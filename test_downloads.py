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
