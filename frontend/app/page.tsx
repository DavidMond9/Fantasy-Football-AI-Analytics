"use client";

import { useState, useEffect, useRef } from "react";
import {
  Menu,
  X,
  MessagesSquare, Trophy, ClipboardList, ShieldCheck, LayoutGrid, ArrowLeftRight, SlidersHorizontal, ChevronDown, ChevronLeft, Check,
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
  const [collapsed, collapse] = useState(false);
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
  const navigation = [
    ["Chat", MessagesSquare], ["Standings", Trophy], ["Draft", ClipboardList],
    ["Keepers", ShieldCheck], ["Lineups", LayoutGrid], ["Transactions", ArrowLeftRight],
    ["Scoring", SlidersHorizontal],
  ] as const;
  const disabled = !!busy || chatBusy;
  if (!ready) return <main className="splash"><Brand /></main>;
  if (!session) return <Access done={() => refresh()} />;

  const sidebar = <>
    <div className="sideBrand">
      <Brand/>
      <button className="icon mobile" aria-label="Close navigation" onClick={()=>menu.current?.close()}><X size={20}/></button>
    </div>
    <div className="sideScroll">
      {!!session.spaces.length && (
        <label className="leaguePicker">
          <span className="caption">League</span>
          <span className="leagueSelect">
            <span className="leagueMark">{space?.name.slice(0,1).toUpperCase() || "＋"}</span>
            <select value={id} disabled={disabled} aria-label="Choose league"
              onChange={e=>{const key=e.target.value;run("Opening league…",()=>open(key))}}>
              {!id && <option value="" disabled>Select league</option>}
              {session.spaces.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            <ChevronDown size={16}/>
          </span>
        </label>
      )}
      <button className="sideItem add" disabled={disabled} onClick={()=>run("",()=>open(""))}><Plus size={17}/> Add or join league</button>
      {space && detail && <>
        <nav aria-label="League navigation">
          <span className="caption">Workspace</span>
          {navigation.map(([name,Icon])=>
            <button className="sideItem" key={name} aria-current={tab===name?"page":undefined} disabled={disabled}
              onClick={()=>{view(name);menu.current?.close()}}>
              <Icon size={18}/> {name==="Chat"?"League chat":name}
            </button>)}
        </nav>
        {space.admin && <div className="manage">
          <span className="caption">Manage</span>
          <button className="sideItem" disabled={disabled} onClick={()=>connect(space.external)}>
            <RefreshCw size={17}/> Refresh data
          </button>
          <button className="sideItem" disabled={disabled} onClick={()=>run("Creating invite…",async()=>
            invite((await api<{code:string}>("/spaces/"+id+"/invite",{})).code))}>
            <Users size={17}/> Invite member
          </button>
          {code && <div className="invite" role="status"><Check size={14}/> One use · 24 hours<code>{code}</code></div>}
        </div>}
        <div className="lastSync">Updated {new Date(space.updated*1000).toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"})}</div>
      </>}
      {busy && <p className="mobile" role="status">{busy}</p>}
      {error && <p className="mobile" role="alert">{error}</p>}
    </div>
    <div className="profile">
      <span className="avatar">{session.username.slice(0,2).toUpperCase()}</span>
      <b>{session.username}</b>
      <button className="icon" disabled={disabled} title="Sign out" aria-label="Sign out" onClick={()=>run("Signing out…",async()=>{
        await api("/session",undefined,"DELETE");
        await open("");
        set(undefined)
      })}><LogOut size={18}/></button>
    </div>
  </>;
  return (
    <main className={collapsed?"arena collapsed":"arena"}>
      <aside className="sidebar">{sidebar}</aside>
      <dialog ref={menu} className="drawer" aria-label="League menu" onClick={e=>{
        if(e.target===menu.current && e.clientX>e.currentTarget.getBoundingClientRect().right) menu.current.close()
      }}>{sidebar}</dialog>
      <section className="workspace">
        <header className="top">
          <button className="icon mobile" aria-label="League menu" onClick={()=>menu.current?.showModal()}><Menu size={21}/></button>
          <button className="icon desktop" aria-label={collapsed?"Show navigation":"Hide navigation"} onClick={()=>collapse(!collapsed)}>
            {collapsed?<Menu size={19}/>:<ChevronLeft size={19}/>}
          </button>
          <div className="heading"><b>{space?.name || "My leagues"}</b>
            {space && detail && <span>{space.source==="demo"?"Demo":"Sleeper"} · {detail.data.teams.length} teams</span>}
          </div>
          {detail && (tab==="Chat"?<div className="scope"><span/> {detail.years.length} {detail.years.length===1?"season":"seasons"} loaded</div>:
            <>
              <button className="backChat" onClick={()=>view("Chat")} aria-label="League chat"><MessagesSquare size={17}/><span>Chat</span></button>
              <select className="season" aria-label="Season" value={detail.data.year} disabled={disabled} onChange={e=>{
                const year=Number(e.target.value);run("Loading season…",()=>open(id,year))
              }}>{detail.years.map(y=><option key={y}>{y}</option>)}</select>
            </>)}
        </header>
        {error && <div className="banner" role="alert">{error}</div>}
        {busy && <div className="banner" role="status">{busy}</div>}
        {detail && space && tab==="Chat" ? (
          <Chat key={id} detail={detail} session={session} space={id} lock={lock}
            append={m=>show(old=>old===detail?{...detail,messages:[...detail.messages,m]}:old)} />
        ) : (
          <div key={tab} className="records">
            {detail && space ? <Records tab={tab} data={detail.data}/> :
              <fieldset className="setup" disabled={disabled}><Connect run={connect}/></fieldset>}
          </div>
        )}
      </section>
    </main>
  );
}
