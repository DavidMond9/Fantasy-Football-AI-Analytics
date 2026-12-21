"use client";

import { useState, type KeyboardEvent } from "react";
import type { Message } from "../lib/api";
import { valid } from "../lib/chart";
import styles from "./ScoreChart.module.css";

type Chart = NonNullable<Message["chart"]>;
const colors = ["#c0fa62", "#66bdff", "#ccabff", "#ffd788"];
const week = /^W(?:eek)?\s*(\d{1,2})$/i;
const fmt = (v: number | null) => v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: 2 });

function navigate(event: KeyboardEvent<HTMLButtonElement>) {
  const row = event.currentTarget;
  const targets = Array.from(row.parentElement!.querySelectorAll("button"));
  const i = targets.indexOf(row);
  const next = ({ ArrowLeft: i - 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowDown: i + 1,
    Home: 0, End: targets.length - 1 } as Record<string, number>)[event.key];
  if (next === undefined) return;
  event.preventDefault();
  targets[next]?.focus();
}

export function ScoreChart({ chart }: { chart: Chart }) {
  if (!valid(chart)) return null;
  return <InteractiveChart key={JSON.stringify([chart.title, chart.labels, chart.series.map(s => s.name)])} chart={chart} />;
}

function InteractiveChart({ chart }: { chart: Chart }) {
  const [active, select] = useState<number | null>(null);
  const [hidden, hide] = useState<number[]>([]);
  const [expanded, expand] = useState(false);
  const { labels, series } = chart;
  const shown = series.map((s, i) => ({ ...s, color: colors[i % colors.length], i }))
    .filter(s => !hidden.includes(s.i));
  const weeks = labels.map(l => Number(week.exec(l)?.[1]));
  const weekly = weeks.every((w, i) => w > 0 && w <= 22 && (!i || w > weeks[i - 1]));
  const values = shown.flatMap(s => s.values).filter((v): v is number => v !== null);
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values) || (low ? 0 : 1);
  const scale = (v: number) => 100 * (v - low) / (high - low);
  const x = (i: number) => 100 * (weeks[i] - weeks[0]) / (weeks.at(-1)! - weeks[0]);
  const current = active !== null && active < labels.length ? active : null;
  const describe = (i: number) => (weekly ? "Week " + weeks[i] : labels[i]) + ", " +
    shown.map(s => s.name + " " + (s.values[i] == null ? "unavailable" : fmt(s.values[i]))).join(", ");
  const events = (i: number) => ({
    "aria-label": describe(i),
    onMouseEnter: () => select(i), onFocus: () => select(i), onClick: () => select(i),
    onKeyDown: (event: KeyboardEvent<HTMLButtonElement>) => {
      if (event.key === "Escape") select(null);
      else navigate(event);
    },
  });

  return (
    <figure className={styles.chart} onMouseLeave={() => select(null)} onBlur={() => select(null)}>
      <figcaption>{chart.title}</figcaption>
      {series.length > 1 && (
        <div className={styles.legend}>
          {series.map((s, i) => {
            const off = hidden.includes(i);
            return <button key={i} type="button" aria-pressed={!off} disabled={!off && shown.length === 1}
              onClick={() => hide(off ? hidden.filter(j => i !== j) : [...hidden, i])}>
              <i style={{ background: colors[i % colors.length] }} />{s.name}
            </button>;
          })}
        </div>
      )}
      {weekly ? (
        <div className={styles.plot}>
          {[0, 1, 2, 3, 4].map(t => (
            <div className={styles.tick} key={t} style={{ bottom: t * 25 + "%" }}>
              <span>{fmt(low + (high - low) * t / 4)}</span>
            </div>
          ))}
          {low < 0 && <div className={styles.zero} style={{ bottom: scale(0) + "%" }} />}
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {shown.map(s => (
              <path key={s.i} fill="none" stroke={s.color} strokeWidth="2.5" vectorEffect="non-scaling-stroke"
                strokeLinecap="round" strokeLinejoin="round"
                d={s.values.map((v, i) => v === null ? "" :
                  (s.values[i - 1] == null || weeks[i] !== weeks[i - 1] + 1 ? "M" : "L") +
                  x(i) + " " + (100 - scale(v))).join(" ")} />
            ))}
          </svg>
          {weeks.map((w, i) => (
            <button type="button" key={w} {...events(i)} data-active={current === i}
              className={styles.cursor} style={{ left: x(i) + "%", width: 100 / (weeks.at(-1)! - weeks[0]) + "%" }}>
              {shown.map(s => s.values[i] !== null && (
                <i key={s.i} style={{ bottom: scale(s.values[i]) + "%", background: s.color }} />
              ))}
              {(i === 0 || i === weeks.length - 1 || (current === i) ||
                (weeks.length <= 9 || (i % 2 === 0 && i < weeks.length - 2))) &&
                <span>{w}</span>}
            </button>
          ))}
          {current !== null && (
            <div role="tooltip" className={styles.tip} style={x(current) > 50 ? { left: 0 } : { right: 0 }}>
              <strong>Week {weeks[current]}</strong>
              {shown.map(s => <div key={s.i}><span>{s.name}</span><b style={{ color: s.color }}>{fmt(s.values[current])}</b></div>)}
            </div>
          )}
        </div>
      ) : (
        <div className={styles.bars}>
          {labels.slice(0, expanded ? undefined : 10).map((label, i) => (
            <button type="button" key={i} {...events(i)} className={styles.row} data-active={current === i}>
              <span>{label}</span>
              <span className={styles.tracks}>
                {shown.map(s => {
                  const v = s.values[i];
                  return <span className={styles.track} key={s.i}>
                    {v !== null && <i style={{ left: Math.min(scale(v), scale(0)) + "%",
                      width: Math.abs(scale(v) - scale(0)) + "%",
                      background: v < 0 ? "#ff887e" : s.color }} />}
                    {low < 0 && <em style={{ left: scale(0) + "%" }} />}
                  </span>;
                })}
              </span>
              <span className={styles.values}>
                {shown.map(s => <b key={s.i} style={{ color: s.values[i] != null && s.values[i] < 0 ? "#ff998e" : s.color }}>
                  {fmt(s.values[i])}</b>)}
              </span>
              {current === i && <span role="tooltip" className={styles.barTip}>{describe(i)}</span>}
            </button>
          ))}
        </div>
      )}
      {weekly ? <div className={styles.axis}>Week</div> : labels.length > 10 &&
        <button type="button" className={styles.more} aria-expanded={expanded} onClick={() => expand(!expanded)}>
          {expanded ? "Show fewer" : "Show all " + labels.length}
        </button>}
    </figure>
  );
}
