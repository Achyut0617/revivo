import json
from revivo.engine.backup import BackupLog, pending_backups, mark_undone


def test_backup_written_immediately(tmp_path):
    log = BackupLog(tmp_path)
    log.record("anim", "window_animation_scale", "1.0")
    files = pending_backups(tmp_path)
    assert len(files) == 1
    assert json.loads(files[0].read_text())[0] == {"kind": "anim", "target": "window_animation_scale", "old": "1.0"}


def test_two_logs_two_files(tmp_path):
    BackupLog(tmp_path).record("anim", "a", None)
    BackupLog(tmp_path).record("anim", "b", None)
    assert len(pending_backups(tmp_path)) == 2


def test_mark_undone(tmp_path):
    BackupLog(tmp_path).record("uninstall", "x", None)
    f = pending_backups(tmp_path)[0]
    mark_undone(f)
    assert pending_backups(tmp_path) == []
