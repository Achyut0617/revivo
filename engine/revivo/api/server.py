"""Local engine API for the desktop and phone apps.

Safety: binds 127.0.0.1 only; every request needs the X-Revivo-Token header; the Host header
must be 127.0.0.1 or localhost (blocks DNS rebinding from web pages); no CORS, so browsers
cannot read responses from other origins.
"""
from __future__ import annotations

import os
import re
import secrets
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from revivo import __version__
from revivo.engine.ai.advisor import advise
from revivo.engine.ai.learn import record_feedback, record_outcome, set_pending
from revivo.engine.ai.store import ProfileStore, device_key
from revivo.engine.checks import run_checks
from revivo.engine.deepclean import CleanItem, clean, is_allowed_path, removed_packages, scan
from revivo.engine.detect import DeviceInfo, detect
from revivo.engine.fixes import (BLOCKED_HINT, DEFAULT_ACTIONS, FixPlan, StepResult, fix_step_count, run_fixes,
                                 undo_all, undo_step_count)
from revivo.engine.report import format_advice, format_report, format_steps, save_report
from revivo.engine.rulebook import Rulebook
from revivo.engine.selection import select_packages

ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
HISTORY_KEEP = 100  # CHECKs remembered per phone


def history_point(r: dict, at: str) -> dict:
    """The few numbers worth charting from one CHECK report (None where unavailable)."""
    ram_free = None
    if r.get("ram_total_kb") and r.get("ram_avail_kb") is not None:
        ram_free = round(100 * r["ram_avail_kb"] / r["ram_total_kb"])
    return {"at": at, "score": r.get("score"), "storage_pct": r.get("storage_pct"),
            "ram_free_pct": ram_free, "battery_capacity_pct": r.get("battery_capacity_pct"),
            "bloat": len(r.get("bloat_present") or [])}


REPORT_NAME = re.compile(r"[A-Za-z0-9_-]+\.txt")
NO_PHONE = "No phone found. Connect USB and turn on USB debugging."
NO_ADB = "ADB is not installed yet. Click Get ADB to download Google's platform-tools (~7 MB)."


class FixBody(BaseModel):
    remove: list[str] = []
    restrict: list[str] = []
    actions: list[str] = []


class CleanBody(BaseModel):
    paths: list[str]


class FeedbackBody(BaseModel):
    action: str
    accepted: bool


def _host_ok(host: str) -> bool:
    host = host.strip().lower()
    name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return name in ALLOWED_HOSTS


def _err(code: int, msg: str) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=code)


def create_app(adb_provider: Callable[[], object | None], rb: Rulebook, base_dir: Path, token: str,
               adb_finder: Callable[[], str | None] | None = None,
               adb_downloader: Callable[..., str] | None = None,
               phones=None) -> FastAPI:
    """`adb_finder` says where ADB is (None = not installed); `adb_downloader(log)` fetches it.
    Both default to "ADB is there" / "can't download" so tests and old callers keep working.
    `phones` (a revivo.engine.phones.Phones) gives /devices the real connection status."""
    base_dir = Path(base_dir)
    find = adb_finder or (lambda: "adb")
    backups = base_dir / "backups"
    app = FastAPI(title="Revivo engine", docs_url=None, redoc_url=None, openapi_url=None)
    pool = ThreadPoolExecutor(max_workers=1)
    jobs: dict[str, dict] = {}
    lock = threading.Lock()
    store = ProfileStore(base_dir)
    last_reports: dict[str, dict] = {}
    last_phone: dict[str, str | None] = {"key": None}  # phone of the most recent CHECK
    ai_lock = threading.Lock()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if not _host_ok(request.headers.get("host", "")):
            return _err(403, "Forbidden host")
        if not secrets.compare_digest(request.headers.get("x-revivo-token", ""), token):
            return _err(401, "Missing or wrong X-Revivo-Token")
        return await call_next(request)

    def submit(fn, report_kind: str | None = None, total: int | None = None) -> dict:
        """Run `fn(log)` on the worker. With `report_kind`, its steps are saved to reports/ too.
        `total` = how many steps it will run, for GET /jobs progress."""
        jid = uuid.uuid4().hex[:12]
        job = {"status": "running", "log": [], "results": None, "total": total}
        with lock:
            jobs[jid] = job

        def run():
            try:
                res = fn(job["log"].append)
                if report_kind:
                    try:  # a report that can't be written must not turn a done job into an error
                        saved = save_report(format_steps(res), base_dir / "reports", report_kind)
                        job["log"].append(f"Report saved: {saved.name}")
                    except OSError as e:
                        job["log"].append(f"Report not saved: {e}")
                job["results"] = [asdict(r) for r in res]
                job["status"] = "done"
            except Exception as e:  # reported through the job, never crashes the server
                job["log"].append(f"error: {e}")
                job["status"] = "error"

        pool.submit(run)
        return {"job": jid}

    def phone_state(adb):
        device = detect(adb, rb)
        pm = adb.shell("pm list packages --user 0")
        installed = [l.split(":", 1)[1].strip() for l in pm.out.splitlines() if l.startswith("package:")] \
            if pm.ok else []
        return device, select_packages(rb, device, installed)

    def default_actions(brand_id: str) -> list[dict]:
        """The default FIX actions that are in the catalog and apply to this brand, in FIX order."""
        out = []
        for a in DEFAULT_ACTIONS:
            v = rb.actions.get(a)
            if v and v["kind"] in ("setting", "shell") and (v.get("brands", "all") == "all" or brand_id in v["brands"]):
                out.append({"id": a, "title": v["title"], "risk": v["risk"]})
        return out

    def key_of(d: dict) -> str:
        return device_key(d.get("brand_id", ""), d.get("model", ""))

    def checked(adb) -> tuple[dict, str, dict | None]:
        """CHECK, then settle any pending FIX outcome so the advisor learns from it.
        Also returns this phone's previous CHECK ({score, at}) if there was one."""
        r = run_checks(adb, rb)
        k = key_of(r["device"])
        with ai_lock:
            prof = store.load(k)
            record_outcome(prof, r)
            prev = prof.get("last_check") if isinstance(prof.get("last_check"), dict) else None
            if r.get("score") is not None:
                prof["last_check"] = {"score": r["score"], "at": datetime.now().isoformat(timespec="seconds")}
                # "history" is the advisor's FIX log; CHECK numbers live under "checks"
                pts = prof.get("checks") if isinstance(prof.get("checks"), list) else []
                prof["checks"] = (pts + [history_point(r, prof["last_check"]["at"])])[-HISTORY_KEEP:]
            store.save(k, prof)
            last_reports[k] = r
            last_phone["key"] = k
        return r, k, prev

    @app.get("/version")
    def version():
        return {"engine": __version__}

    @app.get("/devices")
    def devices():
        if not find():
            return {"serial": None, "message": NO_ADB, "adb": False}
        if phones is not None:
            return {**phones.status(), "adb": True}
        adb = adb_provider()
        if adb is None:
            return {"serial": None, "message": NO_PHONE, "adb": True}
        serial = getattr(adb, "serial", None)
        return {"serial": serial, "message": f"Connected ({serial})", "adb": True}

    @app.post("/select")
    def select(body: dict):
        """Pick which of several connected phones to work on: {"serial": "..."}."""
        if phones is None:
            return _err(501, "This engine can't switch phones.")
        serial = body.get("serial") if isinstance(body, dict) else None
        if not isinstance(serial, str) or not phones.select(serial):
            return _err(404, "That phone isn't connected (or not allowed yet).")
        return phones.status()

    @app.post("/wireless/pair")
    def wireless_pair(body: dict):
        """Wi-Fi debugging, step 1: {"address": "192.168.1.5:37011", "code": "123456"}."""
        if phones is None:
            return _err(501, "This engine can't use Wi-Fi debugging.")
        r = phones.pair(str(body.get("address", "")), str(body.get("code", "")))
        return {"ok": True, "message": r.out} if r.ok else _err(400, r.out)

    @app.post("/wireless/connect")
    def wireless_connect(body: dict):
        """Wi-Fi debugging, step 2: {"address": "192.168.1.5:5555"}; that phone becomes the chosen one."""
        if phones is None:
            return _err(501, "This engine can't use Wi-Fi debugging.")
        r = phones.connect(str(body.get("address", "")))
        return {**phones.status(), "ok": True} if r.ok else _err(400, r.out)

    @app.post("/setup/adb")
    def setup_adb():
        """Download Google's platform-tools into the data folder (a job, like FIX)."""
        if adb_downloader is None:
            return _err(501, "This engine can't download ADB. Install Android platform-tools yourself.")
        where = find()
        if where:
            return _err(409, f"ADB is already installed ({where}).")

        def go(log):
            log("Downloading Android platform-tools from Google...")
            path = adb_downloader(log)
            log(f"ADB ready: {path}")
            return [StepResult("Download platform-tools", "ok", path)]

        return submit(go)

    def full_advice(r: dict, k: str) -> dict:
        names = DeviceInfo.__dataclass_fields__
        dev = DeviceInfo(**{n: v for n, v in r["device"].items() if n in names})
        sel = select_packages(rb, dev, r.get("installed") or [])
        with ai_lock:
            prof = store.load(k)
        return advise(r, rb, sel, prof).to_dict()

    @app.post("/checkup")
    def checkup():
        """CHECK + Advice from one read of the phone; the text report is saved to reports/."""
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        try:
            r, k, prev = checked(adb)
        except RuntimeError as e:
            return _err(409, str(e))
        text = format_report(r)
        if prev and r.get("score") is not None:
            text = text.replace(f"Score: {r['score']}/100",
                                f"Score: {r['score']}/100 ({r['score'] - prev['score']:+d} since {prev['at'][:10]})", 1)
        try:  # advice is extra; it must never break CHECK
            adv = full_advice(r, k)
            text += "\n\n" + format_advice(adv)
        except Exception as e:
            adv = None
            text += f"\n\nAdvice unavailable: {e}"
        saved = save_report(text, base_dir / "reports", "check")
        return {"report": r, "advice": adv, "saved": saved.name, "text": text, "previous": prev}

    @app.post("/check")
    def check():
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        try:
            return checked(adb)[0]
        except RuntimeError as e:
            return _err(409, str(e))

    @app.get("/advice")
    def advice():
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        try:
            r, k, _ = checked(adb)
        except RuntimeError as e:
            return _err(409, str(e))
        return full_advice(r, k)

    @app.post("/advice/feedback")
    def advice_feedback(body: FeedbackBody):
        if body.action not in rb.actions:
            return _err(400, f"Unknown action: {body.action}")
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        d = detect(adb, rb)
        k = device_key(d.brand_id, d.model)
        with ai_lock:
            prof = store.load(k)
            record_feedback(prof, body.action, body.accepted)
            store.save(k, prof)
        return {"ok": True}

    @app.get("/plan")
    def plan():
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        device, sel = phone_state(adb)
        return {"ticked": [c.to_dict() for c in sel.ticked], "unticked": [c.to_dict() for c in sel.unticked],
                "actions": default_actions(device.brand_id)}

    @app.post("/fix")
    def fix(body: FixBody):
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        device, sel = phone_state(adb)
        offered = {c.package: c.action for c in sel.ticked + sel.unticked}
        bad = [p for p in body.remove if offered.get(p) != "remove"] + \
              [p for p in body.restrict if offered.get(p) != "restrict"]
        if bad:
            return _err(400, "Not offered for this phone: " + ", ".join(bad))
        allowed_actions = {a for a, v in rb.actions.items() if v["kind"] in ("setting", "shell")}
        bad_actions = [a for a in body.actions if a not in allowed_actions]
        if bad_actions:
            return _err(400, "Unknown actions: " + ", ".join(bad_actions))
        brand = rb.brands.get(device.brand_id)
        hint = " ".join(q["hint"] for q in brand.quirks) if brand and brand.quirks else BLOCKED_HINT
        fp = FixPlan(sorted(set(body.remove)), sorted(set(body.restrict)), list(dict.fromkeys(body.actions)))
        k = device_key(device.brand_id, device.model)

        def go(log):
            results = run_fixes(adb, rb, fp, backups, hint, log)
            before = last_reports.get(k)
            if before is not None and any(r.status == "ok" for r in results):
                applied = list(fp.actions) + (["remove"] if fp.remove else []) + \
                    (["restrict"] if fp.restrict else [])
                with ai_lock:  # the next CHECK measures whether these helped
                    prof = store.load(k)
                    set_pending(prof, before, applied)
                    store.save(k, prof)
            return results

        return submit(go, "fix", fix_step_count(rb, fp))

    @app.post("/undo")
    def undo():
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        return submit(lambda log: undo_all(adb, rb, backups, log), "undo", undo_step_count(backups) or None)

    def brand_of(adb):
        return rb.brands.get(detect(adb, rb).brand_id)

    @app.post("/deepclean/scan")
    def deepclean_scan():
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        return [i.to_dict() for i in scan(adb, brand_of(adb), removed_packages(backups))]

    @app.post("/deepclean/clean")
    def deepclean_clean(body: CleanBody):
        adb = adb_provider()
        if adb is None:
            return _err(409, NO_PHONE)
        brand = brand_of(adb)
        brand_paths = list(brand.clean_paths) if brand else []
        removed = removed_packages(backups)
        bad = [p for p in body.paths if not is_allowed_path(p, removed, brand_paths)]
        if bad:
            return _err(400, "Not allowed to delete: " + ", ".join(bad))
        items = [CleanItem(p, 0, "") for p in body.paths]
        return submit(lambda log: clean(adb, items, removed, brand_paths, log), "deepclean", len(items))

    @app.get("/jobs/{jid}")
    def job(jid: str):
        j = jobs.get(jid)
        if j is None:
            return _err(404, "No such job")
        log = list(j["log"])
        out = {"status": j["status"], "log": log, "results": j["results"]}
        if j.get("total"):  # steps log "<name> ..." when they start
            started = sum(1 for line in log if line.endswith(" ..."))
            done = started if j["status"] != "running" else max(started - 1, 0)
            out["progress"] = {"done": min(done, j["total"]), "total": j["total"]}
        return out

    @app.get("/history")
    def history():
        """Score, storage, free RAM and battery capacity over time, for the phone of the last CHECK."""
        k = last_phone["key"]
        if k is None:
            return {"phone": None, "points": []}
        with ai_lock:
            prof = store.load(k)
        pts = prof.get("checks") if isinstance(prof.get("checks"), list) else []
        return {"phone": k, "points": pts}

    @app.get("/reports")
    def reports():
        d = base_dir / "reports"
        return sorted(p.name for p in d.glob("*.txt")) if d.exists() else []

    @app.get("/reports/{name}")
    def report_text(name: str):
        """The text of one saved report. Only plain `*.txt` names inside reports/ are served."""
        if not REPORT_NAME.fullmatch(name):
            return _err(400, "Bad report name")
        f = base_dir / "reports" / name
        if not f.is_file():
            return _err(404, "No such report")
        return {"name": name, "text": f.read_text(encoding="utf-8", errors="replace")}

    return app


def write_token(base_dir: Path) -> tuple[str, Path]:
    token = secrets.token_urlsafe(32)
    d = Path(base_dir) / ".revivo"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "token"
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token)
    return token, f


def serve(base_dir: Path, port: int = 8765, parent_pid: int | None = None) -> None:
    import uvicorn

    from revivo.engine.adb import download_platform_tools, find_adb
    from revivo.engine.phones import Phones
    from revivo.engine.rulebook import load_rulebook

    import sys

    for name in ("stdout", "stderr"):  # windowless builds have no console; uvicorn needs a stream
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    base_dir = Path(base_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    rb = load_rulebook()

    phones = Phones(lambda: find_adb(base_dir))

    if parent_pid:
        from revivo.api.watchdog import watch_parent
        watch_parent(parent_pid)

    token, f = write_token(base_dir)
    print(f"Revivo API on http://127.0.0.1:{port}  (token in {f})")
    app = create_app(phones.adb, rb, base_dir, token, phones=phones,
                     adb_finder=lambda: find_adb(base_dir),
                     adb_downloader=lambda log: download_platform_tools(base_dir, log=log))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
