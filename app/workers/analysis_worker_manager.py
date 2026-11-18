"""
app/workers/analysis_worker_manager.py

Manages one long-running analysis worker subprocess for the lifetime of the
FastAPI process.

The worker loads Hugging Face models once on startup, then polls
``analysis_worker_runs`` for queued jobs indefinitely.  The API only needs to
INSERT a row into that table — the worker picks it up on the next poll cycle.

Lifecycle
---------
* ``start()``  — called from the FastAPI lifespan on startup.
* ``stop()``   — called from the FastAPI lifespan on shutdown.
* If the worker exits unexpectedly it is restarted after 5 seconds.
* On ``stop()`` the worker receives SIGTERM and is given 10 seconds to finish
  its current batch before being killed.
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
from asyncio.subprocess import Process
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)

_RESTART_DELAY_SECONDS = 5
_SHUTDOWN_GRACE_SECONDS = 10


class AnalysisWorkerManager:
    def __init__(self) -> None:
        self.process: Optional[Process] = None
        self.monitor_task: Optional[asyncio.Task] = None
        self._stopping = False

    # ── Public API ────────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Start the persistent worker subprocess and the monitor coroutine."""
        if self._stopping:
            return
        logger.info("[WorkerManager] Starting persistent analysis worker...")
        await self._launch()
        self.monitor_task = asyncio.create_task(
            self._monitor(), name="analysis-worker-monitor"
        )
        logger.info(
            "[WorkerManager] Persistent analysis worker started (pid=%s)",
            self.process.pid if self.process else "?",
        )

    async def stop(self) -> None:
        """Gracefully stop the worker subprocess."""
        self._stopping = True

        if self.monitor_task and not self.monitor_task.done():
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass

        if self.process and self.process.returncode is None:
            logger.info(
                "[WorkerManager] Sending SIGTERM to worker (pid=%s)...",
                self.process.pid,
            )
            try:
                self.process.send_signal(signal.SIGTERM)
            except ProcessLookupError:
                pass

            try:
                await asyncio.wait_for(
                    self.process.wait(), timeout=_SHUTDOWN_GRACE_SECONDS
                )
                logger.info("[WorkerManager] Worker exited cleanly.")
            except asyncio.TimeoutError:
                logger.warning(
                    "[WorkerManager] Worker did not stop in %ds — killing.",
                    _SHUTDOWN_GRACE_SECONDS,
                )
                try:
                    self.process.kill()
                except ProcessLookupError:
                    pass
                await self.process.wait()

        self.process = None

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _launch(self) -> None:
        """Spawn the worker subprocess."""
        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_XET": "1",
        }
        # Only set USE_AMHARIC_SENTIMENT_MODEL if not already in the environment.
        env.setdefault("USE_AMHARIC_SENTIMENT_MODEL", "true")

        cmd = [
            sys.executable,
            "-m",
            "app.workers.analysis_worker",
            "--batch-size",
            str(settings.analysis_worker_batch_size),
            "--poll-interval",
            "60",
            # No --once: the worker runs indefinitely, polling for queued runs.
        ]

        self.process = await asyncio.create_subprocess_exec(
            *cmd,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Pipe stdout/stderr into the backend logger without blocking.
        asyncio.create_task(
            self._pipe_logs(self.process.stdout, logging.INFO),
            name="worker-stdout",
        )
        asyncio.create_task(
            self._pipe_logs(self.process.stderr, logging.WARNING),
            name="worker-stderr",
        )

    async def _monitor(self) -> None:
        """
        Wait for the worker to exit.  If it exits unexpectedly (and we are not
        shutting down), restart it after a short delay.
        """
        while not self._stopping:
            if self.process is None:
                await asyncio.sleep(_RESTART_DELAY_SECONDS)
                continue

            await self.process.wait()
            rc = self.process.returncode

            if self._stopping:
                break

            logger.warning(
                "[WorkerManager] Worker exited with code %s — restarting in %ds...",
                rc,
                _RESTART_DELAY_SECONDS,
            )
            await asyncio.sleep(_RESTART_DELAY_SECONDS)

            if not self._stopping:
                try:
                    await self._launch()
                    logger.info(
                        "[WorkerManager] Worker restarted (pid=%s)",
                        self.process.pid if self.process else "?",
                    )
                except Exception as exc:
                    logger.exception(
                        "[WorkerManager] Failed to restart worker: %s", exc
                    )

    async def _pipe_logs(
        self, stream: asyncio.StreamReader, level: int
    ) -> None:
        """Read lines from a subprocess stream and forward them to the logger."""
        try:
            while True:
                line = await stream.readline()
                if not line:
                    break
                logger.log(
                    level, "[Worker] %s", line.decode(errors="replace").rstrip()
                )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.debug("[WorkerManager] Log pipe closed: %s", exc)


# Module-level singleton — imported by main.py lifespan.
analysis_worker_manager = AnalysisWorkerManager()
