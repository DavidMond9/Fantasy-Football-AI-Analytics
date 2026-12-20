import unittest

from app.providers.opportunities import summarize
from app.api.presentation import present


class FantasyTests(unittest.TestCase):
    def test_opportunities(self):
        data = b"""season_type,play_type,week,posteam,two_point_attempt,qb_kneel,qb_spike,sack,yardline_100,rusher_player_id,receiver_player_id,passer_player_id,rush_attempt,pass_attempt,complete_pass,rush_touchdown,pass_touchdown,qtr,rushing_yards,receiving_yards
REG,pass,3,DAL,0,0,0,0,5,,X,Y,0,1,1,0,1,4,,5
REG,run,3,DAL,0,0,0,0,20,X,,,1,0,0,1,0,2,20,
REG,run,3,DAL,0,1,0,0,1,Y,,,1,0,0,0,0,4,-1,
POST,pass,3,DAL,0,0,0,0,2,,X,Y,0,1,1,0,1,4,,2
REG,no_play,3,DAL,0,0,0,0,1,X,,,1,0,0,1,0,4,1,
"""
        stats, weeks = summarize(data)
        self.assertEqual(weeks, {("DAL",3)})
        self.assertEqual(stats["X",3]["inside5_targets"],1)
        self.assertEqual(stats["X",3]["red_zone_carries"],1)
        self.assertEqual(stats["Y",3]["red_zone_passes"],1)
        self.assertEqual(stats["Y",3]["inside5_carries"],0)
        self.assertEqual(stats["X",3]["rushes_20plus"],1)

    def test_presentation(self):
        output = present(dict(question="Who led?", summary="Actual totals [2]", display=2, rows=[],
            evidence=[dict(id=1,sql="internal",columns=["check"],rows=[[0]]),
                      dict(id=2,sql="internal",columns=["manager","team_names","points_against"],
                           rows=[["M1","2024: Old,2025: Current",450.75]])]))
        self.assertEqual(output["tables"][0]["rows"], [["Current",450.75]])
        self.assertEqual(output["summary"],"Actual totals")
        self.assertNotIn("internal",str(output))

