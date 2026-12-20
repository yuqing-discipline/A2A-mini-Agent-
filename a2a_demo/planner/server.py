import argparse
import json
import logging
import os
from pathlib import Path

from common.a2a import (
    ERR_UPSTREAM,
    RpcError,
    completed_task,
    has_skill,
    make_user_message,
    new_id,
    parse_scenario,
    rpc_request,
    task_data,
)
from common.http_utils import (
    HttpCallError,
    configure_utf8_stdio,
    ensure_loopback,
    http_get_json,
    http_post_json,
    run_service,
    setup_logging,
)
from planner.logic import build_plan, render_plan_text


def fetch_analyst_card(analyst_url: str, logger: logging.Logger) -> tuple[dict, str, str]:
    base = analyst_url.rstrip("/")
    card_url = base + "/.well-known/agent-card.json"
    try:
        _, card = http_get_json(card_url, timeout=3.0)
    except HttpCallError as exc:
        raise RpcError(ERR_UPSTREAM, f"无法获取 Analyst 能力卡：{exc}", {"url": card_url}) from exc
    logger.info("获取 Analyst 能力卡：\n%s", json.dumps(card, ensure_ascii=False, indent=2))
    if not isinstance(card, dict) or not has_skill(card, "cost-analysis"):
        raise RpcError(ERR_UPSTREAM, "Analyst 能力卡缺少 cost-analysis 技能", {"card_url": card_url})
    rpc_url = (card.get("url") or base).rstrip("/") + "/"
    try:
        ensure_loopback(rpc_url)
    except ValueError as exc:
        raise RpcError(ERR_UPSTREAM, f"Analyst 能力卡 URL 不合法：{exc}") from exc
    return card, rpc_url, card_url


def build_rpc_handler(analyst_url: str, logger: logging.Logger):
    def handle(message: dict) -> dict:
        people, budget = parse_scenario(message)
        context_id = message.get("contextId") or new_id("ctx-")
        _, rpc_url, card_url = fetch_analyst_card(analyst_url, logger)

        downstream_message = make_user_message(
            people, budget, context_id=context_id, text=f"请核算：{people} 人，预算 {budget} 元。"
        )
        request_payload = rpc_request(new_id("req-"), downstream_message)
        logger.info("→ Analyst 请求：\n%s", json.dumps(request_payload, ensure_ascii=False, indent=2))
        try:
            _, response = http_post_json(rpc_url, request_payload, timeout=10.0)
        except HttpCallError as exc:
            raise RpcError(ERR_UPSTREAM, f"调用 Analyst 失败：{exc}", {"url": rpc_url}) from exc
        logger.info("← Analyst 响应：\n%s", json.dumps(response, ensure_ascii=False, indent=2))

        if not isinstance(response, dict) or "error" in response:
            detail = response.get("error") if isinstance(response, dict) else response
            raise RpcError(ERR_UPSTREAM, f"Analyst 返回错误：{detail}")
        result = response.get("result")
        status = result.get("status") if isinstance(result, dict) else None
        if not isinstance(result, dict) or result.get("kind") != "task" or not isinstance(status, dict) or status.get("state") != "completed":
            raise RpcError(ERR_UPSTREAM, "Analyst 返回的任务结构不合法")

        try:
            analysis = task_data(result)
            plan = build_plan(people, budget, analysis)
        except ValueError as exc:
            raise RpcError(ERR_UPSTREAM, f"Analyst 返回数据不一致：{exc}") from exc

        text = render_plan_text(plan)
        result_metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
        trace = {
            "context_id": context_id,
            "analyst_card_url": card_url,
            "analyst_skill": "cost-analysis",
            "analyst_task_id": result.get("id"),
            "analyst_pid": result_metadata.get("pid"),
            "analyst_url": rpc_url,
        }
        conclusion = plan["conclusion"]
        logger.info(
            "Planner 生成结论：verdict=%s executable=%s overage=%s",
            conclusion["verdict"], conclusion["executable"], conclusion["over_budget_amount"],
        )
        return completed_task(
            task_id=new_id("task-"),
            context_id=context_id,
            text=text,
            data=plan,
            metadata={"service": "planner", "pid": os.getpid(), "trace": trace},
            artifact_name="planning-result",
        )

    return handle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Planner A2A 服务：编排 Analyst 并给出结论")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PLANNER_PORT", "8001")))
    parser.add_argument("--analyst-url", default=os.environ.get("ANALYST_URL", "http://127.0.0.1:8002"))
    args = parser.parse_args(argv)

    configure_utf8_stdio()
    logger = setup_logging("planner")
    try:
        ensure_loopback(args.analyst_url)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2
    run_service(
        service_name="planner",
        host=args.host,
        port=args.port,
        card_path=Path(__file__).with_name("agent-card.json"),
        rpc_handler=build_rpc_handler(args.analyst_url, logger),
        logger=logger,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
