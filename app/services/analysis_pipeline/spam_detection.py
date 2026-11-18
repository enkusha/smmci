import re
from typing import Dict, Any

class SpamDetector:
    """
    Identifies spam in social media comments using heuristic rules
    and machine learning.
    """
    def __init__(self):
        # A list of common spam words across languages
        self.spam_keywords = ["buy now", "click here", "subscribe", 
                              "free money", "crypto", "bitcoin",
                              "አሁን ይግዙ", "እዚህ ጠቅ ያድርጉ"] # Example Amharic spam

    def detect_spam(self, text: str) -> Dict[str, Any]:
        """
        Calculates a spam score based on heuristics.
        Returns a dict with 'is_spam' bool and 'score'.
        """
        score = 0.0
        
        # 1. Check for excessive URLs
        url_count = len(re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', text))
        if url_count > 1:
            score += 0.4
            
        # 2. Check for typical spam keywords
        lower_text = text.lower()
        for word in self.spam_keywords:
            if word in lower_text:
                score += 0.3
                
        # 3. Check for excessive repetitive characters / punctuation
        if re.search(r'(.)\1{4,}', text):
            score += 0.2

        if len(text.strip()) > 500:
            score += 0.1 # Very long comments can sometimes be copypasta

        return {
            "score": round(min(score, 1.0), 2),
            "is_spam": score > 0.6
        }
