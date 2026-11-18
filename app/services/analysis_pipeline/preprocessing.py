import re
import emoji
from bs4 import BeautifulSoup

def clean_text(text: str) -> str:
    """
    Cleans raw social media comments by removing URLs, HTML tags, 
    excessive whitespace, and normalizing emojis.
    """
    if not text:
        return ""
    
    import warnings
    from bs4 import MarkupResemblesLocatorWarning
    warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

    # Remove HTML tags
    text = BeautifulSoup(text, "html.parser").get_text()
    
    # Remove URLs
    text = re.sub(r'http[s]?://\S+', '', text)
    
    # Remove mentions/handles (e.g., @username)
    text = re.sub(r'@\w+', '', text)

    # Normalize emojis to text representation (optional, based on requirement)
    # Using emoji.demojize can be helpful, or just strip them.
    # text = emoji.demojize(text)
    
    # Normalize whitespaces
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def preprocess_for_analysis(text: str) -> str:
    """
    Standardizes text for NLP models (lowercase, remove special characters 
    that aren't amharic/english letters or basic punctuation).
    """
    text = clean_text(text)
    
    # Keep English letters, numbers, basic punctuation, 
    # and Amharic Fidel (Unicode range 1200-137F)
    text = re.sub(r'[^\w\s.,!?\u1200-\u137F]', '', text)
    
    # Lowercase (mostly for English, Amharic doesn't have case)
    text = text.lower()
    
    return text
