import type { Message } from "./api";

type Chart = NonNullable<Message["chart"]>;
const metric = /\b(points?|pts|pf|pa|scores?|scored|allowed|wins?|losses|trades?|targets?|carries|yards?|receptions|touchdowns?|shortfall|margin|gain|difference|net)\b/i;
const metadata = /\b(id|ids|identifier|year|season|week|round|rank|position|place|date|number|slot|index|code)\b/i;

export function valid(chart: Chart) {
  const { labels, series } = chart;
  return labels.length >= 2 && labels.every(l => typeof l === "string" && l.trim()) &&
    new Set(labels).size === labels.length && series.length > 0 &&
    series.every(s => s.values.length === labels.length &&
      s.values.every(v => v === null || Number.isFinite(v)) &&
      s.values.filter(Number.isFinite).length >= 2);
}

export function chartFor(m: Message): Chart | undefined {
  if (m.validation?.status === "insufficient") return;
  if (m.chart) return valid(m.chart) ? m.chart : undefined;
  if (m.trade_details?.length) {
    const t = m.trade_details[0];
    if (m.trade_details.length > 1 || !Number.isFinite(t.incoming) || !Number.isFinite(t.outgoing)) return;
    return { title: "Trade points", labels: ["Received", "Sent away"],
      series: [{ name: "Points", values: [t.incoming, t.outgoing] }] };
  }
  if (m.rows.length) {
    const name = m.metric_label ?? "Points";
    if (/\b(id|ids|identifier|year|season|rank|number|index|code)\b/i.test(name.replaceAll("_", " "))) return;
    const chart = { title: name, labels: m.rows.map(r => r.name),
      series: [{ name, values: m.rows.map(r => r.value) }] };
    return valid(chart) ? chart : undefined;
  }

  // Only infer from the primary table. Supporting evidence can have a different scope.
  const inferred = infer(m.tables?.[0]);
  return inferred && valid(inferred) ? inferred : undefined;
}

// Metrics that make sense on the same axis. Never pair arbitrary numeric columns.
const comparisons = [
  ["actual", "expected"], ["actual", "adjusted"], ["original", "adjusted"],
  ["before", "after"], ["actual", "draft only"], ["actual", "projected"],
  ["starter", "bench"], ["points for", "points against"], ["pf", "pa"],
];

type Grid = NonNullable<Message["tables"]>[number];
const entities = /^(team|manager|player|starter|name|team name|player name|manager name)$/i;
const weekNumber = (v: unknown) => Number(/^(?:w(?:eek)?\s*)?([1-9]|1\d|2[0-2])$/i.exec(String(v))?.[1]);

function infer(grid: Grid): Chart | undefined {
  if (!grid || grid.truncated || grid.rows.length < 2) return;
  const { rows } = grid;
  const cols = grid.columns.map(c => c.replace(/[_-]+/g, " ").trim().replace(/\s+/g, " "));
  const keys = cols.map(c => c.toLowerCase());
  if (new Set(keys).size !== keys.length || rows.some(r => r.length !== cols.length)) return;
  if (keys.some((c, i) => /^(season|year)$/.test(c) && new Set(rows.map(r => r[i])).size > 1)) return;
  const w = keys.indexOf("week");
  const candidates = keys.map((key, i) => ({ key, i })).filter(({ key, i }) =>
    !metadata.test(key) && metric.test(key) && !/[%#]|\b(percent|pct|share|rate|percentile)\b/.test(key) &&
    rows.every(r => r[i] === null || Number.isFinite(r[i])) &&
    rows.filter(r => Number.isFinite(r[i])).length >= 2);
  if (!candidates.length) return;
  const gap = candidates.find(c => c.key === "win gap") ??
    candidates.find(c => /\b(net|gain|gained|difference|shortfall|margin|gap|delta)\b/.test(c.key));
  const primary = gap ?? candidates.find(c => /\b(points|pts|pf|scored)\b/.test(c.key)) ?? candidates[0];
  const selected = [primary.i];
  if (!gap) {
    for (const [left, right] of comparisons) {
      if (!primary.key.startsWith(left + " ") && !primary.key.startsWith(right + " ") &&
          primary.key !== left && primary.key !== right) continue;
      const suffix = primary.key.slice(primary.key.startsWith(left) ? left.length : right.length);
      const pair = [left, right].map(prefix => candidates.find(c => c.key === prefix + suffix));
      if (pair.every(Boolean)) {
        selected.splice(0, 1, ...pair.map(c => c!.i));
        break;
      }
    }
  }
  const year = grid.title?.match(/^(20\d\d) · Random schedules$/)?.[1];
  const title = primary.key === "win gap" ? (year ? year + " · " : "") + "Win gap (actual minus expected)" :
    selected.map(i => cols[i]).join(" vs ");
  const names = keys.map((key, i) => entities.test(key) ? i : -1)
    .filter(i => i >= 0 && rows.every(r => typeof r[i] === "string" && String(r[i]).trim()));
  const label = (i: number) => rows.map(r => String(r[i]).trim());
  const value = (row: Grid["rows"][number], i: number) => row[i] as number | null;
  if (w < 0) {
    const team = names.find(i => new Set(label(i)).size === rows.length);
    if (team === undefined) return;
    return { title, labels: label(team),
      series: selected.map(i => ({ name: cols[i], values: rows.map(r => value(r, i)) })) };
  }

  const weeks = [...new Set(rows.map(r => weekNumber(r[w])))].sort((a, b) => a - b);
  if (!weeks.every(Number.isFinite) || weeks.length < 2) return;
  const labels = weeks.map(n => "W" + n);
  // A line must always follow the same entity across weeks. Missing observations are gaps.
  const entity = names.find(i => new Set(label(i)).size > 1);
  if (keys.some((c, i) => entities.test(c) && !names.includes(i))) return;
  if (entity === undefined) {
    if (weeks.length !== rows.length) return;
    const ordered = [...rows].sort((a, b) => weekNumber(a[w]) - weekNumber(b[w]));
    return { title, labels, series: selected.map(i => ({
      name: cols[i], values: ordered.map(r => value(r, i)),
    })) };
  }
  const groups = new Map<string, Map<number, number | null>>();
  for (const row of rows) {
    const name = String(row[entity]).trim();
    const group = groups.get(name) ?? new Map<number, number | null>();
    const week = weekNumber(row[w]);
    if (group.has(week)) return;
    group.set(week, value(row, primary.i));
    groups.set(name, group);
  }
  if (groups.size > 4) return;
  return { title: cols[primary.i], labels, series: Array.from(groups, ([name, group]) => ({
    name, values: weeks.map(n => group.get(n) ?? null),
  })) };
}
