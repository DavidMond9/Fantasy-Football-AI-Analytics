import { Season } from "../lib/api";
export function Records({ data, tab }: { data: Season; tab: string }) {
  const team = (id: number) =>
    data.teams.find((t) => t.id === id)?.name || "Unassigned";
  const teams = [...data.teams].sort((a, b) => b.points - a.points);
  const picks = data.picks.filter((p) => tab !== "Keepers" || p.keeper);
  const rows =
    tab === "Standings"
      ? teams.map((t) => [t.name, t.wins, t.losses, t.ties, t.points])
      : tab === "Transactions"
        ? [...data.transactions]
            .reverse()
            .map((x) => [x.week, x.type, x.teams?.map(team).join(", ")])
        : tab === "Scoring"
          ? Object.entries(data.scoring || {})
          : picks.map((p) => [
              p.round,
              p.pick,
              p.name,
              team(p.team),
              p.keeper ? "Keeper" : "—",
            ]);
  const headers =
    tab === "Standings"
      ? ["Team", "W", "L", "T", "Points ↓"]
      : tab === "Transactions"
        ? ["Week", "Move", "Teams"]
        : tab === "Scoring"
          ? ["Scoring rule", "Value"]
          : ["Round", "Pick", "Player", "Team", "Status"];
  if (tab === "Lineups")
    return (
      <section>
        <h2>Weekly lineups</h2>
        {!data.games.length && <p>No weeks available.</p>}
        {[...data.games].reverse().map((g, i) => (
          <details key={i}>
            <summary>
              W{g.week} {g.playoff ? "· Playoffs" : ""} · {team(g.team)} ·{" "}
              {g.points} pts
            </summary>
            {[g.starters, g.bench].map((list, k) => (
              <div key={k}>
                <small>{k ? "BENCH" : "STARTERS"}</small>
                {list.map((p) => (
                  <p key={p.player}>
                    {p.name} · {p.points ?? "Unavailable"}
                  </p>
                ))}
              </div>
            ))}
          </details>
        ))}
      </section>
    );
  return (
    <section>
      <h2>{tab}</h2>
      {tab === "Standings" && <p>Season records sorted by points scored.</p>}
      <div className="table">
        <table>
          <thead>
            <tr>
              {headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {r.map((v, j) => (
                  <td key={j}>{v}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <p>No records for this season.</p>}
    </section>
  );
}
