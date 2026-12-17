# Fantasy-Football-AI-Analytics

League IQ is a private fantasy football workspace for Sleeper NFL leagues. Create an account and try **Explore a four-season demo** without credentials. The demo contains fictional players and weekly scores.

## Start locally

Use Node 22+ and Python 3.11+ on Windows. Run these commands from the repo root in separate PowerShell windows. Skip the install and environment creation steps if already configured.

### API

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --env-file .env --reload
```

### Web

```powershell
cd apps/web
npm ci
npm run dev -- -H 127.0.0.1
```

Open http://127.0.0.1:3000. The Next.js proxy forwards /api to http://127.0.0.1:8000 by default. Set API_URL in apps/web/.env.local to override it. API docs are at http://127.0.0.1:8000/docs. State-changing requests require the X-League-IQ header set to 1.

## Import and share

1. Import the latest league ID or find a league by Sleeper username and season. The importer follows previous_league_id and saves a snapshot of each linked season. It cannot recover seasons from unlinked leagues.
2. Switch seasons to view records. Refresh data manually after games, stat corrections or transactions. Reimporting the same ID replaces the owner's snapshots in one transaction and retains chats. Older answers reflect the data when asked.
3. Create one invitation per member. Codes expire after 24 hours and are single-use. Members sign in and choose **Add or join**. A public league ID gives access to Sleeper data only. Separate imports by other accounts create separate workspaces. Invitations require access to the same running deployment.
4. Pick a built-in question or enable custom wording. All-seasons rankings group by Sleeper owner ID and display the most recent team name. A team without an owner is treated separately each year. Each member has one private chat per league showing their last 100 questions. Ask for a year, a range, nonconsecutive seasons or all-time results. Follow-ups can reuse the preceding time frame. New undated questions and standard shortcuts default to the latest import. The records season picker does not change chat history.

## Configuration

Keep secrets in apps/api/.env and restart the API after changes.

- **OPENAI_API_KEY** enables custom questions. OPENAI_ANALYST_MODEL defaults to gpt-6.2-sol. Deep selects gpt-6.3-astra and can cost more. Standard single-season shortcuts run locally. AI requests send the question, up to three previous exchanges, coverage and selected query results to OpenAI. These can include team names, player names and scores. Each question can make up to five Responses API calls. The app stores evidence with the answer.
- **SQLITE_PATH** defaults to league.sqlite3 in the API directory. Leave DATABASE_URL blank for this mode. For PostgreSQL, apply supabase/migrations/0002_workspace.sql once using a dedicated server role and set DATABASE_URL to the backend connection string. The app uses the private league_iq schema and its own accounts. The earlier 0001 public Supabase Auth prototype is unused. Never expose the private schema through PostgREST.
- **SECURE_COOKIES** should be 1 behind HTTPS. Sessions expire after seven days. Before opening registration publicly, configure HTTPS, rate limits, AI spending controls, backups, account recovery and a worker queue for long imports. Local mode binds to loopback.

## Supported calculations

Custom questions can use up to four read-only SQLite queries against a disposable copy of selected league data. The copy contains teams, games, all_play, lineups, picks, moves, pick_moves, rules and playoffs. It excludes account data and messages. Rankings show a compact table. Expand How it’s calculated to see the method. The API keeps SQL out of chat responses. No AI answer is guaranteed accurate. The latest scored week is based on the imported snapshot. Positions come from the Sleeper player directory and may differ from historical eligibility. Run python -m app.enrich LEAGUE_ID from apps/api to add position, slot and bid metadata to older imports without replacing their scores. Regular season is the default for scores. Excluding a draft round removes those players wherever they started, without substitutions. Keeper points use Sleeper flags. The importer does not infer missing keeper costs or custom eligibility rules. Ambiguous drafts and missing starter scores can block a calculation. Weeks in progress can change. Transactions cover completed moves returned for the queried NFL weeks. Player scores are fantasy lineup logs, not raw NFL play-by-play.

## NFL availability and playing time

League imports queue a background refresh of a shared public NFL SQLite cache (default nfl.sqlite3, configurable with NFL_CACHE). The API host needs persistent writable storage for this cache even when using Postgres. Within six hours the last successful import is reused. A failed download leaves previous data in place. To rebuild, run `python -m app.providers.nfl 2023 2024 2025 2026` in apps/api. Public [nflverse data](https://github.com/nflverse/nflverse-data/releases) supplies weekly rosters, injury reports, snap counts and weekly player stats. Matching uses Sleeper, GSIS and PFR IDs. Missing IDs, byes and unreported snaps leave gaps. Only selected rostered player-weeks are available to chat.

The starter snap report uses QB/RB/WR/TE offensive snap share compared with a rolling median of the last three to four positive-snap games with known league scoring that season. A sharp drop requires a baseline of at least 40%, a fall of at least 25 percentage points and a positive share at most half of baseline. The comparison uses same-week injury notes, including practice reports, excluding common rest and non-injury labels. Notes can predate kickoff. This screen misses some in-game injuries and zero-snap absences. It cannot establish causation. The what-if adds only positive shortfalls from typical scoring on flagged starts to both sides, without changing official results or schedule luck.

## Fantasy opportunities

The NFL refresh also summarizes play-by-play into weekly player opportunity counts. Red-zone plays start at or inside the 20, goal-line opportunities at or inside the five. Fourth-quarter carries and targets exclude overtime. Explosive rushes and catches gain 20 or more yards. The feed excludes no-plays, sacks, kneels, spikes and two-point attempts. These are usage indicators for rostered players. Official fantasy scores still come from Sleeper. Public play data comes from [nflverse](https://github.com/nflverse/nflverse-data/releases/tag/pbp).

## Modules and tests

- apps/api/app/providers contains Sleeper transport, history discovery and conversion to season snapshots.
- db, auth and spaces manage persistence, sessions, invitations, imports and private conversations.
- chat routes standard shortcuts to analytics. analyst runs the query loop and warehouse builds the isolated SQLite tables.
- apps/web/components contains account setup, chat and record tables. lib/api.ts holds the typed HTTP client.

```powershell
cd apps/api
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ../web
npm run build
```

Tests use temporary SQLite storage, mocked providers and fictional data. No live API key is required.
