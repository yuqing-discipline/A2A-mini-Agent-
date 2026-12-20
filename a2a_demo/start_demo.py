import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from common.a2a import make_user_message, new_id, rpc_request, task_data, task_text
from common.http_utils import HttpCallError, configure_utf8_stdio, http_get_json, http_post_json, write_json

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"


class _Tee:
    """把入口的标准输出同时写到控制台与 <evidence-dir>/demo.log。"""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, data: str) -> int:
        for stream in self.streams:
            stream.write(data)
        return len(data)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()


def find_free_port(preferred: int, host: str = HOST, span: int = 20) -> int:
    for port in range(preferred, preferred + span):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def wait_health(base_url: str, proc: subprocess.Popen, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    last_error = "尚未收到响应"
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"服务进程提前退出（pid={proc.pid}，退出码={proc.returncode}）")
        try:
            _, payload = http_get_json(base_url.rstrip("/") + "/health", timeout=1.0)
            if isinstance(payload, dict) and payload.get("status") == "ok" and payload.get("pid") == proc.pid:
                return payload
            last_error = f"健康检查返回异常：{payload}"
        except Exception as exc:  # noqa: BLE001 - 启动阶段轮询
            last_error = str(exc)
        time.sleep(0.1)
    raise RuntimeError(f"等待服务 {base_url} 超时：{last_error}")


def terminate(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="一键启动 Analyst 与 Planner，并发送真实的 18 人/1,100 元 HTTP 请求")
    parser.add_argument("--evidence-dir", default="evidence/latest", help="证据输出目录；相对路径按 a2a_demo/ 解析")
    parser.add_argument("--planner-port", type=int, default=8001)
    parser.add_argument("--analyst-port", type=int, default=8002)
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args(argv)

    configure_utf8_stdio()
    evidence_dir = Path(args.evidence_dir)
    if not evidence_dir.is_absolute():
        evidence_dir = ROOT / evidence_dir
    evidence_dir.mkdir(parents=True, exist_ok=True)
    demo_log = open(evidence_dir / "demo.log", "w", encoding="utf-8")
    sys.stdout = _Tee(sys.stdout, demo_log)
    sys.stderr = _Tee(sys.stderr, demo_log)

    analyst_port = find_free_port(args.analyst_port)
    planner_port = find_free_port(args.planner_port)
    if planner_port == analyst_port:
        planner_port = find_free_port(args.planner_port + 1)
    analyst_base = f"http://{HOST}:{analyst_port}/"
    planner_base = f"http://{HOST}:{planner_port}/"

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    analyst_log = open(evidence_dir / "analyst.log", "w", encoding="utf-8")
    planner_log = open(evidence_dir / "planner.log", "w", encoding="utf-8")
    analyst_proc = None
    planner_proc = None
    success = False
    error_text = None
    result = None
    trace = {}
    conclusion = {}
    analysis = {}

    try:
        print(f"[1/5] 启动 Analyst 服务：{analyst_base}", flush=True)
        analyst_proc = subprocess.Popen(
            [sys.executable, "-m", "analyst.server", "--host", HOST, "--port", str(analyst_port)],
            cwd=ROOT, env=env, stdout=analyst_log, stderr=subprocess.STDOUT,
        )
        print(f"      Analyst pid={analyst_proc.pid}", flush=True)

        print(f"[2/5] 启动 Planner 服务：{planner_base}", flush=True)
        planner_proc = subprocess.Popen(
            [sys.executable, "-m", "planner.server", "--host", HOST, "--port", str(planner_port),
             "--analyst-url", f"http://{HOST}:{analyst_port}"],
            cwd=ROOT, env=env, stdout=planner_log, stderr=subprocess.STDOUT,
        )
        print(f"      Planner pid={planner_proc.pid}", flush=True)

        analyst_health = wait_health(analyst_base, analyst_proc, args.timeout)
        planner_health = wait_health(planner_base, planner_proc, args.timeout)
        _, analyst_card = http_get_json(analyst_base + ".well-known/agent-card.json")
        _, planner_card = http_get_json(planner_base + ".well-known/agent-card.json")
        write_json(evidence_dir / "analyst_card.json", analyst_card)
        write_json(evidence_dir / "planner_card.json", planner_card)
        print(
            f"[3/5] 健康检查通过：Analyst pid={analyst_health['pid']}，Planner pid={planner_health['pid']}；"
            f"已获取两份 Agent Card",
            flush=True,
        )

        context_id = new_id("ctx-")
        message = make_user_message(
            18, 1100, context_id=context_id, text="18 人，预算 1,100 元，请核算成本并给出是否可执行的结论。"
        )
        request_payload = rpc_request("demo-request-1", message)
        write_json(evidence_dir / "request.json", request_payload)
        print(f"[4/5] 发送真实 HTTP 请求：POST {planner_base}  method=message/send", flush=True)

        try:
            _, response = http_post_json(planner_base, request_payload, timeout=args.timeout)
        except HttpCallError as exc:
            raise RuntimeError(f"调用 Planner 失败：{exc}") from exc
        write_json(evidence_dir / "response.json", response)

        if not isinstance(response, dict) or "error" in response:
            raise RuntimeError(f"Planner 返回 JSON-RPC 错误：{response.get('error') if isinstance(response, dict) else response}")
        result = response.get("result")
        status = result.get("status") if isinstance(result, dict) else None
        if (
            not isinstance(result, dict)
            or result.get("kind") != "task"
            or not isinstance(status, dict)
            or status.get("state") != "completed"
        ):
            raise RuntimeError("Planner 返回的任务结构不合法")

        text = task_text(result)
        plan = task_data(result)
        analysis = plan["analysis"]
        conclusion = plan["conclusion"]
        metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
        trace = metadata.get("trace") if isinstance(metadata.get("trace"), dict) else {}

        checks = {
            "成本=1160": analysis.get("cost") == 1160,
            "over_budget=True": analysis.get("over_budget") is True,
            "超支=60": analysis.get("overage") == 60,
            "预算内最多15人": analysis.get("max_people_within_budget") == 15,
            "executable=False": conclusion.get("executable") is False,
            "结论=不可执行（超预算）": conclusion.get("verdict") == "不可执行（超预算）",
            "建议至少2条": isinstance(conclusion.get("suggestions"), list) and len(conclusion["suggestions"]) >= 2,
            "文本含结论与超支": "结论：不可执行（超预算）" in text and "超支金额：60 元" in text,
            "两个进程PID不同": analyst_proc.pid != planner_proc.pid,
            "交接的 Analyst PID 与真实进程一致": trace.get("analyst_pid") == analyst_proc.pid,
        }
        failed = [name for name, passed in checks.items() if not passed]
        if failed:
            raise RuntimeError("验收断言失败：" + "、".join(failed))

        write_json(evidence_dir / "result.json", result)
        lines = [
            "# 演示结果（真实运行）",
            "",
            "- 场景：18 人，预算 1,100 元",
            f"- 结论：{conclusion['verdict']}",
            f"- 成本：{analysis['cost']:,} 元",
            f"- 超支金额：{conclusion['over_budget_amount']:,} 元",
            f"- 预算内最多人数：{analysis['max_people_within_budget']} 人",
            f"- 全部验收断言：通过（{len(checks)}/{len(checks)}）",
            "",
            "## Planner 输出",
            "",
            "```text",
            text,
            "```",
            "",
            "## 交接追踪",
            "",
            f"- Planner 进程 PID：{metadata.get('pid')}",
            f"- Analyst 进程 PID：{trace.get('analyst_pid')}",
            f"- Analyst 能力卡：{trace.get('analyst_card_url')}",
            f"- Analyst 任务 ID：{trace.get('analyst_task_id')}",
            f"- contextId：{result.get('contextId')}",
            "",
            "完整的请求、响应与两个进程日志见同目录的 JSON 与 .log 文件。",
            "",
        ]
        (evidence_dir / "result.md").write_text("\n".join(lines), encoding="utf-8")
        success = True

        print("[5/5] 验收断言全部通过（10/10）", flush=True)
        print("", flush=True)
        print(text, flush=True)
        print("", flush=True)
        print(
            f"交接追踪：Planner pid={metadata.get('pid')} → Analyst pid={trace.get('analyst_pid')}，"
            f"Analyst task={trace.get('analyst_task_id')}",
            flush=True,
        )
        print(f"证据目录：{evidence_dir}", flush=True)
        print(
            "结果文件：result.md、result.json、request.json、response.json、analyst.log、planner.log、meta.json",
            flush=True,
        )
    except Exception as exc:  # noqa: BLE001 - 顶层演示入口需要给出清晰失败信息
        error_text = f"{type(exc).__name__}: {exc}"
        print(f"[失败] {error_text}", file=sys.stderr, flush=True)
    finally:
        terminate(planner_proc)
        terminate(analyst_proc)
        analyst_log.flush()
        analyst_log.close()
        planner_log.flush()
        planner_log.close()

    meta = {
        "ok": success,
        "error": error_text,
        "exit_code": 0 if success else 1,
        "scenario": {"people": 18, "budget": 1100},
        "analyst_port": analyst_port,
        "planner_port": planner_port,
        "analyst_url": analyst_base,
        "planner_url": planner_base,
        "analyst_pid": analyst_proc.pid if analyst_proc is not None else None,
        "planner_pid": planner_proc.pid if planner_proc is not None else None,
        "context_id": result.get("contextId") if isinstance(result, dict) else None,
        "planner_task_id": result.get("id") if isinstance(result, dict) else None,
        "analyst_task_id": trace.get("analyst_task_id") if trace else None,
        "conclusion": conclusion.get("verdict") if conclusion else None,
        "cost": analysis.get("cost") if analysis else None,
        "overage": conclusion.get("over_budget_amount") if conclusion else None,
        "evidence_dir": str(evidence_dir),
    }
    write_json(evidence_dir / "meta.json", meta)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
