import re
from typing import Dict, List

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from .preprocessing import clean_text


TOPIC_STOPWORDS = {
    "about",
    "after",
    "again",
    "also",
    "and",
    "any",
    "are",
    "all",
    "because",
    "been",
    "being",
    "but",
    "can",
    "could",
    "did",
    "does",
    "doing",
    "don",
    "dont",
    "don t",
    "for",
    "from",
    "get",
    "got",
    "had",
    "has",
    "have",
    "her",
    "here",
    "him",
    "his",
    "how",
    "just",
    "like",
    "lol",
    "more",
    "nice",
    "not",
    "now",
    "one",
    "our",
    "out",
    "really",
    "see",
    "she",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "they",
    "this",
    "its",
    "it",
    "too",
    "very",
    "was",
    "way",
    "were",
    "what",
    "when",
    "where",
    "who",
    "why",
    "will",
    "with",
    "would",
    "want",
    "you",
    "your",
    "youtube",
    "video",
    "channel",
    "comment",
    "comments",
    "subscribe",
    "subscribed",
    "watch",
    "watching",
    "ነው",
    "ናቸው",
    "እና",
    "ወደ",
    "ላይ",
    "ጋር",
    "እንደ",
    "ይህ",
    "ያ",
}


TOPIC_ALIASES = {
    "cost": "pricing",
    "costs": "pricing",
    "price": "pricing",
    "prices": "pricing",
    "expensive": "pricing",
    "cheap": "pricing",
    "customer service": "support",
    "service": "support",
    "help": "support",
    "quality": "quality",
    "delivery": "delivery",
    "shipping": "delivery",
}


def normalise_topic_keyword(keyword: str | None) -> str | None:
    """
    Convert noisy extracted tokens into displayable topic labels.
    """
    if not keyword:
        return None

    cleaned = clean_text(keyword).lower()
    cleaned = re.sub(r"[^0-9a-z\u1200-\u137F\s]+", " ", cleaned)
    tokens = []
    for token in cleaned.split():
        token = token.strip()
        if (
            len(token) < 3
            or token.isdigit()
            or token in TOPIC_STOPWORDS
            or re.fullmatch(r"[a-z]*\d+[a-z0-9]*", token)
        ):
            continue
        tokens.append(token)

    if not tokens:
        return None

    label = " ".join(tokens[:3])
    return TOPIC_ALIASES.get(label, label)


def normalise_topic_keywords(keywords: List[str], limit: int = 5) -> List[str]:
    """
    Normalize and deduplicate topic keywords while preserving model ranking.
    """
    result: List[str] = []
    seen: set[str] = set()
    for keyword in keywords:
        label = normalise_topic_keyword(keyword)
        if not label or label in seen:
            continue
        seen.add(label)
        result.append(label)
        if len(result) >= limit:
            break
    return result


def extract_topic_candidates_from_text(text: str | None, limit: int = 5) -> List[str]:
    """
    Derive stable topic labels from raw comment text when model topics are absent.

    This is intentionally conservative: it prefers known product/support
    keywords, then falls back to cleaned content tokens. It never emits
    sentiment labels as topics.
    """
    if not text:
        return []

    cleaned = clean_text(text).lower()
    candidates: List[str] = []

    for raw, label in TOPIC_ALIASES.items():
        if re.search(rf"\b{re.escape(raw)}\b", cleaned):
            candidates.append(label)

    candidates.extend(cleaned.split())
    return normalise_topic_keywords(candidates, limit=limit)


class TopicClusterer:
    """
    Clusters comments into distinct topics.
    In real scenarios, BERTopic or simple TF-IDF + KMeans works well.
    TF-IDF with KMeans is very lightweight for immediate topic discovery.
    """
    
    def __init__(self, num_clusters: int = 5):
        self.num_clusters = num_clusters
        self.vectorizer = TfidfVectorizer(
            max_features=1500,
            min_df=1,
            ngram_range=(1, 2),
            stop_words=list(TOPIC_STOPWORDS),
            token_pattern=r"(?u)\b[\w\u1200-\u137F]{3,}\b",
        )
        self.model = KMeans(n_clusters=self.num_clusters, random_state=42)

    def cluster(self, texts: List[str]) -> List[int]:
        """
        Assigns each text to a topic cluster (0 to num_clusters-1).
        Returns a list of cluster IDs corresponding to the input texts.
        """
        if not texts:
            return []

        if len(texts) < self.num_clusters:
            # Not enough data to cluster effectively
            self.model = KMeans(n_clusters=len(texts), random_state=42)
            
        tfidf_matrix = self.vectorizer.fit_transform(texts)
        clusters = self.model.fit_predict(tfidf_matrix)

        return clusters.tolist()

    def extract_top_words_per_cluster(self, num_words: int = 5) -> Dict[int, List[str]]:
        """
        Extract the most representative words for each cluster.
        Returns a dictionary mapping cluster ID to top N words.
        """
        order_centroids = self.model.cluster_centers_.argsort()[:, ::-1]
        terms = self.vectorizer.get_feature_names_out()
        
        top_words = {}
        for i in range(self.model.n_clusters):
            candidates = [terms[ind] for ind in order_centroids[i, : num_words * 3]]
            top_words[i] = normalise_topic_keywords(candidates, limit=num_words)
            
        return top_words
