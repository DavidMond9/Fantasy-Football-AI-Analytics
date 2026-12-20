import json
import unittest

from app.quality.answer_audit import measure


class AnswerAuditTest(unittest.TestCase):
    def test_metrics(self):
        item = dict(summary="private", evidence=[
            dict(id=1, columns=["points"], rows=[[10]]),
            dict(id=2, columns=["value"], rows=[[3], [7]])],
            display=1, support=[dict(id=2, title="Players", sum_column="value", total_column="points")])
        good = json.dumps(item)
        item["evidence"][0]["rows"] = [[12]]
        result = measure([(good,), (json.dumps(item),), ("invalid",), ('{"summary":"private"}',)])
        self.assertEqual(result["saved"], 4)
        self.assertEqual(result["unrenderable"], 1)
        self.assertEqual(result["hidden_breakdown"], 1)
        self.assertEqual(result["with_verified_sum"], 1)
        self.assertEqual(result["with_multiple_tables"], 1)
        self.assertEqual(result["with_rows_or_tables"], 2)
        self.assertNotIn("private", str(result))
