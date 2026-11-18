from transformers import pipeline
from typing import List, Dict, Any

class CommentSummarizer:
    """
    Generates concise summaries of comment streams to highlight key points
    and dominant themes, per the SRS Section 3.2.6 (Content Summarization).
    """
    def __init__(self):
        # Uses a multilingual T5 model or a standard BART model for summarization.
        # For production with Amharic, fine-tuned mT5 is ideal.
        try:
            self.summarizer = pipeline("summarization", model="facebook/bart-large-cnn")
        except Exception as e:
            print(f"Failed to load summarizer model. Error: {e}")
            self.summarizer = None

    def summarize_cluster(self, comments: List[str], max_length: int = 130, min_length: int = 30) -> str:
        """
        Summarizes a list of comments belonging to a specific cluster.
        """
        if not comments:
            return "No comments to summarize."
            
        combined_text = " ".join(comments)
        
        # Truncate to avoid exceeding model's max token limit (usually 1024)
        combined_text = combined_text[:3000]
        
        if len(combined_text) < 50:
            return combined_text
            
        if self.summarizer:
            try:
                summary = self.summarizer(combined_text, max_length=max_length, min_length=min_length, do_sample=False)
                return summary[0]['summary_text']
            except Exception as e:
                return "Summary generation failed due to model limits."
        
        return "Model not initialized."
