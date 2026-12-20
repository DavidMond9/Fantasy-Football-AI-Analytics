import { useState } from "react";
import Image from "next/image";
import { ArrowRight, Eye, EyeOff, UserRound, LockKeyhole, ArrowUpRight, Ticket, Zap } from "lucide-react";
import { api } from "../lib/api";

export function Brand() {
  return <strong className="brand">
    <svg width="34" height="34" viewBox="0 0 40 40" aria-hidden="true">
      <rect width="40" height="40" rx="11" fill="var(--mint)" />
      <g transform="rotate(32 20 20)" fill="#0b1019">
        <path d="M20 3Q0 20 20 37Q40 20 20 3Z" />
        <path stroke="var(--mint)" strokeWidth="2" d="M20 12v16m-4-12h8m-8 4h8m-8 4h8" />
      </g>
    </svg>
    <span>League <em>IQ</em></span>
  </strong>;
}

export function Access({ done }: { done: () => Promise<void> }) {
  const [register, set] = useState(false);
  const [show, reveal] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  return (
    <main className="entry">
      <section className="poster">
        <Image src="/player.webp" fill unoptimized preload alt="" />
        <Brand />
        <div className="posterCopy">
          <div className="eyebrow">Fantasy football analytics</div>
          <h1>Know your league.<br/><em>Win the argument.</em></h1>
          <p>Dig into every matchup, draft and trade with answers backed by your league’s history.</p>
        </div>
      </section>
      <div className="authPanel">
        <form className="authForm"
          onSubmit={async (e) => {
            e.preventDefault();
            wait(true);
            fail("");
            try {
              await api("/auth/" + (register ? "register" : "login"),
                Object.fromEntries(new FormData(e.currentTarget)));
              await done();
            } catch (e) {
              fail((e as Error).message);
            } finally {
              wait(false);
            }
          }}>
          <div className="eyebrow">League IQ</div>
          <h2>{register ? "Create your account" : "Welcome back"}</h2>
          <p>{register ? "Join your league or start with a four-season demo." : "Sign in to explore your fantasy league."}</p>
          <label htmlFor="username">Username</label>
          <div className="inputBox"><UserRound size={18} />
            <input id="username" name="username" autoComplete="username" required
              pattern="[A-Za-z0-9_\-]{3,32}" title="Use 3–32 letters, digits, underscores or hyphens"
              placeholder={register ? "Choose a username" : "Enter your username"} />
          </div>
          <label htmlFor="password">Password</label>
          <div className="inputBox"><LockKeyhole size={18} />
            <input id="password" name="password" autoComplete={register ? "new-password" : "current-password"}
              type={show ? "text" : "password"} minLength={10} maxLength={128} required
              placeholder={register ? "At least 10 characters" : "Enter your password"} />
            <button type="button" className="icon" onClick={()=>reveal(!show)} aria-label={show ? "Hide password" : "Show password"}>
              {show ? <EyeOff size={18}/> : <Eye size={18}/>}
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            {busy ? "Please wait…" : register ? "Create account" : "Sign in"} <ArrowRight size={18}/>
          </button>
          <div className="authSwitch">
            {register ? "Already have an account?" : "New to League IQ?"}
            <button type="button" disabled={busy} onClick={()=>{set(!register);fail("");reveal(false)}}>
              {register ? "Sign in" : "Create account"}
            </button>
          </div>
        </form>
      </div>
    </main>
  );
}

export function Connect({
  run,
}: {
  run: (key: string, join?: boolean) => void;
}) {
  const [choices, list] = useState<{ id: string; name: string }[]>([]);
  const [status, report] = useState("");
  return (
    <section className="connect">
      <div className="eyebrow">Get started</div>
      <h1>Bring in your league</h1>
      <p>
        Use the latest Sleeper league ID to load linked NFL seasons. No password
        needed.
      </p>
      <form
        className="line"
        onSubmit={(e) => {
          e.preventDefault();
          run(String(new FormData(e.currentTarget).get("id")));
        }}
      >
        <input
          name="id"
          aria-label="Sleeper league ID"
          placeholder="Sleeper league ID"
          required
          pattern="[0-9]{1,24}"
        />
        <button className="primary">Import league</button>
      </form>
      <details>
        <summary>Find a league by Sleeper username</summary>
        <form
          className="line"
          onSubmit={async (e) => {
            e.preventDefault();
            const values = new FormData(e.currentTarget);
            report("Looking up leagues…");
            list([]);
            try {
              const leagues = await api<{ id: string; name: string }[]>(
                "/leagues/sleeper/user/" +
                  values.get("username") +
                  "/" +
                  values.get("year"),
              );
              list(leagues);
              report(leagues.length ? "" : "No leagues found.");
            } catch (e) {
              report((e as Error).message);
            }
          }}
        >
          <input
            name="username"
            aria-label="Sleeper username"
            pattern="[a-zA-Z0-9_]{1,40}"
            required
            placeholder="Username"
          />
          <input
            name="year"
            aria-label="NFL season"
            type="number"
            min={2000}
            max={2100}
            required
            defaultValue={new Date().getFullYear()}
          />
          <button className="secondary">Find</button>
        </form>
        <p>{status}</p>
        {choices.map((s) => (
          <button className="secondary" key={s.id} onClick={() => run(s.id)}>
            {s.name} · Import
          </button>
        ))}
      </details>
      <button className="demoLink" onClick={() => run("demo")}>
        <Zap size={17}/> Explore a four-season demo <ArrowUpRight size={16}/>
      </button>
      <h3><Ticket size={19}/> Have an invitation?</h3>
      <form
        className="line"
        onSubmit={(e) => {
          e.preventDefault();
          run(String(new FormData(e.currentTarget).get("code")), true);
        }}
      >
        <input
          required
          name="code"
          aria-label="Invitation code"
          placeholder="Invitation code"
        />
        <button className="secondary">Join league</button>
      </form>
    </section>
  );
}
