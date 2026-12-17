import { useState } from "react";
import { ChartNoAxesCombined, ChevronDown } from "lucide-react";
import { Message } from "../lib/api";

type Grid = NonNullable<Message["tables"]>[number];

function format(value: string | number | null, column: string) {
  if (value === null) return "—";
  if (typeof value === "string") return value;
  const points = /point|pts|gap|margin|score|shortfall/i.test(column);
  return value.toLocaleString("en-US", {
    minimumFractionDigits: points ? 2 : 0,
    maximumFractionDigits: 2,
  });
}

function Scoreboard({ grid }: { grid: Grid }) {
  const [expanded, set] = useState(false);
  return (
    <div className="scoreboard">
      <div className="window">
        <table>
          <thead>
            <tr>
              {grid.columns.map((c, i) => (
                <th
                  key={i}
                  className={
                    typeof grid.rows[0]?.[i] === "number" ? "numeric" : ""
                  }
                >
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.rows.slice(0, expanded ? undefined : 5).map((r, i) => (
              <tr key={i}>
                {r.map((v, j) => (
                  <td
                    key={j}
                    className={typeof v === "number" ? "numeric" : ""}
                  >
                    {format(v, grid.columns[j])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {grid.rows.length > 5 && (
        <button className="plain expand" onClick={() => set(!expanded)}>
          {expanded ? "Show fewer" : "Show all " + grid.rows.length}
          <ChevronDown size={14} />
        </button>
      )}
      {grid.truncated && <small>Partial results</small>}
    </div>
  );
}

export function Answer({ m }: { m: Message }) {
  const ranked = m.rows.length > 0;
  const groups = m.tables ?? [];
  const headline =
    m.summary.length > 180 && groups.length ? "League results" : m.summary;
  const old = headline !== m.summary;
  const notes = [
    old ? m.summary : "",
    m.explanation,
    m.caveats && m.caveats.length > 130 ? m.caveats : "",
  ].filter(Boolean);
  return (
    <div className="response">
      <div className="bot">
        <ChartNoAxesCombined size={17} />
        League IQ
        <span className="answerYears">
          {m.years?.join(" · ") || (m.all_seasons ? "All seasons" : m.year)}
        </span>
      </div>
      <div className="headline">{headline}</div>
      {ranked && (
        <Scoreboard
          grid={{
            columns: ["#", "Team", m.metric_label ?? "Points"],
            rows: m.rows.map((r) => [
              m.rows.findIndex((t) => t.value === r.value) + 1,
              r.name,
              r.value,
            ]),
            truncated: false,
          }}
        />
      )}
      {groups.map((grid, i) =>
        grid.title ? (
          <details key={i}>
            <summary>{grid.title}</summary>
            <Scoreboard grid={grid} />
          </details>
        ) : (
          <Scoreboard key={i} grid={grid} />
        ),
      )}
      {m.caveats && m.caveats.length <= 130 && (
        <div className="note">{m.caveats}</div>
      )}
      {notes.length > 0 && (
        <details>
          <summary>How it’s calculated</summary>
          {notes.map((n, i) => (
            <p key={i}>{n}</p>
          ))}
        </details>
      )}
    </div>
  );
}
