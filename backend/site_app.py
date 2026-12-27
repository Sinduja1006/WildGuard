import io
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import cv2, numpy as np, torch
from fastapi import File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Mapped, Session, mapped_column
from torchvision.models import MobileNet_V3_Large_Weights as W, mobilenet_v3_large
from main import DATA, Base, Sighting, app, engine

class Observation(Base):
    __tablename__ = "observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    sighting_id: Mapped[int]
    category: Mapped[str]
    note: Mapped[str]
    x: Mapped[float]
    y: Mapped[float]
    status: Mapped[str]
    created: Mapped[str]

Base.metadata.create_all(engine)

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "index.html")

@lru_cache
def classifier():
    return mobilenet_v3_large(weights=W.DEFAULT).eval()

@app.post("/api/species")
def species(file: UploadFile = File(...)):
    try:
        img = Image.open(io.BytesIO(file.file.read(15_000_000))).convert("RGB")
    except Exception:
        raise HTTPException(400, "Not a readable image.")
    with torch.no_grad():
        p = classifier()(W.DEFAULT.transforms()(img)[None])[0].softmax(0)
    top = p.topk(3)
    return [dict(name=W.DEFAULT.meta["categories"][i].lower(), score=round(v, 2))
            for v, i in zip(top.values.tolist(), top.indices.tolist())]

def gray(sid):
    with Session(engine) as db:
        s = db.get(Sighting, sid)
    if not s:
        raise HTTPException(404, "Sighting not found.")
    return cv2.imread(str(DATA / s.crop))

def differences(a, b):
    """Align photo b onto a. Returns photo a, a mask of differing pixels and their share."""
    first, second = gray(a), gray(b)
    g1, g2 = (cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) for i in (first, second))
    sift = cv2.SIFT_create()
    k1, d1 = sift.detectAndCompute(g1, None)
    k2, d2 = sift.detectAndCompute(g2, None)
    good = []
    if d1 is not None and d2 is not None and len(d1) > 1:
        good = [m for m, n in cv2.BFMatcher().knnMatch(d2, d1, k=2) if m.distance < .75 * n.distance]
    fail = HTTPException(422, "Inconclusive: the two photos could not be aligned (different pose, side or quality).")
    if len(good) < 15:
        raise fail
    H, mask = cv2.findHomography(np.float32([k2[m.queryIdx].pt for m in good]),
                                 np.float32([k1[m.trainIdx].pt for m in good]), cv2.RANSAC, 6)
    if H is None or mask.sum() < 15:
        raise fail
    size = (g1.shape[1], g1.shape[0])
    moved = cv2.warpPerspective(g2, H, size)
    valid = cv2.warpPerspective(np.full(g2.shape, 255, np.uint8), H, size)
    eq = cv2.createCLAHE(2, (8, 8))
    diff = cv2.absdiff(cv2.GaussianBlur(eq.apply(g1), (15, 15), 0), cv2.GaussianBlur(eq.apply(moved), (15, 15), 0))
    changed = (diff > 45) & (valid == 255)
    return first, changed, float(changed.sum()) / max(int((valid == 255).sum()), 1)

@app.get("/api/compare")
def compare(a: int, b: int):
    """Tint the areas that differ. A visual aid, not injury detection."""
    first, changed, _ = differences(a, b)
    out = first.copy()
    out[changed] = (out[changed] * .4 + np.array([0, 140, 255]) * .6).astype(np.uint8)
    return Response(cv2.imencode(".jpg", out)[1].tobytes(), media_type="image/jpeg")

ALERT_SHARE = 0.08  # not calibrated yet: lighting or pose can also cross it

@lru_cache
def share(a, b, crop_a, crop_b):  # crop names keep the cache correct if the database is reset
    try:
        return differences(a, b)[2]
    except HTTPException:
        return None  # photos could not be aligned

@app.get("/api/alerts")
def alerts():
    """Compare the two latest sightings of each animal and report large visible changes."""
    with Session(engine) as db:
        seen = {}
        for s in db.scalars(select(Sighting).order_by(Sighting.id)):
            if s.animal_id:
                seen.setdefault(s.animal_id, []).append((s.id, s.crop))
    found = []
    for animal, h in seen.items():
        if len(h) > 1:
            (a, ca), (b, cb) = h[-2:]
            v = share(a, b, ca, cb)
            if v is None or v > ALERT_SHARE:
                found.append(dict(animal_id=animal, a=a, b=b, percent=None if v is None else round(v * 100)))
    return found

def row(o):
    return {c.name: getattr(o, c.name) for c in o.__table__.columns}

@app.get("/api/observations")
def observations():
    with Session(engine) as db:
        return [row(o) for o in db.scalars(select(Observation).order_by(Observation.id.desc()))]

@app.post("/api/observations")
def add(sighting_id: int, category: str, note: str, x: float, y: float):
    with Session(engine) as db, db.begin():
        if not db.get(Sighting, sighting_id):
            raise HTTPException(404, "Sighting not found.")
        db.add(Observation(sighting_id=sighting_id, category=category, note=note[:500], x=x, y=y,
                           status="Needs expert review", created=datetime.now().strftime("%Y-%m-%d %H:%M")))

@app.post("/api/observations/{oid}")
def review(oid: int, status: str):
    with Session(engine) as db, db.begin():
        o = db.get(Observation, oid)
        if not o or status not in ("Confirmed", "Inconclusive", "Closed"):
            raise HTTPException(400, "Invalid review.")
        o.status = status
