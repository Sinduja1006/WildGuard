import io, os, uuid
from datetime import datetime
from pathlib import Path
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from sqlalchemy import ForeignKey, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
import ai
from match import decide

DATA = Path(os.getenv("WILDGUARD_DATA_DIR", Path(__file__).parent / "data"))
DATA.mkdir(exist_ok=True)
engine = create_engine(os.getenv("DATABASE_URL", f"sqlite:///{DATA / 'wildguard.db'}"))

class Base(DeclarativeBase): pass

class Animal(Base):
    __tablename__ = "animals"
    id: Mapped[int] = mapped_column(primary_key=True)
    species: Mapped[str] = mapped_column(index=True)

class Sighting(Base):
    __tablename__ = "sightings"
    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), index=True)
    species: Mapped[str]
    station: Mapped[str]
    seen: Mapped[str]
    crop: Mapped[str]
    status: Mapped[str]
    embedding: Mapped[bytes]

Base.metadata.create_all(engine)
app = FastAPI(title="WildGuard")
app.mount("/images", StaticFiles(directory=DATA), name="images")

def view(s, ranked=()):
    return dict(id=s.id, animal_id=s.animal_id, species=s.species, station=s.station, seen=s.seen,
                status=s.status, image=f"/images/{s.crop}",
                candidates=[dict(animal_id=a, similarity=round(v, 2)) for a, v in ranked])

def known(db, species):
    q = select(Sighting).where(Sighting.species == species, Sighting.animal_id.is_not(None))
    return [(s.animal_id, np.frombuffer(s.embedding, np.float32)) for s in db.scalars(q)]

def create_animal(db, species):
    a = Animal(species=species)
    db.add(a)
    db.flush()
    return a.id

@app.post("/api/analyse")
def analyse(file: UploadFile = File(...), species: str = Form(...), station: str = Form(""), seen: str = Form("")):
    raw = file.file.read(15_000_001)
    if len(raw) > 15_000_000:
        raise HTTPException(413, "Image is larger than 15 MB.")
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    except Exception:
        raise HTTPException(400, "This file is not a readable image.")
    species, results, used = species.strip().lower(), [], set()
    with Session(engine) as db, db.begin():
        for box, conf in ai.detect(img):
            crop = img.crop(tuple(box))
            emb = ai.embed(crop)
            decision, aid, ranked = decide(emb, known(db, species), conf is None or ai.is_poor(crop), used)
            if decision == "new":
                aid = create_animal(db, species)
            if aid:
                used.add(aid)
            name = f"{uuid.uuid4().hex}.jpg"
            crop.save(DATA / name)
            s = Sighting(animal_id=aid, species=species, station=station, crop=name, status=decision,
                         seen=seen or datetime.now().strftime("%Y-%m-%d %H:%M"), embedding=emb.tobytes())
            db.add(s)
            db.flush()
            results.append(view(s, ranked))
    return results

@app.get("/api/sightings")
def sightings():
    with Session(engine) as db:
        out = []
        for s in db.scalars(select(Sighting).order_by(Sighting.seen)):
            ranked = []
            if s.animal_id is None:
                ranked = decide(np.frombuffer(s.embedding, np.float32), known(db, s.species))[2]
            out.append(view(s, ranked))
        return out

@app.post("/api/sightings/{sid}/assign")
def assign(sid: int, animal_id: int = 0):
    with Session(engine) as db, db.begin():
        s = db.get(Sighting, sid)
        a = db.get(Animal, animal_id) if animal_id else None
        if not s or (animal_id and (not a or a.species != s.species)):
            raise HTTPException(404, "Sighting or individual not found.")
        s.animal_id = animal_id or create_animal(db, s.species)
        s.status = "confirmed"
        return view(s)


FRONTEND = Path(__file__).parent / "frontend_dist"
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
