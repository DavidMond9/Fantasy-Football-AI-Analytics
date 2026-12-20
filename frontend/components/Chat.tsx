import { useLayoutEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowDown,
  Lightbulb,
  ChartNoAxesCombined,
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
    <section className="conversation">
      <div
        ref={list}
        className="feed"
        role="log"
        aria-label="League conversation"
        onScroll={(e) => {
          const el = e.currentTarget;
          const latest = el.querySelector(".turn:last-child");
          offer(
            !!latest &&
              latest.getBoundingClientRect().top >
                el.getBoundingClientRect().bottom,
          );
        }}
      >
        <div className="thread">
          {!items.length && !busy && (
            <div className="welcomeChat">
              <ChartNoAxesCombined size={38} />
              <h1>Ask your league a question</h1>
              <p>
                {detail.years.slice().reverse().join(", ")} ·{" "}
                {detail.data.teams.length} teams · {detail.data.name}
              </p>
              <div>
                {prompts.slice(0, 4).map((q) => (
                  <button key={q} onClick={() => send(q)}>
                    {q}
                    <ArrowUpRight size={17} />
                  </button>
                ))}
              </div>
            </div>
          )}
          {items.map((m, i) => (
            <div className="turn" key={i}>
              <div className="bubble">{m.question}</div>
              <Answer m={m} />
            </div>
          ))}
          {pending && (
            <div className="turn">
              <div className="bubble">{pending}</div>
              <div className="bot" role="status">
                <ChartNoAxesCombined size={16} />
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
        {ideas && (
          <div className="ideas">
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
            readOnly={busy || !session.ai}
            onChange={(e) => set(e.target.value)}
            aria-label="Question"
            placeholder={
              session.ai
                ? "Ask about any season or compare years…"
                : "Pick a question from Ideas"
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
              onClick={() => toggle(!ideas)}
            >
              <Lightbulb size={16} /> Ideas
            </button>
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
                AI questions send selected league results and up to three prior
                exchanges to OpenAI. Standard shortcuts use the latest season.
                Ask for other years by name.
              </p>
            </details>
            <button
              className="send"
              aria-label="Send question"
              disabled={!session.ai || busy || !text.trim()}
            >
              <ArrowUp size={21} />
            </button>
          </div>
        </form>
      </div>
    </section>
  );
}
