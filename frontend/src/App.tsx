import { FormEvent, useEffect, useState } from "react";
import { motion } from "motion/react";

type Sighting = { id: number; animal_id: number | null; species: string; station: string; seen: string;
  status: string; image: string; candidates: { animal_id: number; similarity: number }[] };
const code = (id: number) => `WG-${String(id).padStart(4, "0")}`;
const rise = { initial: { opacity: 0, y: 16 }, animate: { opacity: 1, y: 0 } };

export default function App() {
  const [page, setPage] = useState("Home");
  const [all, setAll] = useState<Sighting[]>([]);
  const [results, setResults] = useState<Sighting[]>([]);
  const [selected, setSelected] = useState<number>();
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function call(url: string, init?: RequestInit) {
    const r = await fetch(url, init);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? "The server could not complete this. Check the backend window.");
    return r.json();
  }
  const load = () => call("/api/sightings").then(setAll).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);

  async function analyse(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = new FormData(e.currentTarget);
    body.set("seen", String(body.get("seen")).replace("T", " "));
    setBusy(true); setError(""); setResults([]);
    try { setResults(await call("/api/analyse", { method: "POST", body })); await load(); }
    catch (err) { setError((err as Error).message); }
    setBusy(false);
  }
  async function assign(s: Sighting, animal: number) {
    try { await call(`/api/sightings/${s.id}/assign?animal_id=${animal}`, { method: "POST" }); setResults([]); await load(); }
    catch (err) { setError((err as Error).message); }
  }

  const animals = [...new Set(all.flatMap(s => s.animal_id ? [s.animal_id] : []))];
  const review = all.filter(s => !s.animal_id);
  const current = selected ?? animals[0];
  const history = all.filter(s => s.animal_id === current);
  const open = (id: number) => { setSelected(id); setPage("Individuals"); };

  return <>
    <nav><b>WildGuard</b>{["Home", "Identify", "Individuals", "Review"].map(p =>
      <button key={p} aria-current={page === p} onClick={() => setPage(p)}>{p}{p === "Review" && review.length ? ` (${review.length})` : ""}</button>)}</nav>
    {error && <p className="error" role="alert">{error}</p>}

    {page === "Home" && <>
      <header>
        <motion.div {...rise} transition={{ duration: .7 }}>
          <h1>One animal.<br />One continuous identity.</h1>
          <p>WildGuard links camera-trap sightings to the same individual, so every animal builds its own history.</p>
          <button className="go" onClick={() => setPage("Identify")}>Identify an animal</button>
        </motion.div>
      </header>
      <section className="stats">{[["Individuals", animals.length], ["Sightings", all.length], ["Waiting for review", review.length]].map(([n, v]) =>
        <div key={n}><strong>{v}</strong>{n}</div>)}</section>
    </>}

    {page === "Identify" && <main className="split">
      <form onSubmit={analyse}>
        <h2>New sighting</h2>
        <label>Photo<input name="file" type="file" accept="image/jpeg,image/png" required
          onChange={e => { setResults([]); setPreview(e.target.files?.[0] ? URL.createObjectURL(e.target.files[0]) : ""); }} /></label>
        <label>Species<input name="species" required defaultValue="tiger" /></label>
        <label>Camera station<input name="station" /></label>
        <label>Captured at<input name="seen" type="datetime-local" /></label>
        <button className="go" disabled={busy}>{busy ? "Analysing…" : "Analyse photo"}</button>
      </form>
      <div>
        {preview && <div className="frame"><img src={preview} alt="Selected upload" />
          {busy && <motion.i animate={{ top: ["0%", "100%"] }} transition={{ repeat: Infinity, duration: 1.6 }} />}</div>}
        {results.map(r => <motion.article key={r.id} {...rise}>
          <img src={r.image} alt="Detected animal" />
          <div><h3>{r.animal_id ? code(r.animal_id) : "Needs your review"}</h3>
            <p>{r.status === "matched" ? "Matched to an existing individual" : r.status === "new" ? "New provisional individual" : "Not certain enough to decide"}</p>
            {r.candidates.map(c => <p key={c.animal_id}>{code(c.animal_id)} similarity {c.similarity}</p>)}
            {r.animal_id ? <button onClick={() => open(r.animal_id!)}>Open profile</button> : <button onClick={() => setPage("Review")}>Review it</button>}</div>
        </motion.article>)}
      </div>
    </main>}

    {page === "Individuals" && <main>
      {!current ? <p>No individuals yet. Identify a photo to create the first profile.</p> : <>
        <div className="chips">{animals.map(a => <button key={a} aria-current={a === current} onClick={() => setSelected(a)}>{code(a)}</button>)}</div>
        <motion.section key={current} {...rise} className="profile">
          <img src={history[0].image} alt="Reference" />
          <div><h2>{code(current)}</h2><p>{history[0].species}</p>
            <p>{history.length} sightings. First {history[0].seen}, latest {history[history.length - 1].seen}.</p></div>
        </motion.section>
        <ol>{history.map((s, i) => <motion.li key={s.id} {...rise} transition={{ delay: i * .08 }}>
          <img src={s.image} alt={`Sighting on ${s.seen}`} />
          <div><h3>{s.seen}</h3><p>{s.station || "Station not recorded"}</p><p>Identity: {s.status}</p></div></motion.li>)}</ol>
      </>}
    </main>}

    {page === "Review" && <main>
      <h2>Review queue</h2>
      {!review.length && <p>Nothing is waiting.</p>}
      {review.map(s => <article key={s.id}><img src={s.image} alt="Uncertain sighting" />
        <div><h3>{s.species}, {s.seen}</h3>
          {s.candidates.map(c => <div className="candidate" key={c.animal_id}>
            <img src={all.find(x => x.animal_id === c.animal_id)?.image} alt={code(c.animal_id)} />
            <button onClick={() => assign(s, c.animal_id)}>Same as {code(c.animal_id)} ({c.similarity})</button></div>)}
          <button onClick={() => assign(s, 0)}>New individual</button></div></article>)}
    </main>}
  </>;
}
