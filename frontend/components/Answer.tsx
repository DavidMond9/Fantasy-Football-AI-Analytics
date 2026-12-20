import { useState } from "react";
import { ChartNoAxesCombined, ChevronDown } from "lucide-react";
import { Message } from "../lib/api";
import { ScoreChart, chartFor } from "./ScoreChart";
import { TradeBreakdown } from "./TradeBreakdown";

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
  const [expanded, set] = useState(grid.rows.length <= 10);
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
      {grid.rows.length > 10 && (
        <button className="plain expand" onClick={() => set(!expanded)}>
          {expanded ? "Show fewer" : "Show all " + grid.rows.length}
          <ChevronDown size={14} />
        </button>
      )}
      {grid.truncated && <small>Partial results</small>}
    </div>
  );
}

const checkLabels = {
  verified: "Numbers checked",
  estimated: "Estimate",
  partial: "Partial results",
  insufficient: "Insufficient evidence",
};

export function Answer({ m }: { m: Message }) {
  const ranked = m.rows.length > 0;
  const groups = m.tables ?? [];
  const chart = chartFor(m);
  return (
    <div className="response">
      <div className="bot">
        <ChartNoAxesCombined size={17} />
        League IQ
        <span className="answerYears">
          {m.years?.join(" · ") || (m.all_seasons ? "All seasons" : m.year)}
        </span>
      </div>
      <div className="headline">{m.summary}</div>
      {m.validation && (
        <details className="answerCheck" data-status={m.validation.status}>
          <summary>{checkLabels[m.validation.status]}</summary>
          <p>{m.validation.reason}</p>
        </details>
      )}
      {m.refreshed && (
        <div className="note">
          Recalculated from the latest imported lineups
        </div>
      )}
      {m.metrics && (
        <div className="metrics">
          {m.metrics.map(([name, value]) => (
            <div key={name}>
              <span>{name}</span>
              <b>{value}</b>
            </div>
          ))}
        </div>
      )}
      {m.caveats && <p className="note">{m.caveats}</p>}
      {chart && <ScoreChart chart={chart} />}
      {m.insights?.map((v, i) => (
        <p key={i} className="insight">
          {v}
        </p>
      ))}
      {m.explanation && <p className="insight">{m.explanation}</p>}
      {m.trade_details?.map((trade, i) => (
        <TradeBreakdown key={i} trade={trade} />
      ))}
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
        grid.inline ? (
          <section className="support" key={i}>
            <strong>{grid.title}</strong>
            <Scoreboard grid={grid} />
            {grid.verified !== undefined && (
              <div className="note">
                ✓ Adds up to {format(grid.verified, "points")}
              </div>
            )}
          </section>
        ) : grid.title ? (
          <details key={i}>
            <summary>{grid.title}</summary>
            <Scoreboard grid={grid} />
          </details>
        ) : (
          <Scoreboard key={i} grid={grid} />
        ),
      )}
      {m.validation_note && <div className="note">{m.validation_note}</div>}
      {m.method && (
        <details>
          <summary>How it’s calculated</summary>
          <p>{m.method}</p>
        </details>
      )}
    </div>
  );
}
