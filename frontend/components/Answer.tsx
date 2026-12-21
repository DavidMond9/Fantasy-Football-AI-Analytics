"use client";

import { useState } from "react";
import {
  ArrowDown, ArrowUp, ArrowUpDown, ChartNoAxesCombined, ChevronDown,
  CircleCheck, Info, Table2,
} from "lucide-react";
import type { Message } from "../lib/api";
import { chartFor } from "../lib/chart";
import { ScoreChart } from "./ScoreChart";
import { TradeBreakdown } from "./TradeBreakdown";
import s from "./Answer.module.css";

type Grid = NonNullable<Message["tables"]>[number];
type Sort = { index: number; descending: boolean };

const labels = {
  verified: "Numbers checked",
  estimated: "Estimate",
  partial: "Partial results",
  insufficient: "Insufficient data",
};

function format(value: string | number | null, column: string) {
  if (value === null) return "—";
  if (typeof value === "string") return value;
  if (/^(year|season|draft year)$/i.test(column)) return String(value);
  return value.toLocaleString("en-US", {
    minimumFractionDigits: /point|pts|gap|margin|score|shortfall|^p[fa]$/i.test(column) ? 2 : 0,
    maximumFractionDigits: 2,
  });
}

function tone(value: number | string | null, label: string) {
  if (value === null) return s.muted;
  if (/^[−-]\d/.test(String(value))) return s.loss;
  if (/^\+\d/.test(String(value)) || (typeof value === "number" && value > 0 && /net|gain|change|delta/i.test(label))) return s.gain;
}

function Scoreboard({ grid }: { grid: Grid }) {
  const [expanded, setExpanded] = useState(false);
  const [sort, setSort] = useState<Sort>();
  const { rows, columns } = grid;
  const numeric = columns.map((_, i) => rows.every(r => r[i] == null || typeof r[i] === "number"));
  const ranked = columns.findIndex(c => /^(#|place|rank)$/i.test(c));
  const ordered = rows.slice();
  if (sort) {
    const { index, descending } = sort;
    ordered.sort((a, b) => {
      const x = a[index], y = b[index];
      if (x === y) return 0;
      if (x == null || y == null) return x == null ? 1 : -1;
      const diff = typeof x === "number" && typeof y === "number"
        ? x - y : String(x).localeCompare(String(y), "en", { numeric: true });
      return descending ? -diff : diff;
    });
  }
  function toggle(index: number) {
    const descending = numeric[index] && !/^(#|rank|place|week|year|season)$/i.test(columns[index]);
    if (sort?.index !== index) setSort({ index, descending });
    else if (sort.descending === descending) setSort({ index, descending: !descending });
    else setSort(undefined);
  }
  const label = grid.title || "Results";
  const limit = 6;
  return (
    <div className={s.board}>
      <div className={s.scroller} role="region" aria-label={label} tabIndex={0}>
        <table aria-label={label}>
          <thead><tr>
            {columns.map((col, i) => {
              const active = sort?.index === i;
              const Icon = !active ? ArrowUpDown : sort.descending ? ArrowDown : ArrowUp;
              return (
                <th key={i} scope="col" data-number={numeric[i]}
                    aria-sort={active ? (sort.descending ? "descending" : "ascending") : undefined}>
                  <button type="button" onClick={() => toggle(i)}>
                    {col}<Icon size={12} aria-hidden />
                  </button>
                </th>
              );
            })}
          </tr></thead>
          <tbody>
            {ordered.slice(0, expanded ? undefined : limit).map((row, i) => (
              <tr key={i} data-leader={ranked >= 0 && Number(row[ranked]) === 1}>
                {row.map((value, j) => (
                  <td key={j} data-number={numeric[j]} className={tone(value, columns[j])}>
                    {format(value, columns[j])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && (
        <button type="button" className={s.expand} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? "Show fewer" : "Show all " + rows.length + " rows"} <ChevronDown size={15} aria-hidden />
        </button>
      )}
      {grid.truncated && <div className={s.foot}>Only part of the results was returned.</div>}
      {grid.verified != null && (
        <div className={s.foot}><CircleCheck size={14} aria-hidden /> Adds up to {format(grid.verified, "points")}</div>
      )}
    </div>
  );
}

function Results({ grid, collapsed }: { grid: Grid; collapsed: boolean }) {
  if (!grid.rows.length || !grid.columns.length) return null;
  if (collapsed) return (
    <details className={s.disclosure}>
      <summary>
        <Table2 size={16} aria-hidden />{grid.title || "View data table"}
        <span>{grid.rows.length}{grid.truncated ? "+" : ""} {grid.rows.length === 1 ? "row" : "rows"}</span>
        <ChevronDown size={15} aria-hidden />
      </summary>
      <Scoreboard grid={grid} />
    </details>
  );
  return (
    <section>
      {grid.title && <h3 className={s.title}>{grid.title}</h3>}
      <Scoreboard grid={grid} />
    </section>
  );
}

function matchesChart(grid: Grid, chart: Message["chart"]) {
  if (!chart || chart.labels.length !== grid.rows.length || grid.rows.length < 4) return false;
  return grid.columns.some((_, i) => chart.labels.every((label, j) =>
    String(grid.rows[j][i]) === label || "W" + grid.rows[j][i] === label
  )) && chart.series.some(series => grid.columns.some((_, i) =>
    grid.rows.every((row, j) => row[i] === series.values[j])
  ));
}

export function Answer({ m }: { m: Message }) {
  const [selected, setSelected] = useState<number>();
  const years = [...new Set(m.tables?.flatMap(t => t.simulation_year ? [t.simulation_year] : []))];
  const index = Math.max(0, years.indexOf(selected ?? years[0]));
  const tables = m.tables?.filter(t => !t.simulation_year || t.simulation_year === years[index]);
  const chart = chartFor({ ...m, tables });
  const status = m.validation?.status;
  const Check = status === "verified" ? CircleCheck : Info;
  const highlights = [...new Set(m.insights?.filter(Boolean))].filter(v => v !== m.summary);
  const ranked = m.rows.length > 0;
  return (
    <article className={s.answer}>
      <header className={s.byline}>
        <strong><ChartNoAxesCombined size={17} aria-hidden />League IQ</strong>
        <span>{m.years?.join(" · ") || (m.all_seasons ? "All seasons" : m.year)}</span>
        {m.validation && (
          <details className={s.check} data-status={status}>
            <summary><Check size={14} aria-hidden />{labels[m.validation.status]}<ChevronDown size={13} aria-hidden /></summary>
            <p>{m.validation.reason}</p>
          </details>
        )}
      </header>
      {years.length > 1 && (
        <div className={s.seasons} role="group" aria-label="Schedule simulation season">
          {years.map((year, i) => (
            <button key={year} type="button" aria-pressed={index === i}
              onClick={() => setSelected(year)}>{year}</button>
          ))}
        </div>
      )}
      <h2 className={s.headline}>{index ? m.insights?.[index - 1] ?? m.summary : m.summary}</h2>
      {m.refreshed && <p className={s.note}>Updated with the latest imported lineups.</p>}
      {!!m.metrics?.length && (
        <dl className={s.metrics}>
          {m.metrics.map(([label, value], i) => (
            <div key={i}><dt>{label}</dt><dd className={tone(value, label)}>{format(value, label)}</dd></div>
          ))}
        </dl>
      )}
      {m.caveats && <p className={s.note}>{m.caveats}</p>}
      {chart && <ScoreChart chart={chart} />}
      {ranked && (
        <Results collapsed={!!chart && m.rows.length > 3} grid={{
          columns: ["#", "Team", m.metric_label ?? "Points"],
          rows: m.rows.map(r => [m.rows.findIndex(t => t.value === r.value) + 1, r.name, r.value]),
          truncated: false,
        }} />
      )}
      {!years.length && !!highlights.length && <ul className={s.highlights}>
        {highlights.map((v, i) => <li key={i}>{v}</li>)}
      </ul>}
      {m.explanation && m.explanation !== m.summary && !highlights.includes(m.explanation) &&
        <p className={s.copy}>{m.explanation}</p>}
      {m.trade_details?.map((trade, i) => <TradeBreakdown key={i} trade={trade} />)}
      {tables?.map((grid, i) => (
        <Results key={`${grid.simulation_year ?? ""}-${i}`} grid={grid}
          collapsed={(!grid.inline && !!grid.title) || (grid.columns.length <= 3 && matchesChart(grid, chart))} />
      ))}
      {m.validation_note && <p className={s.note}>{m.validation_note}</p>}
      {m.method && m.method !== m.explanation && (
        <details className={s.disclosure}>
          <summary><Info size={15} aria-hidden />How it’s calculated<ChevronDown size={15} aria-hidden /></summary>
          <p className={s.copy}>{m.method}</p>
        </details>
      )}
    </article>
  );
}
