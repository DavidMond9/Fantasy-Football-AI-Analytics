"use client";

import { useState, useEffect, useRef } from "react";
import {
  Menu,
  X,
  MessageCircle,
  Users,
  RefreshCw,
  Plus,
  LogOut,
} from "lucide-react";
import { Access, Brand, Connect } from "../components/Access";
import { Chat } from "../components/Chat";
import { Records } from "../components/Records";
import { api, Session, Detail } from "../lib/api";

export default function Home() {
  const [session, set] = useState<Session>(),
    [ready, start] = useState(false),
    [id, select] = useState(""),
    [detail, show] = useState<Detail>(),
    [tab, view] = useState("Chat"),
    [busy, wait] = useState(""),
    [error, fail] = useState(""),
    [code, invite] = useState("");
  const menu = useRef<HTMLDialogElement>(null);
  const [chatBusy, lock] = useState(false);
  const space = session?.spaces.find((s) => s.id === id);
  async function run(label: string, task: () => Promise<void>) {
    wait(label);
    fail("");
    invite("");
    try {
      await task();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait("");
    }
  }
  async function open(key: string, year?: number) {
    const data = key
      ? await api<Detail>("/spaces/" + key + (year ? "?year=" + year : ""))
      : undefined;
    select(key);
    show(data);
    if (!year) {
      view("Chat");
    }
    menu.current?.close();
  }
  async function refresh(key?: string) {
    const s = await api<Session>("/session");
    set(s);
    await open(key ?? s.spaces[0]?.id ?? "");
  }
  useEffect(() => {
    refresh()
      .catch((e) => {
        if (e.message !== "Please sign in") fail(e.message);
      })
      .finally(() => start(true));
  }, []);
  function connect(key: string, join = false) {
    run(
      join ? "Joining league…" : "Loading seasons, lineups and draft history…",
      async () => {
        const result = await api<{ id: string }>(
          join ? "/join" : "/imports",
          join ? { code: key } : { league_id: key },
        );
        await refresh(result.id);
      },
    );
  }
  if (!ready)
    return (
      <main className="entry">
        <Brand />
      </main>
    );
  if (!session) return <Access done={() => refresh()} />;
  return (
    <main className="arena">
      <header className="top">
        <button
          className="plain icon"
          aria-label="League menu"
          onClick={() => menu.current?.showModal()}
        >
          <Menu size={21} />
        </button>
        <Brand />
        <div className="leagueName">{space?.name || "My leagues"}</div>
        {detail && tab !== "Chat" && (
          <>
            <button className="secondary" onClick={() => view("Chat")}>
              <MessageCircle size={16} /> Chat
            </button>
            <select
              aria-label="Season"
              value={detail.data.year}
              disabled={!!busy || chatBusy}
              onChange={(e) => {
                const y = e.target.value;
                if (Number(y) !== detail.data.year)
                  run("Loading…", () => open(id, Number(y)));
              }}
            >
              {detail.years.map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </>
        )}
      </header>
      <dialog
        ref={menu}
        className="drawer"
        aria-label="League menu"
        onClick={(e) => {
          if (
            e.target === menu.current &&
            e.clientX > e.currentTarget.getBoundingClientRect().right
          )
            menu.current?.close();
        }}
      >
        <div className="line">
          <Brand />
          <button
            className="plain icon"
            aria-label="Close menu"
            onClick={() => menu.current?.close()}
          >
            <X size={20} />
          </button>
        </div>
        <fieldset disabled={!!busy || chatBusy}>
          <small>MY LEAGUES</small>
          {session.spaces.map((s) => (
            <button
              key={s.id}
              className={s.id === id ? "selected" : "plain"}
              onClick={() => run("Opening…", () => open(s.id))}
            >
              {s.name}
              {s.source === "demo" ? " · Demo" : ""}
            </button>
          ))}
          <button className="plain" onClick={() => run("", () => open(""))}>
            <Plus size={16} /> Add or join
          </button>
          {space && detail && (
            <>
              <small>LEAGUE RECORDS</small>
              {[
                "Chat",
                "Standings",
                "Draft",
                "Keepers",
                "Lineups",
                "Transactions",
                "Scoring",
              ].map((t) => (
                <button
                  className={tab === t ? "selected" : "plain"}
                  key={t}
                  onClick={() => {
                    view(t);
                    menu.current?.close();
                  }}
                >
                  {t}
                </button>
              ))}
              <small>
                {detail.data.teams.length} TEAMS · {space.source.toUpperCase()}
              </small>
              <p>Updated {new Date(space.updated * 1000).toLocaleString()}</p>
              {space.admin && (
                <>
                  <button
                    className="plain"
                    onClick={() => connect(space.external)}
                  >
                    <RefreshCw size={16} /> Refresh data
                  </button>
                  <button
                    className="plain"
                    onClick={() =>
                      run("Creating invite…", async () =>
                        invite(
                          (
                            await api<{ code: string }>(
                              "/spaces/" + id + "/invite",
                              {},
                            )
                          ).code,
                        ),
                      )
                    }
                  >
                    <Users size={16} /> Invite member
                  </button>
                  {code && (
                    <p>
                      One use · expires in 24 hours <code>{code}</code>
                    </p>
                  )}
                </>
              )}
            </>
          )}
          <button
            className="plain"
            onClick={() =>
              run("Signing out…", async () => {
                await api("/session", undefined, "DELETE");
                await open("");
                set(undefined);
              })
            }
          >
            <LogOut size={16} /> Sign out · {session.username}
          </button>
          {busy && <p>{busy}</p>}
          {error && <p role="alert">{error}</p>}
        </fieldset>
      </dialog>
      {error && <p role="alert">{error}</p>}
      {busy && <p role="status">{busy}</p>}
      {detail && space && tab === "Chat" ? (
        <Chat
          key={id}
          detail={detail}
          session={session}
          space={id}
          lock={lock}
          append={(m) =>
            show((old) =>
              old === detail
                ? { ...detail, messages: [...detail.messages, m] }
                : old,
            )
          }
        />
      ) : (
        <div className="records">
          {detail && space ? (
            <Records tab={tab} data={detail.data} />
          ) : (
            <Connect run={connect} />
          )}
        </div>
      )}
    </main>
  );
}
