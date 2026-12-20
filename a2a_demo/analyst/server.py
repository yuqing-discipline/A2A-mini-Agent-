import argparse
import logging
import os
from pathlib import Path

from analyst.logic import analyze_cost, render_analysis_text
from common.a2a import completed_task, new_id, parse_scenario
from common.http_utils import configure_utf8_stdio, run_service, setup_logging


def build_rpc_handler():
    logger = logging.getLogger("analyst")

    def handle(message: dict) -> dict:
        people, budget = parse_scenario(message)
        analysis = analyze_cost(people, budget)
        text = render_analysis_text(analysis)
        context_id = message.get("contextId") or new_id("ctx-")
        task_id = new_id("task-")
        logger.info(
            "核算完成 task=%s people=%s budget=%s cost=%s over_budget=%s",
            task_id, people, budget, analysis["cost"], analysis["over_budget"],
        )
        return completed_task(
            task_id=task_id,
            context_id=context_id,
            text=text,
            data=analysis,
            metadata={"service": "analyst", "pid": os.getpid(), "formula": "cost = 800 + 20 * people"},
            artifact_name="cost-analysis",
        )

    return handle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyst A2A 服务：成本核算")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("ANALYST_PORT", "8002")))
    args = parser.parse_args(argv)

    configure_utf8_stdio()
    logger = setup_logging("analyst")
    run_service(
        service_name="analyst",
        host=args.host,
        port=args.port,
        card_path=Path(__file__).with_name("agent-card.json"),
        rpc_handler=build_rpc_handler(),
        logger=logger,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
