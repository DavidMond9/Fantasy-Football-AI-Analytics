import { useState } from "react";
import type { Message } from "../lib/api";
type Chart = NonNullable<Message["chart"]>;

export function chartFor(m: Message): Chart | undefined {
  if (m.chart) return m.chart;
  if (m.trade_details?.length) {
    const t = m.trade_details[0];
    return {
      title: "Trade points",
      labels: ["Received", "Sent away"],
      series: [{ name: "Points", values: [t.incoming, t.outgoing] }],
    };
  }
  if (m.rows.length > 1)
    return {
      title: m.metric_label ?? "Points",
      labels: m.rows.map((r) => r.name),
      series: [
        {
          name: m.metric_label ?? "Points",
          values: m.rows.map((r) => r.value),
        },
      ],
    };
  for (const grid of m.tables ?? []) {
    if (grid.rows.length < 2) continue;
    const labels = grid.columns.findIndex((c) =>
      /^(player|team|manager|starter|week|season|opponent|name|team name|player name|year)$/i.test(
        c,
      ),
    );
    const scores = grid.columns
      .map((c, i) => ({ c, i }))
      .filter(
        ({ c, i }) =>
          i !== labels &&
          !/^(#|rank|place|id|week|year|season|games|starts|matchups|position)$/i.test(
            c,
          ) &&
          grid.rows.every((r) => typeof r[i] === "number" || r[i] === null) &&
          grid.rows.some((r) => typeof r[i] === "number"),
      );
    if (labels < 0 || !scores.length) continue;
    const metric =
      scores.find(({ c }) => /net|gain|difference|gap|shortfall/i.test(c)) ??
      scores[scores.length - 1];
    return {
      title: metric.c,
      labels: grid.rows.map(
        (r) =>
          (/^week$/i.test(grid.columns[labels]) ? "W" : "") +
          String(r[labels] ?? "—"),
      ),
      series: [
        {
          name: metric.c,
          values: grid.rows.map((r) => r[metric.i] as number | null),
        },
      ],
    };
  }
}

function fmt(n: number) {
  return n.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

export function ScoreChart({ chart }: { chart: Chart }) {
  const [index, select] = useState(0);
  const values = chart.series
    .flatMap((s) => s.values)
    .filter((x): x is number => x !== null);
  if (!values.length) return null;
  const max = Math.max(...values, 1),
    min = Math.min(0, ...values);
  const left = (v: number) => (100 * (v - min)) / (max - min);
  const active = Math.min(index, chart.labels.length - 1);
  const weekly =
    chart.labels.length >= 3 && chart.labels.every((l) => /^W\d+$/.test(l));
  return (
    <figure className="scoreChart">
      <figcaption>{chart.title}</figcaption>
      {weekly ? (
        <div>
          <div className="graphLegend">
            <b>{chart.labels[active]}</b>
            {chart.series.map((s) => (
              <span key={s.name}>
                {s.name} <b>{s.values[active]?.toFixed(2) ?? "—"}</b>
              </span>
            ))}
          </div>
          <div className="plot">
            {chart.labels.map((label, i) => (
              <button
                key={i}
                type="button"
                aria-pressed={active === i}
                aria-label={
                  label +
                  " " +
                  chart.series
                    .map((s) => s.name + " " + (s.values[i] ?? "unknown"))
                    .join(", ")
                }
                onClick={() => select(i)}
                onFocus={() => select(i)}
                onMouseEnter={() => select(i)}
              >
                {chart.series.map((s, j) => {
                  const v = s.values[i];
                  return v === null ? null : (
                    <span
                      key={j}
                      style={{
                        bottom: Math.min(left(v), left(0)) + "%",
                        height: Math.abs(left(v) - left(0)) + "%",
                      }}
                    />
                  );
                })}
                <small>{label.slice(1)}</small>
              </button>
            ))}
          </div>
          <div className="axis">Week · Select a week for scores</div>
        </div>
      ) : (
        chart.labels.slice(0, 10).map((label, i) => {
          const v = chart.series[0].values[i];
          return (
            <div className="barRow" key={i}>
              <span title={label}>{label}</span>
              <div>
                {v !== null && (
                  <div
                    style={{
                      left: Math.min(left(v), left(0)) + "%",
                      width: Math.abs(left(v) - left(0)) + "%",
                      background: v < 0 ? "#ffb98c" : undefined,
                    }}
                  />
                )}
              </div>
              <b>{v === null ? "—" : fmt(v)}</b>
            </div>
          );
        })
      )}
      {!weekly && chart.labels.length > 10 && (
        <div className="note">First 10 shown</div>
      )}
    </figure>
  );
}
