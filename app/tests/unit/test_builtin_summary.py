"""Built-in (rule-based) source summary."""
from app.services.builtin_summary import NOT_ENOUGH_DATA_MESSAGE, SourceStats, build_summary


def aspect(name, pos, neu, neg):
    return {"aspect_name": name, "positive_count": pos, "neutral_count": neu,
            "negative_count": neg, "total_mentions": pos + neu + neg}


def test_too_few_comments():
    assert build_summary("X", SourceStats(total=3, positive=3), []) == NOT_ENOUGH_DATA_MESSAGE


def test_percentages_and_dominant_sentiment():
    s = build_summary("Ahava", SourceStats(total=100, positive=60, neutral=30, negative=10), [])
    assert "100 analysed comments on Ahava" in s
    assert "mostly positive (60% positive, 30% neutral and 10% negative)" in s
    assert "6.0 to 1" in s


def test_negative_majority_flags_attention():
    s = build_summary("X", SourceStats(total=50, positive=5, neutral=10, negative=35), [])
    assert "mostly negative" in s and "may need attention" in s


def test_high_neutral_explained():
    s = build_summary("X", SourceStats(total=152, positive=34, neutral=114, negative=4), [])
    assert "mostly neutral" in s and "large share of comments is neutral" in s


def test_aspects_praise_and_criticism():
    aspects = [aspect("voice", 8, 1, 1), aspect("video quality", 1, 1, 6), aspect("price", 0, 0, 0)]
    s = build_summary("X", SourceStats(total=40, positive=20, neutral=10, negative=10), aspects)
    assert "Voice receives the most praise (80% positive)" in s
    assert "video quality draws the most criticism (75% negative)" in s


def test_unmentioned_aspects_reported():
    s = build_summary("X", SourceStats(total=20, positive=5, neutral=10, negative=5), [aspect("price value", 0, 0, 0)])
    assert "None of the tracked aspects (price value) are mentioned" in s


def test_languages_and_spam():
    st = SourceStats(total=10, positive=5, neutral=5, spam=2, languages={"am": 5, "am-latn": 3, "en": 2})
    s = build_summary("X", st, [])
    assert "Amharic (Ethiopic script) (50%), Romanized Amharic (30%) and English (20%)" in s
    assert "2 comments (20%) were flagged as possible spam" in s


def test_unidentified_languages_reported():
    st = SourceStats(total=100, positive=50, neutral=50, languages={"am": 70, "en": 10, "unknown": 15, "cy": 5})
    s = build_summary("X", st, [])
    assert "other or unidentified languages (20%" in s
