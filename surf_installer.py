#!/usr/bin/env python3
"""surf_installer.py - install DMGs into ~/Applications with no admin rights."""

import os
import plistlib
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog

# --- force every font to a family Tk can always resolve ---
_orig_init = tkfont.Font.__init__
def _font_init(self, *a, **k):
    if "family" in k:
        k["family"] = "Helvetica"
    _orig_init(self, *a, **k)
tkfont.Font.__init__ = _font_init

_orig_copy = tkfont.Font.copy
def _font_copy(self, *a, **k):
    f = _orig_copy(self, *a, **k)
    try:
        f.configure(family="Helvetica")
    except Exception:
        pass
    return f
tkfont.Font.copy = _font_copy

def _patch_widget(cls):
    original = cls.__init__
    def wrapper(self, *a, **k):
        fnt = k.get("font")
        if isinstance(fnt, tuple) and fnt and isinstance(fnt[0], str):
            k["font"] = ("Helvetica",) + tuple(fnt[1:])
        original(self, *a, **k)
    cls.__init__ = wrapper

for _cls in (tk.Label, tk.Button, tk.Checkbutton, tk.Entry, tk.Text, tk.Message, tk.Radiobutton):
    _patch_widget(_cls)
# -----------------------------------------------------------

class RoundedPanel(tk.Frame):
    """Canvas-backed rounded surface; children remain ordinary Tk widgets."""
    def __init__(self, parent, surface, background):
        super().__init__(parent, bg=surface, bd=0, padx=8, pady=12)
        self._surface = tk.Canvas(self, bg=background, highlightthickness=0)
        self._surface.place(x=0, y=0, relwidth=1, relheight=1)
        def draw(event):
            w, h, r = event.width, event.height, 18
            self._surface.delete("all")
            self._surface.create_polygon(
                r,0,w-r,0,w,0,w,r,w,h-r,w,h,w-r,h,r,h,0,h,0,h-r,0,r,0,0,
                smooth=True, splinesteps=24, fill=surface, outline=surface)
        self._surface.bind("<Configure>", draw)

_button_init = tk.Button.__init__
def _styled_button(self, *args, **kwargs):
    kwargs.update(cursor="hand2", highlightthickness=0, pady=kwargs.get("pady", 7))
    _button_init(self, *args, **kwargs)
    base = self.cget("background")
    def enter(_event):
        if str(self.cget("state")) != "disabled":
            self.configure(background="#456bce", foreground="white")
    original_fg = self.cget("foreground")
    self.bind("<Enter>", enter)
    self.bind("<Leave>", lambda _event: self.configure(background=base, foreground=original_fg))
tk.Button.__init__ = _styled_button

HOME = os.path.expanduser("~")
DEST = os.path.join(HOME, "Applications")
SUPPORT = os.path.join(HOME, "Library", "Application Support", "SurfInstaller")
MASTERS = os.path.join(SUPPORT, "Masters")
DISK_RE = re.compile(r"^/dev/disk\d+")
FAM = "Helvetica"
MONO = "Menlo"


def run(cmd, timeout=1800):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as exc:
        class R:
            returncode = 1
            stdout = ""
            stderr = str(exc)
        return R()


def mounted_images():
    out = run(["hdiutil", "info"]).stdout
    found, current = [], None
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("image-path"):
            current = s.split(":", 1)[1].strip()
        elif current and DISK_RE.match(s):
            parts = s.split("\t")
            point = parts[-1].strip()
            if point.startswith("/Volumes"):
                found.append((current, point))
    return found


def detach(point):
    if run(["hdiutil", "detach", point]).returncode == 0:
        return True
    return run(["hdiutil", "detach", "-force", point]).returncode == 0


def clear_mounts(dmg):
    for image, point in mounted_images():
        if image == dmg or os.path.basename(image) == os.path.basename(dmg):
            detach(point)


def attach(dmg):
    clear_mounts(dmg)
    r = run(["hdiutil", "attach", "-nobrowse", "-noverify", "-noautoopen", "-readonly", dmg])
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1])
    for line in reversed([l for l in r.stdout.splitlines() if l.strip()]):
        parts = line.split("\t")
        if len(parts) >= 3 and parts[-1].strip().startswith("/Volumes"):
            return parts[-1].strip()
    raise RuntimeError("mounted but no mount point found")


def bundle_ok(bundle):
    if not bundle.endswith(".app"):
        return False
    info = os.path.join(bundle, "Contents", "Info.plist")
    if not os.path.exists(info):
        return False
    try:
        with open(info, "rb") as fh:
            data = plistlib.load(fh)
    except Exception:
        return False
    exe = data.get("CFBundleExecutable")
    if not exe:
        return False
    path = os.path.join(bundle, "Contents", "MacOS", exe)
    return os.path.exists(path) and os.access(path, os.X_OK)


def bundle_id(bundle):
    try:
        with open(os.path.join(bundle, "Contents", "Info.plist"), "rb") as fh:
            return plistlib.load(fh).get("CFBundleIdentifier") or "?"
    except Exception:
        return "?"


def signature(bundle):
    text = run(["codesign", "-dv", "--verbose=2", bundle], timeout=60).stderr
    authority = re.search(r"Authority=(.+)", text)
    team = re.search(r"TeamIdentifier=(\S+)", text)
    if authority:
        name = authority.group(1).strip()
        if team and team.group(1) != "not set":
            name = "%s (%s)" % (name, team.group(1))
        return name
    return "unsigned / ad-hoc"


def notarised(bundle):
    r = run(["spctl", "-a", "-vv", "-t", "exec", bundle], timeout=60)
    return "accepted" in (r.stderr + r.stdout).lower()


def strip_trust(path):
    run(["xattr", "-cr", path])
    run(["xattr", "-dr", "com.apple.provenance", path])
    run(["xattr", "-dr", "com.apple.quarantine", path])


def sign(path):
    run(["xattr", "-cr", path])
    run(["codesign", "--force", "--deep", "--sign", "-", path])


def lock(path):
    run(["chflags", "uchg", path])
    run(["chflags", "-R", "uchg", path])


def unlock(path):
    run(["chflags", "nouchg", path])
    run(["chflags", "-R", "nouchg", path])


def copy_bundle(src, dst):
    name = os.path.basename(src)
    work = tempfile.mkdtemp(prefix="surf-")
    archive = os.path.join(work, "b.zip")
    errors = []
    try:
        r = run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", src, archive])
        if r.returncode == 0:
            out = os.path.join(work, "out")
            os.makedirs(out, exist_ok=True)
            r2 = run(["ditto", "-x", "-k", archive, out])
            if r2.returncode == 0:
                produced = os.path.join(out, name)
                if os.path.exists(produced):
                    if os.path.exists(dst):
                        unlock(dst)
                        shutil.rmtree(dst, ignore_errors=True)
                    shutil.move(produced, dst)
                    return "zip round-trip"
                errors.append("zip produced nothing")
            else:
                errors.append("unzip: " + (r2.stderr.strip() or "failed"))
        else:
            errors.append("zip: " + (r.stderr.strip() or "failed"))
        for label, cmd in (("ditto", ["ditto", src, dst]), ("cp", ["cp", "-R", src, dst])):
            if os.path.exists(dst):
                unlock(dst)
                shutil.rmtree(dst, ignore_errors=True)
            r3 = run(cmd)
            if r3.returncode == 0 and os.path.exists(dst):
                return label
            errors.append("%s: %s" % (label, r3.stderr.strip() or "failed"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    raise RuntimeError(" | ".join(errors))


def running(path):
    return run(["pgrep", "-f", path], timeout=20).returncode == 0


class Installer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Surf Installer")
        self.geometry("960x780")
        self.minsize(820, 680)
        self.dark = "Dark" in run(["defaults", "read", "-g", "AppleInterfaceStyle"], timeout=20).stdout
        self.pal = self.colours()
        self.q = queue.Queue()
        self.rows = []
        self.busy = False
        self.cancelled = False
        self.auto_want = False
        self.mount = None
        self.dmg = ""
        self.f_h1 = (FAM, 28, "bold")
        self.f_h2 = (FAM, 13, "bold")
        self.f_body = (FAM, 12)
        self.f_small = (FAM, 11)
        self.f_mono = (MONO, 11)
        self.build()
        self.after(70, self.drain)
        self.after(120, self.first_show)

    def colours(self):
        if self.dark:
            return dict(bg="#10151f", panel="#1b2433", text="#f0f5ff", dim="#9eafc9",
                        entry="#151d2b", line="#314057", accent="#527df3", ok="#4cc06a",
                        warn="#e0a83c", err="#e8635a")
        return dict(bg="#edf2fa", panel="#ffffff", text="#18243b", dim="#61708a",
                    entry="#ffffff", line="#d2dced", accent="#365fda", ok="#1c7a37",
                    warn="#8f6400", err="#b3261e")

    def build(self):
        p = self.pal
        self.configure(bg=p["bg"])
        head = tk.Frame(self, bg=p["bg"])
        head.pack(fill="x", padx=28, pady=(28, 12))
        tk.Label(head, text="Surf Installer", font=self.f_h1, fg=p["text"], bg=p["bg"]).pack(anchor="w")
        tk.Label(head, text="YOUR APPS. YOUR SPACE.   /   Install disk images into your personal Applications folder.",
                 font=self.f_small, fg=p["dim"], bg=p["bg"]).pack(anchor="w", pady=(2, 0))
        pathrow = tk.Frame(self, bg=p["bg"])
        pathrow.pack(fill="x", padx=28, pady=(12, 6))
        self.path = tk.Entry(pathrow, font=self.f_body, bg=p["entry"], fg=p["text"],
                             insertbackground=p["text"], relief="solid", bd=1)
        self.path.pack(side="left", fill="x", expand=True, ipady=4)
        self.b_browse = tk.Button(pathrow, text="Browse\u2026", font=self.f_small, command=self.browse,
                                  bg=p["panel"], fg=p["text"], relief="solid", bd=1, padx=10)
        self.b_browse.pack(side="left", padx=(6, 0))
        acts = tk.Frame(self, bg=p["bg"])
        acts.pack(fill="x", padx=28)
        self.b_inspect = tk.Button(acts, text="Inspect", font=self.f_small, command=self.inspect,
                                   bg=p["panel"], fg=p["text"], relief="solid", bd=1, padx=10)
        self.b_inspect.pack(side="left")
        self.b_roblox = tk.Button(acts, text="Get Roblox Player", font=self.f_small,
                                  command=self.get_roblox, bg=p["panel"], fg=p["text"],
                                  relief="solid", bd=1, padx=10)
        self.b_roblox.pack(side="left", padx=6)
        self.auto = tk.BooleanVar(value=False)
        tk.Checkbutton(acts, text="Install after inspection", variable=self.auto, font=self.f_small,
                       fg=p["text"], bg=p["bg"], selectcolor=p["panel"],
                       activebackground=p["bg"], activeforeground=p["text"],
                       highlightthickness=0, bd=0).pack(side="left", padx=6)
        listwrap = tk.Frame(self, bg=p["bg"])
        listwrap.pack(fill="both", expand=False, padx=28, pady=10)
        tk.Label(listwrap, text="01   APPLICATIONS IN THIS IMAGE", font=self.f_small,
                 fg=p["dim"], bg=p["bg"]).pack(anchor="w")
        self.listbox = RoundedPanel(listwrap, surface=p["panel"], background=p["bg"])
        self.listbox.pack(fill="x", pady=(4, 0))
        self.empty = tk.Label(self.listbox, text="Nothing inspected yet.", font=self.f_body,
                              fg=p["dim"], bg=p["panel"], pady=14)
        self.empty.pack()
        btns = tk.Frame(self, bg=p["bg"])
        btns.pack(fill="x", padx=28)
        self.b_install = tk.Button(btns, text="Install selected", font=self.f_h2, command=self.install,
                                   bg=p["accent"], fg="#ffffff", relief="flat", padx=14, pady=6,
                                   state="disabled", disabledforeground="#d0d0d0")
        self.b_install.pack(side="left")
        self.b_cancel = tk.Button(btns, text="Cancel", font=self.f_small, command=self.cancel,
                                  bg=p["panel"], fg=p["text"], relief="solid", bd=1, padx=10,
                                  state="disabled")
        self.b_cancel.pack(side="left", padx=6)
        self.status = tk.Label(btns, text="", font=self.f_small, fg=p["dim"], bg=p["bg"])
        self.status.pack(side="left", padx=8)
        self.bar = tk.Canvas(self, height=6, bg=p["line"], highlightthickness=0)
        self.bar.pack(fill="x", padx=28, pady=(10, 0))
        self.fill = self.bar.create_rectangle(0, 0, 0, 6, fill=p["accent"], width=0)
        logwrap = tk.Frame(self, bg=p["bg"])
        logwrap.pack(fill="both", expand=True, padx=28, pady=(10, 0))
        self.log = tk.Text(logwrap, height=9, font=self.f_mono, bg=p["panel"], fg=p["text"],
                           relief="solid", bd=1, wrap="word", padx=8, pady=6)
        self.log.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(logwrap, command=self.log.yview)
        scroll.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=scroll.set, state="disabled")
        for tag, colour in (("ok", p["ok"]), ("warn", p["warn"]), ("err", p["err"]), ("info", p["dim"])):
            self.log.tag_configure(tag, foreground=colour)
        foot = tk.Frame(self, bg=p["bg"])
        foot.pack(fill="x", padx=28, pady=12)
        for text, cmd in (("Clean up", self.cleanup), ("Unlock all", self.unlock_all),
                          ("Restore all", self.restore_all), ("Copy log", self.copy_log)):
            tk.Button(foot, text=text, font=self.f_small, command=cmd, bg=p["panel"],
                      fg=p["text"], relief="solid", bd=1, padx=8).pack(side="left", padx=(0, 6))
        tk.Label(foot, text=DEST, font=self.f_small, fg=p["dim"], bg=p["bg"]).pack(side="right")

    def first_show(self):
        try:
            self.update_idletasks()
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def send(self, kind, payload=None):
        self.q.put((kind, payload))

    def post(self, message, tag="info"):
        self.send("log", (message, tag))

    def drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.write(*payload)
                elif kind == "rows":
                    self.render(payload)
                elif kind == "progress":
                    self.set_progress(payload)
                elif kind == "status":
                    self.status.configure(text=payload)
                elif kind == "done":
                    self.finish(payload)
        except queue.Empty:
            pass
        self.after(70, self.drain)

    def write(self, message, tag="info"):
        self.log.configure(state="normal")
        self.log.insert("end", message.rstrip() + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def set_progress(self, fraction):
        width = self.bar.winfo_width() or 1
        self.bar.coords(self.fill, 0, 0, int(width * max(0.0, min(1.0, fraction))), 6)

    def worker(self, fn):
        if self.busy:
            return
        self.busy = True
        self.cancelled = False
        self.toggle(True)
        self.set_progress(0)
        threading.Thread(target=fn, daemon=True).start()

    def toggle(self, busy):
        state = "disabled" if busy else "normal"
        for w in (self.b_browse, self.b_inspect, self.b_roblox):
            w.configure(state=state)
        self.b_cancel.configure(state="normal" if busy else "disabled")
        if busy:
            self.b_install.configure(state="disabled")
        else:
            self.refresh_install()

    def finish(self, message):
        self.busy = False
        self.toggle(False)
        self.set_progress(1)
        self.status.configure(text=message or "Done.")
        if self.auto_want:
            self.auto_want = False
            self.after(200, self.install)

    def cancel(self):
        self.cancelled = True
        self.write("Cancel requested \u2014 finishing current item.", "warn")

    def browse(self):
        name = filedialog.askopenfilename(title="Choose a disk image",
                                          filetypes=[("Disk image", "*.dmg"), ("All files", "*")])
        if name:
            self.path.delete(0, "end")
            self.path.insert(0, name)
            self.inspect()

    def inspect(self):
        dmg = self.path.get().strip()
        if not dmg or not os.path.exists(dmg):
            self.write("Pick a .dmg first.", "warn")
            return
        if self.busy:
            return
        self.dmg = os.path.abspath(dmg)
        self.inspect_auto = self.auto.get()
        self.clear_rows()
        self.worker(self._inspect)

    def _inspect(self):
        mount = None
        try:
            self.send("status", "Mounting\u2026")
            mount = attach(self.dmg)
            self.post("Mounted at " + mount, "info")
            found = []
            for entry in sorted(os.listdir(mount)):
                if not entry.endswith(".app"):
                    continue
                full = os.path.join(mount, entry)
                if not bundle_ok(full):
                    self.post("%s is an installer stub \u2014 not usable on its own" % entry, "warn")
                    continue
                size = 0
                for root, _dirs, files in os.walk(full):
                    for f in files:
                        try:
                            size += os.path.getsize(os.path.join(root, f))
                        except OSError:
                            pass
                found.append({"name": entry, "path": full, "image": self.dmg, "relative": entry, "size": size, "id": bundle_id(full),
                              "sig": signature(full), "notarised": notarised(full), "var": None})
                self.post("Found %s" % entry, "info")
            if not found:
                self.post("No installable .app in this image.", "err")
            self.send("rows", found)
            if found and self.inspect_auto:
                self.auto_want = True
        except Exception as exc:
            self.post("Inspect failed: %s" % exc, "err")
        finally:
            if mount:
                detach(mount)
            self.send("done", "Inspected.")

    def clear_rows(self):
        for child in self.listbox.winfo_children():
            
            if not isinstance(child, tk.Canvas):
                child.destroy()
        self.rows = []
        self.empty = tk.Label(self.listbox, text="Nothing inspected yet.", font=self.f_body,
                              fg=self.pal["dim"], bg=self.pal["panel"], pady=14)
        self.empty.pack()
        self.refresh_install()

    def render(self, records):
        self.empty.destroy()
        p = self.pal
        for rec in records:
            row = tk.Frame(self.listbox, bg=p["panel"])
            row.pack(fill="x", pady=10, padx=16)
            rec["var"] = tk.BooleanVar(value=True)
            tk.Checkbutton(row, variable=rec["var"], bg=p["panel"], fg=p["text"],
                           selectcolor=p["panel"], activebackground=p["panel"],
                           highlightthickness=0, bd=0,
                           command=self.refresh_install).pack(side="left")
            tk.Label(row, text=rec["name"], font=self.f_h2, fg=p["text"], bg=p["panel"]).pack(side="left")
            detail = "%.0f MB \u00b7 %s \u00b7 %s" % (rec["size"] / 1e6, rec["sig"],
                                                   "notarised" if rec["notarised"] else "not notarised")
            tk.Label(row, text=detail, font=self.f_small, fg=p["dim"], bg=p["panel"], wraplength=650, justify="left").pack(anchor="w", padx=8, pady=4)
            self.rows.append(rec)
        self.refresh_install()

    def refresh_install(self):
        picked = [r for r in self.rows if r["var"] and r["var"].get()]
        self.b_install.configure(state="normal" if picked and not self.busy else "disabled")
        self.status.configure(text="%d selected" % len(picked) if picked else "")

    def install(self):
        picked = [r for r in self.rows if r["var"] and r["var"].get()]
        if picked:
            self.worker(lambda: self._install_all(picked))

    def _install_all(self, picked):
        completed = failures = 0
        mounts = {}
        try:
            os.makedirs(DEST, exist_ok=True)
            os.makedirs(MASTERS, exist_ok=True)
            for index, original in enumerate(picked):
                if self.cancelled:
                    break
                rec = dict(original)
                self.send("status", "Installing %s…" % rec["name"])
                try:
                    image = rec.get("image")
                    if image:
                        if image not in mounts:
                            mounts[image] = attach(image)
                        rec["path"] = os.path.join(mounts[image], rec["relative"])
                    self._install_one(rec)
                    completed += 1
                except Exception as exc:
                    failures += 1
                    self.post("%s failed: %s" % (rec["name"], exc), "err")
                self.send("progress", (index + 1) / len(picked))
        except Exception as exc:
            failures += 1
            self.post("Installation failed: %s" % exc, "err")
        finally:
            for mount in mounts.values():
                detach(mount)
            self.send("done", "%s — %d installed, %d failed." %
                      ("Cancelled" if self.cancelled else "Finished", completed, failures))

    def _install_one(self, rec):
        name = rec["name"]
        target = os.path.join(DEST, name)
        self.post("Installing %s" % name, "info")
        if os.path.exists(target):
            self.post("%s already installed \u2014 replacing" % name, "warn")
            unlock(target)
            shutil.rmtree(target, ignore_errors=True)
        how = copy_bundle(rec["path"], target)
        self.post("Copied via %s" % how, "info")
        strip_trust(target)
        if not bundle_ok(target):
            shutil.rmtree(target, ignore_errors=True)
            raise RuntimeError("copy did not verify \u2014 rolled back")
        if rec["sig"].startswith("unsigned") or not rec["notarised"]:
            self.post("%s is not notarised \u2014 re-signing ad-hoc" % name, "warn")
            sign(target)
        master = os.path.join(MASTERS, name)
        try:
            if os.path.exists(master):
                unlock(master)
                shutil.rmtree(master, ignore_errors=True)
            copy_bundle(target, master)
            strip_trust(master)
            lock(master)
        except Exception as exc:
            self.post("Master copy failed: %s" % exc, "warn")
        lock(target)
        run(["open", "-R", target])
        self.post("%s installed and locked" % name, "ok")
        threading.Thread(target=self._watch, args=(target, master, name), daemon=True).start()

    def _watch(self, target, master, name):
        time.sleep(9)
        if not os.path.exists(target):
            self.post("%s vanished after launch \u2014 restoring" % name, "warn")
            for attempt in range(1, 4):
                try:
                    copy_bundle(master, target)
                    strip_trust(target)
                    sign(target)
                    lock(target)
                    run(["open", target])
                    self.post("Restored %s (attempt %d)" % (name, attempt), "ok")
                except Exception as exc:
                    self.post("Restore %d failed: %s" % (attempt, exc), "err")
                time.sleep(11)
                if os.path.exists(target):
                    return
            self.post("%s keeps disappearing \u2014 master copy is in Application Support" % name, "err")
            return
        if running(target):
            return
        self.post("%s is on disk but not running \u2014 repairing" % name, "warn")
        for _attempt in range(2):
            unlock(target)
            sign(target)
            lock(target)
            run(["open", target])
            time.sleep(9)
            if running(target):
                self.post("%s launched after repair" % name, "ok")
                return
        self.post("%s still won't stay open" % name, "err")

    def get_roblox(self):
        self.worker(self._roblox)

    def _roblox(self):
        import json
        import urllib.request
        work = tempfile.mkdtemp(prefix="roblox-")
        try:
            self.send("status", "Resolving Roblox version\u2026")
            url = "https://clientsettingscdn.roblox.com/v2/client-version/MacPlayer"
            with urllib.request.urlopen(url, timeout=30) as fh:
                version = json.load(fh)["clientVersionUpload"]
            self.post("Roblox version %s" % version, "info")
            archive = os.path.join(work, "player.zip")
            self.send("status", "Downloading Roblox Player\u2026")
            urllib.request.urlretrieve("https://setup.rbxcdn.com/mac/%s-RobloxPlayer.zip" % version, archive)
            self.post("Downloaded %.1f MB" % (os.path.getsize(archive) / 1e6), "info")
            out = os.path.join(work, "out")
            os.makedirs(out)
            run(["ditto", "-x", "-k", archive, out])
            apps = [d for d in os.listdir(out) if d.endswith(".app")]
            if not apps:
                raise RuntimeError("archive did not contain an app")
            full = os.path.join(out, apps[0])
            rec = {"name": apps[0], "path": full, "size": os.path.getsize(archive),
                   "id": bundle_id(full), "sig": signature(full), "notarised": False, "var": None}
            self.send("rows", [rec])
            self._install_all([rec])
        except Exception as exc:
            self.post("Roblox fetch failed: %s" % exc, "err")
            self.send("done", "Roblox failed.")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def cleanup(self):
        n = 0
        for _image, point in mounted_images():
            if detach(point):
                n += 1
        self.write("Detached %d volume(s)." % n, "ok")

    def unlock_all(self):
        if not os.path.isdir(DEST):
            self.write("Nothing installed yet.", "warn")
            return
        for name in os.listdir(DEST):
            if name.endswith(".app"):
                unlock(os.path.join(DEST, name))
        self.write("Unlocked everything in ~/Applications.", "ok")

    def restore_all(self):
        if not os.path.isdir(MASTERS):
            self.write("No master copies yet.", "warn")
            return
        self.worker(self._restore_all)

    def _restore_all(self):
        names = [n for n in os.listdir(MASTERS) if n.endswith(".app")]
        for index, name in enumerate(names):
            if self.cancelled:
                break
            target = os.path.join(DEST, name)
            try:
                copy_bundle(os.path.join(MASTERS, name), target)
                strip_trust(target)
                sign(target)
                lock(target)
                self.post("Restored %s" % name, "ok")
            except Exception as exc:
                self.post("%s restore failed: %s" % (name, exc), "err")
            self.send("progress", (index + 1) / max(1, len(names)))
        self.send("done", "Restore pass complete.")

    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log.get("1.0", "end"))
        self.write("Log copied to clipboard.", "info")


if __name__ == "__main__":
    if sys.platform != "darwin":
        raise SystemExit("Surf Installer requires macOS.")
    app = Installer()
    if "--smoke-test" in sys.argv:
        app.update_idletasks()
        app.update()
        app.destroy()
        print("Classic GUI smoke test passed")
    else:
        app.mainloop()
