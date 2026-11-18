"""End-to-end evaluation of the ABSA pipeline against the validated CSV.

Reports the same metrics on the same data the pipeline was originally
benchmarked on: validity (spam) accuracy, overall sentiment accuracy, aspect
set-overlap rate, and per-aspect sentiment accuracy.

The test is **opt-in**: it loads ~7 GB of HuggingFace weights on first run
and takes minutes per row. It only executes when the CSV is reachable —
either:

* ``ABSA_EVAL_CSV`` env var points at a CSV file, or
* the default Telegram-Desktop download path
  ``~/Downloads/Telegram Desktop/combined_multilingual_entity_sentiment_dataset_v2_CLEAN_VALIDATED.csv``
  exists.

Limit rows with ``ABSA_EVAL_MAX_ROWS`` (default ``50``). Set to ``0`` for
the whole file. Outputs land in ``ABSA_EVAL_OUTPUT_DIR`` (default
``app/tests/_artifacts/``).

Run only this test:

    ABSA_EVAL_MAX_ROWS=20 pytest -m absa_eval -s
"""
from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

# Windows consoles default to cp1252, which can't render the box-drawing /
# checkmark characters we use in the report. Reconfigure once at import.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding='utf-8')  # type: ignore[union-attr]
    except Exception:
        pass


pytestmark = pytest.mark.absa_eval


# ── Locate dataset ────────────────────────────────────────────────────────────

def _default_csv_path() -> Path | None:
    candidates = [
        os.environ.get('ABSA_EVAL_CSV'),
        str(Path.home() / 'Downloads' / 'Telegram Desktop'
            / 'combined_multilingual_entity_sentiment_dataset_v2_CLEAN_VALIDATED.csv'),
        str(Path.home() / 'Downloads'
            / 'combined_multilingual_entity_sentiment_dataset_v2_CLEAN_VALIDATED.csv'),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        p = Path(candidate)
        if p.exists():
            return p
    return None


CSV_PATH = _default_csv_path()
MAX_ROWS = int(os.environ.get('ABSA_EVAL_MAX_ROWS', '50'))
ARTIFACT_DIR = Path(
    os.environ.get(
        'ABSA_EVAL_OUTPUT_DIR',
        str(Path(__file__).resolve().parents[1] / '_artifacts'),
    )
)


@pytest.fixture(scope='module')
def absa_pipeline():
    """Instantiate the ABSA pipeline once per test module."""
    if CSV_PATH is None:
        pytest.skip(
            'ABSA_EVAL_CSV not set and no default CSV found. '
            'Point ABSA_EVAL_CSV at the validated dataset to run this test.'
        )
    # Defer the heavy import so test collection stays cheap.
    from app.services.analysis_pipeline.absa_pipeline import ABSAPipeline
    return ABSAPipeline(domain='combined', extraction_strategy='nli')


# ── Evaluation helpers (gold-label parsers + summary reducers) ────────────────

def _parse_bool(value: Any) -> bool:
    return str(value).strip().lower() in {'true', '1', 'yes'}


def _normalize_sentiment(value: Any) -> str:
    v = (value or '').strip().lower()
    if v in {'positive', 'negative', 'neutral'}:
        return v
    if v == 'mixed':
        return 'mixed'
    return 'unknown'


def _parse_stage_aspects(value: Any) -> set[str]:
    raw = (value or '').strip()
    if not raw or raw.lower() == 'not_applicable':
        return set()
    return {part.strip().lower() for part in raw.split('|') if part.strip()}


def _majority_sentiment(results: list[dict[str, Any]]) -> str:
    sentiments = [str(r.get('sentiment', '')).strip().lower() for r in results if r.get('sentiment')]
    sentiments = [s for s in sentiments if s in {'positive', 'negative', 'neutral'}]
    if not sentiments:
        return 'unknown'
    return Counter(sentiments).most_common(1)[0][0]


def _predicted_aspects(results: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for r in results:
        a = str(r.get('aspect_category', '')).strip().lower()
        if a and a not in ('general', 'general_opinion'):
            out.add(a)
    return out


def _parse_aspect_sentiment_gold(value: Any) -> dict[str, set[str]]:
    """Parse ``stage8_entity_aspect_sentiment`` → ``{aspect: {sentiments}}``.

    Format observed in the validated CSV:
        ``Garmin:health_fitness_tracking:negative | Fitbit Air:battery_life:positive``

    Multiple entities may produce the same (aspect, sentiment) pair; we keep
    the set of distinct sentiments per aspect so a predicted sentiment counts
    as correct when it matches any gold sentiment for that aspect.
    """
    raw = (value or '').strip()
    if not raw or raw.lower() == 'not_applicable':
        return {}
    out: dict[str, set[str]] = {}
    for part in raw.split('|'):
        segs = [s.strip() for s in part.split(':')]
        if len(segs) != 3:
            continue
        _entity, aspect, sentiment = segs
        aspect_lc = aspect.lower()
        sent_lc = sentiment.lower()
        if sent_lc in {'positive', 'negative', 'neutral'} and aspect_lc:
            out.setdefault(aspect_lc, set()).add(sent_lc)
    return out


def _predicted_aspect_sentiments(results: list[dict[str, Any]]) -> dict[str, str]:
    """Pipeline output → ``{aspect_category_lower: predicted_sentiment}``.

    If the pipeline emitted the same aspect twice (e.g. once in NLI cap, once
    in fallback), the first occurrence wins.
    """
    out: dict[str, str] = {}
    for r in results:
        a = str(r.get('aspect_category', '')).strip().lower()
        s = str(r.get('sentiment', '')).strip().lower()
        if not a or s not in {'positive', 'negative', 'neutral'}:
            continue
        out.setdefault(a, s)
    return out


# ── The actual evaluation ─────────────────────────────────────────────────────

def test_absa_pipeline_matches_validated_csv(absa_pipeline):
    """Run the pipeline over the validated CSV and report metrics.

    Asserts each metric exceeds a floor that mirrors the original reference
    numbers on the same data so a regression in any stage surfaces as a failure.
    """
    assert CSV_PATH is not None  # absa_pipeline fixture would have skipped otherwise

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))

    total = 0
    valid_label_rows = valid_correct = 0
    sentiment_rows = sentiment_correct = 0
    aspect_rows = aspect_overlap_rows = 0
    # Per-aspect sentiment scoring — the strict contract that distinguishes
    # this evaluation from a simple aspect-coverage check.
    aspect_sent_pairs_total = aspect_sent_pairs_correct = 0
    rows_emitting_aspect_sentiment = 0
    rows_with_non_spam_results = 0
    sample_mismatches: list[tuple[str, str, str, str]] = []
    row_outputs: list[dict[str, Any]] = []

    import time as _time
    _t_start = _time.time()
    _progress_every = int(os.environ.get('ABSA_EVAL_PROGRESS_EVERY', '5'))
    for row in rows:
        total += 1
        if MAX_ROWS and total > MAX_ROWS:
            break

        text = (
            row.get('ai_pipeline_text')
            or row.get('text_cleaned')
            or row.get('text_original')
            or row.get('text')
            or ''
        ).strip()
        if not text:
            continue

        if _progress_every and (total - 1) % _progress_every == 0:
            elapsed = _time.time() - _t_start
            print(
                f'[progress] row {total}/{MAX_ROWS or len(rows)} '
                f'elapsed={elapsed:.0f}s '
                f'(~{elapsed / max(total - 1, 1):.1f}s/row)',
                flush=True,
            )

        video_metadata = {
            'source_name':   row.get('source_name', ''),
            'video_title':   row.get('video_title', ''),
            'target_entity': row.get('ai_target_entity', ''),
        }
        result = absa_pipeline.run(text, video_metadata=video_metadata)

        # ── Validity (spam) ────────────────────────────────────────────────
        expected_valid = _parse_bool(row.get('stage2_valid_comment', ''))
        predicted_valid = not result.get('is_spam', False)
        valid_label_rows += 1
        if expected_valid == predicted_valid:
            valid_correct += 1

        # ── Sentiment ─────────────────────────────────────────────────────
        expected_sent = _normalize_sentiment(row.get('stage7_overall_sentiment', ''))
        pred_sent = _majority_sentiment(result.get('results', []))
        if expected_sent in {'positive', 'negative', 'neutral'}:
            sentiment_rows += 1
            if pred_sent == expected_sent:
                sentiment_correct += 1
            elif len(sample_mismatches) < 8:
                sample_mismatches.append((text[:120], expected_sent, pred_sent, 'sentiment'))

        # ── Aspects (set overlap, ignores sentiment) ──────────────────────
        gold_aspects = _parse_stage_aspects(row.get('stage6_detected_aspects', ''))
        pred_aspects = _predicted_aspects(result.get('results', []))
        if gold_aspects:
            aspect_rows += 1
            if gold_aspects.intersection(pred_aspects):
                aspect_overlap_rows += 1
            elif len(sample_mismatches) < 8:
                sample_mismatches.append((
                    text[:120],
                    ','.join(sorted(gold_aspects)),
                    ','.join(sorted(pred_aspects)) or 'none',
                    'aspect',
                ))

        # ── Per-aspect sentiment (the core contract this pipeline must meet) ──
        pipeline_results = result.get('results', []) or []
        pred_aspect_sentiments = _predicted_aspect_sentiments(pipeline_results)
        gold_aspect_sentiments = _parse_aspect_sentiment_gold(
            row.get('stage8_entity_aspect_sentiment', '')
        )

        # Generation check: every non-spam row must produce at least one
        # (aspect_category, sentiment) tuple. This is what the dashboards and
        # the worker's aspect-score upsert depend on.
        if not result.get('is_spam', False):
            rows_with_non_spam_results += 1
            generated = [
                r for r in pipeline_results
                if str(r.get('aspect_category') or '').strip()
                and str(r.get('sentiment') or '').lower() in {'positive', 'negative', 'neutral'}
            ]
            if generated:
                rows_emitting_aspect_sentiment += 1

        # Accuracy: for each gold (aspect, sentiment) pair, did we predict
        # the same sentiment when we covered that aspect?
        per_aspect_match_log: list[str] = []
        for gold_aspect, gold_sents in gold_aspect_sentiments.items():
            if gold_aspect not in pred_aspect_sentiments:
                continue  # aspect coverage already accounted for above
            aspect_sent_pairs_total += 1
            pred_sent_for_aspect = pred_aspect_sentiments[gold_aspect]
            if pred_sent_for_aspect in gold_sents:
                aspect_sent_pairs_correct += 1
                per_aspect_match_log.append(f'{gold_aspect}=✓{pred_sent_for_aspect}')
            else:
                per_aspect_match_log.append(
                    f'{gold_aspect}=✗(pred={pred_sent_for_aspect}/gold={"|".join(sorted(gold_sents))})'
                )
                if len(sample_mismatches) < 12:
                    sample_mismatches.append((
                        text[:120],
                        f'{gold_aspect}:{"/".join(sorted(gold_sents))}',
                        f'{gold_aspect}:{pred_sent_for_aspect}',
                        'aspect_sentiment',
                    ))

        row_outputs.append({
            'text': text,
            'detected_language': result.get('detected_language', ''),
            'is_spam': result.get('is_spam', False),
            'gold_valid': expected_valid,
            'pred_valid': predicted_valid,
            'gold_sentiment': expected_sent,
            'pred_sentiment': pred_sent,
            'gold_aspects': ','.join(sorted(gold_aspects)),
            'pred_aspects': ','.join(sorted(pred_aspects)),
            'gold_aspect_sentiment': ' | '.join(
                f'{a}:{"|".join(sorted(s))}' for a, s in sorted(gold_aspect_sentiments.items())
            ),
            'pred_aspect_sentiment': ' | '.join(
                f'{a}:{s}' for a, s in sorted(pred_aspect_sentiments.items())
            ),
            'per_aspect_match': ' | '.join(per_aspect_match_log),
            'model_results': json.dumps(pipeline_results, ensure_ascii=False),
        })

    # ── Report ──────────────────────────────────────────────────────────────
    valid_acc = (valid_correct / valid_label_rows * 100) if valid_label_rows else 0.0
    sent_acc = (sentiment_correct / sentiment_rows * 100) if sentiment_rows else 0.0
    aspect_acc = (aspect_overlap_rows / aspect_rows * 100) if aspect_rows else 0.0
    per_aspect_sent_acc = (
        aspect_sent_pairs_correct / aspect_sent_pairs_total * 100
        if aspect_sent_pairs_total else 0.0
    )
    generation_rate = (
        rows_emitting_aspect_sentiment / rows_with_non_spam_results * 100
        if rows_with_non_spam_results else 0.0
    )

    print('\n' + '=' * 60)
    print(f'  ABSA pipeline evaluation on {CSV_PATH.name}')
    print('=' * 60)
    print(f'  Rows processed:           {min(total, MAX_ROWS or total)}')
    print(f'  Validity accuracy:        {valid_correct}/{valid_label_rows} = {valid_acc:.2f}%')
    print(f'  Overall sentiment acc:    {sentiment_correct}/{sentiment_rows} = {sent_acc:.2f}%')
    print(f'  Aspect set-overlap rate:  {aspect_overlap_rows}/{aspect_rows} = {aspect_acc:.2f}%')
    print(f'  Per-aspect sentiment acc: {aspect_sent_pairs_correct}/{aspect_sent_pairs_total} = {per_aspect_sent_acc:.2f}%')
    print(f'  Aspect-sentiment emitted: {rows_emitting_aspect_sentiment}/{rows_with_non_spam_results} = {generation_rate:.2f}%')
    if sample_mismatches:
        print('\n  Sample mismatches:')
        for i, (txt, exp, pred, kind) in enumerate(sample_mismatches, 1):
            print(f'    {i}. [{kind}] expected={exp} predicted={pred}')
            print(f'       {txt}')
    print('=' * 60)

    out_csv = ARTIFACT_DIR / 'absa_eval_results.csv'
    if row_outputs:
        with open(out_csv, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(row_outputs[0].keys()))
            writer.writeheader()
            writer.writerows(row_outputs)
        print(f'  Row-level outputs → {out_csv}')

    # ── Hard generation invariant ──────────────────────────────────────────
    # Independent of the strict-mode toggle. Every non-spam row must emit at
    # least one (aspect_category, sentiment) tuple — otherwise the
    # `comment_aspect_scores` table never gets written and the dashboards
    # render empty. This is the contract the worker depends on.
    assert rows_with_non_spam_results > 0, (
        'No non-spam rows in the sample — broaden the dataset to exercise '
        'per-aspect sentiment generation.'
    )
    assert generation_rate == 100.0, (
        f'Pipeline emitted aspect sentiment for only '
        f'{rows_emitting_aspect_sentiment}/{rows_with_non_spam_results} '
        f'non-spam rows ({generation_rate:.1f}%). Every non-spam row must '
        'produce at least one (aspect_category, sentiment) tuple.'
    )

    # ── Accuracy floors (overridable, can be turned off) ──────────────────
    if os.environ.get('ABSA_EVAL_STRICT', '1') == '1':
        min_valid = float(os.environ.get('ABSA_EVAL_MIN_VALID', '60'))
        min_sent = float(os.environ.get('ABSA_EVAL_MIN_SENT', '50'))
        min_aspect = float(os.environ.get('ABSA_EVAL_MIN_ASPECT', '40'))
        min_aspect_sent = float(os.environ.get('ABSA_EVAL_MIN_ASPECT_SENT', '40'))
        assert valid_acc >= min_valid, f'validity {valid_acc:.1f}% below floor {min_valid}%'
        assert sent_acc >= min_sent, f'overall sentiment {sent_acc:.1f}% below floor {min_sent}%'
        assert aspect_acc >= min_aspect, f'aspect overlap {aspect_acc:.1f}% below floor {min_aspect}%'
        # Only assert per-aspect sentiment accuracy when we had pairs to score
        # against — small samples can have zero overlap with gold tuples.
        if aspect_sent_pairs_total > 0:
            assert per_aspect_sent_acc >= min_aspect_sent, (
                f'per-aspect sentiment {per_aspect_sent_acc:.1f}% '
                f'({aspect_sent_pairs_correct}/{aspect_sent_pairs_total}) '
                f'below floor {min_aspect_sent}%'
            )


# ── Light-weight smoke tests (no model load) ──────────────────────────────────

@pytest.mark.unit
def test_normalizer_strips_urls_and_dedupes_runs():
    from app.services.analysis_pipeline.absa_pipeline import EthiopicNormalizer
    n = EthiopicNormalizer()
    assert n.normalize('check this https://example.com out') == 'check this  out'.strip()
    # 4 consecutive 'a' chars should collapse to 2
    assert n.normalize('aaaa great') == 'aa great'
    assert n.normalize('') == '[empty]'


@pytest.mark.unit
def test_spam_filter_flags_url_only_and_short():
    from app.services.analysis_pipeline.absa_pipeline import SpamFilter
    sf = SpamFilter()
    assert sf.is_spam('https://spam.example.com')['is_spam'] is True
    assert sf.is_spam('ok')['is_spam'] is True  # too short
    assert sf.is_spam('this is a genuinely substantive comment about cameras')['is_spam'] is False


@pytest.mark.unit
def test_source_domain_resolver_maps_known_channels():
    from app.services.analysis_pipeline.absa_pipeline import ABSAPipeline
    # Don't construct the full pipeline (would download models) — just exercise
    # the resolver on a stub.
    from app.services.analysis_pipeline.absa_pipeline import SOURCE_DOMAIN_MAP

    def resolve(meta: dict) -> str:
        source = (meta.get('source_name') or '').lower()
        title = (meta.get('video_title') or '').lower()
        search = f'{source} {title}'
        for k, d in SOURCE_DOMAIN_MAP.items():
            if k in search:
                return d
        return 'combined'

    assert resolve({'source_name': 'Marques Brownlee'}) == 'tech_product'
    assert resolve({'source_name': 'ESPN FC'}) == 'sports'
    assert resolve({'video_title': 'CBE news today'}) == 'banking'
    assert resolve({'source_name': 'random unknown'}) == 'combined'
