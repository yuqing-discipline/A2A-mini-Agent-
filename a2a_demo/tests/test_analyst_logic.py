import unittest

from analyst.logic import analyze_cost, render_analysis_text


class TestAnalyzeCost(unittest.TestCase):
    def test_18_people_and_1100_budget(self):
        result = analyze_cost(18, 1100)
        expected = {
            "people": 18,
            "budget": 1100,
            "fixed_cost": 800,
            "per_person_cost": 20,
            "cost": 1160,
            "over_budget": True,
            "overage": 60,
            "max_people_within_budget": 15,
            "min_budget_required": 1160,
        }

        self.assertEqual(result, expected)
        self.assertIs(result["over_budget"], True)
        self.assertEqual(result["overage"], 60)
        self.assertEqual(result["max_people_within_budget"], 15)

    def test_15_people_and_1100_budget(self):
        result = analyze_cost(15, 1100)

        self.assertEqual(result["cost"], 1100)
        self.assertIs(result["over_budget"], False)
        self.assertEqual(result["overage"], 0)
        self.assertEqual(result["max_people_within_budget"], 15)

    def test_zero_people_and_700_budget(self):
        result = analyze_cost(0, 700)

        self.assertEqual(result["cost"], 800)
        self.assertIs(result["over_budget"], True)
        self.assertEqual(result["overage"], 100)
        self.assertIsNone(result["max_people_within_budget"])
        self.assertEqual(result["min_budget_required"], 800)

    def test_zero_people_and_800_budget(self):
        result = analyze_cost(0, 800)

        self.assertEqual(result["cost"], 800)
        self.assertIs(result["over_budget"], False)
        self.assertEqual(result["overage"], 0)
        self.assertEqual(result["max_people_within_budget"], 0)
        self.assertEqual(result["min_budget_required"], 800)

    def test_invalid_inputs_raise_value_error(self):
        invalid_cases = [
            (-1, 1100),
            (18, -1),
            (18.0, 1100),
            (True, 1100),
            (False, 1100),
            ("18", 1100),
            (18, None),
            (18, True),
        ]

        for people, budget in invalid_cases:
            with self.subTest(people=people, budget=budget):
                with self.assertRaises(ValueError):
                    analyze_cost(people, budget)

    def test_render_analysis_text(self):
        over_budget_text = render_analysis_text(analyze_cost(18, 1100))
        self.assertEqual(
            over_budget_text,
            "成本 1,160 元，预算 1,100 元，超预算 60 元；预算内最多 15 人。",
        )

        within_budget_text = render_analysis_text(analyze_cost(15, 1100))
        self.assertIn("未超预算", within_budget_text)
        self.assertIn("预算内最多 15 人", within_budget_text)

        below_fixed_cost_text = render_analysis_text(analyze_cost(0, 700))
        self.assertIn(
            "预算低于固定成本 800 元，即使 0 人也不可执行。",
            below_fixed_cost_text,
        )


if __name__ == "__main__":
    unittest.main()
