import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('surf', Path(__file__).parent / 'surf_installer.py')
surf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(surf)

class Downloads(unittest.TestCase):
    def app(self):
        # No Tk root or display needed to exercise the worker methods.
        app = object.__new__(surf.Installer)
        app.cancelled = False
        app.send = Mock()
        app.post = Mock()
        app.download_file = Mock()
        app._install_all = Mock()
        return app

    def test_discord_uses_architecture_and_unmounts_after_install(self):
        app = self.app()
        order = []
        app._install_all.side_effect = lambda picked: order.append(('install', picked[0]['path']))
        with patch.object(surf.platform, 'machine', return_value='arm64'), \
             patch.object(surf, 'attach', return_value='/Volumes/Discord'), \
             patch.object(surf, 'detach', side_effect=lambda p: order.append(('detach', p))), \
             patch.object(surf, 'bundle_ok', return_value=True), \
             patch.object(surf, 'signature', return_value='Developer ID'), \
             patch.object(surf, 'notarised', return_value=True):
            app._quick_download('Discord')
        self.assertIn('arch=arm64', app.download_file.call_args.args[0])
        self.assertEqual(order, [('install', '/Volumes/Discord/Discord.app'), ('detach', '/Volumes/Discord')])
        self.assertFalse(Path(app.download_file.call_args.args[1]).parent.exists())

    def test_prism_selects_macos_zip_and_rejects_other_host(self):
        app = self.app()
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        payload = {'assets': [{'name':'PrismLauncher-macOS-11.1.1.zip',
                              'browser_download_url':'https://example.com/launcher.zip'}]}
        with patch.object(surf.urllib.request, 'urlopen', return_value=response), \
             patch.object(surf.json, 'load', return_value=payload):
            app._quick_download('Prism Launcher')
        app.download_file.assert_not_called()
        app._install_all.assert_not_called()
        self.assertEqual(app.send.call_args.args, ('done', 'Download failed.'))

    def test_cancel_prevents_install(self):
        app = self.app()
        app.cancelled = True
        with patch.object(surf, 'attach', return_value='/Volumes/Discord'), \
             patch.object(surf, 'detach') as detach, \
             patch.object(surf, 'bundle_ok', return_value=True):
            app._quick_download('Discord')
        app._install_all.assert_not_called()
        detach.assert_called_once()
        self.assertEqual(app.send.call_args.args, ('done', 'Cancelled.'))

    def test_image_stays_mounted_through_install_and_counts_cancellation(self):
        app = self.app()
        order = []
        def install(rec):
            order.append(rec['path'])
            app.cancelled = True
        app._install_one = Mock(side_effect=install)
        with tempfile.TemporaryDirectory() as d, \
             patch.object(surf, 'DEST', d), patch.object(surf, 'MASTERS', d), \
             patch.object(surf, 'attach', return_value='/Volumes/Apps'), \
             patch.object(surf, 'detach', side_effect=lambda p: order.append('detach')):
            app._install_all = surf.Installer._install_all.__get__(app)
            app._install_all([{'name':'One.app','image':'/a.dmg','relative':'One.app'},
                              {'name':'Two.app','image':'/a.dmg','relative':'Two.app'}])
        self.assertEqual(order, ['/Volumes/Apps/One.app', 'detach'])
        self.assertEqual(app.send.call_args.args, ('done', 'Cancelled — 1 installed, 0 failed.'))

if __name__ == '__main__':
    unittest.main()
