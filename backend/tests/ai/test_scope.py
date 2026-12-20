import unittest

from app.ai.scope import resolve_scope


class ScopeTests(unittest.TestCase):
    seasons = [2026, 2023, 2025, 2024]

    def test_explicit(self):
        for text, expected in [
            ("2026 vs 2024 and 2024", [2024, 2026]),
            ("2024–26", [2024, 2025, 2026]),
            ("between 2023 and 2025", [2023, 2024, 2025]),
            ("2023 through 2026 excluding 2025", [2023, 2024, 2026]),
            ("since 2024", [2024, 2025, 2026]),
            ("2023-2024 and 2026", [2023, 2024, 2026]),
            ("Who scored 2025 points?", None),
            ("Rank teams by 2024 points against", [2024]),
            ("Who had over 2023.5 PF?", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(resolve_scope(text, [], self.seasons), expected)

    def test_relative(self):
        for text, expected in [
            ("This season versus last season", [2025, 2026]),
            ("Past three seasons", [2024, 2025, 2026]),
            ("Last 2 completed seasons", [2024, 2025]),
            ("Previous year", [2025]),
            ("All-time wins", sorted(self.seasons)),
            ("League history except 2024", [2023, 2025, 2026]),
            ("last 3 seasons without first-round picks", [2024, 2025, 2026]),
        ]:
            with self.subTest(text=text):
                self.assertEqual(resolve_scope(text, [], self.seasons), expected)

    def test_unavailable(self):
        available = [{"year": 2026}, {"year": 2024}]
        self.assertEqual(resolve_scope("2022 and 2024", [], available), [2022, 2024])
        self.assertEqual(resolve_scope("last year", [], available), [2025])
        self.assertEqual(resolve_scope("last 3 years", [], available), [2024, 2025, 2026])
        self.assertEqual(resolve_scope("all seasons", [], available), [2024, 2026])

    def test_followup(self):
        history = [{"question": "Compare 2024 and 2026", "years": [2026, 2024], "answer": "2025"}]
        for text in ("Why?", "What about bench points?", "Show me the players", "How did they do?"):
            self.assertEqual(resolve_scope(text, history, self.seasons), [2024, 2026])
        self.assertEqual(resolve_scope("Exclude 2026", history, self.seasons), [2024])
        self.assertEqual(resolve_scope("What about last year?", history, self.seasons), [2025])
        self.assertIsNone(resolve_scope("Rank teams by wins.", history, self.seasons))
        self.assertIsNone(resolve_scope("Show the highest scoring week", history, self.seasons))
        self.assertEqual(resolve_scope("Why?", ["Who won in 2024?"], self.seasons), [2024])
        self.assertEqual(resolve_scope("Why?", [{"years": "all"}], self.seasons), sorted(self.seasons))
        self.assertIsNone(resolve_scope("Why?", [], self.seasons))
