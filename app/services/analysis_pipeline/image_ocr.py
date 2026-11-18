import logging
import io
import re
from typing import Optional
from urllib.parse import urlparse

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
import requests

logger = logging.getLogger(__name__)

try:
    import easyocr
    EASYOCR_AVAILABLE = True
except ImportError:
    EASYOCR_AVAILABLE = False
    logger.warning("EasyOCR not installed. OCR will return empty results.")


class ImageOCRProcessor:
    """
    Extracts text from images using EasyOCR.
    Handles local files, URLs, PIL Images, and numpy arrays.
    Applies preprocessing (denoising, contrast enhancement) for noisy images.
    """

    LANGUAGES = ["en", "am"]  # English + Amharic (Ethiopic)

    def __init__(self, use_gpu: bool = False, languages: Optional[list] = None):
        """
        Initialize the OCR processor.

        Args:
            use_gpu: Whether to attempt GPU acceleration.
            languages: List of language codes to use. Defaults to ['en', 'am'].
        """
        self.use_gpu = use_gpu and not self._is_wsl()
        self.languages = languages or self.LANGUAGES
        self._reader: Optional["easyocr.Reader"] = None

    @staticmethod
    def _is_wsl() -> bool:
        """Detect WSL environment where GPU passthrough is typically unavailable."""
        return (
            "WSL_DISTRO_NAME" in __import__("os").environ
            or "/proc/version" in __import__("os").__dict__
            and "microsoft" in open("/proc/version").read().lower()
        )

    def _get_reader(self) -> Optional["easyocr.Reader"]:
        """Lazy-load the EasyOCR reader (model download on first call)."""
        if not EASYOCR_AVAILABLE:
            return None
        if self._reader is None:
            try:
                self._reader = easyocr.Reader(
                    self.languages,
                    gpu=self.use_gpu,
                    verbose=False,
                )
            except Exception as e:
                logger.error(f"Failed to initialize EasyOCR reader: {e}")
                return None
        return self._reader

    # ── Image Loading ──────────────────────────────────────────────────────────

    @staticmethod
    def _load_from_path(path: str) -> Optional[np.ndarray]:
        """Load an image from a local file path."""
        try:
            img = Image.open(path)
            return ImageOCRProcessor._pil_to_cv2(img)
        except Exception as e:
            logger.error(f"Failed to load image from path '{path}': {e}")
            return None

    @staticmethod
    def _load_from_url(url: str, timeout: int = 10) -> Optional[np.ndarray]:
        """Load an image from a URL."""
        try:
            parsed = urlparse(url)
            if not parsed.scheme:
                logger.error(f"Invalid URL: {url}")
                return None
            response = requests.get(url, timeout=timeout)
            response.raise_for_status()
            img = Image.open(io.BytesIO(response.content))
            return ImageOCRProcessor._pil_to_cv2(img)
        except Exception as e:
            logger.error(f"Failed to load image from URL '{url}': {e}")
            return None

    @staticmethod
    def _load_from_array(arr: np.ndarray) -> Optional[np.ndarray]:
        """Validate and return a numpy array as-is."""
        if not isinstance(arr, np.ndarray):
            logger.error("Input is not a numpy array")
            return None
        if arr.size == 0:
            logger.error("Empty numpy array received")
            return None
        return arr

    @staticmethod
    def _pil_to_cv2(pil_img: Image.Image) -> np.ndarray:
        """Convert PIL Image to OpenCV (BGR) format."""
        # Convert palette/greyscale to RGB first
        if pil_img.mode == "P":
            pil_img = pil_img.convert("RGBA")
        if pil_img.mode in ("RGBA", "LA", "P"):
            # RGBA background -> white
            background = Image.new("RGB", pil_img.size, (255, 255, 255))
            if pil_img.mode == "P":
                pil_img = pil_img.convert("RGBA")
            if pil_img.mode == "RGBA":
                background.paste(pil_img, mask=pil_img.split()[-1])
            elif pil_img.mode == "LA":
                background.paste(pil_img, mask=pil_img.split()[-1])
            else:
                background.paste(pil_img)
            pil_img = background
        elif pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")
        # PIL RGB -> OpenCV BGR
        return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    # ── Preprocessing ─────────────────────────────────────────────────────────

    @staticmethod
    def _preprocess(img: np.ndarray) -> np.ndarray:
        """
        Apply preprocessing to improve OCR accuracy on noisy images.
        Steps: convert to grayscale -> denoise -> adaptive threshold.
        """
        if img is None:
            return img

        # Convert to grayscale
        if len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            gray = img.copy()

        # Denoise
        denoised = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7)

        # Adaptive thresholding for uneven lighting
        thresh = cv2.adaptiveThreshold(
            denoised,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=11,
            C=2,
        )

        # Convert back to BGR for EasyOCR (it expects color or grayscale)
        return cv2.cvtColor(thresh, cv2.COLOR_GRAY2BGR)

    # ── Core OCR ─────────────────────────────────────────────────────────────

    def extract_text(
        self,
        source,
        preprocess: bool = True,
        detail: int = 1,
    ) -> dict:
        """
        Extract text from an image.

        Args:
            source: Image source — file path (str), URL (str), PIL.Image,
                    numpy array, or bytes.
            preprocess: Whether to apply denoising/thresholding on noisy images.
            detail: 0 = combine all text into one string.
                    1 = return per-block results with bounding boxes and confidence.

        Returns:
            dict with keys:
                - text (str): concatenated extracted text
                - confidence (float): average confidence across all blocks
                - blocks (list): per-block details (if detail=1)
                - success (bool): whether extraction succeeded
                - error (str or None): error message if failed
        """
        # ── Load image ──────────────────────────────────────────────────────
        img = None
        if isinstance(source, np.ndarray):
            img = self._load_from_array(source)
        elif isinstance(source, Image.Image):
            img = self._pil_to_cv2(source)
        elif isinstance(source, bytes):
            try:
                img = self._pil_to_cv2(Image.open(io.BytesIO(source)))
            except Exception as e:
                logger.error(f"Failed to load image from bytes: {e}")
        elif isinstance(source, str):
            if source.startswith(("http://", "https://")):
                img = self._load_from_url(source)
            else:
                img = self._load_from_path(source)
        else:
            return {
                "text": "",
                "confidence": 0.0,
                "blocks": [],
                "success": False,
                "error": f"Unsupported source type: {type(source)}",
            }

        if img is None:
            return {
                "text": "",
                "confidence": 0.0,
                "blocks": [],
                "success": False,
                "error": "Failed to load image",
            }

        # ── Preprocess ──────────────────────────────────────────────────────
        processed = self._preprocess(img) if preprocess else img

        # ── OCR ─────────────────────────────────────────────────────────────
        reader = self._get_reader()
        if not reader:
            return {
                "text": "",
                "confidence": 0.0,
                "blocks": [],
                "success": False,
                "error": "EasyOCR not available",
            }

        try:
            results = reader.readtext(processed, detail=detail, paragraph=True)
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            return {
                "text": "",
                "confidence": 0.0,
                "blocks": [],
                "success": False,
                "error": str(e),
            }

        # ── Parse results ───────────────────────────────────────────────────
        if detail == 0:
            text = " ".join(results).strip() if results else ""
            confidence = 1.0 if text else 0.0
            blocks = []
        else:
            blocks = []
            total_conf = 0.0
            for bbox, text_block, conf in results:
                blocks.append({
                    "text": text_block,
                    "confidence": float(conf),
                    "bbox": bbox,  # list of 4 corner points
                })
                total_conf += conf

            text = " ".join(b["text"] for b in blocks).strip()
            confidence = round(total_conf / len(blocks), 4) if blocks else 0.0

        # Clean up whitespace
        text = re.sub(r"\s+", " ", text).strip()

        return {
            "text": text,
            "confidence": confidence,
            "blocks": blocks,
            "success": bool(text),
            "error": None,
        }

    def extract_from_batch(self, sources: list, **kwargs) -> list:
        """Process multiple images in sequence."""
        return [self.extract_text(src, **kwargs) for src in sources]
