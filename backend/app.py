import hashlib
from datetime import datetime
from html import escape
import numpy as np
import streamlit as st
import db, vision
import observations as obs

st.set_page_config("WildGuard", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:wght@500;600&family=Figtree:wght@400;500;600&display=swap');
.stApp{background:#F7F8F4;color:#1D2A23}
.stApp p,.stApp label,.stApp button,.stApp input{font-family:Figtree,sans-serif}
h1,h2,h3{font-family:Fraunces,Georgia,serif!important;color:#163A29}
[data-testid=stSidebar]{background:#12301F}
[data-testid=stSidebar] *{color:#EAF0E6!important}
.band{background:linear-gradient(105deg,#12301F 60%,#2F5B41);border-radius:14px;padding:30px 34px;margin-bottom:22px;border-bottom:5px solid #D9A441}
.band h1{color:#fff!important;margin:0;padding:0;font-size:2.3rem}
.band p{color:#D5E2D3;margin:8px 0 0;max-width:60ch}
[data-testid=stMetric]{background:#fff;border-left:4px solid #2F6B49;padding:14px 18px;border-radius:6px}
[data-testid=stImage] img{border-radius:10px}
.stButton button{border-radius:6px;font-weight:600}
</style>""", unsafe_allow_html=True)

def band(title, text):
    st.markdown(f'<div class="band"><h1>{escape(title)}</h1><p>{escape(text)}</p></div>', unsafe_allow_html=True)

con = db.connect()
obs.init(con)
q = lambda sql, *a: con.execute(sql, a).fetchall()
ids = lambda sp: [r[0] for r in q("SELECT DISTINCT animal_id FROM sightings WHERE species=? AND animal_id IS NOT NULL", sp)]
label = lambda a: "New individual" if a is None else db.code(a)
pending = q("SELECT COUNT(*) FROM sightings WHERE status='review'")[0][0]

st.sidebar.title("WildGuard")
page = st.sidebar.radio("Go to", ["Overview", "Analyse images", "Review queue", "Individuals", "Health monitoring", "Alert centre", "Sighting history"])
st.sidebar.write(f"{pending} sighting(s) waiting for review")

def gallery(rows, cols=4):
    grid = st.columns(cols)
    for i, r in enumerate(rows):
        with grid[i % cols].container(border=True):
            st.image(r["crop"], width="stretch")
            st.markdown(f"**{label(r['animal_id']) if r['animal_id'] else 'Awaiting review'}**")
            st.caption(f"{r['species'].title()}, {r['seen']}")

if page == "Overview":
    band("One animal, one continuous record", "Recognise returning individuals across camera-trap sightings and follow each one over time.")
    total, known = q("SELECT COUNT(*), COUNT(DISTINCT animal_id) FROM sightings")[0]
    for col, name, value in zip(st.columns(3), ["Individuals", "Sightings", "Waiting for review"], [known, total, pending]):
        col.metric(name, value)
    if not total:
        st.info("No sightings yet. Open Analyse images and upload your first camera-trap photo.")
    else:
        st.subheader("Recent sightings")
        gallery(q("SELECT * FROM sightings ORDER BY id DESC LIMIT 4"))
        st.subheader("Sightings by species")
        data = q("SELECT species, COUNT(*) FROM sightings GROUP BY species")
        st.bar_chart({"Species": [r[0] for r in data], "Sightings": [r[1] for r in data]}, x="Species", y="Sightings", color="#2F6B49")

elif page == "Analyse images":
    band("Analyse camera-trap images", "Add one or many photos. Each animal found is compared with earlier sightings of its species.")
    left, right = st.columns([2, 3], gap="large")
    with left:
        species = st.text_input("Species", "tiger").strip().lower()
        station = st.text_input("Camera station")
        day = st.date_input("Capture date (used if the photo has none)")
        time = st.time_input("Capture time (used if the photo has none)")
        notes = st.text_area("Field notes")
    with right:
        files = st.file_uploader("Photos", ["jpg", "jpeg", "png"], accept_multiple_files=True)
        if st.button("Analyse photos", type="primary", disabled=not (files and species)):
            bar = st.progress(0.0, "Loading models")
            for n, f in enumerate(files):
                try:
                    name = hashlib.sha1(f.getvalue()).hexdigest()
                    path = db.DATA / f"{name}.jpg"
                    if q("SELECT 1 FROM sightings WHERE image=?", str(path)):
                        st.warning(f"{f.name} was already analysed, so it was skipped.")
                        continue
                    img = vision.load(f)
                    exif = vision.Image.open(f).getexif()
                    stamp = exif.get_ifd(0x8769).get(36867) or exif.get(306)
                    try:
                        seen = datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S").strftime("%Y-%m-%d %H:%M")
                    except (TypeError, ValueError):
                        seen = f"{day} {time:%H:%M}"
                    img.save(path)
                    for i, (crop, conf) in enumerate(vision.detect(img)):
                        cpath = db.DATA / f"{name}_{i}.jpg"
                        crop.save(cpath)
                        poor = conf is None or vision.is_poor(crop)
                        aid, status, score = db.add_sighting(
                            con, species, vision.embed(crop), poor, image=str(path), crop=str(cpath),
                            seen=seen, station=station, notes=notes, det_conf=conf)
                        with st.container(border=True):
                            a, b = st.columns([2, 3])
                            a.image(crop, width="stretch")
                            b.subheader(label(aid) if aid else "Needs review")
                            b.write(f"{f.name}: {status}")
                            b.write(f"Similarity: {'no earlier records' if score is None else f'{score:.2f}'}")
                            b.write(f"Detection: {f'{conf:.2f}' if conf else 'no animal box, full image kept'}")
                except Exception as e:
                    st.error(f"Could not process {f.name}: {e}")
                finally:
                    bar.progress((n + 1) / len(files), f"{n + 1} of {len(files)} photos")

elif page == "Review queue":
    band("Review queue", "The system was unsure about these. Compare the photos and decide.")
    rows = q("SELECT * FROM sightings WHERE status='review'")
    if not rows:
        st.success("Nothing is waiting for review.")
    for r in rows:
        with st.container(border=True):
            cols = st.columns(4)
            cols[0].image(r["crop"], caption=f"New photo, {r['seen']}", width="stretch")
            for col, (aid, score) in zip(cols[1:], db.rank(con, r["species"], np.frombuffer(r["embedding"], np.float32))[:3]):
                ref = q("SELECT crop FROM sightings WHERE animal_id=?", aid)[0]
                col.image(ref[0], caption=f"{db.code(aid)}, similarity {score:.2f}", width="stretch")
            choice = st.selectbox("This is", [None] + ids(r["species"]), format_func=label, key=f"c{r['id']}")
            if st.button("Confirm identity", key=f"b{r['id']}", type="primary"):
                db.assign(con, r["id"], choice)
                st.rerun()

elif page == "Individuals":
    band("Individuals", "Open an animal to follow its history and compare sightings side by side.")
    animals = [r[0] for r in q("SELECT DISTINCT animal_id FROM sightings WHERE animal_id IS NOT NULL ORDER BY 1")]
    if not animals:
        st.info("No profiles yet. Analyse a photo first.")
    else:
        aid = st.selectbox("Individual", animals, format_func=db.code)
        rows = q("SELECT * FROM sightings WHERE animal_id=? ORDER BY seen", aid)
        for col, name, value in zip(st.columns(3), ["Sightings", "First seen", "Last seen"], [len(rows), rows[0]["seen"][:10], rows[-1]["seen"][:10]]):
            col.metric(name, value)
        if len(rows) > 1:
            st.subheader("Compare sightings")
            for col, title, start in zip(st.columns(2), ["Earlier", "Later"], [0, len(rows) - 1]):
                r = col.selectbox(title, rows, index=start, format_func=lambda r: f"{r['seen']} (#{r['id']})", key=f"{title}{aid}")
                col.image(r["crop"], width="stretch")
        st.subheader("Timeline")
        for r in rows:
            with st.container(border=True):
                a, b = st.columns([1, 3])
                a.image(r["crop"], width="stretch")
                b.markdown(f"**{r['seen']}**")
                b.write(f"Station: {r['station'] or 'not recorded'}. Identity: {r['status']}.")
                if r["notes"]:
                    b.caption(r["notes"])
                with b.expander("Correct this identity"):
                    choice = st.selectbox("Move to", [None] + ids(r["species"]), format_func=label, key=f"m{r['id']}")
                    if st.button("Move sighting", key=f"mb{r['id']}"):
                        db.assign(con, r["id"], choice)
                        st.rerun()

elif page == "Health monitoring":
    band("Health monitoring", "Record visible changes between two sightings of one animal. This is not a diagnosis.")
    animals = [r[0] for r in q("SELECT animal_id FROM sightings WHERE animal_id IS NOT NULL GROUP BY animal_id HAVING COUNT(*)>1")]
    if not animals:
        st.info("An individual needs at least two sightings before they can be compared.")
    else:
        aid = st.selectbox("Individual", animals, format_func=db.code)
        rows = q("SELECT * FROM sightings WHERE animal_id=? ORDER BY seen", aid)
        picked = []
        for col, title, start in zip(st.columns(2), ["Earlier", "Later"], [0, len(rows) - 1]):
            r = col.selectbox(title, rows, index=start, format_func=lambda r: f"{r['seen']} (#{r['id']})", key=f"h{title}{aid}")
            col.image(r["crop"], width="stretch")
            if vision.is_poor(vision.load(r["crop"])):
                col.warning("Low image quality. A comparison may be unreliable.")
            picked.append(r["id"])
        st.caption("Lighting, angle, distance, hidden body parts and season can all look like a change.")
        with st.form("observe", clear_on_submit=True):
            category = st.selectbox("Category", obs.CATEGORIES)
            description = st.text_area("What can you see?")
            evidence = st.select_slider("Evidence quality", ["Weak", "Moderate", "Clear"])
            if st.form_submit_button("Record observation"):
                try:
                    obs.add(con, *picked, category, description, evidence)
                    st.success("Recorded. It is listed in the Alert centre.")
                except ValueError as e:
                    st.error(str(e))

elif page == "Alert centre":
    band("Alert centre", "Recorded observations waiting for expert review, with their evidence.")
    if pending:
        st.warning(f"{pending} sighting(s) have an uncertain identity. Open Review queue to decide.")
    show = st.multiselect("Status", obs.STATUSES, default=obs.STATUSES[:2])
    rows = [r for r in obs.listing(con) if not show or r["status"] in show]
    if not rows:
        st.info("No observations with this status.")
    for r in rows:
        with st.container(border=True):
            st.subheader(f"{r['category']}: {label(r['animal']) if r['animal'] else 'identity changed'}")
            if r["animal"] != r["animal2"]:
                st.error("These sightings now belong to different individuals. Recheck this observation.")
            for col, crop, seen in zip(st.columns(2), [r["crop1"], r["crop2"]], [r["seen1"], r["seen2"]]):
                col.image(crop, caption=seen, width="stretch")
            st.text(r["description"])
            st.caption(f"Evidence: {r['evidence']}. Status: {r['status']}. Recorded {r['created']}.")
            for h in q("SELECT * FROM reviews WHERE observation_id=?", r["id"]):
                st.text(f"{h['created']}  {h['status']}  {h['note']}")
            status = st.selectbox("New status", obs.STATUSES, index=obs.STATUSES.index(r["status"]), key=f"s{r['id']}")
            note = st.text_input("Reviewer note", key=f"n{r['id']}")
            if st.button("Save review", key=f"r{r['id']}"):
                obs.review(con, r["id"], status, note)
                st.rerun()

else:
    band("Sighting history", "Filter every recorded sighting by species or camera station.")
    a, b = st.columns(2)
    sp = a.multiselect("Species", [r[0] for r in q("SELECT DISTINCT species FROM sightings")])
    stations = b.multiselect("Camera station", [r[0] for r in q("SELECT DISTINCT station FROM sightings WHERE station<>''")])
    rows = [r for r in q("SELECT * FROM sightings ORDER BY seen DESC")
            if (not sp or r["species"] in sp) and (not stations or r["station"] in stations)]
    if rows:
        st.dataframe([{"Individual": label(r["animal_id"]) if r["animal_id"] else "Awaiting review", "Species": r["species"],
                       "Seen": r["seen"], "Station": r["station"], "Identity": r["status"]} for r in rows], width="stretch")
    else:
        st.info("No sightings match.")
