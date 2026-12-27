import sqlite3
from pathlib import Path
import numpy as np

DATA = Path(__file__).parent / "data"
MATCH, NEW = 0.70, 0.50   # uncalibrated: tune on labelled pairs

def connect(path=None):
    DATA.mkdir(exist_ok=True)
    con = sqlite3.connect(path or DATA / "wildguard.db")
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS animals(id INTEGER PRIMARY KEY, species TEXT);
    CREATE TABLE IF NOT EXISTS sightings(id INTEGER PRIMARY KEY, animal_id INTEGER,
      species TEXT, image TEXT, crop TEXT, seen TEXT, station TEXT, notes TEXT,
      det_conf REAL, similarity REAL, status TEXT, embedding BLOB);
    """)
    return con

def rank(con, species, emb):
    """Best cosine similarity per individual, confirmed sightings only."""
    best = {}
    q = "SELECT animal_id, embedding FROM sightings WHERE species=? AND animal_id IS NOT NULL"
    for r in con.execute(q, (species,)):
        score = float(np.dot(emb, np.frombuffer(r["embedding"], np.float32)))
        best[r["animal_id"]] = max(score, best.get(r["animal_id"], -1))
    return sorted(best.items(), key=lambda x: -x[1])

def new_animal(con, species):
    return con.execute("INSERT INTO animals(species) VALUES(?)", (species,)).lastrowid

def add_sighting(con, species, emb, poor, **f):
    # two animals in one photo cannot be the same individual
    used = {r[0] for r in con.execute("SELECT animal_id FROM sightings WHERE image=?", (f.get("image"),))}
    top = [t for t in rank(con, species, emb) if t[0] not in used]
    score = top[0][1] if top else None
    aid, status = None, "review"
    if not poor:
        if score is None or score < NEW:
            aid, status = new_animal(con, species), "new (provisional)"
        elif score >= MATCH:
            aid, status = top[0][0], "auto-matched"
    f.update(species=species, animal_id=aid, status=status, similarity=score,
             embedding=emb.astype(np.float32).tobytes())
    con.execute(f"INSERT INTO sightings({','.join(f)}) VALUES({','.join('?'*len(f))})", list(f.values()))
    con.commit()
    return aid, status, score

def assign(con, sid, aid):
    """Human decision. aid=None creates a new individual."""
    if aid is None:
        sp = con.execute("SELECT species FROM sightings WHERE id=?", (sid,)).fetchone()[0]
        aid = new_animal(con, sp)
    con.execute("UPDATE sightings SET animal_id=?, status='confirmed' WHERE id=?", (aid, sid))
    con.commit()
    return aid

def code(aid):
    return f"WG-{aid:04d}"
