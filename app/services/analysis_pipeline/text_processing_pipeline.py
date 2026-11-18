from typing import List, Dict, Any

from .preprocessing import clean_text as light_clean, preprocess_for_analysis
from .language_detection import detect_language
from .sentiment import SentimentAnalyzer
from .clustering import TopicClusterer
from .spam_detection import SpamDetector


class TextProcessingPipeline:
    """
    Main entry point for all text processing tasks in the application.

    Fast batch flow:
    1. Clean all comments.
    2. Detect language.
    3. Detect spam.
    4. Run sentiment in batch.
    5. Detect aspects with keyword matching.
    6. Cluster non-spam comments.
    """

    def __init__(self):
        self.sentiment_analyzer = SentimentAnalyzer()
        self.spam_detector = SpamDetector()

    def process_comment(
        self,
        raw_text: str,
        aspects: List[str] = None,
    ) -> Dict[str, Any]:
        """
        Process a single comment.

        Kept for backwards compatibility.
        Prefer process_and_cluster_batch for worker usage.
        """
        results = self.process_and_cluster_batch(
            comments=[raw_text],
            aspects=aspects or [],
        )

        return results[0] if results else {}

    def process_and_cluster_batch(
        self,
        comments: List[str],
        aspects: List[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Process a batch of comments.

        This version avoids running heavy model inference one comment at a time.
        """
        if not comments:
            return []

        aspects = aspects or []

        base_results: List[Dict[str, Any]] = []
        clean_texts: List[str] = []
        model_texts: List[str] = []
        languages: List[str] = []

        for raw_text in comments:
            raw_text = raw_text or ""

            clean_text = preprocess_for_analysis(raw_text)
            language_code, language_confidence = detect_language(clean_text)
            spam_result = self.spam_detector.detect_spam(raw_text)

            clean_texts.append(clean_text)
            # The sentiment models were trained on social-media text and read
            # emoji and capitals ("❤❤❤", "WOW"); preprocess_for_analysis removes
            # them, which turned every emoji-only comment into "neutral". The
            # models therefore get the lightly cleaned text (URLs and @handles
            # removed, emoji and case kept).
            model_texts.append(light_clean(raw_text))
            languages.append(language_code)

            base_results.append(
                {
                    "original_text": raw_text,
                    "clean_text": clean_text,
                    "language": language_code,
                    "language_confidence": language_confidence,
                    "is_spam": spam_result["is_spam"],
                    "spam_score": spam_result["score"],
                }
            )

        sentiment_results = self.sentiment_analyzer.analyze_batch(
            texts=model_texts,
            aspects=aspects,
            languages=languages,
        )

        for base_result, sentiment_result in zip(base_results, sentiment_results):
            base_result["sentiment"] = sentiment_result

        valid_texts = [
            result["clean_text"]
            for result in base_results
            if not result["is_spam"] and result["clean_text"].strip()
        ]

        if valid_texts:
            clusterer = TopicClusterer(num_clusters=min(5, len(valid_texts)))
            labels = clusterer.cluster(valid_texts)
            top_words_per_cluster = clusterer.extract_top_words_per_cluster()

            valid_index = 0

            for result in base_results:
                if not result["is_spam"] and result["clean_text"].strip():
                    topic_id = labels[valid_index]
                    result["topic_id"] = topic_id
                    result["topic_keywords"] = top_words_per_cluster.get(topic_id, [])
                    valid_index += 1
                else:
                    result["topic_id"] = -1
                    result["topic_keywords"] = []
        else:
            for result in base_results:
                result["topic_id"] = -1
                result["topic_keywords"] = []

        return base_results