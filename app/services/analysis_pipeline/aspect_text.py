# app/services/analysis_pipeline/aspect_text.py
"""
Text logic for aspect-based sentiment (no model loading, so it is unit-testable).

1. Aspect lexicon — keywords in English, Amharic (Ge'ez script) and Romanized
   Amharic for the workspace's default aspects and for aspects that matter on
   Ethiopian YouTube (voice, song, lyrics, video, sound, presenter, guest, content).
2. Clause splitting — a comment is split at sentence punctuation, commas and
   contrast words ("but", "however", "ግን", "ነገር ግን", "ቢሆንም", "gin"…), so that
   "the voice is great but the video quality is bad" gives one clause per aspect.
3. aspect_clauses() — the part of the comment that talks about each aspect.
   The sentiment model is then run on that part instead of the whole comment.
"""
from __future__ import annotations

import re

# ── Lexicon ───────────────────────────────────────────────────────────────────
# Keys are canonical aspect names. Latin keywords match whole words. Ge'ez
# keywords match at the start of a word, optionally after a common prefix
# (በ, ለ, የ, ከ, ስለ, እንደ, ወደ, እና …), and may take any suffix — so ዋጋው, በዋጋ and
# ድምፅሽ match, but ብር inside ገብርኤል or ለትብብር does not.
ASPECT_LEXICON: dict[str, list[str]] = {
    "price value": [
        "price", "prices", "pricing", "cost", "costs", "expensive", "cheap", "affordable",
        "overpriced", "worth", "value for money", "discount", "birr",
        # "ብር" (birr) and "ውድ" (also "dear") were removed: they matched prayers,
        # slogans and condolences in real comments.
        "ዋጋ", "ርካሽ", "ቅናሽ", "ክፍያ",
        "waga", "rikash", "wud",
    ],
    "brand reputation": [
        "brand", "reputation", "trust", "trusted", "trustworthy", "reliable", "scam", "fake",
        "company", "legit",
        # "እምነት" removed: in real comments it means religious faith.
        "ታማኝ", "ማጭበርበር", "ድርጅት", "ተቋም", "ብራንድ",
        "tamagn", "imnet",
    ],
    "performance features": [
        "performance", "feature", "features", "fast", "slow", "speed", "battery", "network",
        "app", "update", "bug", "bugs", "crash",
        "ፍጥነት", "ፈጣን", "ቀርፋፋ", "ኔትወርክ", "አፕ", "ባትሪ",
        "fetan", "kerfafa",
    ],
    "comparison competitor": [
        "better than", "worse than", "compared", "compare", "versus", "vs", "instead of",
        "competitor", "competitors",
        "ይሻላል", "ይበልጣል", "ከሌላው", "ይሻል",
        "yishalal", "yibeltal",
    ],
    "voice": [
        "voice", "vocal", "vocals", "singing", "singer", "sing", "sings", "sang",
        "ድምፅ", "ድምጽ", "ድምፂ", "ድምጺ",
        "dimts", "dmts", "dimtsish", "dmtsish", "dimtsh",
    ],
    "song music": [
        # "beat" and "track" removed: matched "beat the target" / "on the right track".
        "song", "songs", "music", "melody", "mezmur", "zefen", "album",
        "ዘፈን", "ሙዚቃ", "መዝሙር", "ዜማ", "አልበም",
        "zefen", "muzika", "zema", "mezmur",
    ],
    "lyrics message": [
        "lyrics", "lyric", "message", "meaning", "words",
        "ግጥም", "መልእክት", "መልዕክት", "ትርጉም",
        "gitm", "meliikt", "melikt",
    ],
    "video quality": [
        "video", "camera", "editing", "edit", "picture", "clip", "visuals", "hd", "resolution",
        "cinematography",
        "ቪዲዮ", "ቪድዮ", "ካሜራ", "ምስል", "ክሊፕ", "ኤዲቲንግ",
    ],
    "sound quality": [
        "sound", "audio", "mic", "microphone", "volume", "noise", "echo",
        "ሳውንድ", "ማይክ", "ጩኸት",
    ],
    "presenter host": [
        "host", "presenter", "interviewer", "journalist", "anchor", "mc",
        "አቅራቢ", "ጋዜጠኛ", "ጠያቂ", "አዘጋጅ",
        "gazetegna", "akrabi",
    ],
    "guest": [
        "guest", "guests", "interviewee",
        "እንግዳ",
        "engida", "ingida",
    ],
    "content topic": [
        "content", "topic", "story", "program", "episode", "information", "interview",
        "documentary",
        "ፕሮግራም", "ርዕስ", "ታሪክ", "ቃለ መጠይቅ", "መረጃ", "ዝግጅት",
        "program", "tarik",
    ],
    # Older e-commerce aspect names kept for existing workspaces.
    "quality": ["quality", "durable", "broken", "defective", "ጥራት", "tirat"],
    "delivery": ["delivery", "deliver", "delivered", "shipping", "shipped", "ማድረስ", "ማጓጓዣ"],
    "customer service": ["support", "service", "customer service", "agent", "help", "አገልግሎት", "ድጋፍ"],
    "availability": ["available", "availability", "stock", "out of stock", "ተገኝነት", "አይገኝም"],
}

# Different names a workspace may use for the same canonical aspect.
ASPECT_ALIASES: dict[str, str] = {
    "price": "price value", "pricing": "price value", "cost": "price value", "value": "price value",
    "brand": "brand reputation", "reputation": "brand reputation",
    "performance": "performance features", "features": "performance features",
    "comparison": "comparison competitor", "competitor": "comparison competitor",
    "vocals": "voice", "singing": "voice", "voice singing": "voice",
    "song": "song music", "music": "song music", "songs": "song music",
    "lyrics": "lyrics message", "message": "lyrics message",
    "video": "video quality", "visuals": "video quality",
    "sound": "sound quality", "audio": "sound quality", "audio quality": "sound quality",
    "host": "presenter host", "presenter": "presenter host", "journalist": "presenter host",
    "content": "content topic", "topic": "content topic", "story": "content topic",
    "product quality": "quality",
    "shipping": "delivery",
    "support": "customer service", "customer support": "customer service",
}

GENERAL_ASPECTS = {"general opinion", "general", "overall", "overall opinion", "overall experience"}

_ETHIOPIC = re.compile(r"[ሀ-፿]")
# Word start (no Ge'ez letter before), then an optional attached prefix.
_GEEZ_PREFIX = r"(?<![ሀ-፿])(?:እንደ|ስለ|ወደ|እስከ|እና|በ|ለ|የ|ከ|ና)?"


def normalize_aspect_name(name: str) -> str:
    """'Price_Value' / 'price-value' / 'song music,' -> 'price value' / 'song music'."""
    cleaned = re.sub(r"[_\-/]+", " ", (name or "").lower())
    cleaned = re.sub(r"[,;:.!?\"()\[\]]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def is_general_aspect(name: str) -> bool:
    return normalize_aspect_name(name) in GENERAL_ASPECTS


def aspect_keywords(name: str) -> list[str]:
    """Keywords for an aspect name: lexicon entry (via aliases) plus the name itself."""
    key = normalize_aspect_name(name)
    canonical = ASPECT_ALIASES.get(key, key)
    words = list(ASPECT_LEXICON.get(canonical, []))
    words.append(key)
    if canonical != key:
        words.append(canonical)
    seen: set[str] = set()
    return [w for w in words if w and not (w in seen or seen.add(w))]


def _geez_stem_pattern(keyword: str) -> str:
    """
    Amharic suffixes change the vowel of the word's last letter
    (ፕሮግራም + ው -> ፕሮግራሙ, ድምፅ + ው -> ድምፁ). For keywords of 3+ letters the last
    letter may therefore appear in any vowel form of the same consonant
    (each Ge'ez consonant occupies a block of 8 code points).
    """
    last = keyword[-1]
    if len(keyword) < 3 or not _ETHIOPIC.match(last):
        return re.escape(keyword)
    start = 0x1200 + (ord(last) - 0x1200) // 8 * 8
    return re.escape(keyword[:-1]) + f"[{chr(start)}-{chr(start + 7)}]"


def keyword_in(text_lower: str, keyword: str) -> bool:
    """Ge'ez keywords match inside words; Latin keywords match whole words."""
    keyword = keyword.lower().strip()
    if not keyword:
        return False
    if _ETHIOPIC.search(keyword):
        return re.search(_GEEZ_PREFIX + _geez_stem_pattern(keyword), text_lower) is not None
    return re.search(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", text_lower) is not None


def mentions_aspect(text: str, name: str) -> bool:
    text_lower = (text or "").lower()
    return any(keyword_in(text_lower, kw) for kw in aspect_keywords(name))


def detect_aspects(text: str, aspects: list[str]) -> list[str]:
    """
    Aspects mentioned in the text. A 'general opinion' aspect is assigned only
    when no specific aspect is mentioned, so every comment counts somewhere.
    """
    if not text or not text.strip():
        return []
    specific = [a for a in aspects if a and not is_general_aspect(a) and mentions_aspect(text, a)]
    if specific:
        return specific
    general = [a for a in aspects if a and is_general_aspect(a)]
    return general[:1]


# ── Clause splitting ──────────────────────────────────────────────────────────

_CONTRAST = [
    # English
    r"\bbut\b", r"\bhowever\b", r"\balthough\b", r"\bthough\b", r"\byet\b", r"\bwhereas\b", r"\bexcept\b",
    # Romanized Amharic
    r"\bneger\s+gin\b", r"\bnegergin\b", r"\bgin\b", r"\bgn\b", r"\bbihonm\b", r"\bhonom\b",
    # Amharic (Ge'ez) — written as separate words
    r"ነገር\s*ግን", r"(?<![ሀ-፿])ግን(?![ሀ-፿])", r"ቢሆንም", r"ሆኖም", r"(?<![ሀ-፿])እንጂ(?![ሀ-፿])",
]
_SPLIT_RE = re.compile(r"[.!?;\n።፧፤,፣]+|" + "|".join(_CONTRAST), re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z0-9ሀ-፿']+")


def split_clauses(text: str) -> list[str]:
    """
    Split a comment into clauses. One-word fragments are merged into the
    following clause (or the previous one at the end) so they keep context.
    """
    if not text or not text.strip():
        return []
    parts = [p.strip() for p in _SPLIT_RE.split(text) if p and p.strip()]
    parts = [p for p in parts if _WORD_RE.search(p)]
    merged: list[str] = []
    carry = ""
    for p in parts:
        piece = f"{carry} {p}".strip() if carry else p
        if len(_WORD_RE.findall(piece)) < 2:
            carry = piece
            continue
        merged.append(piece)
        carry = ""
    if carry:
        if merged:
            merged[-1] = f"{merged[-1]} {carry}"
        else:
            merged.append(carry)
    return merged or [text.strip()]


def aspect_clauses(text: str, aspect: str) -> str | None:
    """
    The clauses of `text` that mention `aspect`, joined. Returns None when the
    whole comment should be used instead (single clause, general aspect, or
    the aspect appears in every clause).
    """
    if is_general_aspect(aspect):
        return None
    clauses = split_clauses(text)
    if len(clauses) < 2:
        return None
    hits = [c for c in clauses if mentions_aspect(c, aspect)]
    if not hits or len(hits) == len(clauses):
        return None
    return " ".join(hits)
