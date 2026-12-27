"""Human-recorded visible changes and their review history. No automated diagnosis."""
from datetime import datetime

CATEGORIES = ["Possible visible injury", "Possible body-condition change", "Coat or skin change",
              "Posture or mobility", "Unusual behaviour", "Comparison not reliable"]
STATUSES = ["New", "Under review", "Confirmed observation", "Inconclusive", "Closed"]

def init(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY, earlier INTEGER, later INTEGER,
      category TEXT, description TEXT, evidence TEXT, status TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, observation_id INTEGER,
      status TEXT, note TEXT, created TEXT);
    """)

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")

def add(con, earlier, later, category, description, evidence):
    a, b = (con.execute("SELECT animal_id, seen FROM sightings WHERE id=?", (i,)).fetchone()
            for i in (earlier, later))
    if not (a and b) or earlier == later or a[0] is None or a[0] != b[0]:
        raise ValueError("Choose two different sightings of the same individual.")
    if a[1] > b[1]:
        raise ValueError("The earlier sighting must come first.")
    if category not in CATEGORIES or not description.strip():
        raise ValueError("Choose a category and describe what you see.")
    status = "Inconclusive" if category == CATEGORIES[-1] else "New"
    with con:
        return con.execute("INSERT INTO observations(earlier,later,category,description,evidence,status,created) "
                           "VALUES(?,?,?,?,?,?,?)",
                           (earlier, later, category, description.strip(), evidence, status, now())).lastrowid

def review(con, oid, status, note):
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    with con:
        con.execute("UPDATE observations SET status=? WHERE id=?", (status, oid))
        con.execute("INSERT INTO reviews(observation_id,status,note,created) VALUES(?,?,?,?)",
                    (oid, status, note.strip(), now()))

def listing(con):
    return con.execute("""SELECT o.*, a.animal_id animal, b.animal_id animal2, a.crop crop1, b.crop crop2,
        a.seen seen1, b.seen seen2 FROM observations o JOIN sightings a ON a.id=o.earlier
        JOIN sightings b ON b.id=o.later ORDER BY o.id DESC""").fetchall()
