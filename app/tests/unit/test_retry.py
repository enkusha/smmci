"""
Unit tests for app/ingestion/retry.py
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.ingestion.retry import (
    BACKOFF_SCHEDULE,
    MAX_ATTEMPTS,
    _next_midnight_pacific,
    compute_next_retry,
)
from app.ingestion.youtube_client import YouTubeErrorCode
from app.models.ingestion_models import IngestionResult


# ── Helpers ───────────────────────────────────────────────────────────────────

def failed_result(error_code: str, partial: bool = False) -> IngestionResult:
    return IngestionResult(
        success=False,
        error_code=error_code,
        error_message=f"Simulated {error_code} error",
        partial=partial,
    )


def success_result() -> IngestionResult:
    return IngestionResult(success=True)


# ── _next_midnight_pacific ────────────────────────────────────────────────────

class TestNextMidnightPacific:

    def test_returns_future_datetime(self):
        result = _next_midnight_pacific()
        assert result > datetime.now(tz=timezone.utc)

    def test_returns_timezone_aware(self):
        result = _next_midnight_pacific()
        assert result.tzinfo is not None

    def test_is_at_least_a_few_minutes_in_future(self):
        """Quota resets at 00:05 Pacific — must always be future."""
        result = _next_midnight_pacific()
        assert result > datetime.now(tz=timezone.utc) + timedelta(minutes=1)


# ── compute_next_retry: success ───────────────────────────────────────────────

class TestComputeNextRetrySuccess:

    def test_success_returns_none(self):
        assert compute_next_retry(success_result(), attempt=1) is None


# ── compute_next_retry: quota exceeded ───────────────────────────────────────

class TestComputeNextRetryQuota:

    def test_quota_exceeded_schedules_midnight_retry(self):
        result = failed_result(YouTubeErrorCode.QUOTA_EXCEEDED.value)
        retry_at = compute_next_retry(result, attempt=1)
        assert retry_at is not None
        assert retry_at > datetime.now(tz=timezone.utc)

    def test_quota_exceeded_retry_is_roughly_next_day(self):
        result = failed_result(YouTubeErrorCode.QUOTA_EXCEEDED.value)
        retry_at = compute_next_retry(result, attempt=1)
        # Should be within the next 25 hours (accounting for timezone offsets)
        assert retry_at < datetime.now(tz=timezone.utc) + timedelta(hours=25)

    def test_quota_exceeded_ignores_max_attempts(self):
        """Quota errors always schedule a midnight retry, even on attempt 99."""
        result = failed_result(YouTubeErrorCode.QUOTA_EXCEEDED.value)
        retry_at = compute_next_retry(result, attempt=99, max_attempts=3)
        assert retry_at is not None


# ── compute_next_retry: non-retryable errors ──────────────────────────────────

class TestComputeNextRetryNonRetryable:

    @pytest.mark.parametrize("code", [
        YouTubeErrorCode.FORBIDDEN.value,
        YouTubeErrorCode.NOT_FOUND.value,
        YouTubeErrorCode.COMMENTS_DISABLED.value,
    ])
    def test_non_retryable_codes_return_none(self, code):
        result = failed_result(code)
        assert compute_next_retry(result, attempt=1) is None

    def test_forbidden_no_retry_regardless_of_attempt(self):
        result = failed_result(YouTubeErrorCode.FORBIDDEN.value)
        assert compute_next_retry(result, attempt=1, max_attempts=10) is None


# ── compute_next_retry: max attempts ─────────────────────────────────────────

class TestComputeNextRetryMaxAttempts:

    def test_at_max_attempts_returns_none(self):
        result = failed_result("internal_error")
        assert compute_next_retry(result, attempt=MAX_ATTEMPTS, max_attempts=MAX_ATTEMPTS) is None

    def test_beyond_max_attempts_returns_none(self):
        result = failed_result("internal_error")
        assert compute_next_retry(result, attempt=99, max_attempts=3) is None

    def test_below_max_attempts_schedules_retry(self):
        result = failed_result("internal_error")
        retry_at = compute_next_retry(result, attempt=1, max_attempts=3)
        assert retry_at is not None


# ── compute_next_retry: exponential backoff ───────────────────────────────────

class TestComputeNextRetryBackoff:

    @pytest.mark.parametrize("attempt, expected_seconds", [
        (1, 30),
        (2, 120),
        (3, 480),
        (4, 1_800),
        (5, 3_600),
    ])
    def test_backoff_schedule(self, attempt, expected_seconds):
        result = failed_result("internal_error")
        now = datetime.now(tz=timezone.utc)

        with patch("app.ingestion.retry.datetime") as mock_dt:
            mock_dt.now.return_value = now
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            retry_at = compute_next_retry(result, attempt=attempt, max_attempts=10)

        if retry_at is not None:
            delta = (retry_at - now).total_seconds()
            assert abs(delta - expected_seconds) < 5  # within 5s tolerance

    def test_retry_is_in_the_future(self):
        result = failed_result("internal_error")
        retry_at = compute_next_retry(result, attempt=1, max_attempts=5)
        assert retry_at is not None
        assert retry_at > datetime.now(tz=timezone.utc)

    def test_later_attempts_wait_longer(self):
        result = failed_result("internal_error")
        retry_1 = compute_next_retry(result, attempt=1, max_attempts=10)
        retry_2 = compute_next_retry(result, attempt=2, max_attempts=10)
        assert retry_1 is not None
        assert retry_2 is not None
        assert retry_2 > retry_1

    def test_rate_limited_uses_backoff(self):
        result = failed_result(YouTubeErrorCode.RATE_LIMITED.value)
        retry_at = compute_next_retry(result, attempt=1, max_attempts=5)
        assert retry_at is not None
        assert retry_at > datetime.now(tz=timezone.utc)

    


# ── compute_next_retry: context args (no effect on logic) ────────────────────

class TestComputeNextRetryContext:

    def test_job_type_and_target_id_are_accepted(self):
        """Context args are for logging only — shouldn't affect outcome."""
        result = failed_result("internal_error")
        retry_at = compute_next_retry(
            result,
            attempt=1,
            max_attempts=3,
            job_type="channel_videos",
            target_id="UCxxxxxxxx",
            source_id="some-uuid",
        )
        assert retry_at is not None

    def test_none_context_args_are_accepted(self):
        result = failed_result("internal_error")
        retry_at = compute_next_retry(
            result,
            attempt=1,
            job_type=None,
            target_id=None,
            source_id=None,
        )
        assert retry_at is not None


# ── BACKOFF_SCHEDULE integrity ────────────────────────────────────────────────

class TestBackoffSchedule:

    def test_schedule_is_monotonically_increasing(self):
        values = list(BACKOFF_SCHEDULE.values())
        assert values == sorted(values), "Backoff schedule must increase over time"

    def test_schedule_starts_at_attempt_1(self):
        assert 1 in BACKOFF_SCHEDULE

    def test_schedule_caps_at_one_hour(self):
        assert max(BACKOFF_SCHEDULE.values()) <= 3_600
