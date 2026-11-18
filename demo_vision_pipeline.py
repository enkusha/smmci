#!/usr/bin/env python3
"""
demo_vision_pipeline.py
~~~~~~~~~~~~~~~~~~~~~~~

Demonstrates the Image Processing & Multimodal Integration module.

Usage:
    # Install dependencies first:
    #   pip install -r requirements.txt
    #
    # Run demo:
    #   python demo_vision_pipeline.py
    #
    # Run with a real image:
    #   python demo_vision_pipeline.py --image https://example.com/photo.jpg
    #   python demo_vision_pipeline.py --image ./photo.jpg --caption "My holiday trip"

Flags:
    --image   Path or URL to an image (optional — generates a synthetic test image)
    --caption Caption text to associate with the image (optional)
    --batch   Enable batch processing demo with multiple images
"""

import argparse
import logging
import sys
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("demo")

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))


# ════════════════════════════════════════════════════════════════════════════
# Synthetic Test Images — generate PIL images for demo when no real image given
# ════════════════════════════════════════════════════════════════════════════

def create_test_image_text() -> Image.Image:
    """Create a synthetic image with English + Amharic text for OCR demo."""
    W, H = 800, 200
    img = Image.new("RGB", (W, H), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Draw some text lines
    lines = [
        "Welcome to BrandIntel Analytics!",
        "This image contains Amharic text: ሰላም ልዑል ሆይ እንዴት ነህ?",
        "Contact us: info@brandintel.example.com",
    ]

    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
        amharic_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    except Exception:
        font = ImageFont.load_default()
        amharic_font = font

    y = 20
    for line in lines:
        if "ሰላም" in line:
            draw.text((20, y), line, fill=(20, 60, 140), font=amharic_font)
        else:
            draw.text((20, y), line, fill=(20, 60, 140), font=font)
        y += 45

    # Add a fake URL to test URL-stripping in OCR
    draw.text((20, y), "Visit https://brandintel.example.com today!", fill=(0, 100, 0), font=font)

    # Add a rectangle border
    draw.rectangle([0, 0, W - 1, H - 1], outline=(100, 100, 100), width=2)
    return img


def create_test_image_scene() -> Image.Image:
    """Create a synthetic scene image (car, person silhouette) for object detection demo."""
    W, H = 640, 480
    img = Image.new("RGB", (W, H), color=(135, 206, 235))  # Sky blue
    draw = ImageDraw.Draw(img)

    # Ground
    draw.rectangle([0, 350, W, H], fill=(76, 175, 80))

    # Road
    draw.rectangle([200, 350, 440, H], fill=(80, 80, 80))

    # Car body (rectangle)
    draw.rectangle([100, 380, 300, 430], fill=(220, 20, 60), outline=(0, 0, 0))
    draw.rectangle([110, 360, 290, 385], fill=(220, 20, 60), outline=(0, 0, 0))
    # Wheels
    draw.ellipse([110, 420, 150, 460], fill=(30, 30, 30))
    draw.ellipse([250, 420, 290, 460], fill=(30, 30, 30))

    # Person silhouette (simple)
    # Head
    draw.ellipse([460, 290, 500, 330], fill=(50, 50, 50))
    # Body
    draw.rectangle([462, 330, 498, 400], fill=(50, 50, 50))
    # Legs
    draw.rectangle([462, 400, 475, 448], fill=(50, 50, 50))
    draw.rectangle([485, 400, 498, 448], fill=(50, 50, 50))

    # Tree
    draw.rectangle([580, 380, 600, 448], fill=(101, 67, 33))
    draw.ellipse([550, 290, 630, 390], fill=(34, 139, 34))

    return img


# ════════════════════════════════════════════════════════════════════════════
# Demo Print Helpers
# ════════════════════════════════════════════════════════════════════════════

def divider(title: str = ""):
    width = 80
    if title:
        print(f"\n{'═' * width}")
        print(f"  {title}")
        print(f"{'═' * width}")
    else:
        print(f"{'─' * width}")


def print_result(label: str, data: dict, indent: int = 2):
    prefix = " " * indent
    print(f"{prefix}{label}:")
    for key, value in data.items():
        if isinstance(value, (list, dict)):
            print(f"{prefix}  {key}:")
            if isinstance(value, list) and value and isinstance(value[0], dict):
                for item in value[:5]:  # cap at 5 items
                    print(f"{prefix}    - {item}")
            elif isinstance(value, dict):
                for k, v in list(value.items())[:8]:
                    print(f"{prefix}    {k}: {v}")
            else:
                for item in value[:8]:
                    print(f"{prefix}    - {item}")
        elif isinstance(value, np.ndarray):
            print(f"{prefix}  {key}: ndarray(shape={value.shape}, dtype={value.dtype})")
        elif isinstance(value, float):
            print(f"{prefix}  {key}: {value:.4f}")
        else:
            print(f"{prefix}  {key}: {value}")


# ════════════════════════════════════════════════════════════════════════════
# Demo 1: OCR Module Standalone
# ════════════════════════════════════════════════════════════════════════════

def demo_ocr_only(pipeline, img: Image.Image):
    divider("DEMO 1 — Image OCR (Standalone)")
    print("Input:  Synthetic image with English + Amharic text + URL")
    print("Model:  EasyOCR (English + Amharic)")
    print("Preprocessing: grayscale → denoise (NL Means) → adaptive threshold")
    print()

    result = pipeline.ocr.extract_text(img, preprocess=True, detail=1)

    print_result("OCR Result", result)
    return result


# ════════════════════════════════════════════════════════════════════════════
# Demo 2: Feature Extraction Standalone
# ════════════════════════════════════════════════════════════════════════════

def demo_feature_extraction_only(pipeline, img: Image.Image):
    divider("DEMO 2 — Image Feature Extraction (Standalone)")
    print("Input:  Synthetic scene image (car, person, tree)")
    print("Models: ResNet50 (2048-dim embeddings) + Faster R-CNN (object detection)")
    print("        + KMeans color analysis")
    print()

    result = pipeline.feature_extractor.extract_features(img)

    print_result("Feature Extraction Result", result)

    if result.get("objects"):
        print("\n  Detected Objects:")
        for obj in result["objects"]:
            print(f"    • {obj['label']} (confidence: {obj['score']:.2%})")

    if result.get("dominant_colors"):
        print(f"\n  Dominant Colors: {', '.join(result['dominant_colors'])}")
    return result


# ════════════════════════════════════════════════════════════════════════════
# Demo 3: Multimodal Fusion Standalone
# ════════════════════════════════════════════════════════════════════════════

def demo_fusion_only(pipeline, ocr_img: Image.Image, scene_img: Image.Image):
    divider("DEMO 3 — Multimodal Fusion (Standalone)")

    print("Scenario A: OCR + caption (semantic alignment)")
    print("-" * 40)
    ocr_result = pipeline.ocr.extract_text(ocr_img, preprocess=True)
    feat_result = pipeline.feature_extractor.extract_features(scene_img)

    fusion_result = pipeline.fusion.fuse(
        ocr_result=ocr_result,
        image_features=feat_result,
        caption="A beautiful landscape with a red car and a person walking",
    )
    print_result("Fusion Result (A)", fusion_result)

    print()
    print("Scenario B: OCR only (no caption)")
    print("-" * 40)
    fusion_b = pipeline.fusion.fuse(
        ocr_result=ocr_result,
        image_features=feat_result,
        caption=None,
    )
    print_result("Fusion Result (B)", fusion_b)

    print()
    print("Scenario C: Caption only (OCR failed — graceful fallback)")
    print("-" * 40)
    bad_ocr = {"text": "", "confidence": 0.0, "success": False}
    fusion_c = pipeline.fusion.fuse(
        ocr_result=bad_ocr,
        image_features=feat_result,
        caption="A photo shared by a user",
    )
    print_result("Fusion Result (C)", fusion_c)
    return fusion_result


# ════════════════════════════════════════════════════════════════════════════
# Demo 4: Full Vision Pipeline (Image + Caption)
# ════════════════════════════════════════════════════════════════════════════

def demo_vision_pipeline(pipeline, img: Image.Image):
    divider("DEMO 4 — Full Vision Pipeline (VisionPipeline orchestrator)")
    print("Process: OCR → Feature Extraction → Multimodal Fusion → NLP Enrichment")
    print()

    result = pipeline.process_image(
        img,
        caption="BrandIntel dashboard analytics screenshot with graphs",
    )

    print("── OCR ──────────────────────────────────────────────")
    print_result("OCR", result["ocr"])

    print("\n── Image Features ───────────────────────────────────")
    feat = result["image_features"]
    print(f"  Metadata:       {feat.get('metadata', {})}")
    print(f"  Objects:        {[o['label'] for o in feat.get('objects', [])]}")
    print(f"  Colors:         {feat.get('dominant_colors', [])}")
    print(f"  Feature vector: {feat.get('features', np.array([])).shape if isinstance(feat.get('features'), np.ndarray) else 'N/A'}")

    print("\n── Multimodal Fusion ────────────────────────────────")
    vis = result["vision"]
    print_result("Fusion", vis)

    print("\n── NLP Text Insights (from fused text) ─────────────")
    txt = result["text_insights"]
    print(f"  Language:       {txt.get('language', 'N/A')}")
    print(f"  Sentiment:       {txt.get('sentiment', {})}")
    print(f"  Spam detected:   {txt.get('is_spam', 'N/A')}")
    return result


# ════════════════════════════════════════════════════════════════════════════
# Demo 5: Comment with Image (YouTube scenario)
# ════════════════════════════════════════════════════════════════════════════

def demo_comment_with_image(pipeline, ocr_img: Image.Image, scene_img: Image.Image):
    divider("DEMO 5 — YouTube Comment with Image")
    print("Scenario: A YouTube comment that has text AND an attached image")
    print("Strategy: Run NlpPipeline on text + VisionPipeline on image")
    print("          → Merge both sentiment signals into a unified score")
    print()

    comment_text = "Wow this is amazing content! Love the analysis and charts."
    result = pipeline.process_comment_with_image(
        comment_text=comment_text,
        image_source=scene_img,
    )

    print("Comment text:", textwrap.fill(comment_text, width=70))
    print()

    print("── Text NLP Insights ────────────────────────────────")
    txt = result["text_insights"]
    if txt:
        print(f"  Language:       {txt.get('language', 'N/A')}")
        print(f"  Sentiment:       {txt.get('sentiment', {})}")
    else:
        print("  (NLP unavailable)")

    print("\n── Vision Insights ──────────────────────────────────")
    vis = result["vision_result"]
    if vis.get("vision"):
        print(f"  Objects:  {[o['label'] for o in vis['vision'].get('image_objects', [])]}")
        print(f"  Sentiment: {vis['vision'].get('sentiment', {})}")
    else:
        print("  (Vision unavailable)")

    print("\n── Combined Sentiment (confidence-weighted merge) ─")
    combined = result["combined_sentiment"]
    print(f"  Label:         {combined.get('label', 'N/A')}")
    print(f"  Confidence:    {combined.get('confidence', 0.0):.4f}")
    if combined.get("text_sentiment"):
        print(f"  Text source:   {combined['text_sentiment']}")
    if combined.get("image_sentiment"):
        print(f"  Image source:  {combined['image_sentiment']}")


# ════════════════════════════════════════════════════════════════════════════
# Demo 6: Batch Processing
# ════════════════════════════════════════════════════════════════════════════

def demo_batch(pipeline, images: list):
    divider("DEMO 6 — Batch Processing")
    print(f"Processing {len(images)} images in batch mode...")
    print()

    results = pipeline.process_batch(images, show_progress=True)

    print()
    print(f"{'Index':<8} {'Success':<10} {'Objects':<30} {'Colors':<20} {'Text Source'}")
    print("-" * 90)
    for i, r in enumerate(results):
        success = "✓" if r["success"] else "✗"
        feat = r.get("image_features", {})
        objects = ", ".join(o["label"] for o in feat.get("objects", [])[:3]) or "none"
        colors = ", ".join(feat.get("dominant_colors", [])[:2]) or "none"
        text_src = r.get("vision", {}).get("text_source", "none")
        print(f"{i:<8} {success:<10} {objects:<30} {colors:<20} {text_src}")


# ════════════════════════════════════════════════════════════════════════════
# Entry Point
# ════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="Vision Pipeline Demo")
    parser.add_argument("--image", type=str, default=None, help="Path or URL to an image")
    parser.add_argument("--caption", type=str, default=None, help="Caption text")
    parser.add_argument("--batch", action="store_true", help="Run batch demo")
    args = parser.parse_args()

    print()
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║   Multimodal Social Media Monitoring — Vision Pipeline Demo   ║")
    print("╚══════════════════════════════════════════════════════════════╝")

    # ── Load VisionPipeline ─────────────────────────────────────────────────
    try:
        from app.services.analysis_pipeline.vision_pipeline import VisionPipeline, VisionConfig

        config = VisionConfig(
            ocr_languages=["en", "am"],
            ocr_use_gpu=False,
            feat_use_yolo=False,        # Use Faster R-CNN (YOLO needs separate install)
            feat_detection_threshold=0.5,
            fusion_semantic_threshold=0.3,
            use_nlp_for_text=True,
        )
        pipeline = VisionPipeline(config=config)
        print(f"[VisionPipeline loaded successfully]")
        print(f"  OCR languages : {config.ocr_languages}")
        print(f"  GPU for OCR   : {config.ocr_use_gpu}")
        print(f"  YOLO enabled  : {config.feat_use_yolo}")
        print(f"  NLP for text  : {config.use_nlp_for_text}")
    except ImportError as e:
        print(f"[ERROR] Could not import VisionPipeline: {e}")
        print("Make sure all dependencies are installed: pip install -r requirements.txt")
        sys.exit(1)

    divider()
    print("Generating synthetic test images...")
    ocr_test_img = create_test_image_text()
    scene_test_img = create_test_image_scene()
    print("  ✓ OCR test image created")
    print("  ✓ Scene test image created")

    if args.batch:
        demo_batch(pipeline, [ocr_test_img, scene_test_img, ocr_test_img])
        return

    # Run all demos
    try:
        demo_ocr_only(pipeline, ocr_test_img)
    except Exception as e:
        print(f"[OCR Demo Error] {e}")

    try:
        demo_feature_extraction_only(pipeline, scene_test_img)
    except Exception as e:
        print(f"[Feature Demo Error] {e}")

    try:
        demo_fusion_only(pipeline, ocr_test_img, scene_test_img)
    except Exception as e:
        print(f"[Fusion Demo Error] {e}")

    try:
        demo_vision_pipeline(pipeline, scene_test_img)
    except Exception as e:
        print(f"[VisionPipeline Demo Error] {e}")

    try:
        demo_comment_with_image(pipeline, ocr_test_img, scene_test_img)
    except Exception as e:
        print(f"[Comment+Image Demo Error] {e}")

    divider()
    print("DONE. All demos completed.")
    print()
    print("To run with your own images:")
    print("  python demo_vision_pipeline.py --image ./my_photo.jpg --caption 'My caption'")
    print("  python demo_vision_pipeline.py --image https://example.com/photo.jpg")
    print()


if __name__ == "__main__":
    main()
