"""
app.services.analysis_pipeline
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Unified NLP + Vision analysis pipeline for social media Comment Analysis.

Text / NLP modules
------------------
  absa_pipeline             — ABSA core (aspect extraction + sentiment classification)
  sentiment                 — adapter exposing the legacy SentimentAnalyzer API
  text_processing_pipeline  — orchestrator used by the analysis worker
  preprocessing             — legacy text cleaning helpers (still used by clustering)
  language_detection        — legacy script/langdetect helpers (kept for compat)
  spam_detection            — legacy heuristic SpamDetector (superseded in-pipeline)
  clustering                — TF-IDF + KMeans topic clustering
  summarization             — extractive comment summarization

Vision / multimodal modules
---------------------------
  image_ocr, image_feature_extractor, multimodal_fusion, vision_pipeline

All non-trivial submodules are loaded lazily via __getattr__ so importing a
single class (e.g. ``from app.services.analysis_pipeline.absa_pipeline import
ABSAPipeline``) doesn't drag in every optional dependency.
"""


def __getattr__(name: str):
    """Lazily resolve subpackage exports so missing optional deps stay local."""
    if name in {"clean_text", "preprocess_for_analysis"}:
        from .preprocessing import clean_text, preprocess_for_analysis
        return {"clean_text": clean_text, "preprocess_for_analysis": preprocess_for_analysis}[name]
    if name in {"detect_language", "is_amharic_script"}:
        from .language_detection import detect_language, is_amharic_script
        return {"detect_language": detect_language, "is_amharic_script": is_amharic_script}[name]
    if name == "SentimentAnalyzer":
        from .sentiment import SentimentAnalyzer
        return SentimentAnalyzer
    if name == "ABSAPipeline":
        from .absa_pipeline import ABSAPipeline
        return ABSAPipeline
    if name == "SpamDetector":
        from .spam_detection import SpamDetector
        return SpamDetector
    if name == "TopicClusterer":
        from .clustering import TopicClusterer
        return TopicClusterer
    if name == "CommentSummarizer":
        from .summarization import CommentSummarizer
        return CommentSummarizer
    if name == "NlpPipeline":
        from .text_processing_pipeline import TextProcessingPipeline
        return TextProcessingPipeline
    if name == "ImageOCRProcessor":
        from .image_ocr import ImageOCRProcessor
        return ImageOCRProcessor
    if name == "ImageFeatureExtractor":
        from .image_feature_extractor import ImageFeatureExtractor
        return ImageFeatureExtractor
    if name == "MultimodalFusion":
        from .multimodal_fusion import MultimodalFusion
        return MultimodalFusion
    if name in {"VisionPipeline", "VisionConfig"}:
        from .vision_pipeline import VisionPipeline, VisionConfig
        return {"VisionPipeline": VisionPipeline, "VisionConfig": VisionConfig}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    # Text / NLP
    "clean_text",
    "preprocess_for_analysis",
    "detect_language",
    "is_amharic_script",
    "SentimentAnalyzer",
    "ABSAPipeline",
    "SpamDetector",
    "TopicClusterer",
    "CommentSummarizer",
    "NlpPipeline",
    # Vision / Multimodal
    "ImageOCRProcessor",
    "ImageFeatureExtractor",
    "MultimodalFusion",
    "VisionPipeline",
    "VisionConfig",
]
