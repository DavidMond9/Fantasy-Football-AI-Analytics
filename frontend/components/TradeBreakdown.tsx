import { ChevronRight, CircleCheck } from "lucide-react";
import type { TradeDetail, TradePlayer } from "../lib/api";

import s from "./Answer.module.css";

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
    <section className={s.side} data-incoming={incoming}>
      <div className={s.sideTitle}>
        <strong>{incoming ? "Received" : "Sent away"}</strong>
        <b>{pts(total)}</b>
      </div>
      {players.length === 0 && <p>No players on this side.</p>}
      {players.map((player, i) => (
        <details key={i}>
          <summary>
            <ChevronRight size={14} aria-hidden />
            <span>
              {player.player}
              <span className={s.stint}>
                {player.year} · Wk {player.week} · {player.starts.length}{" "}
                {player.starts.length === 1 ? "start" : "starts"}
              </span>
            </span>
            <b>{pts(player.points)}</b>
          </summary>
          <div className={s.startList}>
            <span>
              {incoming ? "From" : "To"} {player.partner}
            </span>
            {player.starts.length === 0 && <span>No qualifying starts</span>}
            {player.starts.map((start) => (
              <div key={start.week}>
                Week {start.week}
                <b>{pts(start.points)}</b>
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
    <div className={s.trade}>
      <div className={s.tradeTotal}>
        <strong>{trade.team}</strong>
        <span>
          {pts(trade.incoming)} − {pts(trade.outgoing)} ={" "}
          <b className={trade.net < 0 ? s.loss : s.gain}>
            {trade.net > 0 ? "+" : ""}
            {pts(trade.net)} pts
          </b>
        </span>
      </div>
      <div className={s.tradeHint} data-ok={matches}>
        {matches ? (
          <>
            <CircleCheck size={14} /> Totals match weekly starts
          </>
        ) : (
          "Check totals · weekly scores differ"
        )}
      </div>
      <div className={s.tradeSides}>
        <Side players={trade.received} total={trade.incoming} incoming />
        <Side players={trade.sent} total={trade.outgoing} incoming={false} />
      </div>
      <div className={s.note}>
        Select a player for weekly points and trade partner. Trade weeks and
        playoffs excluded.
      </div>
    </div>
  );
}
