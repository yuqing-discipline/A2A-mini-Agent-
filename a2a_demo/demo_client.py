import argparse
import json
import sys

from common.a2a import make_user_message, new_id, rpc_request, task_text
from common.http_utils import HttpCallError, configure_utf8_stdio, ensure_loopback, http_post_json


def build_client_request(people: int, budget: int, context_id: str | None = None) -> dict:
    message = make_user_message(
        people, budget, context_id=context_id, text=f"请评估：{people} 人，预算 {budget} 元。"
    )
    return rpc_request(new_id("req-"), message)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="向已启动的 Planner 发送一次 message/send 请求")
    parser.add_argument("--planner-url", default="http://127.0.0.1:8001/")
    parser.add_argument("--people", type=int, default=18)
    parser.add_argument("--budget", type=int, default=1100)
    parser.add_argument("--context-id", default=None)
    args = parser.parse_args(argv)

    configure_utf8_stdio()
    try:
        ensure_loopback(args.planner_url)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    payload = build_client_request(args.people, args.budget, args.context_id)
    try:
        _, response = http_post_json(args.planner_url, payload, timeout=15.0)
    except HttpCallError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(json.dumps(response, ensure_ascii=False, indent=2))
    if "error" in response:
        print(f"Planner 返回 JSON-RPC 错误：{response['error']}", file=sys.stderr)
        return 1
    result = response.get("result")
    status = result.get("status") if isinstance(result, dict) else None
    if not isinstance(result, dict) or not isinstance(status, dict) or status.get("state") != "completed":
        print("Planner 没有返回已完成的任务", file=sys.stderr)
        return 1

    print("\n=== Planner 文本产物 ===")
    print(task_text(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
