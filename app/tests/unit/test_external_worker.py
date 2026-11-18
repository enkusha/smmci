"""API without a local analysis worker (ANALYSIS_AUTO_RUN_ENABLED=false)."""
from uuid import uuid4

from app.services import analysis_run_repository as repo


def test_no_subprocess_when_external_worker(monkeypatch):
    started = []
    monkeypatch.setattr(repo.settings, "analysis_auto_run_enabled", False)
    monkeypatch.setattr(repo.asyncio, "create_task", lambda coro: started.append(coro))
    repo.launch_analysis_worker_background(uuid4(), uuid4())
    assert started == []          # the run stays queued for the external worker

