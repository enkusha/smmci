"""
Unit tests for app/services/analysis_pipeline/language_detection.py
"""
from __future__ import annotations

import pytest

from app.services.analysis_pipeline.language_detection import (
    detect_language,
    is_romanized_amharic,
    romanized_amharic_score,
)


# Real comments collected from an Ethiopian YouTube channel.
ROMANIZED_AMHARIC = [
    "Betam des ylale brtu",
    "wedishalew betam azeniku gin geta gar nw yehedishiw",
    "nebsh beselam tref ehtie",
    "Tebareki",
    "Tebarekuuuuu",
    "yene konjo geta berekrek yargesh",
    "Yene ehet meskin le bezuwoch bertat honesh marefsh betley ye Geta honesh",
]

ENGLISH = [
    "Amen blessed you this is an amazing song",
    "Why does this mezmur feel so sad",
    "I waited 5 min for the des moines bus",
    "Hulu and Netflix prices went up again",
    "Ante up, the poker game starts at nine",
    "Customer service at the bank was slow and the app keeps crashing",
]


class TestIsRomanizedAmharic:
    @pytest.mark.parametrize("text", ROMANIZED_AMHARIC)
    def test_detects_romanized_amharic(self, text):
        assert is_romanized_amharic(text) is True

    @pytest.mark.parametrize("text", ENGLISH)
    def test_english_is_not_romanized_amharic(self, text):
        assert is_romanized_amharic(text) is False

    def test_text_without_latin_words(self):
        assert is_romanized_amharic("😭😭😭 ❤❤") is False
        assert romanized_amharic_score("😭😭😭") == 0.0


class TestDetectLanguage:
    def test_empty_text_is_unknown(self):
        assert detect_language("   ") == ("unknown", 0.0)

    def test_ethiopic_script_is_am(self):
        assert detect_language("ድንቅ ልጅ ጀግና ነሺ መልካም እርፈት ይሁንልሺ") == ("am", 1.0)

    def test_romanized_amharic_is_am_latn(self):
        lang, confidence = detect_language("betam des ylale brtu")
        assert lang == "am-latn"
        assert 0.0 < confidence <= 1.0

    def test_english_stays_en(self):
        lang, _ = detect_language("the new phone is great but the battery is bad")
        assert lang == "en"


# ── 2026-11 extension: real comments the first word list missed ─────────────

@pytest.mark.parametrize("text", [
    "Gin beka endanchi manim albem endemasera new misemagn yena konjo beka",  # was Indonesian
    "yekebed bet felge neber ezih akebabi endale negrognal gin slku ayseram",  # was Danish
    "Yasino bewunet beka techelalek ende ene kevin hart rega bilek gen betam nw",
    "Rejem edma lewdu meriyachen",
    "Turu sira new berta",
    "Yabede new",
    "Jegna berta",
])
def test_more_romanized_amharic(text):
    assert detect_language(text)[0] == "am-latn"


@pytest.mark.parametrize("text", [
    "Asge waamaraa qabdaa waa maraa!",
    "jabdu namaa jabaadhu",
    "Ida'amuun Humna ijaarsaati tokkummaa keenya",
    "Abbichuu abbaa malaa umurii dheeraa nuf jiraadhu",
])
def test_oromo_is_om(text):
    assert detect_language(text)[0] == "om"


@pytest.mark.parametrize("text", ["Good job", "Best song", "New song", "Wow", "best Asge", "Abichu we love you", "Keep it up!"])
def test_short_english_is_en(text):
    assert detect_language(text)[0] == "en"


def test_weak_words_alone_do_not_make_amharic():
    # "new", "set", "min" are also English words
    assert is_romanized_amharic("new set") is False
    assert is_romanized_amharic("Yabede new") is True


def test_detection_is_repeatable():
    text = "Asge 🎉"
    assert len({detect_language(text) for _ in range(5)}) == 1
