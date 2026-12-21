export type Space = {
  id: string;
  name: string;
  admin: boolean;
  external: string;
  source: string;
  updated: number;
};
export type Session = {
  username: string;
  spaces: Space[];
  prompts: string[];
  ai: boolean;
  model: string;
};
export type TradePlayer = {
  player: string;
  year: number;
  week: number;
  partner: string;
  points: number;
  starts: { week: number; points: number }[];
};
export type TradeDetail = {
  team: string;
  incoming: number;
  outgoing: number;
  net: number;
  received: TradePlayer[];
  sent: TradePlayer[];
};
export type Message = {
  trade_details?: TradeDetail[];
  validation_note?: string;
  validation?: {
    status: "verified" | "estimated" | "partial" | "insufficient";
    reason: string;
  };
  question: string;
  metric_label?: string;
  metrics?: [string, number | string][];
  insights?: string[];
  refreshed?: boolean;
  method?: string;
  chart?: {
    title: string;
    labels: string[];
    series: { name: string; values: (number | null)[] }[];
  };
  explanation?: string;
  caveats?: string;
  tables?: {
    title?: string;
    inline?: boolean;
    simulation_year?: number;
    verified?: number;
    columns: string[];
    rows: (string | number | null)[][];
    truncated: boolean;
  }[];
  years?: number[];
  year?: number;
  all_seasons?: boolean;
  summary: string;
  rows: { name: string; value: number }[];
};
type Player = { player: string; name: string; points: number | null };
export type Season = {
  name: string;
  year: number;
  teams: {
    id: number;
    name: string;
    points: number;
    wins: number;
    losses: number;
    ties: number;
  }[];
  picks: {
    name: string;
    pick: number;
    round: number;
    team: number;
    keeper: boolean;
  }[];
  games: {
    team: number;
    week: number;
    points: number;
    playoff: boolean;
    starters: Player[];
    bench: Player[];
  }[];
  transactions: {
    week: number;
    type: string;
    teams: number[] | null;
    id: string;
  }[];
  scoring: Record<string, number> | null;
};
export type Detail = { data: Season; years: number[]; messages: Message[] };
export async function api<T>(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
): Promise<T> {
  const res = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-League-IQ": "1" },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  const result = await res.json().catch(() => null);
  if (!res.ok || !result)
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : "Request failed. Check the API and your inputs.",
    );
  return result;
}
