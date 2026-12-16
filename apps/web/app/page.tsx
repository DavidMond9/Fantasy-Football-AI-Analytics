"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, ChartNoAxesCombined, History, Trophy, Bookmark } from "lucide-react";

type Season = { id: string; name: string; season: string; teams: number };

export default function Home() {
  const [history, setHistory] = useState<Season[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const id = new FormData(event.currentTarget).get("league");
    setBusy(true);
    setHistory([]);
    setError("");
    try {
      const response = await fetch("/api/leagues/sleeper/" + id);
      if (!response.ok) throw new Error();
      setHistory(await response.json());
    } catch {
      setError("Couldn’t load this league. Check the ID and the API connection.");
    } finally {
      setBusy(false);
    }
  }

  return <main>
    <header><ChartNoAxesCombined /> League IQ</header>
    <section>
      <small>FANTASY FOOTBALL</small>
      <h1>Explore your league history</h1>
      <p>Enter a Sleeper league ID to preview its linked seasons.</p>
      <form onSubmit={lookup}>
        <input name="league" aria-label="Sleeper league ID" inputMode="numeric"
          required pattern="[0-9]{1,24}" placeholder="Sleeper league ID" />
        <button disabled={busy}>{busy ? "Searching…" : "Find league"} <ArrowRight size={18}/></button>
      </form>
      <div aria-live="polite">
        {error && <p>{error}</p>}
        {history.map(row => <article key={row.id}><b>{row.season}</b> {row.name} · {row.teams} teams</article>)}
      </div>
    </section>
    <small>PLANNED CHAT QUESTIONS</small>
    <aside>
      <article><Trophy/>Who scored the most without first-round picks?</article>
      <article><Bookmark/>Which keepers gave us the best draft value?</article>
      <article><History/>Who has the longest winning streak?</article>
    </aside>
  </main>;
}
