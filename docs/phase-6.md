# Schedule simulations and answer checks

In League chat, open Ideas and select **Simulate random schedules this season.**
You can also ask “Simulate random schedules in 2024 and 2026” and follow up with “What about 2025?”
In standard mode these exact questions run locally. Deep analysis and open-ended requests may use the model.

## Reading the chart

The bars show actual head-to-head wins minus expected wins. A gap of −2 means the team won two fewer games than expected against random opponents. Select a season above the result to switch the headline, chart, standings and expandable weekly matchup table together.

The calculation holds weekly scores fixed. Each week, every other team is an equally likely opponent. Repeats are allowed. The distribution counts every possible win, loss and tie path for each team independently. A tie adds half a win. The percentile columns are the first win totals where cumulative probability reaches 10% and 90%. Perfect-season odds require outright wins in every included week. A displayed 0% can reflect rounding.

These results describe imported regular-season weeks only. They exclude median bonuses and playoffs. They do not predict future games or simulate full-league playoff seeds. Missing weeks, duplicate scores and unpaired teams prevent a complete replay.

## Verification

A second calculation checks each team's cumulative distribution and reconciles all ranking values against the weekly scores. The open-ended answer checker also compares direct claims such as “Team A scored 120 points” with matching score rows when the evidence identifies a single subject and score column. This cannot establish that an arbitrary query answered the intended question.

Run `python -m unittest discover -s tests -t .` from backend and `node --test tests/chart.test.mjs` from frontend with Node 24. Run `npm run build` in frontend to check production compilation.

