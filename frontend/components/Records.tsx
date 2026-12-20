"use client";

import { Fragment, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, Search, X } from "lucide-react";
import type { Season } from "../lib/api";
import { ScoreChart } from "./ScoreChart";
import styles from "./Records.module.css";

type Props = { data: Season; tab: string };
type Game = Season["games"][number];
type Cell = string | number;
type Row = { cells: Cell[]; game?: Game; search?: string };
type View = {
  description: string;
  stats: [string, Cell][];
  headers: string[];
  rows: Row[];
  initial: string;
  descending?: boolean;
  filter?: string;
  placeholder: string;
};

// Older snapshots and the demo can omit these optional Sleeper fields.
type Snapshot = Season & {
  player_positions?: Record<string, string>;
  settings?: { last_scored_leg?: number };
};
const points = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const collator = new Intl.Collator("en", { numeric: true, sensitivity: "base" });
const display = (key: string) => key.replaceAll("_", " ").replace(/^./, c => c.toUpperCase());
const position = (data: Snapshot, id: string) => data.player_positions?.[id] || "—";
const numeric = new Set(["Rank", "W", "L", "T", "Win %", "Points", "Week", "Bench", "Round", "Pick", "Value", "Bid"]);
const decimals = new Set(["Bench", "Points"]);
const scored = (list: Game["bench"]) =>
  list.every(p => p.points != null) ? list.reduce((n, p) => n + p.points, 0) : "—";

function WeeklyScores({ data }: { data: Snapshot }) {
  const [selected, setSelected] = useState<number>();
  const team = data.teams.find(t => t.id === selected) ?? data.teams[0];
  if (!team || data.teams.length < 2) return null;

  const last = data.settings?.last_scored_leg ?? 18;
  const scores = new Map<number, Map<number, number>>();
  for (const game of data.games) {
    if (game.playoff || game.week < 1 || game.week > last || !Number.isFinite(game.points)) continue;
    const week = scores.get(game.week) ?? new Map<number, number>();
    week.set(game.team, game.points);
    scores.set(game.week, week);
  }
  const medians = new Map<number, number>();
  for (const [week, values] of scores) {
    if (!data.teams.every(t => values.has(t.id))) continue;
    const sorted = data.teams.map(t => values.get(t.id)!).sort((a, b) => a - b);
    if (sorted.every(v => v === 0)) continue;
    const mid = (sorted.length - 1) / 2;
    medians.set(week, (sorted[Math.floor(mid)] + sorted[Math.ceil(mid)]) / 2);
  }
  if (medians.size < 2) return null;
  const weeks = Array.from({ length: Math.max(...medians.keys()) }, (_, i) => i + 1);
  const above = weeks.filter(w => medians.has(w) && scores.get(w)!.get(team.id)! > medians.get(w)!).length;
  return <section aria-label="Weekly scores" style={{ marginTop: 28 }}>
    <div className={styles.tools}>
      <select aria-label="Compare team with league median" value={team.id}
        onChange={event => setSelected(Number(event.target.value))}>
        {data.teams.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
      </select>
      <strong>Above median in {above} of {medians.size} weeks</strong>
    </div>
    <ScoreChart chart={{
      title: "Regular season · Weekly points",
      labels: weeks.map(w => "W" + w),
      series: [
        { name: team.name, values: weeks.map(w => medians.has(w) ? scores.get(w)!.get(team.id)! : null) },
        { name: "League median", values: weeks.map(w => medians.get(w) ?? null) },
      ],
    }} />
  </section>;
}

function build(data: Snapshot, tab: string): View {
  const names = new Map(data.teams.map(t => [t.id, t.name]));
  const team = (id: number) => names.get(id) || "Unassigned";
  if (tab === "Standings") {
    const ranked = data.teams.map(t => {
      const played = t.wins + t.losses + t.ties;
      return { ...t, rate: played ? (t.wins + t.ties / 2) / played : null };
    }).sort((a,b) => (b.rate ?? -1) - (a.rate ?? -1) || b.points - a.points);
    const average = ranked.reduce((n, t) => n + t.points, 0) / ranked.length;
    const high = Math.max(...ranked.map(t => t.points));
    let rank = 0;
    return {
      description: "Ranked by win percentage, then points scored. Ties count as half a win.",
      stats: [["Teams", ranked.length], ["Highest points", ranked.length ? points.format(high) : "—"],
              ["Average points", ranked.length ? points.format(average) : "—"]],
      headers: ["Rank", "Team", "W", "L", "T", "Win %", "Points"],
      rows: ranked.map((t, i) => {
        const prev = ranked[i - 1];
        if (!prev || prev.rate !== t.rate || prev.points !== t.points) rank = i + 1;
        return { cells: [rank, t.name, t.wins, t.losses, t.ties, t.rate ?? "—", t.points] };
      }),
      initial: "Rank", placeholder: "Search teams",
    };
  }
  if (tab === "Lineups") {
    const last = data.settings?.last_scored_leg;
    const games = data.games.filter(g => last == null || g.week <= last);
    const peak = Math.max(...games.map(g => g.points));
    return {
      description: "Open a team to compare its starters and bench for that week.",
      stats: [["Weeks", new Set(games.map(g => g.week)).size], ["Lineups", games.length],
              ["Best week", games.length ? points.format(peak) + " pts" : "—"]],
      headers: ["Week", "Team", "Stage", "Points", "Bench"],
      rows: games.map(g => ({
        cells: [g.week, team(g.team), g.playoff ? "Playoffs" : "Regular", g.points, scored(g.bench)],
        game: g, search: [...g.starters, ...g.bench].map(p => p.name).join(" "),
      })),
      initial: "Week", descending: true, filter: "Week", placeholder: "Search teams or players",
    };
  }
  if (tab === "Transactions") {
    const moves = data.transactions;
    return {
      description: "Completed trades, waiver claims and free agent moves.",
      stats: [["Total moves", moves.length], ["Trades", moves.filter(t => t.type === "trade").length],
              ["Waivers", moves.filter(t => t.type === "waiver").length]],
      headers: ["Week", "Move", "Teams", "Bid"],
      rows: [...moves].reverse().map((t: Season["transactions"][number] & { bid?: number }) => ({
        cells: [t.week, display(t.type), t.teams?.map(team).join(", ") || "—", t.bid ?? "—"],
      })),
      initial: "Week", descending: true, filter: "Move", placeholder: "Search teams or moves",
    };
  }
  if (tab === "Scoring") {
    const rules = Object.entries(data.scoring || {});
    return {
      description: "Points awarded or deducted for each Sleeper scoring rule.",
      stats: [["Rules", rules.length], ["Positive", rules.filter(([,v]) => v > 0).length],
              ["Deductions", rules.filter(([,v]) => v < 0).length]],
      headers: ["Scoring rule", "Sleeper key", "Value"],
      rows: rules.map(([key, value]) => ({ cells: [display(key), key, value] })),
      initial: "Scoring rule", placeholder: "Search scoring rules",
    };
  }
  const keepers = tab === "Keepers";
  const picks = data.picks.filter(p => !keepers || p.keeper);
  const positions = picks.map((p: Season["picks"][number] & { player?: string }) => position(data, p.player));
  const hasPosition = positions.some(v => v !== "—");
  return {
    description: keepers ? "Retained players and the picks used to keep them." : "Draft order, roster assignments and keeper selections.",
    stats: [[keepers ? "Keepers" : "Selections", picks.length],
            ["Teams", new Set(picks.map(p => p.team).filter(id => names.has(id))).size],
            keepers ? ["Rounds used", new Set(picks.map(p => p.round)).size] : ["Keepers", picks.filter(p => p.keeper).length]],
    headers: ["Pick", "Round", "Player", ...(hasPosition ? ["Pos"] : []), "Team", ...(keepers ? [] : ["Status"])],
    rows: picks.map((p, i) => ({
      cells: [p.pick, p.round, p.name, ...(hasPosition ? [positions[i]] : []), team(p.team), ...(keepers ? [] : [p.keeper ? "Keeper" : "Drafted"])],
    })),
    initial: "Pick", filter: hasPosition ? "Pos" : "Round", placeholder: "Search players or teams",
  };
}

function Badge({ value }: { value: Cell }) {
  return <span className={styles.badge} data-value={value}>{value}</span>;
}

function Lineup({ game, data }: { game: Game; data: Snapshot }) {
  return <div className={styles.roster}>
    {(["starters", "bench"] as const).map(group => (
      <div key={group}>
        <h3>{display(group)}</h3>
        {game[group].map((p,i) => (
          <div className={styles.player} key={i}>
            <Badge value={position(data, p.player)} />
            <span>{p.name}</span>
            <strong className={p.points < 0 ? styles.negative : undefined}>
              {p.points == null ? "—" : points.format(p.points)}
            </strong>
          </div>
        ))}
        {!game[group].length && <p>No players listed.</p>}
      </div>
    ))}
  </div>;
}

function format(header: string, value: Cell) {
  if (["Move", "Status", "Pos"].includes(header)) return <Badge value={value} />;
  if (typeof value !== "number") return value;
  if (header === "Rank") return <span className={styles.rank} data-first={value === 1}>{value}</span>;
  if (header === "Win %") return (value * 100).toFixed(1) + "%";
  if (header === "Value") return value > 0 ? "+" + value : value;
  if (header === "Bid") return "$" + value;
  return decimals.has(header) ? points.format(value) : value;
}

export function Records({ data, tab }: Props) {
  return <RecordView key={[data.name,data.year,tab].join("-")} data={data} tab={tab} />;
}

function RecordView({ data, tab }: Props) {
  const view = useMemo(() => build(data, tab), [data, tab]);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState({ key: view.initial, desc: !!view.descending });
  const [open, setOpen] = useState<number | null>(null);
  const index = view.headers.indexOf(sort.key);
  const facet = view.headers.indexOf(view.filter);
  const options = Array.from(new Set(view.rows.map(r => String(r.cells[facet])))).sort(collator.compare);
  const query = search.trim().toLowerCase();
  const visible = view.rows.map((row,id) => ({ ...row, id })).filter(r =>
    (!filter || String(r.cells[facet]) === filter) &&
    (!query || [...r.cells, r.search].join(" ").toLowerCase().includes(query))
  ).sort((a,b) => {
    const x = a.cells[index], y = b.cells[index];
    if (x === "—" || y === "—") return Number(x === "—") - Number(y === "—");
    const cmp = typeof x === "number" && typeof y === "number" ? x-y : collator.compare(String(x),String(y));
    return sort.desc ? -cmp : cmp;
  });

  return <section className={styles.records}>
    <header>
      <h2>{tab} <span>{data.year}</span></h2>
      <p>{view.description}</p>
    </header>
    <dl className={styles.stats}>
      {view.stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
    <div className={styles.tools}>
      <label className={styles.search}>
        <Search size={16} aria-hidden />
        <input aria-label={view.placeholder} placeholder={view.placeholder} value={search} onChange={e => setSearch(e.target.value)} />
        {search && <button aria-label="Clear search" onClick={() => setSearch("")}><X size={15} /></button>}
      </label>
      {facet >= 0 && options.length > 1 && <select aria-label={"Filter by " + view.filter} value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="">{view.filter === "Pos" ? "All positions" : "All " + view.filter.toLowerCase() + "s"}</option>
        {options.map(v => <option key={v} value={v}>{numeric.has(view.filter) && view.filter + " "}{v}</option>)}
      </select>}
      <span role="status">{visible.length} of {view.rows.length}</span>
    </div>
    <div className={styles.scroll}>
      <table aria-label={data.year + " " + tab}>
        <thead><tr>{view.headers.map(h => {
          const active = sort.key === h;
          const Icon = !active ? ArrowUpDown : sort.desc ? ArrowDown : ArrowUp;
          return <th key={h} scope="col" data-num={numeric.has(h)} aria-sort={active ? (sort.desc ? "descending" : "ascending") : undefined}>
            <button onClick={() => setSort({ key: h, desc: active ? !sort.desc : numeric.has(h) && !["Rank","Round","Pick"].includes(h) })}>
              {h}<Icon size={13} aria-hidden />
            </button>
          </th>;
        })}</tr></thead>
        <tbody>{visible.map(({cells,game,id}) => <Fragment key={id}>
          <tr data-open={game && open === id}>
            {cells.map((v,i) => {
              const h = view.headers[i];
              const main = ["Player","Team","Scoring rule"].includes(h);
              return <td key={h} data-num={numeric.has(h)} data-main={main}
                className={typeof v === "number" && v < 0 ? styles.negative : ["Points","Value"].includes(h) ? styles.accent : undefined}>
                {game && h === "Team" ?
                  <button className={styles.expand} aria-expanded={open === id} onClick={() => setOpen(open === id ? null : id)}>
                    <ChevronDown size={15} aria-hidden />{v}
                  </button> : format(h, v)}
              </td>;
            })}
          </tr>
          {game && open === id && <tr><td colSpan={view.headers.length} className={styles.detail}><Lineup game={game} data={data} /></td></tr>}
        </Fragment>)}</tbody>
      </table>
      {!visible.length && <div className={styles.empty}>
        {view.rows.length ? <>No matching records. <button onClick={() => { setSearch(""); setFilter(""); }}>Clear filters</button></> : "No records for this season."}
      </div>}
    </div>
    {tab === "Standings" && <WeeklyScores data={data} />}
  </section>;
}
