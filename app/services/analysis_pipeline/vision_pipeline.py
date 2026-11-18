import logging
import os
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Lazy imports — avoid blocking startup if GPU/deps unavailable
_ocr_module = None
_feat_module = None
_fusion_module = None


def _get_ocr():
    global _ocr_module
    if _ocr_module is None:
        from . import image_ocr as mod
        _ocr_module = mod
    return _ocr_module


def _get_feat():
    global _feat_module
    if _feat_module is None:
        from . import image_feature_extractor as mod
        _feat_module = mod
    return _feat_module


def _get_fusion():
    global _fusion_module
    if _fusion_module is None:
        from . import multimodal_fusion as mod
        _fusion_module = mod
    return _fusion_module


@dataclass
class VisionConfig:
    """Configuration for the Vision Pipeline."""

    # OCR
    ocr_languages: list = field(default_factory=lambda: ["en", "am"])
    ocr_use_gpu: bool = False
    ocr_preprocess: bool = True

    # Feature extraction
    feat_device: Optional[str] = None           # None = auto-detect
    feat_use_yolo: bool = True
    feat_detection_threshold: float = 0.5

    # Fusion
    fusion_semantic_threshold: float = 0.3
    fusion_sentiment_fallback: bool = True

    # Pipeline behaviour
    skip_ocr_on_image_fail: bool = True
    skip_feat_on_ocr_fail: bool = True
    use_nlp_for_text: bool = True                 # Feed fused text to TextProcessingPipeline

    @classmethod
    def from_env(cls) -> "VisionConfig":
        """Load configuration from environment variables."""
        return cls(
            ocr_languages=os.getenv("OCR_LANGUAGES", "en,am").split(","),
            ocr_use_gpu=os.getenv("OCR_USE_GPU", "0") == "1",
            feat_use_yolo=os.getenv("FEAT_USE_YOLO", "1") == "1",
            feat_detection_threshold=float(os.getenv("FEAT_DETECTION_THRESHOLD", "0.5")),
            fusion_semantic_threshold=float(os.getenv("FUSION_SEMANTIC_THRESHOLD", "0.3")),
            use_nlp_for_text=os.getenv("USE_NLP_FOR_TEXT", "1") == "1",
        )


class VisionPipeline:
    """
    High-level orchestrator for the complete image → multimodal pipeline.

    Coordinates three stages:
        1. ImageOCRProcessor  — extract text from images
        2. ImageFeatureExtractor — extract visual features, objects, colors
        3. MultimodalFusion   — fuse OCR + image + optional caption into
                                unified insights

    Graceful degradation:
        - Image load fails     → OCR skipped, features skipped, fusion uses caption/text only
        - OCR fails            → fusion uses caption + image features only
        - Feature extraction fails → fusion uses OCR + caption only
        - Semantic model fails → TF-IDF cosine similarity fallback
        - Overall              → never raises, always returns a dict

    Usage:
        pipeline = VisionPipeline()
        result = pipeline.process_image("photo.jpg", caption="my holiday pic")
        result = pipeline.process_batch(["img1.jpg", "img2.jpg"])
    """

    def __init__(self, config: Optional[VisionConfig] = None):
        """
        Initialize the vision pipeline.

        Args:
            config: VisionConfig instance. Loads from env if None.
        """
        self.config = config or VisionConfig.from_env()
        self._ocr: Optional["ImageOCRProcessor"] = None
        self._feat: Optional["ImageFeatureExtractor"] = None
        self._fusion: Optional["MultimodalFusion"] = None
        self._nlp = None   # Lazy reference to existing TextProcessingPipeline

        logger.info(
            f"VisionPipeline initialized | OCR GPU={self.config.ocr_use_gpu}, "
            f"YOLO={self.config.feat_use_yolo}, NLP={self.config.use_nlp_for_text}"
        )

    # ── Lazy Component Initialization ────────────────────────────────────────

    @property
    def ocr(self):
        if self._ocr is None:
            mod = _get_ocr()
            self._ocr = mod.ImageOCRProcessor(
                use_gpu=self.config.ocr_use_gpu,
                languages=self.config.ocr_languages,
            )
            logger.debug("ImageOCRProcessor initialized")
        return self._ocr

    @property
    def feature_extractor(self):
        if self._feat is None:
            mod = _get_feat()
            self._feat = mod.ImageFeatureExtractor(
                device=self.config.feat_device,
                use_yolo=self.config.feat_use_yolo,
                detection_threshold=self.config.feat_detection_threshold,
            )
            logger.debug("ImageFeatureExtractor initialized")
        return self._feat

    @property
    def fusion(self):
        if self._fusion is None:
            mod = _get_fusion()
            self._fusion = mod.MultimodalFusion(
                semantic_threshold=self.config.fusion_semantic_threshold,
                sentiment_fallback=self.config.fusion_sentiment_fallback,
            )
            logger.debug("MultimodalFusion initialized")
        return self._fusion

    @property
    def nlp(self):
        """Lazy reference to existing TextProcessingPipeline for text enrichment."""
        if self._nlp is None and self.config.use_nlp_for_text:
            try:
                from .text_processing_pipeline import TextProcessingPipeline
                self._nlp = TextProcessingPipeline()
                logger.debug("TextProcessingPipeline loaded for text enrichment")
            except Exception as e:
                logger.warning(f"TextProcessingPipeline unavailable: {e}. Text enrichment disabled.")
                self._nlp = None
        return self._nlp

    # ── Single-Image Processing ───────────────────────────────────────────────

    def process_image(
        self,
        image_source,
        caption: Optional[str] = None,
        associated_text: Optional[str] = None,
    ) -> dict:
        """
        Process a single image through the full vision pipeline.

        Args:
            image_source:  Path, URL, PIL.Image, numpy array, or bytes.
            caption:       Optional short caption describing the image.
            associated_text: Optional related text (e.g. YouTube comment body).

        Returns:
            dict with keys:
                - vision (dict):       multimodal fusion output
                - ocr (dict):          raw OCR result
                - image_features (dict): raw feature extraction result
                - text_insights (dict): TextProcessingPipeline result (if enabled)
                - success (bool)
                - error (str or None)
        """
        ocr_result = {"text": "", "confidence": 0.0, "blocks": [], "success": False, "error": None}
        feat_result = {
            "features": [],
            "objects": [],
            "metadata": {},
            "dominant_colors": [],
            "success": False,
            "error": None,
        }

        # ── Stage 1: OCR ─────────────────────────────────────────────────────
        try:
            ocr_result = self.ocr.extract_text(
                image_source,
                preprocess=self.config.ocr_preprocess,
            )
        except Exception as e:
            logger.warning(f"OCR failed: {e}")
            ocr_result["error"] = str(e)

        # ── Stage 2: Feature Extraction ─────────────────────────────────────
        if not (self.config.skip_feat_on_ocr_fail and not ocr_result["success"]):
            try:
                feat_result = self.feature_extractor.extract_features(image_source)
            except Exception as e:
                logger.warning(f"Feature extraction failed: {e}")
                feat_result["error"] = str(e)

        # ── Stage 3: Multimodal Fusion ───────────────────────────────────────
        # Use associated_text as additional text context if no caption
        text_to_fuse = caption or associated_text

        fusion_result = self.fusion.fuse(
            ocr_result=ocr_result,
            image_features=feat_result,
            caption=text_to_fuse,
        )

        # ── Stage 4: Text Enrichment via TextProcessingPipeline ─────────────────────────
        text_insights = {}
        if self.nlp and fusion_result.get("combined_text"):
            try:
                text_insights = self.nlp.process_comment(fusion_result["combined_text"])
            except Exception as e:
                logger.warning(f"TextProcessingPipeline text enrichment failed: {e}")

        # ── Assemble final result ───────────────────────────────────────────
        return {
            "vision": fusion_result,
            "ocr": ocr_result,
            "image_features": feat_result,
            "text_insights": text_insights,
            "success": fusion_result["success"] or bool(fusion_result["combined_text"]),
            "error": fusion_result.get("error"),
        }

    # ── Batch Processing ─────────────────────────────────────────────────────

    def process_batch(
        self,
        image_sources: list,
        captions: Optional[list] = None,
        associated_texts: Optional[list] = None,
        show_progress: bool = False,
    ) -> list:
        """
        Process multiple images in sequence.

        Args:
            image_sources:    List of image sources.
            captions:         Optional list of captions (parallel to images).
            associated_texts: Optional list of associated texts.
            show_progress:   Print progress dots to stdout.

        Returns:
            List of process_image() results, one per image.
        """
        if captions is None:
            captions = [None] * len(image_sources)
        if associated_texts is None:
            associated_texts = [None] * len(image_sources)

        results = []
        for i, (src, cap, txt) in enumerate(zip(image_sources, captions, associated_texts)):
            if show_progress:
                print(f"  Processing image {i + 1}/{len(image_sources)}...", end=" ")
            result = self.process_image(src, caption=cap, associated_text=txt)
            if show_progress:
                status = "✓" if result["success"] else "✗"
                print(status)
            results.append(result)

        # Summary statistics
        success_count = sum(1 for r in results if r["success"])
        logger.info(
            f"Batch complete: {success_count}/{len(results)} images processed successfully"
        )
        return results

    # ── Convenience: Image + Existing Text (YouTube comment scenario) ─────────

    def process_comment_with_image(
        self,
        comment_text: str,
        image_source=None,
    ) -> dict:
        """
        Process a YouTube-style comment that has both text and an optional image.

        Strategy:
            - Run TextProcessingPipeline on the comment text (existing text pipeline)
            - If image present, run vision pipeline
            - Combine both into a single unified result

        Args:
            comment_text:  The text content of the comment.
            image_source:  Optional image attached to the comment.

        Returns:
            Unified dict with both text and vision insights.
        """
        # Text-only pipeline first
        text_insights = {}
        if self.nlp:
            try:
                text_insights = self.nlp.process_comment(comment_text)
            except Exception as e:
                logger.warning(f"Text NLP failed: {e}")

        # Vision pipeline if image is present
        vision_result = {}
        if image_source is not None:
            try:
                vision_result = self.process_image(
                    image_source,
                    associated_text=comment_text,
                )
            except Exception as e:
                logger.warning(f"Vision pipeline failed: {e}")
                vision_result = {"success": False, "error": str(e)}

        # Combined sentiment: average text and image sentiments
        combined_sentiment = self._merge_sentiments(
            text_sentiment=text_insights.get("sentiment"),
            image_sentiment=vision_result.get("vision", {}).get("sentiment"),
        )

        return {
            "text_insights": text_insights,
            "vision_result": vision_result,
            "combined_sentiment": combined_sentiment,
            "has_image": image_source is not None,
            "success": bool(text_insights or vision_result.get("success")),
        }

    # ── Sentiment Merging ────────────────────────────────────────────────────

    @staticmethod
    def _merge_sentiments(
        text_sentiment: Optional[dict],
        image_sentiment: Optional[dict],
    ) -> dict:
        """Average confidence-weighted sentiment when both modalities are present."""
        label_order = {"negative": 0, "neutral": 1, "positive": 2}

        if not text_sentiment and not image_sentiment:
            return {"label": "neutral", "confidence": 0.0}

        if not text_sentiment:
            return image_sentiment or {"label": "neutral", "confidence": 0.0}
        if not image_sentiment:
            return text_sentiment

        # Weighted average via confidence
        total_conf = (
            text_sentiment.get("confidence", 0)
            + image_sentiment.get("confidence", 0)
        )
        if total_conf == 0:
            return {"label": "neutral", "confidence": 0.0}

        t_conf = text_sentiment.get("confidence", 0) / total_conf
        i_conf = image_sentiment.get("confidence", 0) / total_conf

        # Convert labels to numeric for averaging
        t_score = label_order.get(text_sentiment.get("label", "neutral"), 1)
        i_score = label_order.get(image_sentiment.get("label", "neutral"), 1)
        avg_score = t_score * t_conf + i_score * i_conf

        # Map back to label
        if avg_score < 0.6:
            label = "negative"
        elif avg_score > 1.4:
            label = "positive"
        else:
            label = "neutral"

        return {
            "label": label,
            "confidence": round(total_conf / 2, 4),
            "text_sentiment": text_sentiment,
            "image_sentiment": image_sentiment,
        }
