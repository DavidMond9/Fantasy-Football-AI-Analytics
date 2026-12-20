import unittest
from unittest.mock import patch

from app.analytics.scenarios import best, scenario


class ReplayTests(unittest.TestCase):
    def test_flex_and_unique_starters(self):
        players = [("1","RB",10),("2","WR",25),("3","WR",18),("4","QB",40)]
        self.assertEqual(best(["FLEX","RB","WR"],players), [players[0],players[1],players[2]])
        self.assertIsNone(best(["RB","RB"],players))

    @patch("app.analytics.scenarios.supplements", return_value={(1,"q"):(12,"Weekly stats")})
    def test_draft_replay(self, supplement):
        s = dict(year=2026, teams=[dict(name="Blue",id=1),dict(name="Red",id=2)],
                 player_positions={"q":"QB"},positions=["QB","BN"],
                 picks=[dict(player="q",name="Anne",team=1,round=1,keeper=True,draft="d")],
                 games=[dict(team=k,week=1,matchup=1,points=k*5,playoff=False,
                             starters=[dict(player=str(k),name="Old",points=k*5)],bench=[])
                        for k in (1,2)])
        q = "What would Blue's record be with the original draft team?"
        result = scenario(q,[s])
        self.assertEqual(result["tables"][0]["rows"][0][-1],"L → W")
        self.assertEqual(result["metrics"][2][1],"+7.00")
        self.assertEqual(result["tables"][1]["rows"][0][2],"Anne (12.00)")
        supplement.return_value = {}
        self.assertIsNone(scenario(q,[s])["chart"]["series"][1]["values"][0])
        self.assertIsNone(scenario(q+" in 2024 and 2026",[s]))

