import { useState } from "react";
import { ArrowRight, ChartNoAxesCombined } from "lucide-react";
import { api } from "../lib/api";

export function Brand() {
  return (
    <strong className="brand">
      <ChartNoAxesCombined size={25} /> League IQ
    </strong>
  );
}

export function Access({ done }: { done: () => Promise<void> }) {
  const [register, set] = useState(true),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  return (
    <main className="entry">
      <Brand />
      <div className="welcome">
        <section>
          <small>FANTASY FOOTBALL / LEAGUE ANALYTICS</small>
          <h1>
            Your league,
            <br />
            by the numbers.
          </h1>
          <p>
            Explore past seasons, compare draft picks and settle the debate with
            actual weekly scores.
          </p>
          <div className="example">
            <small>SAMPLE QUESTION</small>
            <h3>Who scored the most without first-round picks?</h3>
            {[81, 43, 66, 54, 88, 59, 72, 40, 60, 94, 64, 76].map((v, i) => (
              <i key={i} style={{ height: v }} />
            ))}
          </div>
        </section>
        <form
          className="card"
          onSubmit={async (e) => {
            e.preventDefault();
            wait(true);
            fail("");
            try {
              await api(
                "/auth/" + (register ? "register" : "login"),
                Object.fromEntries(new FormData(e.currentTarget)),
              );
              await done();
            } catch (e) {
              fail((e as Error).message);
            } finally {
              wait(false);
            }
          }}
        >
          <h2>{register ? "Create your account" : "Welcome back"}</h2>
          <label>
            Username
            <input
              name="username"
              autoComplete="username"
              required
              pattern="[A-Za-z0-9_\-]{3,32}"
              placeholder="3–32 letters, digits, _ or -"
            />
          </label>
          <label>
            Password
            <input
              name="password"
              autoComplete={register ? "new-password" : "current-password"}
              type="password"
              minLength={10}
              maxLength={128}
              required
              placeholder="At least 10 characters"
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy}>
            {register ? "Create account" : "Sign in"} <ArrowRight size={17} />
          </button>
          <button
            type="button"
            className="plain"
            onClick={() => {
              set(!register);
              fail("");
            }}
          >
            {register ? "Already registered? Sign in" : "Create a new account"}
          </button>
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
      <small>WORKSPACE SETUP</small>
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
        <button>Import league</button>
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
          <button>Find</button>
        </form>
        <p>{status}</p>
        {choices.map((s) => (
          <button className="secondary" key={s.id} onClick={() => run(s.id)}>
            {s.name} · Import
          </button>
        ))}
      </details>
      <button className="secondary" onClick={() => run("demo")}>
        Explore a four-season demo
      </button>
      <h3>Invited by a league member?</h3>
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
        <button>Join league</button>
      </form>
    </section>
  );
}
