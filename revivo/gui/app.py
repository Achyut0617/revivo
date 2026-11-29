"""Tkinter GUI: CHECK / FIX / UNDO."""
from __future__ import annotations

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext

from revivo.engine.adb import Adb, device_status, download_platform_tools, find_adb
from revivo.engine.rulebook import load_rulebook
from revivo.engine.checks import run_checks
from revivo.engine.fixes import FixPlan, run_fixes, undo_all
from revivo.engine.report import format_report, format_steps, save_report


def app_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.base = app_base()
        self.adb: Adb | None = None
        self.report: dict | None = None
        self.busy = False
        self.rb = load_rulebook()
        x = self.rb.overrides["brands"]["xiaomi"]  # interim until Task 9 checklist
        self.bloat = [{"package": p, "action": "remove"} for p in x["remove"]] + \
                     [{"package": p, "action": "restrict"} for p in x["restrict"]]

        root.title("Phone Doctor — Redmi Note 11T 5G")
        root.geometry("680x580")
        top = tk.Frame(root)
        top.pack(fill="x", padx=10, pady=8)
        self.status = tk.Label(top, text="Starting...", anchor="w", font=("Segoe UI", 10, "bold"))
        self.status.pack(side="left", fill="x", expand=True)
        tk.Button(top, text="Refresh", command=self.detect).pack(side="right")

        bar = tk.Frame(root)
        bar.pack(fill="x", padx=10)
        style = {"font": ("Segoe UI", 12, "bold"), "width": 12, "height": 2}
        self.btns = [
            tk.Button(bar, text="🔍 CHECK", command=lambda: self.start(self.do_check), **style),
            tk.Button(bar, text="🛠 FIX", command=self.ask_fix, **style),
            tk.Button(bar, text="↩ UNDO", command=self.ask_undo, **style),
        ]
        for b in self.btns:
            b.pack(side="left", padx=6, pady=6)

        self.out = scrolledtext.ScrolledText(root, font=("Consolas", 10), state="disabled")
        self.out.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        root.after(100, self.setup_adb)

    # ---------- UI helpers (thread-safe) ----------
    def log(self, text: str):
        def _do():
            self.out.configure(state="normal")
            self.out.insert("end", text + "\n")
            self.out.see("end")
            self.out.configure(state="disabled")
        self.root.after(0, _do)

    def clear(self):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")

    def set_buttons(self):
        state = "normal" if (self.adb and self.adb.serial and not self.busy) else "disabled"
        for b in self.btns:
            b.configure(state=state)

    # ---------- setup ----------
    def setup_adb(self):
        path = find_adb(self.base)
        if not path:
            if not messagebox.askyesno("ADB needed",
                                       "Download Android platform-tools from Google (~7 MB)?"):
                self.status.configure(text="ADB is required. Restart the app to download it.")
                self.set_buttons()
                return
            self.status.configure(text="Downloading platform-tools...")
            self.root.update()
            try:
                path = download_platform_tools(self.base)
            except Exception as e:
                self.status.configure(text=f"Download failed: {e}")
                self.set_buttons()
                return
        self.adb = Adb(path)
        self.detect()

    def detect(self):
        if not self.adb:
            return
        serial, msg = device_status(self.adb.devices())
        self.adb.serial = serial
        self.status.configure(text=("● " if serial else "○ ") + msg,
                              fg="#1a7f37" if serial else "#b42318")
        self.set_buttons()

    # ---------- jobs ----------
    def start(self, job, then=None):
        """Run job on a worker thread; on success run `then` on the UI thread after busy clears."""
        if self.busy:
            return
        self.busy = True
        self.set_buttons()
        self.clear()

        def runner():
            ok = False
            try:
                job()
                ok = True
            except Exception as e:
                self.log(f"\nError: {e}")
            finally:
                self.busy = False
                if ok and then:
                    self.root.after(0, then)
                self.root.after(0, self.set_buttons)
        threading.Thread(target=runner, daemon=True).start()

    def do_check(self):
        self.log("Checking phone health...")
        self.report = run_checks(self.adb, [e["package"] for e in self.bloat])
        text = format_report(self.report)
        path = save_report(text, self.base / "reports", "check")
        self.log("\n" + text + f"\n\nSaved: {path}")

    def ask_fix(self):
        if self.report is None:  # check on the worker thread, then come back here
            self.start(self.do_check, then=self.ask_fix)
            return
        if self.report.get("bloat_present") is None:
            messagebox.showwarning("Phone Doctor", "Couldn't read the app list. Reconnect the phone and run CHECK.")
            self.report = None
            return
        have = set(self.report["installed"])
        rem = [e["package"] for e in self.bloat if e["action"] == "remove" and e["package"] in have]
        res = [e["package"] for e in self.bloat if e["action"] == "restrict" and e["package"] in have]
        msg = (f"Remove {len(rem)} apps:\n  " + "\n  ".join(rem or ["(none)"]) +
               f"\n\nStop in background ({len(res)}):\n  " + "\n  ".join(res or ["(none)"]) +
               "\n\nAlso: animations 0.5x, clear caches, storage trim, recompile apps."
               "\n\nAll changes can be undone with UNDO. Compiling apps can take 10–20 minutes.")
        if messagebox.askyesno("Apply fixes?", msg):
            self.start(self.do_fix)

    def do_fix(self):
        have = set(self.report["installed"])
        plan = FixPlan([e["package"] for e in self.bloat if e["action"] == "remove" and e["package"] in have],
                       [e["package"] for e in self.bloat if e["action"] == "restrict" and e["package"] in have])
        results = run_fixes(self.adb, self.rb, plan, self.base / "backups", progress=self.log)
        text = format_steps(results)
        path = save_report(text, self.base / "reports", "fix")
        self.log("\n" + text + f"\nSaved: {path}\n\nRe-checking...")
        self.report = run_checks(self.adb, [e["package"] for e in self.bloat])
        self.log("\n" + format_report(self.report))

    def ask_undo(self):
        if messagebox.askyesno("Undo?", "Restore every app and setting Phone Doctor changed?"):
            self.start(self.do_undo)

    def do_undo(self):
        results = undo_all(self.adb, self.rb, self.base / "backups", self.log)
        self.log("\n" + format_steps(results))
        self.report = None


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
