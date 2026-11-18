import io
import logging
from typing import Optional
from urllib.parse import urlparse

import cv2
import numpy as np
import requests
import torch
import torch.nn as nn
from PIL import Image
from sklearn.cluster import KMeans
from torchvision import models, transforms
from torchvision.models import ResNet50_Weights
from torchvision.ops import FeaturePyramidNetwork, MultiScaleRoIAlign

logger = logging.getLogger(__name__)

try:
    from torchvision.models.detection import fasterrcnn_resnet50_fpn_v2, FasterRCNN_ResNet50_FPN_V2_Weights
    from torchvision.models.detection.faster_rcnn import FastRCNNPredictor
    FASTERCNN_AVAILABLE = True
except ImportError:
    FASTERCNN_AVAILABLE = False
    logger.warning("Faster R-CNN not available. Object detection disabled.")

try:
    import ultralytics
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False


class ImageFeatureExtractor:
    """
    Extracts visual features from images using pretrained deep learning models.

    Capabilities:
        - Feature vectors (ResNet50 2048-dim embeddings)
        - Object detection (Faster R-CNN or YOLOv8 when available)
        - Dominant color analysis (KMeans on color pixels)
        - Basic image metadata

    Supports: local file paths, HTTP/HTTPS URLs, PIL Images, numpy arrays, bytes.
    """

    # ImageNet-1K class labels (subset for Faster R-CNN top predictions)
    IMAGENET_LABELS = None  # Loaded lazily

    def __init__(
        self,
        device: Optional[str] = None,
        use_yolo: bool = True,
        detection_threshold: float = 0.5,
    ):
        """
        Args:
            device: 'cuda', 'cpu', or None (auto-detect).
            use_yolo: Prefer YOLOv8 for object detection if installed.
            detection_threshold: Minimum confidence for detected objects.
        """
        self.device = self._resolve_device(device)
        self.use_yolo = use_yolo and YOLO_AVAILABLE
        self.detection_threshold = detection_threshold

        self._resnet: Optional[nn.Module] = None
        self._object_detector: Optional[nn.Module] = None
        self._yolo_model = None

        # Standard ImageNet preprocessing
        self._transform = transforms.Compose([
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                 std=[0.229, 0.224, 0.225]),
        ])

    # ── Device Resolution ─────────────────────────────────────────────────────

    @staticmethod
    def _resolve_device(device: Optional[str] = None) -> torch.device:
        if device:
            return torch.device(device)
        if torch.cuda.is_available():
            return torch.device("cuda")
        return torch.device("cpu")

    # ── Model Loading ─────────────────────────────────────────────────────────

    def _load_resnet(self) -> nn.Module:
        """Load ResNet50 as a feature extractor (remove final FC layer)."""
        if self._resnet is not None:
            return self._resnet

        try:
            model = models.resnet50(weights=ResNet50_Weights.IMAGENET1K_V2)
            # Remove the final classification layer → 2048-dim output
            self._resnet = nn.Sequential(*list(model.children())[:-1])
            self._resnet.eval()
            self._resnet.to(self.device)
            logger.info(f"ResNet50 loaded on {self.device}")
        except Exception as e:
            logger.error(f"Failed to load ResNet50: {e}")
            raise

        return self._resnet

    def _load_object_detector(self) -> nn.Module:
        """Load Faster R-CNN for object detection."""
        if self._object_detector is not None:
            return self._object_detector

        if not FASTERCNN_AVAILABLE:
            raise RuntimeError("Faster R-CNN is not available on this system.")

        try:
            model = fasterrcnn_resnet50_fpn_v2(weights=FasterRCNN_ResNet50_FPN_V2_Weights.IMAGENET1K_V2)
            # Replace box predictor for 91-class COCO detection
            in_channels = model.roi_heads.box_predictor.cls_score.in_features
            model.roi_heads.box_predictor = FastRCNNPredictor(in_channels, 91)
            model.eval()
            model.to(self.device)
            logger.info(f"Faster R-CNN loaded on {self.device}")
        except Exception as e:
            logger.error(f"Failed to load Faster R-CNN: {e}")
            raise

        self._object_detector = model
        return model

    def _load_yolo(self):
        """Lazy-load YOLOv8."""
        if self._yolo_model is not None:
            return self._yolo_model
        if not YOLO_AVAILABLE:
            raise RuntimeError("YOLO is not available. Install ultralytics: pip install ultralytics")
        from ultralytics import YOLO
        # Using nano variant for speed; swap to 'yolov8m.pt' or 'yolov8l.pt' for higher accuracy
        self._yolo_model = YOLO("yolov8n.pt")
        self._yolo_model.to(self.device)
        logger.info("YOLOv8n loaded")
        return self._yolo_model

    # ── Image Loading ─────────────────────────────────────────────────────────

    @staticmethod
    def _load_pil_from_source(source) -> Optional[Image.Image]:
        """Load a PIL Image from various sources."""
        if isinstance(source, Image.Image):
            return source.convert("RGB")
        if isinstance(source, np.ndarray):
            return Image.fromarray(cv2.cvtColor(source, cv2.COLOR_BGR2RGB)).convert("RGB")
        if isinstance(source, bytes):
            return Image.open(io.BytesIO(source)).convert("RGB")
        if isinstance(source, str):
            if source.startswith(("http://", "https://")):
                try:
                    resp = requests.get(source, timeout=10)
                    resp.raise_for_status()
                    return Image.open(io.BytesIO(resp.content)).convert("RGB")
                except Exception as e:
                    logger.error(f"Failed to load image from URL: {e}")
                    return None
            else:
                try:
                    return Image.open(source).convert("RGB")
                except Exception as e:
                    logger.error(f"Failed to load image from path: {e}")
                    return None
        logger.warning(f"Unsupported image source type: {type(source)}")
        return None

    @staticmethod
    def _load_cv2_from_source(source) -> Optional[np.ndarray]:
        """Load an image as OpenCV BGR numpy array."""
        pil_img = ImageFeatureExtractor._load_pil_from_source(source)
        if pil_img is None:
            return None
        return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    # ── Feature Extraction ───────────────────────────────────────────────────

    def extract_features(self, source) -> dict:
        """
        Extract all visual features from an image.

        Args:
            source: Image path (str), URL (str), PIL.Image, numpy array, or bytes.

        Returns:
            dict with keys:
                - features (np.ndarray): 2048-dim ResNet50 embedding vector
                - objects (list): detected objects with labels and scores
                - metadata (dict): size, format, mode, aspect_ratio
                - dominant_colors (list): top-5 hex color codes
                - success (bool)
                - error (str or None)
        """
        pil_img = self._load_pil_from_source(source)
        if pil_img is None:
            return self._empty_result("Failed to load image")

        try:
            metadata = self._get_metadata(pil_img)
            features = self._extract_resnet_features(pil_img)
            objects = self._detect_objects(source)
            colors = self._analyze_colors(pil_img)

            return {
                "features": features,
                "objects": objects,
                "metadata": metadata,
                "dominant_colors": colors,
                "success": True,
                "error": None,
            }
        except Exception as e:
            logger.error(f"Feature extraction failed: {e}")
            return self._empty_result(str(e))

    def _extract_resnet_features(self, pil_img: Image.Image) -> np.ndarray:
        """Extract 2048-dim feature vector via ResNet50 average pooling."""
        model = self._load_resnet()
        tensor = self._transform(pil_img).unsqueeze(0).to(self.device)
        with torch.no_grad():
            embedding = model(tensor)          # Shape: (1, 2048, 1, 1)
            embedding = embedding.squeeze()    # Shape: (2048,)
        return embedding.cpu().numpy()

    # ── Object Detection ─────────────────────────────────────────────────────

    def _detect_objects(self, source) -> list:
        """
        Detect objects using Faster R-CNN or YOLOv8.

        Returns:
            List of dicts: [{"label": str, "score": float, "bbox": [x1,y1,x2,y2]}, ...]
        """
        if self.use_yolo:
            try:
                return self._detect_yolo(source)
            except Exception as e:
                logger.warning(f"YOLO detection failed, falling back to Faster R-CNN: {e}")

        if FASTERCNN_AVAILABLE:
            try:
                return self._detect_fasterrcnn(source)
            except Exception as e:
                logger.warning(f"Faster R-CNN detection failed: {e}")

        return []

    def _detect_fasterrcnn(self, source) -> list:
        """Use Faster R-CNN for COCO object detection."""
        model = self._load_object_detector()
        cv2_img = self._load_cv2_from_source(source)
        if cv2_img is None:
            return []

        # Convert BGR → RGB and to tensor
        rgb_img = cv2.cvtColor(cv2_img, cv2.COLOR_BGR2RGB)
        tensor = torch.from_numpy(rgb_img).permute(2, 0, 1).float() / 255.0
        tensor = tensor.to(self.device)

        # Normalize with ImageNet stats
        normalize = transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
        tensor = normalize(tensor)

        with torch.no_grad():
            predictions = model([tensor])

        results = []
        pred = predictions[0]
        boxes = pred["boxes"].cpu()
        labels = pred["labels"].cpu()
        scores = pred["scores"].cpu()

        COCO_LABELS = self._get_coco_labels()
        for i in range(len(boxes)):
            if scores[i].item() < self.detection_threshold:
                continue
            label_id = labels[i].item()
            results.append({
                "label": COCO_LABELS.get(label_id, f"class_{label_id}"),
                "score": round(scores[i].item(), 4),
                "bbox": boxes[i].tolist(),
            })

        return results

    def _detect_yolo(self, source) -> list:
        """Use YOLOv8 for object detection."""
        model = self._load_yolo()
        cv2_img = self._load_cv2_from_source(source)
        if cv2_img is None:
            return []

        rgb_img = cv2.cvtColor(cv2_img, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb_img)

        with torch.no_grad():
            results = model(pil_img, verbose=False)

        detected = []
        for r in results:
            boxes = r.boxes
            for box in boxes:
                score = float(box.conf[0])
                if score < self.detection_threshold:
                    continue
                cls_id = int(box.cls[0])
                label = r.names[cls_id]
                bbox = box.xyxy[0].cpu().tolist()
                detected.append({
                    "label": label,
                    "score": round(score, 4),
                    "bbox": bbox,
                })
        return detected

    @staticmethod
    def _get_coco_labels() -> dict:
        """COCO 91-class label map."""
        return {
            1: "person", 2: "bicycle", 3: "car", 4: "motorcycle", 5: "airplane",
            6: "bus", 7: "train", 8: "truck", 9: "boat", 10: "traffic light",
            11: "fire hydrant", 13: "stop sign", 14: "parking meter", 15: "bench",
            16: "bird", 17: "cat", 18: "dog", 19: "horse", 20: "sheep", 21: "cow",
            22: "elephant", 23: "bear", 24: "zebra", 25: "giraffe", 27: "backpack",
            28: "umbrella", 31: "handbag", 32: "tie", 33: "suitcase", 34: "frisbee",
            35: "skis", 36: "snowboard", 37: "sports ball", 38: "kite", 39: "baseball bat",
            40: "baseball glove", 41: "skateboard", 42: "surfboard", 43: "tennis racket",
            44: "bottle", 46: "wine glass", 47: "cup", 48: "fork", 49: "knife",
            50: "spoon", 51: "bowl", 52: "banana", 53: "apple", 54: "sandwich",
            55: "orange", 56: "broccoli", 57: "carrot", 58: "hot dog", 59: "pizza",
            60: "donut", 61: "cake", 62: "chair", 63: "couch", 64: "potted plant",
            65: "bed", 67: "dining table", 70: "toilet", 72: "tv", 73: "laptop",
            74: "mouse", 75: "remote", 76: "keyboard", 77: "cell phone", 78: "microwave",
            79: "oven", 80: "toaster", 81: "sink", 82: "refrigerator", 84: "book",
            85: "clock", 86: "vase", 87: "scissors", 88: "teddy bear", 89: "hair drier",
            90: "toothbrush",
        }

    # ── Color Analysis ───────────────────────────────────────────────────────

    @staticmethod
    def _analyze_colors(pil_img: Image.Image, n_colors: int = 5) -> list:
        """
        Extract dominant colors via KMeans on a sample of pixels.
        Returns a list of hex color codes.
        """
        try:
            img_small = pil_img.resize((100, 100))
            pixels = np.array(img_small).reshape(-1, 3)

            # Filter out near-white and near-black pixels for better palette
            mask = (
                (pixels[:, 0] > 20) & (pixels[:, 0] < 235) &
                (pixels[:, 1] > 20) & (pixels[:, 1] < 235) &
                (pixels[:, 2] > 20) & (pixels[:, 2] < 235)
            )
            filtered = pixels[mask] if mask.sum() > n_colors else pixels

            kmeans = KMeans(n_clusters=min(n_colors, len(filtered)), random_state=42, n_init=10)
            kmeans.fit(filtered)

            # Sort by cluster size (most prominent first)
            counts = np.bincount(kmeans.labels_, minlength=kmeans.n_clusters_)
            sorted_idx = np.argsort(counts)[::-1]

            hex_colors = []
            for idx in sorted_idx:
                rgb = kmeans.cluster_centers_[idx].astype(int)
                hex_colors.append(f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}")
            return hex_colors
        except Exception as e:
            logger.warning(f"Color analysis failed: {e}")
            return []

    # ── Metadata ─────────────────────────────────────────────────────────────

    @staticmethod
    def _get_metadata(pil_img: Image.Image) -> dict:
        """Extract basic image metadata."""
        width, height = pil_img.size
        return {
            "width": width,
            "height": height,
            "aspect_ratio": round(width / height, 3) if height > 0 else 0,
            "format": pil_img.format or "unknown",
            "mode": pil_img.mode,
        }

    # ── Utilities ─────────────────────────────────────────────────────────────

    @staticmethod
    def _empty_result(error: str) -> dict:
        return {
            "features": np.zeros(2048),
            "objects": [],
            "metadata": {},
            "dominant_colors": [],
            "success": False,
            "error": error,
        }

    def extract_batch(self, sources: list) -> list:
        """Process multiple images in sequence."""
        return [self.extract_features(src) for src in sources]
