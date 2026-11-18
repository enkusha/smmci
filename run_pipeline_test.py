from app.services.analysis_pipeline.text_processing_pipeline import TextProcessingPipeline
import time

def test_pipeline():
    print("Initializing Text Processing Pipeline (This might download models if not cached)...")
    start_time = time.time()
    
    try:
        pipeline = TextProcessingPipeline()
    except Exception as e:
        print(f"Error initializing pipeline. Missing dependencies? {e}")
        return

    print(f"Pipeline initialized in {time.time() - start_time:.2f} seconds.\n")

    test_comments = [
        "This product is absolutely amazing! I love using it every day. ❤️",
        "ይህ በጣም ጥሩ ምርት ነው እና እኔ በእውነት እወደዋለሁ።", # "This is a very good product and I really like it." (Amharic)
        "Terrible experience. The app crashed 5 times in an hour. Fix this trash.",
        "Buy Bitcoin now! FREE MONEY click here http://spam-link.local/crypto",
        "እዚህ ጠቅ ያድርጉ እና ነፃ ገንዘብ ያግኙ http://fake.spam", # Spam in Amharic
        "Is there an update scheduled for the next week?",
        "ምርት መቼ ነው የሚለቀቀው?", # "When will the product be released?" (Amharic)
    ]

    print("Running batch processing and topic clustering with aspects...")
    aspects = ["UI", "Pricing", "Customer Support", "Performance"]
    results = pipeline.process_and_cluster_batch(test_comments, aspects=aspects)

    for i, res in enumerate(results):
        print(f"--- Comment {i+1} ---")
        print(f"Original: {res['original_text']}")
        print(f"Cleaned:  {res['clean_text']}")
        print(f"Language: {res['language']} (Confidence: {res['language_confidence']:.2f})")
        print(f"Is Spam:  {res['is_spam']} (Score: {res['spam_score']})")
        print(f"Overall Sentiment:{res['sentiment']}")
        if res.get('aspects'):
            print("Aspects:")
            for aspect, score in res['aspects'].items():
                print(f"  - {aspect}: {score:.4f}")
        print(f"Topic:    Cluster {res.get('topic_id')} | Keywords: {res.get('topic_keywords')}\n")

if __name__ == "__main__":
    test_pipeline()
