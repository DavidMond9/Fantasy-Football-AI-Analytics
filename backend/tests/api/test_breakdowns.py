import unittest
from contextlib import closing

from app.analytics.rankings import calculate, Plan
from app.fixtures.demo import sample
from app.api.presentation import present
from app.analytics.trades import ledger
from app.ai.warehouse import warehouse


class BreakdownTests(unittest.TestCase):
    def test_trade_starts_and_departure(self):
        data = sample()[0]
        data["transactions"] = [
            dict(id="a",type="trade",week=1,adds={"11":1,"99":2},drops={"11":2,"99":1}),
            dict(id="b",type="trade",week=3,adds={"11":3},drops={"11":1})]
        with closing(warehouse([data])) as db:
            teams = ledger(db)
        winner = teams[0]
        self.assertEqual(winner["team"], "Sunday Club")
        self.assertEqual([s["week"] for s in winner["received"][0]["starts"]], [2,3])
        self.assertEqual(winner["outgoing"], 0)
        self.assertEqual(sum(t["net"] for t in teams), 0)

    def test_unmatched_sum(self):
        m = dict(question="Who led?",summary="Scores",rows=[],display=1,
            evidence=[dict(id=1,columns=["Total"],rows=[[45]]),
                      dict(id=2,columns=["Points"],rows=[[21],[24]])],
            support=[dict(id=2,title="Contributions",sum_column="Points",total_column="Total")])
        self.assertEqual(present(m)["tables"][1]["verified"],45)
        m["evidence"][1]["rows"][0][0]=22
        self.assertIn("validation_note",present(m))
        self.assertEqual(len(present(m)["tables"]),1)

    def test_starter_summary(self):
        plan = Plan(metric="points",exclude_round=1,week=None,playoffs=False)
        result = calculate(sample()[0], plan)
        self.assertEqual(sum(r[-1] for r in result["breakdowns"][0]["rows"]),
                         result["rows"][0]["value"])

