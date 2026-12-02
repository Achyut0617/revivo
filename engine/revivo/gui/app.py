"""Tkinter GUI: CHECK / FIX (checklist) / UNDO / DEEP CLEAN, for any supported brand."""
from __future__ import annotations

import threading
import tkinter as tk
from dataclasses import fields
from tkinter import messagebox, scrolledtext

from revivo.engine.ai.advisor import advise
from revivo.engine.ai.loop import give_feedback, remember_fix, settle
from revivo.engine.ai.store import ProfileStore
from revivo.engine.adb import Adb, device_status, download_platform_tools, find_adb
from revivo.engine.checks import run_checks
from revivo.engine.deepclean import clean, removed_packages, scan
from revivo.engine.detect import DeviceInfo
from revivo.engine.fixes import BLOCKED_HINT, FixPlan, plan_from_selection, run_fixes, undo_all
from revivo.engine.report import device_lines, format_advice, format_report, format_steps, plural, save_report
from revivo.engine.rulebook import load_rulebook
from revivo.engine.selection import Selection, select_packages
from revivo.paths import app_base  # noqa: F401  (re-exported for older imports)


def fix_summary(plan: FixPlan) -> str:
    n = len(plan.remove)
    return f"{plural(n, 'app')} will be removed, {len(plan.restrict)} restricted"


def size_text(kb: int) -> str:
    if kb >= 1024 * 1024:
        return f"{kb / 1024 / 1024:.2f} GB"
    if kb >= 1024:
        return f"{kb / 1024:.1f} MB"
    return f"{kb} KB"


def device_from_report(report: dict) -> DeviceInfo:
    d = report["device"]
    return DeviceInfo(**{f.name: d[f.name] for f in fields(DeviceInfo)})


def scroll_list(parent) -> tk.Frame:
    """A vertically scrollable frame inside `parent`; returns the inner frame to pack rows into."""
    canvas = tk.Canvas(parent, highlightthickness=0)
    bar = tk.Scrollbar(parent, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas)
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=bar.set)
    canvas.bind("<Enter>", lambda e: canvas.bind_all(
        "<MouseWheel>", lambda ev: canvas.yview_scroll(int(-ev.delta / 120), "units")))
    canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
    canvas.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    return inner


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.base = app_base()
        self.adb: Adb | None = None
        self.report: dict | None = None
        self.selection: Selection | None = None
        self.clean_items = []
        self.clean_ctx = (None, set())
        self.busy = False
        self.store = ProfileStore(self.base)
        self.rb = load_rulebook()

        root.title("Revivo — Phone Doctor")
        root.geometry("760x600")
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
            tk.Button(bar, text="🧹 DEEP CLEAN", command=lambda: self.start(self.do_scan, then=self.ask_clean),
                      **style),
        ]
        for b in self.btns:
            b.pack(side="left", padx=6, pady=6)
        self.advice: dict | None = None
        self.rate_btn = tk.Button(top, text="👍 Rate advice", command=self.ask_feedback, state="disabled")
        self.rate_btn.pack(side="right", padx=6)  # top row: the big-button row has no room left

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
        self.report, self.selection = None, None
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
        self.report = run_checks(self.adb, self.rb)
        self.selection = None
        if self.report.get("bloat_present") is not None:
            self.selection = select_packages(self.rb, device_from_report(self.report), self.report["installed"])
        phone = device_lines(self.report)[0]
        self.root.after(0, lambda: self.status.configure(text="● " + phone, fg="#1a7f37"))
        text = format_report(self.report)
        self.advice = None
        try:  # advice is extra; it must never break CHECK
            prof = settle(self.store, self.report)
            self.advice = advise(self.report, self.rb, self.selection, prof).to_dict()
            text += "\n\n" + format_advice(self.advice)
        except Exception as e:
            text += f"\n\nAdvice unavailable: {e}"
        has = bool(self.advice and self.advice.get("suggestions"))
        self.root.after(0, lambda: self.rate_btn.configure(state="normal" if has else "disabled"))
        path = save_report(text, self.base / "reports", "check")
        self.log("\n" + text + f"\n\nSaved: {path}")

    def ask_feedback(self):
        """👍 / 👎 per suggestion, like the desktop app; the advisor learns from it for this phone."""
        if not self.report or not self.advice:
            return
        win = tk.Toplevel(self.root)
        win.title("Was this advice useful?")
        win.geometry("620x380")
        tk.Label(win, text="Tell the advisor which suggestions help. It ranks them for this phone next time.",
                 wraplength=580, justify="left").pack(anchor="w", padx=10, pady=8)
        rows = scroll_list(win)
        for s in self.advice.get("suggestions", [])[:6]:
            row = tk.Frame(rows)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=s["title"], anchor="w", width=46).pack(side="left")
            note = tk.Label(row, text="", fg="#1a7f37", width=10)

            def send(accepted, action=s["action"], note=note, row=row):
                give_feedback(self.store, self.report, action, accepted)
                note.configure(text="thanks ✓")
                for w in row.winfo_children():
                    if isinstance(w, tk.Button):
                        w.configure(state="disabled")

            tk.Button(row, text="👍", command=lambda f=send: f(True)).pack(side="left")
            tk.Button(row, text="👎", command=lambda f=send: f(False)).pack(side="left", padx=4)
            note.pack(side="left")

    def blocked_hint(self) -> str:
        brand = self.rb.brands.get((self.report or {}).get("device", {}).get("brand_id", ""))
        return " ".join(q["hint"] for q in brand.quirks) if brand and brand.quirks else BLOCKED_HINT

    # ---------- fix ----------
    def ask_fix(self):
        if self.report is None:  # check on the worker thread, then come back here
            self.start(self.do_check, then=self.ask_fix)
            return
        if self.selection is None:
            messagebox.showwarning("Revivo", "Couldn't read the app list. Reconnect the phone and run CHECK.")
            self.report = None
            return
        sel = self.selection
        win = tk.Toplevel(self.root)
        win.title("Choose what FIX changes")
        win.geometry("720x520")
        win.transient(self.root)
        win.grab_set()
        tk.Label(win, anchor="w", justify="left", wraplength=690, text=(
            "Ticked = recommended for this phone. Unticked = optional: tick only if you are sure you "
            "don't use it. Every app change can be undone with UNDO.")).pack(fill="x", padx=10, pady=(8, 4))
        summary = tk.Label(win, anchor="w", font=("Segoe UI", 10, "bold"))
        frame = tk.Frame(win)
        frame.pack(fill="both", expand=True, padx=10)
        inner = scroll_list(frame)
        vars_: dict[str, tk.BooleanVar] = {}

        def chosen() -> FixPlan:
            return plan_from_selection(sel, {p for p, v in vars_.items() if v.get()})

        def refresh():
            summary.configure(text=fix_summary(chosen()) +
                              " · plus animations 0.5x, clear caches, storage trim, recompile apps")

        def on_tick(c, var):
            if var.get() and c.warning:
                messagebox.showwarning("Careful", f"{c.package}\n\n{c.warning}", parent=win)
            refresh()

        def section(title, cands, ticked):
            tk.Label(inner, text=title, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(6, 0))
            if not cands:
                tk.Label(inner, text="  (none)", anchor="w").pack(fill="x")
            for c in cands:
                var = tk.BooleanVar(value=ticked)
                vars_[c.package] = var
                verb = "Stop in background" if c.action == "restrict" else "Remove"
                desc = (c.description or "")[:90]
                label = f"{verb}: {c.package}" + (f"  — {desc}" if desc else "") + ("   ⚠" if c.warning else "")
                tk.Checkbutton(inner, text=label, variable=var, anchor="w", justify="left",
                               command=lambda c=c, var=var: on_tick(c, var)).pack(fill="x")

        section(f"Recommended ({len(sel.ticked)})", sel.ticked, True)
        section(f"Optional ({len(sel.unticked)})", sel.unticked, False)
        summary.pack(fill="x", padx=10, pady=4)
        refresh()
        btns = tk.Frame(win)
        btns.pack(fill="x", padx=10, pady=(0, 10))

        def apply():
            plan = chosen()
            lines = [f"Remove: {p}" for p in plan.remove] + [f"Stop in background: {p}" for p in plan.restrict]
            msg = (fix_summary(plan) + ".\n\n" + "\n".join(lines[:25] or ["(no apps)"]) +
                   ("\n..." if len(lines) > 25 else "") +
                   "\n\nAlso: animations 0.5x, clear caches, storage trim, recompile apps (10-20 min)."
                   "\nAll app and setting changes can be undone with UNDO.")
            if messagebox.askyesno("Apply fixes?", msg, parent=win):
                win.destroy()
                self.start(lambda: self.do_fix(plan))

        tk.Button(btns, text="Apply", width=12, command=apply).pack(side="right", padx=4)
        tk.Button(btns, text="Cancel", width=12, command=win.destroy).pack(side="right")

    def do_fix(self, plan: FixPlan):
        results = run_fixes(self.adb, self.rb, plan, self.base / "backups", self.blocked_hint(), self.log)
        try:
            remember_fix(self.store, self.report, plan, results)
        except OSError:
            pass  # learning is best-effort
        text = format_steps(results)
        path = save_report(text, self.base / "reports", "fix")
        self.log("\n" + text + f"\nSaved: {path}\n\nRe-checking...")
        self.do_check()

    # ---------- deep clean ----------
    def do_scan(self):
        self.log("Looking for caches, thumbnails and leftovers (photos and media are never touched)...")
        if self.report is None:
            self.report = run_checks(self.adb, self.rb)
        brand = self.rb.brands.get(self.report["device"]["brand_id"])
        removed = removed_packages(self.base / "backups")
        self.clean_ctx = (brand, removed)
        self.clean_items = scan(self.adb, brand, removed)
        self.log(f"Found {plural(len(self.clean_items), 'item')}, {size_text(sum(i.kb for i in self.clean_items))} in total.")

    def ask_clean(self):
        items = self.clean_items
        if not items:
            messagebox.showinfo("Deep clean", "Nothing to clean.")
            return
        brand, removed = self.clean_ctx
        win = tk.Toplevel(self.root)
        win.title("Deep clean")
        win.geometry("720x480")
        win.transient(self.root)
        win.grab_set()
        tk.Label(win, anchor="w", justify="left", wraplength=690, text=(
            "These are caches, thumbnails, logs and leftovers of removed apps. Your photos, videos, "
            "WhatsApp media, downloads and documents are never included.")).pack(fill="x", padx=10, pady=8)
        frame = tk.Frame(win)
        frame.pack(fill="both", expand=True, padx=10)
        inner = scroll_list(frame)
        rows = []
        for it in items:
            var = tk.BooleanVar(value=True)
            rows.append((it, var))
            tk.Checkbutton(inner, text=f"{size_text(it.kb):>10}  [{it.kind}]  {it.path}", variable=var,
                           anchor="w", font=("Consolas", 9)).pack(fill="x")
        btns = tk.Frame(win)
        btns.pack(fill="x", padx=10, pady=10)

        def go():
            chosen = [it for it, v in rows if v.get()]
            if not chosen:
                return
            total = size_text(sum(i.kb for i in chosen))
            if messagebox.askyesno("Delete?", f"Delete {plural(len(chosen), 'item')} ({total})?\n\n"
                                   "Deleted files can't be restored (UNDO does not cover deep clean).",
                                   parent=win):
                win.destroy()
                paths = list(brand.clean_paths) if brand else []
                self.start(lambda: self.do_clean(chosen, removed, paths))

        tk.Button(btns, text="Delete selected", width=16, command=go).pack(side="right", padx=4)
        tk.Button(btns, text="Cancel", width=12, command=win.destroy).pack(side="right")

    def do_clean(self, items, removed, brand_paths):
        results = clean(self.adb, items, removed, brand_paths, self.log)
        text = format_steps(results)
        path = save_report(text, self.base / "reports", "deepclean")
        self.log("\n" + text + f"\nSaved: {path}")
        self.report = None

    # ---------- undo ----------
    def ask_undo(self):
        if messagebox.askyesno("Undo?", "Restore every app and setting Revivo changed?"):
            self.start(self.do_undo)

    def do_undo(self):
        results = undo_all(self.adb, self.rb, self.base / "backups", self.log)
        self.log("\n" + format_steps(results))
        self.report = None


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
