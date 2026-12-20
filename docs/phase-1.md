# League IQ quality baseline

December 18, 2026 · One Supabase workspace · 10 teams · 2023–2026

## What to test first

Open [the review sheet](answer-review.html) locally in a browser. The 105 prompts cover nine categories. Start with #3, #7, #12, #17, then #96 and #97 together. Compare the scores with the references below. Try #61 for an example where the model needs to acknowledge the limits of weekly injury evidence.

Use the same mode and league snapshot for comparisons. Mark Pass only if the requested scope, calculations, evidence and explanation all check out. Mark Partial for omissions, Incorrect for wrong numbers or unsupported claims, Insufficient data for a genuine gap and Error for a failed request. Record the model, time and failure in Notes. Export the results before changing browsers. Do not commit private notes or answers.

## Independent regular-season checks

These values come directly from the weekly_scores and team_records views. Weekly totals use scored games. They provide spot checks against the chatbot, not independent confirmation that Sleeper imported every statistic correctly.

| Year | Low | High | Scores over 150 | Total points | Most wins |
|---|---:|---:|---:|---:|---:|
| 2023 | 71.06 | 183.56 | 19 | 17,294.32 | 11 |
| 2024 | 68.32 | 197.76 | 17 | 17,265.40 | 9 |
| 2025 | 74.84 | 204.06 | 33 | 18,345.72 | 9 |
| 2026 | 68.62 | 201.08 | 33 | 18,625.66 | 13 |

## Coverage

All 560 regular-season team scores matched starter sums within 0.01. All 40 records reconciled. One 2023 standings points total differs from the sum of weekly results by 1.00. Check for scoring adjustments before choosing a season points source. No recorded bench scores were missing. Only 2026 has keeper flags (20). Confirm earlier league rules and draft history before interpreting missing flags.

| Season | Offensive starts | Snap share present | Four prior games eligible | Linked weekly notes | Missing draft scores after supplements |
|---|---:|---:|---:|---:|---|
| 2023 | 980 | 976 | 621 | 199 | 7 WR |
| 2024 | 979 | 974 | 613 | 216 | 0 |
| 2025 | 1,119 | 1,112 | 692 | 195 | 14 QB, 14 WR |
| 2026 | 1,118 | 1,117 | 676 | 237 | 8 K |

Offensive starts cover QB, RB, WR and TE. Four-game eligibility uses the current snap-drop calculation and requires prior games in the same season. Early weeks often lack that history. Weekly notes cannot establish whether a player left a game due to injury.

Of 9,240 drafted player-weeks, 43 still lack scores. In 2026, one kicker score is missing in each of weeks 6–9 and 11–14. Check player IDs, byes, roster status and raw stats. Never fill unknowns with zero by default. A gap only affects replays requiring that player-week.

## Answer baseline

The current presentation code applied to 23 stored answers produced 19 with rows, trade details or tables, 19 with a method, 10 with multiple tables, and 3 with an explicitly verified supporting sum. These counts overlap. The audit uses saved answers before the history page refreshes legacy replays. It does not assess correctness, and it includes both built-in and model answers. The PostgreSQL database measured 109,844,147 bytes, excluding other projects and service usage.

The offline numerical benchmark passed 12 of 13 cases. One custom prompt was unsupported in offline mode. Multi-season cases exercise calculation functions via the answer dispatcher with explicit season inputs. They do not test model-driven year selection. No live model calls were made. Latency, model accuracy, consistency and token spend remain unmeasured.

## Reproduce

From backend with the virtual environment active, run the following commands separately. They print JSON. No API server or OpenAI key is needed.

```sh
python -m app.quality.audit
python -m app.quality.answer_audit
python -m app.quality.benchmark
```

The first two use DATABASE_URL or local SQLite. Use `--space ID` or `--league-id ID` for the first command if multiple workspaces exist. Use `--demo` for fictional league snapshots without NFL coverage. The second command is an operator-only aggregate across **all** accounts and workspaces. It reads saved answers and prints counts only. The third runs isolated fictional cases without Supabase. It exits nonzero on incorrect answers or errors and counts unsupported prompts separately. Recheck after imports or scoring corrections. Keep the review sheet's reference values tied to this snapshot.
