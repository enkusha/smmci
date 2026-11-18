"""Stage logic behind the Sources page progress bar."""
from datetime import datetime, timedelta, timezone

from app.routes.workspaces import _source_stage

NOW = datetime.now(timezone.utc)


def src(state="idle", minutes_ago=0, error=None):
    return {"run_state": state, "run_state_at": NOW - timedelta(minutes=minutes_ago), "run_error": error}


def test_queued_and_collecting():
    assert _source_stage(src("queued", 1), 0, 0, False)[0] == "queued"
    assert _source_stage(src("collecting", 5), 40, 0, True)[0] == "collecting"


def test_stale_runs_become_failed():
    assert _source_stage(src("queued", 11), 0, 0, False)[0] == "failed"
    stage, msg = _source_stage(src("collecting", 46), 10, 0, False)
    assert stage == "failed" and "Run now" in msg


def test_failed_keeps_error():
    assert _source_stage(src("failed", error="quota"), 5, 5, False) == ("failed", "quota")


def test_analysis_stages():
    assert _source_stage(src(), 0, 0, False)[0] == "empty"
    assert _source_stage(src(), 100, 40, True)[0] == "analysing"
    assert _source_stage(src(), 100, 40, False)[0] == "waiting"
    assert _source_stage(src(), 100, 100, False)[0] == "done"


def test_done_with_warning():
    assert _source_stage(src(error="Fetching videos failed"), 10, 10, False) == ("done", "Fetching videos failed")
