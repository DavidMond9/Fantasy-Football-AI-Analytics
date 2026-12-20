import unittest
from unittest.mock import patch

from app.analytics.impact import annotate, metrics, simulate
from app.providers.nfl import combine


class InjuryTests(unittest.TestCase):
    def test_join_by_ids(self):
        roster = dict(sleeper_id="99", gsis_id="g", pfr_id="p", week="3", team="NYG",
                      position="RB", status="ACT")
        snap = dict(week="3", pfr_player_id="p", offense_pct="0.14", offense_snaps="6",
                    defense_snaps="0", st_snaps="2", team="NYG", opponent="DAL")
        report = dict(week="3", gsis_id="g", report_status="Questionable", report_primary_injury="Foot")
        log = dict(week="3", player_id="g", team="NYG", targets="4")
        result = combine([roster], [snap], [report], [log])["99", 3]
        self.assertEqual((result["snap_share"], result["injury"], result["targets"]), (.14, "Foot", 4))

    def test_distinguish_snap_drop_from_injury(self):
        history = [(.8, 14), (.9, 18), (.65, 10)]
        row = dict(snap_share=.2, offense_snaps=8, nfl_position="RB",
                   practice_note="Not injury related - resting player")
        result = annotate(row, history, 3)
        self.assertEqual((result["snap_drop"], result["shortfall"], result["report_linked"]), (1,11,0))
        self.assertNotIn("snap_drop", annotate(row, history[:2], 0))
        self.assertNotIn("shortfall", annotate(dict(row, snap_share=None), history, 0))
        self.assertNotIn("shortfall", annotate(dict(row, snap_share=0), history, 0))
        self.assertEqual(annotate(dict(row, injury="Knee"), history, 3)["report_linked"], 1)

    def test_no_future_data_or_byes_in_baseline(self):
        games = [dict(week=w, starters=[dict(player="9", points=pts)], bench=[])
                 for w, pts in enumerate([10, 20, 0, 15, 2, 45], 1)]
        raw = {("9",w):dict(nfl_position="WR", snap_share=.1 if w==5 else .8, offense_snaps=10)
               for w in (1,2,4,5,6)}
        with patch("app.analytics.impact.lookup", return_value=raw):
            result = metrics(dict(year=2025,id="999",games=games))
        self.assertEqual(result["9",5]["shortfall"],13)
        self.assertNotIn(("9",3), result)

    def test_both_teams_and_tie(self):
        games = [dict(week=4, team=i, points=p, playoff=False, matchup=1)
                 for i,p in enumerate((100,105))]
        result = simulate(dict(games=games), {(4,0):10,(4,1):5}, {0:"A",1:"B"})
        self.assertEqual(result["rows"][0][-2:], ["110.00 vs 110.00", "Changed"])
        self.assertEqual(games[0]["points"],100)
