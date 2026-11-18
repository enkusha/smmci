import logging
import re
from typing import Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)

# ── Optional: sentence-transformers for semantic similarity ──────────────────
try:
    from sentence_transformers import SentenceTransformer
    SEMANTIC_MODEL = SentenceTransformer("paraphrase-MiniLM-L6-v2")
    SEMANTIC_AVAILABLE = True
except ImportError:
    SEMANTIC_AVAILABLE = False
    logger.warning(
        "sentence-transformers not installed. "
        "Semantic similarity will use TF-IDF fallback."
    )

# ── Simple rule-based sentiment (standalone, no GPU needed) ──────────────────
POSITIVE_WORDS = {
    "good", "great", "excellent", "amazing", "love", "best", "awesome",
    "wonderful", "fantastic", "happy", "beautiful", "perfect", "nice",
    "brilliant", "outstanding", "positive", "helpful", "impressive",
    "enjoy", "like", "recommend", "better", "worth", "nice", "cool",
    "superb", "mast", "ይሻል", "ጥሩ", "አስደሳች", "ታሪክ",
}
NEGATIVE_WORDS = {
    "bad", "terrible", "awful", "hate", "worst", "horrible", "poor",
    "disappointing", "disgusting", "boring", "useless", "waste",
    "annoying", "slow", "broken", "fail", "failed", "worst", "negative",
    "spam", "scam", "fake", "stupid", "ridiculous", "መጥፎ", "በጣም ነው",
    "ስህተት", "አይሰራም",
}


def _lexicon_sentiment(text: str) -> tuple[str, float]:
    """
    Simple lexicon-based sentiment using positive/negative word counts.
    Returns (label, confidence).
    """
    if not text:
        return "neutral", 0.0

    words = re.findall(r'\b\w+\b', text.lower())
    pos_count = sum(1 for w in words if w in POSITIVE_WORDS)
    neg_count = sum(1 for w in words if w in NEGATIVE_WORDS)

    total = pos_count + neg_count
    if total == 0:
        return "neutral", 0.0

    score = (pos_count - neg_count) / total  # -1 to 1
    confidence = min(total / max(len(words), 1) * 2, 1.0)  # density-based

    if score > 0.1:
        label = "positive"
    elif score < -0.1:
        label = "negative"
    else:
        label = "neutral"

    return label, round(confidence, 4)


class MultimodalFusion:
    """
    Fuses OCR-extracted text, image visual features, and an optional
    text caption into a unified multimodal insight.

    Fusion strategy:
      1. Use OCR text as primary text source (most reliable).
      2. Use detected objects + dominant colors to enrich description.
      3. If a caption is provided, measure semantic similarity with OCR text.
      4. Compute sentiment on the combined textual content.
      5. Aggregate into a single structured output with confidence score.

    Supports graceful degradation:
      - No OCR text     → use caption as combined text
      - No caption      → use OCR text alone
      - No image data   → text-only fusion
      - No semantic model → TF-IDF cosine similarity fallback
    """

    def __init__(
        self,
        semantic_threshold: float = 0.3,
        sentiment_fallback: bool = True,
    ):
        """
        Args:
            semantic_threshold: Minimum cosine similarity to consider
                                OCR and caption semantically aligned.
            sentiment_fallback: Use lexicon sentiment when ML sentiment unavailable.
        """
        self.semantic_threshold = semantic_threshold
        self.sentiment_fallback = sentiment_fallback
        self._tfidf = TfidfVectorizer(max_features=500, stop_words="english")
        self._fallback_analyzer: Optional["SentimentAnalyzer"] = None

    # ── Semantic Similarity ───────────────────────────────────────────────────

    def _compute_similarity(
        self,
        text1: str,
        text2: str,
    ) -> float:
        """
        Compute semantic similarity between two texts.
        Uses sentence-transformers (MiniLM) if available, else TF-IDF cosine.
        """
        if not text1.strip() or not text2.strip():
            return 0.0

        try:
            if SEMANTIC_AVAILABLE:
                emb1 = SEMANTIC_MODEL.encode(text1, show_progress_bar=False)
                emb2 = SEMANTIC_MODEL.encode(text2, show_progress_bar=False)
                sim = float(np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2)))
                return round(float(sim), 4)
        except Exception as e:
            logger.warning(f"Semantic similarity failed, using TF-IDF fallback: {e}")

        return self._tfidf_similarity(text1, text2)

    @staticmethod
    def _tfidf_similarity(text1: str, text2: str) -> float:
        """TF-IDF cosine similarity fallback."""
        try:
            vectorizer = TfidfVectorizer(max_features=500)
            tfidf = vectorizer.fit_transform([text1, text2])
            sim = cosine_similarity(tfidf[0:1], tfidf[1:2])[0, 0]
            return round(float(sim), 4)
        except Exception:
            return 0.0

    # ── Text Fusion ───────────────────────────────────────────────────────────

    @staticmethod
    def _build_combined_text(ocr_text: str, caption: Optional[str], objects: list) -> str:
        """
        Construct a combined text from OCR, caption, and detected objects.
        Objects are described as a natural-language list.
        """
        parts = []

        # Primary text: OCR (most context-specific)
        if ocr_text.strip():
            parts.append(ocr_text.strip())

        # Object descriptions
        if objects:
            labels = [o["label"] for o in objects if o.get("label")]
            if labels:
                # Deduplicate preserving order
                seen = set()
                unique_labels = []
                for lbl in labels:
                    lbl_lower = lbl.lower()
                    if lbl_lower not in seen:
                        seen.add(lbl_lower)
                        unique_labels.append(lbl)
                parts.append(f"Image contains: {', '.join(unique_labels)}.")

        # Caption as supplementary (only if OCR was weak)
        if caption.strip() and not ocr_text.strip():
            parts.append(caption.strip())

        return " ".join(parts)

    # ── Sentiment ─────────────────────────────────────────────────────────────

    def _compute_sentiment(self, text: str) -> dict:
        """
        Compute sentiment from text.
        Tries ML-based SentimentAnalyzer first, falls back to lexicon.
        """
        if not text.strip():
            return {"label": "neutral", "confidence": 0.0}

        # Try pretrained ML sentiment (from existing pipeline)
        try:
            if self._fallback_analyzer is None:
                from .sentiment import SentimentAnalyzer
                self._fallback_analyzer = SentimentAnalyzer()
            result = self._fallback_analyzer.analyze(text)
            if result.get("confidence", 0) > 0:
                return result
        except Exception as e:
            logger.debug(f"ML sentiment unavailable: {e}")

        # Lexicon fallback
        if self.sentiment_fallback:
            label, confidence = _lexicon_sentiment(text)
            return {"label": label, "confidence": confidence}

        return {"label": "neutral", "confidence": 0.0}

    # ── Core Fusion ──────────────────────────────────────────────────────────

    def fuse(
        self,
        ocr_result: dict,
        image_features: dict,
        caption: Optional[str] = None,
    ) -> dict:
        """
        Fuse OCR, image features, and optional caption into unified output.

        Args:
            ocr_result:        Output from ImageOCRProcessor.extract_text().
            image_features:    Output from ImageFeatureExtractor.extract_features().
            caption:           Optional text caption or comment attached to the image.

        Returns:
            dict with keys:
                - combined_text (str):   fused textual representation
                - image_objects (list): detected object labels
                - dominant_colors (list): hex color codes
                - semantic_alignment (float): OCR ↔ caption similarity (0-1)
                - text_source (str):     'ocr', 'caption', or 'combined'
                - summary (str):         brief natural-language summary
                - sentiment (dict):     {label, confidence}
                - confidence (float):   overall confidence score
                - success (bool)
                - error (str or None)
        """
        # ── Validate inputs ─────────────────────────────────────────────────
        if not isinstance(ocr_result, dict):
            logger.warning("Invalid ocr_result, using empty")
            ocr_result = {"text": "", "confidence": 0.0, "success": False}
        if not isinstance(image_features, dict):
            logger.warning("Invalid image_features, using empty")
            image_features = {"objects": [], "dominant_colors": [], "success": False}

        ocr_text = ocr_result.get("text", "").strip()
        ocr_conf = ocr_result.get("confidence", 0.0)
        caption = (caption or "").strip()

        objects = image_features.get("objects", [])
        colors = image_features.get("dominant_colors", [])
        img_conf = image_features.get("success", False)
        feat_success = image_features.get("success", False)

        try:
            # ── Semantic alignment ──────────────────────────────────────────
            alignment = 0.0
            text_source = "none"

            if ocr_text and caption:
                alignment = self._compute_similarity(ocr_text, caption)
                text_source = "combined" if alignment >= self.semantic_threshold else "ocr"
            elif ocr_text:
                alignment = 1.0
                text_source = "ocr"
            elif caption:
                alignment = 1.0
                text_source = "caption"

            # ── Combined text ────────────────────────────────────────────────
            combined_text = self._build_combined_text(ocr_text, caption, objects)

            # ── Sentiment ─────────────────────────────────────────────────────
            sentiment = self._compute_sentiment(combined_text)

            # ── Object labels ────────────────────────────────────────────────
            object_labels = [
                {"label": o["label"], "score": o["score"]}
                for o in objects
                if o.get("label")
            ]

            # ── Summary ───────────────────────────────────────────────────────
            summary = self._summarize(
                combined_text=combined_text,
                object_labels=[o["label"] for o in object_labels],
                colors=colors,
                text_source=text_source,
                alignment=alignment,
            )

            # ── Overall confidence ────────────────────────────────────────────
            confidence = self._compute_confidence(
                ocr_conf=ocr_conf,
                img_conf=1.0 if feat_success else 0.0,
                alignment=alignment,
                sentiment_conf=sentiment.get("confidence", 0.0),
                text_source=text_source,
            )

            return {
                "combined_text": combined_text,
                "image_objects": object_labels,
                "dominant_colors": colors,
                "semantic_alignment": alignment,
                "text_source": text_source,
                "summary": summary,
                "sentiment": sentiment,
                "confidence": round(confidence, 4),
                "success": True,
                "error": None,
            }

        except Exception as e:
            logger.error(f"Multimodal fusion failed: {e}")
            return {
                "combined_text": ocr_text or caption or "",
                "image_objects": [],
                "dominant_colors": colors,
                "semantic_alignment": 0.0,
                "text_source": "none",
                "summary": "Fusion failed.",
                "sentiment": {"label": "neutral", "confidence": 0.0},
                "confidence": 0.0,
                "success": False,
                "error": str(e),
            }

    # ── Summary Generation ──────────────────────────────────────────────────

    @staticmethod
    def _summarize(
        combined_text: str,
        object_labels: list,
        colors: list,
        text_source: str,
        alignment: float,
    ) -> str:
        """Generate a brief natural-language summary."""
        parts = []

        if text_source == "ocr":
            parts.append("Text extracted from image via OCR.")
        elif text_source == "caption":
            parts.append("Using provided caption text.")
        elif text_source == "combined":
            parts.append("OCR text aligns with caption.")

        if object_labels:
            unique = list(dict.fromkeys(o.capitalize() for o in object_labels[:5]))
            parts.append(f"Visual content: {', '.join(unique)}.")

        if colors:
            parts.append(f"Color palette: {', '.join(colors[:3])}.")

        if not parts:
            parts.append("No significant content detected.")

        return " ".join(parts)

    # ── Confidence Scoring ───────────────────────────────────────────────────

    @staticmethod
    def _compute_confidence(
        ocr_conf: float,
        img_conf: float,
        alignment: float,
        sentiment_conf: float,
        text_source: str,
    ) -> float:
        """
        Weighted confidence across modalities.
        Weights: OCR > Image features > Sentiment > Alignment
        """
        weights = {
            "ocr":      0.45,
            "img":      0.25,
            "sent":     0.20,
            "align":    0.10,
        }

        ocr_weight = weights["ocr"] if text_source in ("ocr", "combined") else 0.0
        cap_weight = weights["ocr"] if text_source == "caption" else 0.0

        score = (
            ocr_conf * max(ocr_weight, cap_weight)
            + img_conf * weights["img"]
            + sentiment_conf * weights["sent"]
            + alignment * weights["align"]
        )
        return min(score, 1.0)
