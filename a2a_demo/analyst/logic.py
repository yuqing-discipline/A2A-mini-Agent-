from common.a2a import FIXED_COST, PER_PERSON_COST, validate_scenario


def analyze_cost(people: int, budget: int) -> dict:
    validate_scenario(people, budget)

    cost = FIXED_COST + PER_PERSON_COST * people
    over_budget = cost > budget
    overage = max(0, cost - budget)
    max_people_within_budget = (
        (budget - FIXED_COST) // PER_PERSON_COST if budget >= FIXED_COST else None
    )

    return {
        "people": people,
        "budget": budget,
        "fixed_cost": FIXED_COST,
        "per_person_cost": PER_PERSON_COST,
        "cost": cost,
        "over_budget": over_budget,
        "overage": overage,
        "max_people_within_budget": max_people_within_budget,
        "min_budget_required": cost,
    }


def render_analysis_text(analysis: dict) -> str:
    cost = analysis["cost"]
    budget = analysis["budget"]
    overage = analysis["overage"]
    max_people = analysis["max_people_within_budget"]
    status = f"超预算 {overage:,} 元" if analysis["over_budget"] else "未超预算"
    if max_people is None:
        tail = f"预算低于固定成本 {analysis['fixed_cost']:,} 元，即使 0 人也不可执行。"
    else:
        tail = f"预算内最多 {max_people} 人。"
    return f"成本 {cost:,} 元，预算 {budget:,} 元，{status}；{tail}"
