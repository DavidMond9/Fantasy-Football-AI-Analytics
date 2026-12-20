# Fantasy-Football-AI-Analytics

League IQ is a private fantasy football workspace for Sleeper NFL leagues. Create an account and try **Explore a four-season demo** without credentials. The demo contains fictional players and weekly scores.

## Repository layout

- `frontend/` holds the Next.js app, components and typed API client.
- `backend/` holds FastAPI, chat tools, data providers, local configuration and tests.
- `database/migrations/` holds the private Supabase schema and reporting views.
- `docs/` holds testing instructions, prompts and audit reports.

When updating an existing checkout, move your ignored API .env, SQLite files and any frontend .env.local into the corresponding new folders. Create a new Python virtual environment in backend. Run commands from the repository root unless otherwise specified.

## Start locally

Use Node 22+ and Python 3.11+ on Windows. Run these commands from the repo root in separate PowerShell windows. Skip the install and environment creation steps if already configured.

### API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --env-file .env --reload
```

### Web

```powershell
cd frontend
npm ci
npm run dev -- -H 127.0.0.1
```

Open http://127.0.0.1:3000. The Next.js proxy forwards /api to http://127.0.0.1:8000 by default. Set API_URL in frontend/.env.local to override it. API docs are at http://127.0.0.1:8000/docs. State-changing requests require the X-League-IQ header set to 1.

## Import and share

1. Import the latest league ID or find a league by Sleeper username and season. The importer follows previous_league_id and saves a snapshot of each linked season. It cannot recover seasons from unlinked leagues.
2. Switch seasons to view records. Refresh data manually after games, stat corrections or transactions. Reimporting the same ID replaces the owner's snapshots in one transaction and retains chats. Older answers reflect the data when asked.
3. Create one invitation per member. Codes expire after 24 hours and are single-use. Members sign in and choose **Add or join**. A public league ID gives access to Sleeper data only. Separate imports by other accounts create separate workspaces. Both members must use APIs connected to the same database.
4. Pick a built-in question or enable custom wording. All-seasons rankings group by Sleeper owner ID and display the most recent team name. A team without an owner is treated separately each year. Each member has one private chat per league showing their last 100 questions. Ask for a year, a range, nonconsecutive seasons or all-time results. Follow-ups can reuse the preceding time frame. New undated questions and standard shortcuts default to the latest import. The records season picker does not change chat history.

## Share an existing workspace through Supabase

Run the transfer once from the owner's machine. Use a separate Supabase development project for shared testing. The app keeps its existing accounts and password hashes. No Supabase Auth setup is needed.

1. Stop the API and any import jobs. Back up both SQLite files. From backend with the virtual environment activated, run `python -m app.commands.migrate` to validate the local workspace and NFL cache. It reads SQLITE_PATH and NFL_CACHE from .env. Both files are required.
2. In the [Supabase dashboard](https://supabase.com/dashboard), choose the project, then Connect and the [Session pooler](https://supabase.com/docs/guides/database/connecting-to-postgres) URI on port 5432. Replace the password placeholder with the URL-encoded database password. Save the URI as SUPABASE_MIGRATION_URL in backend/.env. Leave DATABASE_URL empty during the transfer. Keep both variables server-side.
3. Run `python -m app.commands.migrate --rehearse`. This creates the private schema from 0002 through 0005, copies the rows, compares their hashes with SQLite and rolls back. Check counts before running `python -m app.commands.migrate --apply` to commit. A differing nonempty destination table aborts the transaction. This is a one-time copy. Later edits do not sync back to SQLite.
4. Set DATABASE_URL to the runtime PostgreSQL URI, remove SUPABASE_MIGRATION_URL and restart the API. Use a dedicated login with USAGE on league_iq, SELECT/INSERT/UPDATE/DELETE on its app tables and TEMPORARY on the database. Keep migration credentials private. In Supabase, select the league_iq schema to inspect team_records and weekly_scores. Keep this schema out of the exposed API schemas.
5. Sign in again and check the four seasons for this league. Sessions and unused invites are excluded. Generate a new **Invite member** code. The collaborator registers on the shared API and uses **Add or join** with the code. A separate Sleeper import creates another workspace. An account created in their own SQLite database stays local.
6. For a collaborator running just the web app, set API_URL in frontend/.env.local to the shared HTTPS API and restart Next.js. For backend development use separate credentials for a development database. Anyone with direct database read access can read private messages. An app invite alone only allows access to that member's own chats.

To revert before accepting new writes, clear DATABASE_URL and restart with the original SQLite files. After new shared writes, reconcile changes before reverting.

## Analytics and usage tracking

See [Phase 2 setup and results](docs/phase-2.md) for the 11 private analytics views, historical workload comparisons, draft diagnostics and optional daily model limit. Existing PostgreSQL installations should run `python -m app.ai.usage --install` and `python -m app.commands.normalize --apply` from backend before restarting. The shared development project has already been upgraded.

## Chat calculations

Try “Rank managers by points against across 2024 and 2026.” Then ask “What about 2025?” to repeat the ranking in the new season. “Largest drops in target share among WRs in 2026” compares starting wide receivers with their previous four qualifying games.

Standard mode can answer simple rankings and workload questions locally. The backend/app/ai package resolves season ranges, selects tools and builds ranked results. The model can request a final calculation or gather its tables as evidence before requesting further analysis. Queries run on scoped, read-only copies. A failed or repeated calculation returns feedback to the model within the existing call limit. If the limit runs out, usable intermediate rows are labeled partial. Earlier-year workloads can inform a baseline without adding those seasons to the leaderboard.

Use `python -m unittest discover -s tests -p test_orchestration.py` from backend for offline routing, recovery and follow-up tests. These use mocked provider responses. Test real model choices separately with the review sheet.

## Answer validation

New chat answers include an expandable check label. Numbers checked means the stated check passed. Rankings are recalculated from imported league records. Trade totals are reconciled against listed starts. Model-generated totals are checked against retrieved values and explicitly linked breakdowns. A matching number alone cannot prove the model chose the right player, filters or question.

Replays are estimates, even when the arithmetic checks out. Partial results identify missing evidence. Insufficient evidence means the requested figures could not be established. If the model reports contradictory figures, it gets one correction opportunity within the existing request budget. The API withholds unresolved contradictions before saving a reply. Older answers keep their original content unless recalculated.

Run `python -m unittest discover -s tests/validation` from backend to run only the validation tests. To monitor model usage, run `python -m app.ai.usage`.

## Quality checks

See the [Phase 1 coverage and benchmark report](docs/phase-1.md) for read-only audit commands. Open [the manual answer review](docs/answer-review.html) locally to score 105 prompts in the app. The HTML file makes no network requests. Custom questions sent through League IQ can incur model charges.

## Configuration

Keep secrets in backend/.env and restart the API after changes.

- **OPENAI_API_KEY** enables custom questions. OPENAI_ANALYST_MODEL defaults to gpt-6.2-sol. Deep selects gpt-6.3-astra and can cost more. Standard single-season shortcuts run locally. AI requests send the question, up to three previous exchanges, coverage and selected query results to OpenAI. These can include team names, player names and scores. Each question can make up to six Responses API calls in standard mode or eight in deep mode. The app stores evidence with the answer.
- **SQLITE_PATH** defaults to league.sqlite3 in the API directory. Leave DATABASE_URL blank for this mode. For PostgreSQL, follow the migration steps below. The app uses the private league_iq schema and its own accounts. The earlier 0001 public Supabase Auth prototype is unused. Never expose the private schema through PostgREST.
- **SECURE_COOKIES** should be 1 behind HTTPS. Sessions expire after seven days. Before opening registration publicly, configure HTTPS, rate limits, AI spending controls, backups, account recovery and a worker queue for long imports. Local mode binds to loopback.

## Supported calculations

Custom questions can use up to five read-only SQLite queries in standard mode or seven in deep mode against a disposable copy of selected league data. The copy contains teams, games, all_play, lineups, picks, moves, pick_moves, rules and playoffs. It excludes account data and messages. Rankings show a compact table. Expand How it’s calculated to see the method. The API keeps SQL out of chat responses. No AI answer is guaranteed accurate. The latest scored week is based on the imported snapshot. Positions come from the Sleeper player directory and may differ from historical eligibility. Run python -m app.commands.enrich LEAGUE_ID from backend to add position, slot and bid metadata to older imports without replacing their scores. Regular season is the default for scores. Excluding a draft round removes those players wherever they started, without substitutions. Keeper points use Sleeper flags. The importer does not infer missing keeper costs or custom eligibility rules. Ambiguous drafts and missing starter scores can block a calculation. Weeks in progress can change. Transactions cover completed moves returned for the queried NFL weeks. Player scores are fantasy lineup logs, not raw NFL play-by-play.

## NFL availability and playing time

League imports queue a background refresh of public NFL data. PostgreSQL deployments share the league_iq cache tables. SQLite deployments use nfl.sqlite3, configurable with NFL_CACHE. Within six hours the last successful import is reused. A failed download leaves previous data in place. To rebuild, run `python -m app.providers.nfl 2023 2024 2025 2026` in backend. Public [nflverse data](https://github.com/nflverse/nflverse-data/releases) supplies weekly rosters, injury reports, snap counts and weekly player stats. Matching uses Sleeper, GSIS and PFR IDs. Missing IDs, byes and unreported snaps leave gaps. Only selected rostered player-weeks are available to chat.

The starter snap report uses QB/RB/WR/TE offensive snap share compared with a rolling median of the last three to four positive-snap games with known league scoring that season. A sharp drop requires a baseline of at least 40%, a fall of at least 25 percentage points and a positive share at most half of baseline. The comparison uses same-week injury notes, including practice reports, excluding common rest and non-injury labels. Notes can predate kickoff. This screen misses some in-game injuries and zero-snap absences. It cannot establish causation. The what-if adds only positive shortfalls from typical scoring on flagged starts to both sides, without changing official results or schedule luck.

## Fantasy opportunities

The NFL refresh also summarizes play-by-play into weekly player opportunity counts. Red-zone plays start at or inside the 20, goal-line opportunities at or inside the five. Fourth-quarter carries and targets exclude overtime. Explosive rushes and catches gain 20 or more yards. The feed excludes no-plays, sacks, kneels, spikes and two-point attempts. These are usage indicators for rostered players. Official fantasy scores still come from Sleeper. Public play data comes from [nflverse](https://github.com/nflverse/nflverse-data/releases/tag/pbp).

## Modules and tests

The backend entry point remains `app.main:app`. Backend modules live under `backend/app/`.

| Package | Responsibility |
|---|---|
| api | Authentication, league discovery, workspaces, invitations, response formatting |
| ai | Chat, season selection, tools, model requests, isolated queries and usage tracking |
| analytics | Rankings, luck, trades, injury estimates and replay calculations |
| validation | Independent ranking, evidence and scenario checks before saving answers |
| providers | Sleeper, nflverse, scoring supplements and cache access |
| storage | Database sessions, connection settings and schema initialization |
| commands | Migration, normalization, draft repair and enrichment commands |
| quality | Coverage reports, saved answer audits and offline benchmarks |
| fixtures | Fictional demo seasons |

Test modules are grouped under `backend/tests/`. Frontend components live in `frontend/components/` and the HTTP client in `frontend/lib/api.ts`.

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ../frontend
npm run build
```

Tests use temporary SQLite storage, mocked providers and fictional data. To include the migration and invitation test, set LEAGUE_IQ_TEST_DATABASE_URL to a local PostgreSQL URI with database creation privileges. The test creates and drops its own database. No live API key is required.
