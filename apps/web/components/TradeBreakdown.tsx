import { ChevronRight, CircleCheck } from "lucide-react";
import type { TradeDetail, TradePlayer } from "../lib/api";

function pts(n: number) {
  return n.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function Side({
  players,
  total,
  incoming,
}: {
  players: TradePlayer[];
  total: number;
  incoming: boolean;
}) {
  return (
    <section className={incoming ? "side received" : "side sent"}>
      <div className="sideTitle">
        <strong>{incoming ? "Received" : "Sent away"}</strong>
        <b>{pts(total)}</b>
      </div>
      {players.length === 0 && <p>No players on this side.</p>}
      {players.map((player, i) => (
        <details key={i}>
          <summary>
            <ChevronRight size={14} />
            <span>
              {player.player}
              <span className="stint">
                Wk {player.week} · {player.starts.length}{" "}
                {player.starts.length === 1 ? "start" : "starts"}
              </span>
            </span>
            <b>{pts(player.points)}</b>
          </summary>
          <div className="startList">
            <span>
              {player.year} · {incoming ? "From" : "To"} {player.partner}
            </span>
            {player.starts.length === 0 && <span>No qualifying starts</span>}
            {player.starts.map((s) => (
              <div key={s.week}>
                Week {s.week}
                <b>{pts(s.points)}</b>
              </div>
            ))}
          </div>
        </details>
      ))}
    </section>
  );
}

export function TradeBreakdown({ trade }: { trade: TradeDetail }) {
  const reconciles = (players: TradePlayer[], target: number) =>
    players.every(
      (p) =>
        Math.abs(p.starts.reduce((n, s) => n + s.points, 0) - p.points) <
        0.00501,
    ) &&
    players.reduce((n, p) => n + Math.round(p.points * 100), 0) ===
      Math.round(target * 100);
  const matches =
    reconciles(trade.received, trade.incoming) &&
    reconciles(trade.sent, trade.outgoing) &&
    Math.round(trade.incoming * 100) - Math.round(trade.outgoing * 100) ===
      Math.round(trade.net * 100);
  return (
    <div className="trade">
      <div className="tradeTotal">
        <strong>{trade.team}</strong>
        <span>
          {pts(trade.incoming)} − {pts(trade.outgoing)} ={" "}
          <b>
            {trade.net > 0 ? "+" : ""}
            {pts(trade.net)} pts
          </b>
        </span>
      </div>
      <div className="tradeHint">
        {matches ? (
          <>
            <CircleCheck size={14} /> Totals match weekly starts
          </>
        ) : (
          "Check totals · weekly scores differ"
        )}
      </div>
      <div className="tradeSides">
        <Side players={trade.received} total={trade.incoming} incoming />
        <Side players={trade.sent} total={trade.outgoing} incoming={false} />
      </div>
      <div className="note">
        Select a player for weekly points and trade partner. Trade weeks and
        playoffs excluded.
      </div>
    </div>
  );
}
