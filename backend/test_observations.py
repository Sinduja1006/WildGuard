import numpy as np, db, observations as obs
con = db.connect(":memory:"); obs.init(con)
v = np.array([1, 0], np.float32)
for day, image in (("2026-01-01", "a"), ("2026-02-01", "b")):
    db.add_sighting(con, "tiger", v, False, seen=day, image=image, crop=image)
oid = obs.add(con, 1, 2, obs.CATEGORIES[0], "mark on left leg", "Weak")
obs.review(con, oid, "Inconclusive", "angle differs")
assert obs.listing(con)[0]["status"] == "Inconclusive"
for bad in ((2, 1), (1, 1)):
    try: obs.add(con, *bad, obs.CATEGORIES[0], "x", "Weak")
    except ValueError: pass
    else: raise AssertionError(bad)
# second animal in the same photo gets its own identity
assert db.add_sighting(con, "tiger", v, False, image="c")[0] != db.add_sighting(con, "tiger", v, False, image="c")[0]
print("All observation tests passed")
