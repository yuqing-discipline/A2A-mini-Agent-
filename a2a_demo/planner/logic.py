from common.a2a import FIXED_COST, PER_PERSON_COST, validate_scenario


REQUIRED_ANALYSIS_FIELDS = (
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

INTEGER_ANALYSIS_FIELDS = (
    "people",
    "budget",
    "fixed_cost",
    "per_person_cost",
    "cost",
    "overage",
    "min_budget_required",
)


def _require_integer(analysis: dict, field: str) -> None:
    if type(analysis[field]) is not int:
        raise ValueError(f"analysis['{field}'] 必须是整数")


def build_plan(people: int, budget: int, analysis: dict) -> dict:
    validate_scenario(people, budget)

    if not isinstance(analysis, dict):
        raise ValueError("analysis 必须是字典")

    missing_fields = [field for field in REQUIRED_ANALYSIS_FIELDS if field not in analysis]
    if missing_fields:
        raise ValueError(f"analysis 缺少字段：{'、'.join(missing_fields)}")

    for field in INTEGER_ANALYSIS_FIELDS:
        _require_integer(analysis, field)
    if type(analysis["over_budget"]) is not bool:
        raise ValueError("analysis['over_budget'] 必须是布尔值")

    if analysis["people"] != people or analysis["budget"] != budget:
        raise ValueError("analysis 中的人数或预算与场景不一致")

    fixed_cost = analysis["fixed_cost"]
    per_person_cost = analysis["per_person_cost"]
    cost = analysis["cost"]
    over_budget = analysis["over_budget"]
    overage = analysis["overage"]
    max_people = analysis["max_people_within_budget"]

    if fixed_cost != FIXED_COST or per_person_cost != PER_PERSON_COST:
        raise ValueError("analysis 的成本参数与约定不一致")
    expected_cost = fixed_cost + per_person_cost * people
    if cost != expected_cost:
        raise ValueError("analysis.cost 与成本公式不一致")
    expected_max_people = (
        (budget - fixed_cost) // per_person_cost if budget >= fixed_cost else None
    )
    if max_people != expected_max_people:
        raise ValueError("analysis 中预算内最多人数与预算不一致")

    if analysis["min_budget_required"] != cost:
        raise ValueError("analysis 中最低所需预算与成本不一致")
    if over_budget != (cost > budget):
        raise ValueError("analysis 中超预算标记与成本、预算不一致")
    if overage != max(0, cost - budget):
        raise ValueError("analysis 中超支金额与成本、预算不一致")

    if over_budget:
        if budget >= fixed_cost:
            cost_at_max = fixed_cost + per_person_cost * max_people
            suggestions = [
                (
                    f"将人数从 {people} 人减至 {max_people} 人"
                    f"（减少 {people - max_people} 人），"
                    f"成本降至 {cost_at_max:,} 元，不超过预算"
                ),
                (
                    f"将预算从 {budget:,} 元提高至 {cost:,} 元"
                    f"（增加 {overage:,} 元）"
                ),
            ]
        else:
            suggestions = [
                (
                    f"将预算至少提高到 {fixed_cost:,} 元，"
                    "因为预算低于固定成本时即使 0 人也不可行"
                ),
                (
                    f"若保留当前 {people} 人，将预算提高到 {cost:,} 元"
                    f"（增加 {overage:,} 元）"
                ),
            ]

        conclusion = {
            "executable": False,
            "verdict": "不可执行（超预算）",
            "over_budget_amount": overage,
            "summary": (
                f"成本 {cost:,} 元，超出预算 {overage:,} 元，结论为不可执行。"
            ),
            "suggestions": suggestions,
        }
    else:
        conclusion = {
            "executable": True,
            "verdict": "可执行",
            "over_budget_amount": 0,
            "summary": (
                f"成本 {cost:,} 元，未超出预算 {budget:,} 元，结论为可执行。"
            ),
            "suggestions": [
                f"无需调整，预算剩余 {budget - cost:,} 元",
            ],
        }

    return {
        "scenario": {"people": people, "budget": budget},
        "analysis": dict(analysis),
        "conclusion": conclusion,
    }


def render_plan_text(plan: dict) -> str:
    scenario = plan["scenario"]
    analysis = plan["analysis"]
    conclusion = plan["conclusion"]

    suggestion_lines = []
    suggestions = conclusion["suggestions"]
    last_index = len(suggestions) - 1
    for index, suggestion in enumerate(suggestions):
        punctuation = "。" if index == last_index else "；"
        suggestion_lines.append(f"{index + 1}. {suggestion}{punctuation}")

    lines = [
        f"结论：{conclusion['verdict']}",
        f"场景：{scenario['people']} 人，预算 {scenario['budget']:,} 元",
        (
            f"成本：{analysis['cost']:,} 元"
            f"（固定成本 {analysis['fixed_cost']:,} 元 + "
            f"{analysis['per_person_cost']} 元/人 × {scenario['people']} 人）"
        ),
        f"超支金额：{conclusion['over_budget_amount']:,} 元",
        "建议：",
        *suggestion_lines,
    ]
    return "\n".join(lines)
