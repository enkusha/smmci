from __future__ import annotations

import logging
from pathlib import Path
import os
from typing import Dict, Any, List, Optional

from .aspect_text import aspect_clauses, detect_aspects

# Disable Hugging Face Xet-based background downloads.
# Must be set before importing transformers components.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from transformers import (
    pipeline,
    AutoTokenizer,
    AutoModelForSequenceClassification,
)

logger = logging.getLogger(__name__)


ENGLISH_SENTIMENT_MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"
AMHARIC_SENTIMENT_MODEL_NAME = "Davlan/afrisenti-twitter-sentiment-afroxlmr-large"

NONE_OF_THESE = "none of these"


AMHARIC_ASPECT_LABELS = {
    "pricing": "ስለ ዋጋ",
    "price": "ስለ ዋጋ",
    "cost": "ስለ ዋጋ",
    "quality": "ስለ ጥራት",
    "product quality": "ስለ የምርት ጥራት",
    "delivery": "ስለ ማድረስ",
    "shipping": "ስለ ማጓጓዣ",
    "support": "ስለ ድጋፍ",
    "customer support": "ስለ የደንበኛ ድጋፍ",
    "customer service": "ስለ የደንበኛ አገልግሎት",
    "availability": "ስለ ተገኝነት",
    "brand": "ስለ ብራንድ",
    NONE_OF_THESE: "ከእነዚህ ውስጥ አንዱም አይደለም",
}


ASPECT_KEYWORDS = {
    "pricing": [
        "price",
        "prices",
        "pricing",
        "cost",
        "costs",
        "expensive",
        "cheap",
        "affordable",
        "overpriced",
        "discount",
        "ዋጋ",
        "ክፍያ",
        "ውድ",
        "ርካሽ",
        "ቅናሽ",
    ],
    "price": [
        "price",
        "prices",
        "pricing",
        "cost",
        "costs",
        "expensive",
        "cheap",
        "affordable",
        "overpriced",
        "discount",
        "ዋጋ",
        "ክፍያ",
        "ውድ",
        "ርካሽ",
        "ቅናሽ",
    ],
    "cost": [
        "price",
        "prices",
        "pricing",
        "cost",
        "costs",
        "expensive",
        "cheap",
        "affordable",
        "overpriced",
        "discount",
        "ዋጋ",
        "ክፍያ",
        "ውድ",
        "ርካሽ",
        "ቅናሽ",
    ],
    "quality": [
        "quality",
        "good quality",
        "bad quality",
        "poor quality",
        "excellent",
        "durable",
        "broken",
        "defective",
        "ጥራት",
        "ጥሩ",
        "መጥፎ",
        "ደካማ",
        "በጣም ጥሩ",
    ],
    "product quality": [
        "quality",
        "product",
        "good quality",
        "bad quality",
        "poor quality",
        "excellent",
        "durable",
        "broken",
        "defective",
        "ጥራት",
        "ምርት",
        "ጥሩ",
        "መጥፎ",
    ],
    "delivery": [
        "delivery",
        "deliver",
        "delivered",
        "shipping",
        "shipment",
        "late",
        "delay",
        "arrived",
        "arrival",
        "ማድረስ",
        "ደረሰ",
        "ዘግይቷል",
        "መዘግየት",
    ],
    "shipping": [
        "shipping",
        "shipment",
        "delivery",
        "deliver",
        "delivered",
        "late",
        "delay",
        "arrived",
        "arrival",
        "ማጓጓዣ",
        "ማድረስ",
        "ደረሰ",
        "ዘግይቷል",
    ],
    "support": [
        "support",
        "help",
        "customer service",
        "service",
        "response",
        "respond",
        "agent",
        "staff",
        "assistance",
        "ድጋፍ",
        "እገዛ",
        "አገልግሎት",
        "ሠራተኛ",
        "ምላሽ",
    ],
    "customer support": [
        "support",
        "help",
        "customer service",
        "service",
        "response",
        "respond",
        "agent",
        "staff",
        "assistance",
        "ድጋፍ",
        "እገዛ",
        "አገልግሎት",
        "ሠራተኛ",
        "ምላሽ",
    ],
    "customer service": [
        "support",
        "help",
        "customer service",
        "service",
        "response",
        "respond",
        "agent",
        "staff",
        "assistance",
        "ድጋፍ",
        "እገዛ",
        "አገልግሎት",
        "ሠራተኛ",
        "ምላሽ",
    ],
    "availability": [
        "available",
        "availability",
        "stock",
        "out of stock",
        "sold out",
        "not available",
        "ተገኝነት",
        "አለ",
        "የለም",
        "አልተገኘም",
    ],
    "brand": [
        "brand",
        "company",
        "reputation",
        "trust",
        "trusted",
        "name",
        "ብራንድ",
        "ኩባንያ",
        "እምነት",
        "ስም",
    ],
}


def _amharic_model_source() -> tuple[str, bool]:
    """(model folder or hub id, is_local). The fine-tuned folder is used when it exists."""
    try:
        from app.config import settings
        configured = settings.amharic_sentiment_model
    except Exception:
        configured = ""
    if configured:
        path = Path(configured)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[3] / path
        if path.is_dir() and (path / "config.json").exists():
            return str(path), True
        if "/" in configured and not configured.startswith((".", "models")):
            return configured, False  # a Hugging Face model id
        logger.warning("Amharic model folder %s not found; using %s", configured, AMHARIC_SENTIMENT_MODEL_NAME)
    return AMHARIC_SENTIMENT_MODEL_NAME, False


def _non_english_to_amharic_model() -> bool:
    try:
        from app.config import settings
        return bool(settings.sentiment_non_english_to_amharic_model)
    except Exception:
        return False


def _clause_level_enabled() -> bool:
    """ANALYSIS_ASPECT_CLAUSE_LEVEL (default true); false = whole-comment sentiment for every aspect."""
    try:
        from app.config import settings
        return bool(settings.analysis_aspect_clause_level)
    except Exception:
        return True


class SentimentAnalyzer:
    """
    Fast multilingual sentiment and aspect analyzer.

    Routing:
    - English comments use Cardiff Twitter RoBERTa.
    - Amharic / Ethiopic / code-switched comments use AfroXLMR.
    - Aspect detection remains keyword-based for speed.
    - Aspect sentiment reuses the global sentiment result.
    """

    def __init__(self):
        self.english_sentiment_model = None
        self.amharic_sentiment_model = None

        try:
            english_tokenizer = AutoTokenizer.from_pretrained(
                ENGLISH_SENTIMENT_MODEL_NAME,
                revision="main",
            )

            english_model = AutoModelForSequenceClassification.from_pretrained(
                ENGLISH_SENTIMENT_MODEL_NAME,
                revision="main",
                use_safetensors=False,
            )

            self.english_sentiment_model = pipeline(
                "sentiment-analysis",
                model=english_model,
                tokenizer=english_tokenizer,
                truncation=True,
            )
        except Exception as exc:
            logger.exception(
                "Failed to load English sentiment model %s; English comments "
                "will be labelled neutral: %s",
                ENGLISH_SENTIMENT_MODEL_NAME,
                exc,
            )
            self.english_sentiment_model = None

        # Loaded lazily only when Amharic/code-switched comments appear.
        self.amharic_sentiment_model = None

    @staticmethod
    def _empty_result() -> Dict[str, Any]:
        return {
            "overall_label": "neutral",
            "overall_confidence": 0.0,
            "global_sentiment_label": "neutral",
            "global_sentiment_confidence": 0.0,
            "global_sentiment_score": 0.0,
            "validated_aspects": [],
            "aspects": [],
        }

    @staticmethod
    def _contains_ethiopic(text: str) -> bool:
        return any("\u1200" <= char <= "\u137F" for char in text or "")

    @staticmethod
    def _should_use_amharic_model(text: str, language: Optional[str]) -> bool:
        language = (language or "").lower().strip()

        if language in {"am", "am-latn", "amh", "am-eng", "amh-eng"}:
            return True

        if SentimentAnalyzer._contains_ethiopic(text):
            return True

        # Afaan Oromo, emoji-only and other non-English comments: the fine-tuned
        # model was trained on them too and is more accurate than the English model.
        if language != "en" and _non_english_to_amharic_model():
            return True

        return False

    @staticmethod
    def _normalise_sentiment_label(label: str) -> str:
        label = (label or "neutral").lower().strip()

        label_map = {
            "label_0": "negative",
            "label_1": "neutral",
            "label_2": "positive",
            "negative": "negative",
            "neutral": "neutral",
            "positive": "positive",
            "neg": "negative",
            "neu": "neutral",
            "pos": "positive",
        }

        if label in label_map:
            return label_map[label]

        if "negative" in label:
            return "negative"

        if "positive" in label:
            return "positive"

        if "neutral" in label:
            return "neutral"

        return "neutral"

    @staticmethod
    def _score_from_label(label: str, confidence: float) -> float:
        label = (label or "neutral").lower().strip()

        if label == "positive":
            return confidence

        if label == "negative":
            return -confidence

        return 0.0

    @staticmethod
    def _normalise_pipeline_output(raw: Any) -> List[Dict[str, Any]]:
        """
        Normalize Hugging Face output into a flat list for one input.
        """
        if not raw:
            return []

        if isinstance(raw, list) and raw and isinstance(raw[0], list):
            return raw[0]

        if isinstance(raw, list) and raw and isinstance(raw[0], dict):
            return raw

        if isinstance(raw, dict):
            return [raw]

        return []

    def _load_amharic_model(self) -> None:
        if self.amharic_sentiment_model is not None:
            return

        source, is_local = _amharic_model_source()
        try:
            if is_local:
                amharic_tokenizer = AutoTokenizer.from_pretrained(source)
                amharic_model = AutoModelForSequenceClassification.from_pretrained(source)
            else:
                amharic_tokenizer = AutoTokenizer.from_pretrained(source, revision="main")
                # The original Davlan model is published only as pytorch_model.bin;
                # our fine-tuned model on the Hub is published as model.safetensors.
                extra = {"use_safetensors": False} if source == AMHARIC_SENTIMENT_MODEL_NAME else {}
                amharic_model = AutoModelForSequenceClassification.from_pretrained(
                    source,
                    revision="main",
                    **extra,
                )
            logger.info("Amharic sentiment model loaded from %s", source)

            self.amharic_sentiment_model = pipeline(
                "text-classification",
                model=amharic_model,
                tokenizer=amharic_tokenizer,
                top_k=None,
                truncation=True,
                max_length=512,
            )
        except Exception as exc:
            logger.exception(
                "Failed to load Amharic sentiment model %s; Amharic comments "
                "will be labelled neutral: %s",
                source,
                exc,
            )
            self.amharic_sentiment_model = None

    @staticmethod
    def _contains_keyword(text_lower: str, keyword: str) -> bool:
        keyword = keyword.lower().strip()

        if not keyword:
            return False

        return keyword in text_lower

    def _detect_aspects_for_one(
        self,
        text: str,
        aspects: List[str],
        language: Optional[str] = None,
    ) -> List[str]:
        if not text or not text.strip() or not aspects:
            return []
        # Multilingual lexicon (English, Ge'ez Amharic, Romanized Amharic);
        # "general opinion" is used only when no specific aspect is mentioned.
        return detect_aspects(text, [str(a).strip() for a in aspects])

    def _neutral_batch(self, count: int) -> List[Dict[str, Any]]:
        return [
            {
                "label": "neutral",
                "confidence": 0.0,
                "score": 0.0,
            }
            for _ in range(count)
        ]

    def _classify_english_batch(self, texts: List[str]) -> List[Dict[str, Any]]:
        if not texts:
            return []

        if not self.english_sentiment_model:
            return self._neutral_batch(len(texts))

        safe_texts = [
            text[:512] if text and text.strip() else " "
            for text in texts
        ]

        try:
            predictions = self.english_sentiment_model(
                safe_texts,
                batch_size=16,
                truncation=True,
                max_length=512,
            )
        except Exception as exc:
            logger.exception("English sentiment batch failed: %s", exc)
            return self._neutral_batch(len(texts))

        results: List[Dict[str, Any]] = []

        for prediction in predictions:
            label = self._normalise_sentiment_label(
                prediction.get("label", "neutral")
            )
            confidence = round(float(prediction.get("score") or 0.0), 4)
            score = round(self._score_from_label(label, confidence), 4)

            results.append(
                {
                    "label": label,
                    "confidence": confidence,
                    "score": score,
                }
            )

        return results

    def _classify_amharic_batch(self, texts: List[str]) -> List[Dict[str, Any]]:
        if not texts:
            return []

        self._load_amharic_model()

        if not self.amharic_sentiment_model:
            return self._neutral_batch(len(texts))

        safe_texts = [
            text[:512] if text and text.strip() else " "
            for text in texts
        ]

        try:
            raw_predictions = self.amharic_sentiment_model(
                safe_texts,
                batch_size=8,
                truncation=True,
                max_length=512,
            )
        except Exception as exc:
            logger.exception("Amharic sentiment batch failed: %s", exc)
            return self._neutral_batch(len(texts))

        results: List[Dict[str, Any]] = []

        for raw_prediction in raw_predictions:
            items = self._normalise_pipeline_output(raw_prediction)

            if not items:
                results.append(
                    {
                        "label": "neutral",
                        "confidence": 0.0,
                        "score": 0.0,
                    }
                )
                continue

            best = max(items, key=lambda item: float(item.get("score") or 0.0))
            label = self._normalise_sentiment_label(best.get("label", "neutral"))
            confidence = round(float(best.get("score") or 0.0), 4)
            score = round(self._score_from_label(label, confidence), 4)

            results.append(
                {
                    "label": label,
                    "confidence": confidence,
                    "score": score,
                }
            )

        return results

    def _classify_sentiment_batch(
        self,
        texts: List[str],
        languages: List[Optional[str]],
    ) -> List[Dict[str, Any]]:
        if not texts:
            return []

        results: List[Optional[Dict[str, Any]]] = [None for _ in texts]

        english_indices: List[int] = []
        english_texts: List[str] = []

        amharic_indices: List[int] = []
        amharic_texts: List[str] = []

        for index, text in enumerate(texts):
            language = languages[index] if index < len(languages) else None

            if self._should_use_amharic_model(text, language):
                amharic_indices.append(index)
                amharic_texts.append(text)
            else:
                english_indices.append(index)
                english_texts.append(text)

        english_results = self._classify_english_batch(english_texts)
        amharic_results = self._classify_amharic_batch(amharic_texts)

        for index, result in zip(english_indices, english_results):
            results[index] = result

        for index, result in zip(amharic_indices, amharic_results):
            results[index] = result

        return [
            result
            if result is not None
            else {
                "label": "neutral",
                "confidence": 0.0,
                "score": 0.0,
            }
            for result in results
        ]

    def analyze(
        self,
        text: str,
        aspects: List[str] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        results = self.analyze_batch(
            texts=[text],
            aspects=aspects or [],
            languages=[language],
        )

        return results[0] if results else self._empty_result()

    def analyze_batch(
        self,
        texts: List[str],
        aspects: List[str] = None,
        languages: List[Optional[str]] = None,
    ) -> List[Dict[str, Any]]:
        if not texts:
            return []

        aspects = aspects or []
        languages = languages or [None for _ in texts]

        normalized_texts = [text or "" for text in texts]

        global_sentiments = self._classify_sentiment_batch(
            texts=normalized_texts,
            languages=languages,
        )

        # Aspects per comment, and the clause that talks about each aspect.
        detected_per_text: List[List[str]] = []
        clause_jobs: List[tuple] = []  # (text index, aspect, clause text, language)
        clause_level = _clause_level_enabled()
        for index, (text, language) in enumerate(zip(normalized_texts, languages)):
            found = self._detect_aspects_for_one(text=text, aspects=aspects, language=language) if text.strip() else []
            detected_per_text.append(found)
            if clause_level:
                for aspect in found:
                    clause = aspect_clauses(text, aspect)
                    if clause:
                        clause_jobs.append((index, aspect, clause, language))

        # One extra model pass for all aspect clauses in the batch.
        clause_sentiments: Dict[tuple, Dict[str, Any]] = {}
        if clause_jobs:
            clause_results = self._classify_sentiment_batch(
                texts=[job[2] for job in clause_jobs],
                languages=[job[3] for job in clause_jobs],
            )
            for job, result in zip(clause_jobs, clause_results):
                clause_sentiments[(job[0], job[1])] = result

        results: List[Dict[str, Any]] = []

        for index, (text, language, global_sentiment) in enumerate(zip(
            normalized_texts,
            languages,
            global_sentiments,
        )):
            if not text.strip():
                results.append(self._empty_result())
                continue

            validated_aspects = detected_per_text[index]

            aspect_results = []
            for aspect in validated_aspects:
                own = clause_sentiments.get((index, aspect))
                source = own or global_sentiment
                aspect_results.append({
                    "aspect": aspect,
                    "sentiment": source["label"],
                    "confidence": source["confidence"],
                    "score": source["score"],
                    # "clause": scored on the part of the comment about this aspect;
                    # "comment": the whole comment (single clause or general aspect).
                    "scope": "clause" if own else "comment",
                })

            results.append(
                {
                    "overall_label": global_sentiment["label"],
                    "overall_confidence": global_sentiment["confidence"],
                    "global_sentiment_label": global_sentiment["label"],
                    "global_sentiment_confidence": global_sentiment["confidence"],
                    "global_sentiment_score": global_sentiment["score"],
                    "validated_aspects": validated_aspects,
                    "aspects": aspect_results,
                }
            )

        return results