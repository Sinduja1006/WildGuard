from functools import lru_cache
import numpy as np
import timm, torch
from PIL import ImageFilter
from torchvision import transforms as T
from ultralytics import YOLO

@lru_cache
def detector():
    return YOLO("yolov8n.pt")

@lru_cache
def embedder():
    return timm.create_model("hf-hub:BVRA/MegaDescriptor-T-224", pretrained=True, num_classes=0).eval()

prep = T.Compose([T.Resize((224, 224)), T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])

def detect(img):
    boxes = detector()(img, conf=0.25, classes=list(range(14, 24)), device="cpu", verbose=False)[0].boxes
    found = [([int(n) for n in b.xyxy[0].tolist()], float(b.conf[0])) for b in boxes]
    return found or [([0, 0, *img.size], None)]

def is_poor(crop):
    edges = crop.convert("L").resize((224, 224)).filter(ImageFilter.FIND_EDGES)
    return min(crop.size) < 100 or np.asarray(edges)[2:-2, 2:-2].var() < 100

@torch.no_grad()
def embed(crop):
    return torch.nn.functional.normalize(embedder()(prep(crop)[None])[0], dim=0).numpy().astype(np.float32)
