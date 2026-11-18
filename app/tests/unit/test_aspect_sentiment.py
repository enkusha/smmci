"""Aspect detection and clause-level aspect sentiment."""
import pytest

from app.services.analysis_pipeline.aspect_text import (
    aspect_clauses,
    aspect_keywords,
    detect_aspects,
    normalize_aspect_name,
    split_clauses,
)

DEFAULTS = ["general opinion", "price value", "brand reputation", "performance features", "comparison competitor"]
MEDIA = ["general opinion", "voice", "video quality", "presenter host", "lyrics message", "price value"]


# ── names and keywords ────────────────────────────────────────────────────────

def test_name_normalisation_and_aliases():
    assert normalize_aspect_name("Price_Value") == "price value"
    assert normalize_aspect_name("video-quality") == "video quality"
    assert "ዋጋ" in aspect_keywords("pricing")          # alias -> price value
    assert "dimts" in aspect_keywords("Vocals")          # alias -> voice


def test_default_aspects_are_detectable():
    assert detect_aspects("The price is too expensive", DEFAULTS) == ["price value"]
    assert detect_aspects("ዋጋው በጣም ውድ ነው", DEFAULTS) == ["price value"]
    assert detect_aspects("This app is better than the others", DEFAULTS) == ["performance features", "comparison competitor"]


def test_latin_keywords_need_whole_words():
    assert detect_aspects("costume looks nice", DEFAULTS) == ["general opinion"]
    assert detect_aspects("the cost is fine", DEFAULTS) == ["price value"]


def test_general_opinion_only_when_nothing_specific():
    assert detect_aspects("የኔ ጀግና እናትት", MEDIA) == ["general opinion"]
    assert detect_aspects("Amazing voice!", MEDIA) == ["voice"]
    assert detect_aspects("", MEDIA) == []
    assert detect_aspects("nice", ["voice"]) == []        # no general aspect configured


# ── clause splitting ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,expected", [
    ("The voice is amazing but the video quality is bad", ["The voice is amazing", "the video quality is bad"]),
    ("ድምፅሽ በጣም ቆንጆ ነው ግን ቪዲዮው ጥሩ አይደለም", ["ድምፅሽ በጣም ቆንጆ ነው", "ቪዲዮው ጥሩ አይደለም"]),
    ("ድምፅሽ ቆንጆ ነው ነገር ግን ቪዲዮው መጥፎ ነው", ["ድምፅሽ ቆንጆ ነው", "ቪዲዮው መጥፎ ነው"]),
    ("dimtsish betam konjo new gin video yu tiru aydelem", ["dimtsish betam konjo new", "video yu tiru aydelem"]),
    ("ጋዜጠኛዋ ጎበዝ ናት። እንግዳውም ጥሩ ነበር", ["ጋዜጠኛዋ ጎበዝ ናት", "እንግዳውም ጥሩ ነበር"]),
    ("Great voice, bad video", ["Great voice", "bad video"]),
    ("Amazing voice!", ["Amazing voice"]),
])
def test_split_clauses(text, expected):
    assert split_clauses(text) == expected


def test_one_word_fragments_are_merged():
    assert split_clauses("Wow. The voice is great") == ["Wow The voice is great"]
    assert split_clauses("❤❤❤") == ["❤❤❤"]


def test_aspect_clauses():
    t = "The voice is amazing but the video quality is bad"
    assert aspect_clauses(t, "voice") == "The voice is amazing"
    assert aspect_clauses(t, "video quality") == "the video quality is bad"
    assert aspect_clauses("Amazing voice!", "voice") is None              # single clause -> whole comment
    assert aspect_clauses(t, "general opinion") is None                   # general -> whole comment


# ── analyser: each aspect gets the sentiment of its own clause ───────────────

def _fake_classifier(texts, languages):
    out = []
    for t in texts:
        low = t.lower()
        if any(w in low for w in ("bad", "መጥፎ", "አይደለም", "aydelem")):
            out.append({"label": "negative", "confidence": 0.9, "score": -0.9})
        elif any(w in low for w in ("amazing", "great", "ቆንጆ", "konjo")):
            out.append({"label": "positive", "confidence": 0.9, "score": 0.9})
        else:
            out.append({"label": "neutral", "confidence": 0.6, "score": 0.0})
    return out


@pytest.fixture
def analyzer(monkeypatch):
    from app.services.analysis_pipeline import sentiment as mod
    a = object.__new__(mod.SentimentAnalyzer)          # skip model loading
    monkeypatch.setattr(a, "_classify_sentiment_batch", _fake_classifier)
    return mod, a


def _aspects(result):
    return {x["aspect"]: (x["sentiment"], x["scope"]) for x in result["aspects"]}


def test_mixed_comment_gets_different_aspect_labels(analyzer, monkeypatch):
    mod, a = analyzer
    monkeypatch.setattr(mod, "_clause_level_enabled", lambda: True)
    [r] = a.analyze_batch(["The voice is amazing but the video quality is bad"], MEDIA, ["en"])
    assert _aspects(r) == {"voice": ("positive", "clause"), "video quality": ("negative", "clause")}


def test_mixed_amharic_comment(analyzer, monkeypatch):
    mod, a = analyzer
    monkeypatch.setattr(mod, "_clause_level_enabled", lambda: True)
    [r] = a.analyze_batch(["ድምፅሽ በጣም ቆንጆ ነው ግን ቪዲዮው ጥሩ አይደለም"], MEDIA, ["am"])
    assert _aspects(r) == {"voice": ("positive", "clause"), "video quality": ("negative", "clause")}


def test_switch_off_restores_whole_comment_sentiment(analyzer, monkeypatch):
    mod, a = analyzer
    monkeypatch.setattr(mod, "_clause_level_enabled", lambda: False)
    [r] = a.analyze_batch(["The voice is amazing but the video quality is bad"], MEDIA, ["en"])
    labels = {v[0] for v in _aspects(r).values()}
    assert len(labels) == 1 and all(v[1] == "comment" for v in _aspects(r).values())


def test_single_clause_and_general_use_whole_comment(analyzer, monkeypatch):
    mod, a = analyzer
    monkeypatch.setattr(mod, "_clause_level_enabled", lambda: True)
    r1, r2 = a.analyze_batch(["Amazing voice!", "የኔ ጀግና እናትት"], MEDIA, ["en", "am"])
    assert _aspects(r1) == {"voice": ("positive", "comment")}
    assert _aspects(r2) == {"general opinion": ("neutral", "comment")}


# ── Amharic matching precision (found on real comments) ──────────────────────

@pytest.mark.parametrize("text,keyword,expected", [
    ("ቅዱስ ገብርኤል ይርዳችሑ", "ዋጋ", False),
    ("ዋጋው ውድ ነው", "ዋጋ", True),          # suffix
    ("በዋጋ ደረጃ", "ዋጋ", True),             # prefix
    ("ለመረጃ", "መረጃ", True),
    ("ስለፕሮግራሙ", "ፕሮግራም", True),        # prefix + vowel change ም -> ሙ
    ("ድምፁ ያምራል", "ድምፅ", True),          # vowel change ፅ -> ፁ
    ("ክብር ለእግዚአብሔር", "ክፍያ", False),
])
def test_geez_keyword_matching(text, keyword, expected):
    from app.services.analysis_pipeline.aspect_text import keyword_in
    assert keyword_in(text.lower(), keyword) is expected


def test_prayers_and_slogans_are_not_price():
    assert detect_aspects("ቅዱስ ገብርኤል ይርዳችሑ", DEFAULTS) == ["general opinion"]
    assert detect_aspects("ድል ለትብብር ለህልውና", DEFAULTS) == ["general opinion"]
    assert detect_aspects("ውድ እህቴ ነፍስ ይማር", DEFAULTS) == ["general opinion"]


def test_aspect_names_with_stray_commas():
    assert normalize_aspect_name("song music,") == "song music"
    assert detect_aspects("ዘፈኑ በጣም ያምራል", ["general opinion", "song music,"]) == ["song music,"]
