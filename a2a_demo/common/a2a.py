import re
import uuid
from datetime import datetime, timezone

FIXED_COST = 800
PER_PERSON_COST = 20

ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603
ERR_UPSTREAM = -32001


class RpcError(Exception):
    """A2A JSON-RPC 协议错误。"""

    def __init__(self, code: int, message: str, data=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def validate_scenario(people, budget) -> None:
    if type(people) is not int or people < 0:
        raise ValueError("people 必须是非负整数")
    if type(budget) is not int or budget < 0:
        raise ValueError("budget 必须是非负整数")


def new_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def make_user_message(people: int, budget: int, context_id: str | None = None, text: str | None = None) -> dict:
    return {
        "role": "user",
        "messageId": new_id("msg-"),
        "contextId": context_id or new_id("ctx-"),
        "parts": [
            {"kind": "text", "text": text or f"请核算：{people} 人，预算 {budget} 元。"},
            {"kind": "data", "data": {"people": people, "budget": budget}},
        ],
    }


def parse_scenario(message: dict) -> tuple[int, int]:
    if not isinstance(message, dict):
        raise RpcError(ERR_INVALID_PARAMS, "参数不合法：message 必须是对象")
    parts = message.get("parts")
    if not isinstance(parts, list):
        raise RpcError(ERR_INVALID_PARAMS, "参数不合法：message.parts 必须是数组")

    data = None
    for part in parts:
        if isinstance(part, dict) and part.get("kind") == "data" and isinstance(part.get("data"), dict):
            data = part["data"]
            break

    if data is not None:
        people = data.get("people")
        budget = data.get("budget")
    else:
        text = " ".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and part.get("kind") == "text" and isinstance(part.get("text"), str)
        )
        match = re.search(r"(\d+)\s*人[，,\s]+.*?预算\s*(\d+)", text)
        if not match:
            raise RpcError(ERR_INVALID_PARAMS, "参数不合法：缺少 data 部件（people、budget）")
        people, budget = int(match.group(1)), int(match.group(2))

    try:
        validate_scenario(people, budget)
    except ValueError as exc:
        raise RpcError(ERR_INVALID_PARAMS, f"参数不合法：{exc}") from exc
    return people, budget


def rpc_request(req_id, message: dict, method: str = "message/send") -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": {"message": message}}


def rpc_ok(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def rpc_error(req_id, code: int, message: str, data=None) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message, "data": data}}


def completed_task(*, task_id: str, context_id: str, text: str, data: dict, metadata: dict, artifact_name: str) -> dict:
    return {
        "id": task_id,
        "contextId": context_id,
        "kind": "task",
        "status": {"state": "completed", "timestamp": utc_now()},
        "artifacts": [
            {
                "artifactId": new_id("artifact-"),
                "name": artifact_name,
                "parts": [
                    {"kind": "text", "text": text},
                    {"kind": "data", "data": data},
                ],
            }
        ],
        "metadata": metadata,
    }


def task_text(task: dict) -> str:
    for artifact in task.get("artifacts", []):
        for part in artifact.get("parts", []):
            if part.get("kind") == "text" and isinstance(part.get("text"), str):
                return part["text"]
    raise RpcError(ERR_UPSTREAM, "Analyst 返回的任务结构不合法：缺少 text 部件")


def task_data(task: dict) -> dict:
    for artifact in task.get("artifacts", []):
        for part in artifact.get("parts", []):
            if part.get("kind") == "data" and isinstance(part.get("data"), dict):
                return part["data"]
    raise RpcError(ERR_UPSTREAM, "Analyst 返回的任务结构不合法：缺少 data 部件")


def has_skill(card: dict, skill_id: str) -> bool:
    skills = card.get("skills") if isinstance(card, dict) else None
    return isinstance(skills, list) and any(
        isinstance(skill, dict) and skill.get("id") == skill_id for skill in skills
    )
