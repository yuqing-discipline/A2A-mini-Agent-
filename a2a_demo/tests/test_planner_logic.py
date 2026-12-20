import unittest

from analyst.logic import analyze_cost
from planner.logic import build_plan, render_plan_text


class TestPlannerLogic(unittest.TestCase):
    def test_18_people_and_1100_budget_plan(self):
        analysis = analyze_cost(18, 1100)
        plan = build_plan(18, 1100, analysis)

        self.assertEqual(plan["scenario"], {"people": 18, "budget": 1100})
        self.assertEqual(plan["analysis"], analysis)
        self.assertIs(plan["conclusion"]["executable"], False)
        self.assertEqual(plan["conclusion"]["verdict"], "不可执行（超预算）")
        self.assertEqual(plan["conclusion"]["over_budget_amount"], 60)
        self.assertEqual(
            plan["conclusion"],
            {
                "executable": False,
                "verdict": "不可执行（超预算）",
                "over_budget_amount": 60,
                "summary": "成本 1,160 元，超出预算 60 元，结论为不可执行。",
                "suggestions": [
                    "将人数从 18 人减至 15 人（减少 3 人），成本降至 1,100 元，不超过预算",
                    "将预算从 1,100 元提高至 1,160 元（增加 60 元）",
                ],
            },
        )

    def test_18_people_and_1100_budget_rendered_text(self):
        plan = build_plan(18, 1100, analyze_cost(18, 1100))
        expected = (
            "结论：不可执行（超预算）\n"
            "场景：18 人，预算 1,100 元\n"
            "成本：1,160 元（固定成本 800 元 + 20 元/人 × 18 人）\n"
            "超支金额：60 元\n"
            "建议：\n"
            "1. 将人数从 18 人减至 15 人（减少 3 人），成本降至 1,100 元，不超过预算；\n"
            "2. 将预算从 1,100 元提高至 1,160 元（增加 60 元）。"
        )

        self.assertEqual(render_plan_text(plan), expected)

    def test_15_people_and_1100_budget_is_executable(self):
        plan = build_plan(15, 1100, analyze_cost(15, 1100))
        conclusion = plan["conclusion"]

        self.assertIs(conclusion["executable"], True)
        self.assertEqual(conclusion["verdict"], "可执行")
        self.assertEqual(conclusion["over_budget_amount"], 0)
        self.assertEqual(len(conclusion["suggestions"]), 1)
        self.assertIn("无需调整", conclusion["suggestions"][0])
        self.assertIn("0 元", conclusion["suggestions"][0])

        rendered = render_plan_text(plan)
        self.assertIn("结论：可执行", rendered)
        self.assertIn("超支金额：0 元", rendered)
        self.assertTrue(rendered.endswith("1. 无需调整，预算剩余 0 元。"))

    def test_zero_people_and_700_budget_handles_none_max_people(self):
        analysis = analyze_cost(0, 700)
        self.assertIsNone(analysis["max_people_within_budget"])

        plan = build_plan(0, 700, analysis)
        conclusion = plan["conclusion"]

        self.assertIs(conclusion["executable"], False)
        self.assertEqual(conclusion["over_budget_amount"], 100)
        self.assertEqual(len(conclusion["suggestions"]), 2)
        self.assertIn("将预算至少提高到 800 元", conclusion["suggestions"][0])
        self.assertIn("0 人也不可行", conclusion["suggestions"][0])
        self.assertIn("800", conclusion["suggestions"][1])
        self.assertIn("100", conclusion["suggestions"][1])

    def test_rejects_scenario_mismatch(self):
        analysis = analyze_cost(18, 1100)

        with self.assertRaises(ValueError):
            build_plan(17, 1100, analysis)
        with self.assertRaises(ValueError):
            build_plan(18, 1000, analysis)

    def test_rejects_non_dict_analysis(self):
        for analysis in (None, [], "analysis"):
            with self.subTest(analysis=analysis):
                with self.assertRaises(ValueError):
                    build_plan(18, 1100, analysis)

    def test_rejects_each_missing_required_field(self):
        required_fields = (
            "people",
            "budget",
            "fixed_cost",
            "per_person_cost",
            "cost",
            "over_budget",
            "overage",
            "max_people_within_budget",
            "min_budget_required",
        )

        for field in required_fields:
            with self.subTest(field=field):
                analysis = analyze_cost(18, 1100)
                del analysis[field]
                with self.assertRaises(ValueError):
                    build_plan(18, 1100, analysis)

    def test_rejects_invalid_analysis_field_types(self):
        invalid_values = {
            "people": True,
            "budget": False,
            "fixed_cost": "800",
            "per_person_cost": "20",
            "cost": "1160",
            "over_budget": 1,
            "overage": True,
            "min_budget_required": "1160",
        }

        for field, invalid_value in invalid_values.items():
            with self.subTest(field=field):
                analysis = analyze_cost(18, 1100)
                analysis[field] = invalid_value
                people = 1 if field == "people" else 18
                budget = 1 if field == "budget" else 1100
                with self.assertRaises(ValueError):
                    build_plan(people, budget, analysis)

    def test_rejects_inconsistent_analysis_values(self):
        tampering_cases = [
            ("min_budget_required", 1100),
            ("over_budget", False),
            ("overage", 61),
            ("overage", -1),
        ]

        for field, value in tampering_cases:
            with self.subTest(field=field, value=value):
                analysis = analyze_cost(18, 1100)
                analysis[field] = value
                with self.assertRaises(ValueError):
                    build_plan(18, 1100, analysis)

    def test_rejects_invalid_max_people_when_over_budget(self):
        for max_people in (None, True, -1, 18, 19):
            with self.subTest(max_people=max_people):
                analysis = analyze_cost(18, 1100)
                analysis["max_people_within_budget"] = max_people
                with self.assertRaises(ValueError) as context:
                    build_plan(18, 1100, analysis)
                self.assertNotIsInstance(context.exception, TypeError)

    def test_rejects_tampered_cost_formula_and_constants(self):
        analysis = analyze_cost(18, 1100)
        analysis.update(
            cost=1000,
            min_budget_required=1000,
            over_budget=False,
            overage=0,
        )
        with self.assertRaises(ValueError):
            build_plan(18, 1100, analysis)

        for field, value in (("fixed_cost", 900), ("per_person_cost", 10)):
            with self.subTest(field=field):
                analysis = analyze_cost(18, 1100)
                analysis[field] = value
                with self.assertRaises(ValueError):
                    build_plan(18, 1100, analysis)

    def test_rejects_inconsistent_max_people_when_within_budget(self):
        cases = ((15, 1100, 14), (10, 1100, 10), (15, 1100, None))
        for people, budget, max_people in cases:
            with self.subTest(people=people, budget=budget, max_people=max_people):
                analysis = analyze_cost(people, budget)
                analysis["max_people_within_budget"] = max_people
                with self.assertRaises(ValueError):
                    build_plan(people, budget, analysis)


if __name__ == "__main__":
    unittest.main()
