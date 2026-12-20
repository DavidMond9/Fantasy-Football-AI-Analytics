# Historical analytics and model usage

## Deployment

Run commands in backend with the virtual environment active. The December 19 shared development deployment is already upgraded. For an existing PostgreSQL 15+ installation with migrations 0002 and 0003, use a schema owner for these commands.

```sh
python -m app.ai.usage --install
python -m app.commands.normalize --rehearse
python -m app.commands.normalize --apply
python -m app.commands.normalize
```

The last command verifies the installed views without changes. The installer checks each workspace and season independently and needs an imported season. Fresh SQLite imports through app.commands.migrate install 0004 and 0005 automatically. SQLite API startup creates its own usage table. A separate runtime role needs SELECT, INSERT and UPDATE on league_iq.model_usage. Keep direct database access restricted to trusted operators. Invoker views require the reader's underlying permissions and do not enforce workspace membership themselves.

## Querying league history

The private league_iq schema has these live views over existing season snapshots. Filter by space and year, using space alone for managers. Use roster_id within a season and manager_id across seasons. Do not join using names. Refreshing a snapshot updates the views without a second sync.

| View | Grain | Initial count |
|---|---|---:|
| fantasy_managers | One manager per workspace | 15 |
| fantasy_teams | One roster per season | 40 |
| fantasy_matchups | One side of a matchup including playoff rows | 690 |
| fantasy_lineups | Starter or bench observation | 11,642 |
| fantasy_roster_history | Weekly roster observation, no interpolation | 11,642 |
| fantasy_draft_picks | Selection | 660 |
| fantasy_keepers | Explicitly marked keeper | 20 |
| fantasy_transactions | Completed transaction | 1,519 |
| fantasy_trades | Trade | 74 |
| fantasy_trade_assets | Player or draft pick in a trade | 314 |
| fantasy_waivers | Waiver transaction, excluding free agency | 489 |

Chat continues to use a disposable query database built only from authorized snapshots. The model has no Supabase credentials. New workload fields are included in its nfl table. The private views provide direct reporting and a basis for later backend analysis.

## Evidence checks

Run `python -m app.commands.draft_repair` for a dry run against Sleeper. Use `--space ID` or `--league-id ID` if multiple imports exist. The optional `--apply` inserts supported missing draft_stats only, one season at a time. It never changes keeper flags, standings or existing stats. Review provider failures and recheck with app.quality.audit after any inserts.

The December 19 run found no eligible replacements for the 43 missing player-weeks. The 2023 roster 4 discrepancy occurs upstream too. Sleeper gives 1,692.32 standings points versus 1,693.32 summed weekly points without a reported override. Keep both totals labeled. All 20 imported keeper flags in 2026 matched explicit source flags. Earlier seasons did not supply enough flags to infer keeper status.

Run `python -m app.quality.nfl_history` to measure historical comparisons. Restrict to the regular season and players with four prior positive-snap appearances with known scores, the same observed NFL team and position, and at most one prior adjacent season. Bench appearances count toward history. Team, position and scoring changes limit comparability. Weekly injury notes do not confirm an exit.

| Year | Strict within-season four-game baseline | Workload including carryover | Comparable fantasy points |
|---|---:|---:|---:|
| 2023 | 392 | 392 | 392 |
| 2024 | 408 | 609 | 609 |
| 2025 | 437 | 633 | 633 |
| 2026 | 421 | 649 | 421 |

The existing injury replay keeps its own season-only method. For custom queries use usage_eligible for workload and cross_eligible for points. Cross-season medians can include earlier-year games even when the answer covers one year. The 2026 change in scoring blocks 228 workload comparisons from being used to estimate points. Try asking “In 2026, which starting receivers had the largest declines in target share against their previous four games, allowing comparable 2025 workload data? Show week, player, current share, median share, change in percentage points and number of prior-season games used.”

## Model usage

Run `python -m app.ai.usage` for today or `python -m app.ai.usage --day 2026-12-19` for a UTC date. The server records each model call, grouping calls by a random question ID. No question text, account names, responses or keys are stored in the ledger. Latency is per provider call. Completed provider calls can still produce an unsatisfactory answer.

Set these optional values in backend/.env and restart each backend using the shared project. Keep limits consistent across instances.

- AI_DAILY_CALL_LIMIT counts attempts across the entire database per UTC day. Blank is unlimited. Zero blocks all calls. A question can take several calls and stop partway through if the limit is reached. Failed requests still consume an attempt. Interrupted requests can remain pending. Built-in calculations remain available.
- AI_RATES_PER_MILLION accepts JSON such as `{"example-model":[2,0.5,10]}` with illustrative rates only. Use the exact model ID and current USD rates per million uncached input, cached input and output tokens. Missing prices leave estimates unknown. Prices are applied when the call finishes. Estimates cover only priced calls with usage returned and are not invoices or a dollar cap.

The usage table starts empty and cannot reconstruct prior provider bills. No live model calls were made during setup.
