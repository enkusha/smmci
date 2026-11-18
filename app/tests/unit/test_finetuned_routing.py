"""Fine-tuned model selection, non-English routing and emoji-preserving model input."""
import pytest

from app.services.analysis_pipeline import sentiment as mod
from app.services.analysis_pipeline.preprocessing import clean_text, preprocess_for_analysis


def test_old_cleaning_removed_emoji_but_model_text_keeps_them():
    assert preprocess_for_analysis("❤❤❤") == ""            # the old defect
    assert clean_text("❤❤❤") == "❤❤❤"
    assert clean_text("Wow ❤ @someone http://x.y") == "Wow ❤"


@pytest.mark.parametrize("text,lang,routed", [
    ("ድምፅሽ ያምራል", "am", True),
    ("betam konjo", "am-latn", True),
    ("Jabaadhu goota keenya", "om", True),
    ("❤❤❤", "unknown", True),
    ("Great song", "en", False),
])
def test_non_english_goes_to_finetuned_model(monkeypatch, text, lang, routed):
    monkeypatch.setattr(mod, "_non_english_to_amharic_model", lambda: True)
    assert mod.SentimentAnalyzer._should_use_amharic_model(text, lang) is routed


def test_switch_off_restores_original_routing(monkeypatch):
    monkeypatch.setattr(mod, "_non_english_to_amharic_model", lambda: False)
    assert mod.SentimentAnalyzer._should_use_amharic_model("Jabaadhu goota keenya", "om") is False
    assert mod.SentimentAnalyzer._should_use_amharic_model("betam konjo", "am-latn") is True


def test_missing_model_folder_falls_back_to_original(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "amharic_sentiment_model", "models/does-not-exist")
    assert mod._amharic_model_source() == (mod.AMHARIC_SENTIMENT_MODEL_NAME, False)


def test_hub_id_is_used_as_is(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "amharic_sentiment_model", "someone/some-model")
    assert mod._amharic_model_source() == ("someone/some-model", False)
