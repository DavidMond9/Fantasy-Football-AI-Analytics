import Image from "next/image";
import { useLayoutEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowDown,
  Lightbulb, History, Dices, Trophy, ArrowLeftRight, ShieldCheck, X, LoaderCircle,
  Info,
  ArrowUpRight,
} from "lucide-react";
import { api, Detail, Message, Session } from "../lib/api";
import { Answer } from "./Answer";

export function Chat({
  session,
  space,
  detail,
  lock,
  append,
}: {
  session: Session;
  space: string;
  detail: Detail;
  lock: (b: boolean) => void;
  append: (m: Message) => void;
}) {
  const [text, set] = useState(""),
    [pending, wait] = useState(""),
    [error, fail] = useState("");
  const [deep, setDeep] = useState(false),
    [ideas, toggle] = useState(false),
    [history, browse] = useState(false),
    [jump, offer] = useState(false);
  const list = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null);
  const items = detail.messages;
  const busy = !!pending;
  const prompts = [...session.prompts];
  if (session.ai)
    prompts.splice(
      2,
      0,
      "Whose starters got the most red-zone targets?",
      "Who lost with a top-three weekly score?",
    );
  const cards = [
    { label: "Schedule luck", icon: Dices, question: prompts[0] },
    { label: "Draft value", icon: Trophy, question: "Who scored the most without first-round picks?" },
    { label: "Trade impact", icon: ArrowLeftRight, question: "Who gained the most net points from trades?" },
    { label: "Keepers", icon: ShieldCheck, question: "Which team got the most points from keepers?" },
  ];
  function bottom() {
    const el = list.current;
    if (el) el.scrollTop = el.scrollHeight;
  }
  useLayoutEffect(() => {
    bottom();
    const feed = list.current;
    const turn = feed?.querySelector<HTMLElement>(".turn:last-child");
    if (feed && turn && turn.offsetHeight > feed.clientHeight - 40) {
      feed.scrollTop +=
        turn.getBoundingClientRect().top -
        feed.getBoundingClientRect().top -
        14;
    }
    offer(false);
  }, [items.length, pending]);
  useLayoutEffect(() => {
    const el = input.current;
    if (el) {
      el.style.height = "auto";
      el.style.height = Math.min(140, el.scrollHeight) + "px";
    }
  }, [text]);
  async function send(raw: string) {
    const question = raw.trim();
    if (!question || busy) return;
    toggle(false);
    browse(false);
    wait(question);
    lock(true);
    fail("");
    set("");
    try {
      append(
        await api<Message>("/spaces/" + space + "/chat", {
          question,
          deep,
        }),
      );
    } catch (e) {
      fail((e as Error).message);
      set(question);
    } finally {
      wait("");
      lock(false);
      input.current?.focus();
    }
  }
  return (
    <section className="conversation" onKeyDown={e=>{if(e.key==="Escape"){browse(false);toggle(false)}}}>
      <div
        ref={list}
        className="feed"
        role="log"
        aria-label="League conversation"
        onScroll={(e) => {
          const el = e.currentTarget;
          offer(el.scrollHeight - el.scrollTop - el.clientHeight > 220);
        }}
      >
        <div className="thread">
          {!items.length && !busy && (
            <div className="welcomeChat">
              <div className="hero">
                <Image src="/stadium.webp" fill unoptimized preload alt=""/>
                <div className="heroText">
                  <div className="eyebrow">League chat</div>
                  <h1>Ask about<br/>your league.</h1>
                  <p>{detail.years.length > 1 ? "Compare seasons from " + Math.min(...detail.years) + " to " + Math.max(...detail.years) + "." : "Explore the " + detail.years[0] + " season."}</p>
                </div>
              </div>
              <div className="promptTitle"><h2>Start with a question</h2>
                <button onClick={()=>toggle(!ideas)}>More ideas <ArrowUpRight size={15}/></button>
              </div>
              <div className="starterGrid">
                {cards.map(({label,icon:Icon,question})=>(
                  <button key={label} onClick={()=>send(question)}>
                    <span><Icon size={17}/>{label}<ArrowUpRight size={16}/></span>
                    {question}
                  </button>
                ))}
              </div>
            </div>
          )}
          {items.map((m, i) => (
            <div className="turn" key={i} tabIndex={-1}>
              <div className="bubble">{m.question}</div>
              <Answer m={m} />
            </div>
          ))}
          {pending && (
            <div className="turn">
              <div className="bubble">{pending}</div>
              <div className="bot" role="status">
                <LoaderCircle className="spin" size={17} />
                Checking league stats…
              </div>
            </div>
          )}
        </div>
      </div>
      <div className="dock">
        {jump && (
          <button className="latest" onClick={bottom}>
            <ArrowDown size={15} /> Latest
          </button>
        )}
        {error && <p role="alert">{error}</p>}
        {history && (
          <div className="ideas" aria-label="Previous questions">
            <div className="optionsTitle">Previous questions<button className="icon" aria-label="Close history" onClick={()=>browse(false)}><X size={17}/></button></div>
            {[...items].reverse().map((item,index)=>(
              <button key={index} onClick={()=>{
                browse(false);
                const turn=list.current?.querySelectorAll<HTMLElement>(".turn")[items.length-1-index];
                turn?.focus({preventScroll:true});
                turn?.scrollIntoView({block:"start"});
              }}><span>{item.question}</span><ArrowUpRight size={15}/></button>
            ))}
          </div>
        )}
        {ideas && (
          <div className="ideas">
            <div className="optionsTitle">Question ideas<button className="icon" aria-label="Close ideas" onClick={()=>toggle(false)}><X size={17}/></button></div>
            {prompts.map((q) => (
              <button key={q} onClick={() => send(q)}>
                {q}
                <ArrowUpRight size={15} />
              </button>
            ))}
          </div>
        )}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
        >
          <textarea
            ref={input}
            rows={1}
            value={text}
            maxLength={600}
            readOnly={busy}
            onChange={(e) => set(e.target.value)}
            aria-label="Question"
            placeholder={
              session.ai
                ? "Ask about any season or compare years…"
                : "Ask a ranking question or pick an idea…"
            }
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                send(text);
              }
              if (e.key === "Escape") toggle(false);
            }}
          />
          <div className="tools">
            <button
              type="button"
              className="plain"
              aria-expanded={ideas}
              disabled={busy}
              onClick={() => {browse(false);toggle(!ideas)}}
            >
              <Lightbulb size={16} /> Ideas
            </button>
            {!!items.length && <button className="plain" type="button" aria-label="Previous questions" aria-expanded={history} onClick={()=>{toggle(false);browse(!history)}}>
              <History size={16}/><span>History</span>
            </button>}
            {session.ai && (
              <select
                aria-label="Analysis mode"
                disabled={busy}
                value={deep ? "deep" : "standard"}
                onChange={(e) => setDeep(e.target.value === "deep")}
              >
                <option value="standard">Standard</option>
                <option value="deep">Deep · higher cost</option>
              </select>
            )}
            <details>
              <summary aria-label="Chat privacy">
                <Info size={16} />
              </summary>
              <p>
                {session.ai ? "AI questions send selected league results and up to three prior exchanges to OpenAI." : "Built-in questions and local rankings are available. Other AI questions require an API key."} Standard shortcuts use the latest season. Ask for other years by name.
              </p>
            </details>
            <button
              className="send"
              aria-label="Send question"
              disabled={busy || !text.trim()}
            >
              <ArrowUp size={21} />
            </button>
          </div>
        </form>
      </div>
    </section>
  );
}
