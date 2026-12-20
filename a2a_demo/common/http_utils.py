import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request
from urllib.parse import urlparse

from common.a2a import (
    ERR_INTERNAL,
    ERR_INVALID_REQUEST,
    ERR_METHOD_NOT_FOUND,
    ERR_PARSE,
    ERR_INVALID_PARAMS,
    RpcError,
    rpc_error,
    rpc_ok,
)

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class HttpCallError(RuntimeError):
    def __init__(self, url: str, status: int | None = None, body: str = ""):
        self.url = url
        self.status = status
        self.body = body
        detail = f"HTTP 状态 {status}" if status is not None else "连接失败"
        super().__init__(f"HTTP 调用失败：{url}（{detail}）{(' ' + body[:200]) if body else ''}")


def configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def setup_logging(service_name: str) -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s pid=%(process)d] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    return logging.getLogger(service_name)


def ensure_loopback(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in LOOPBACK_HOSTS:
        raise ValueError(f"只允许访问回环 HTTP 地址：{url}")


class _LoopbackRedirectHandler(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ensure_loopback(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = request.build_opener(request.ProxyHandler({}), _LoopbackRedirectHandler)


def _http_json(url: str, *, payload: dict | None = None, timeout: float) -> tuple[int, dict]:
    ensure_loopback(url)
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with _OPENER.open(req, timeout=timeout) as response:
            status = response.status
            body = response.read().decode("utf-8", errors="replace")
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise HttpCallError(url, exc.code, body) from exc
    except (error.URLError, OSError, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        raise HttpCallError(url, None, str(reason)) from exc
    try:
        return status, json.loads(body)
    except json.JSONDecodeError as exc:
        raise HttpCallError(url, status, f"响应不是合法 JSON：{body[:200]}") from exc


def http_get_json(url: str, timeout: float = 3.0) -> tuple[int, dict]:
    return _http_json(url, timeout=timeout)


def http_post_json(url: str, payload: dict, timeout: float = 10.0) -> tuple[int, dict]:
    return _http_json(url, payload=payload, timeout=timeout)


def load_agent_card(card_path: Path, url: str) -> dict:
    with open(card_path, encoding="utf-8") as handle:
        card = json.load(handle)
    card["url"] = url.rstrip("/") + "/"
    return card


def write_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class A2AServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, *, service_name: str, card: dict, rpc_handler, logger: logging.Logger):
        self.service_name = service_name
        self.card = card
        self.rpc_handler = rpc_handler
        self.logger = logger
        super().__init__(server_address, A2ARequestHandler)


class A2ARequestHandler(BaseHTTPRequestHandler):
    server_version = "A2ADemo/1.0"

    def log_message(self, fmt, *args):
        self.server.logger.info("HTTP %s %s", self.address_string(), fmt % args)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Service-Name", self.server.service_name)
        self.send_header("X-Service-PID", str(os.getpid()))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            self._send_json(200, {"status": "ok", "service": self.server.service_name, "pid": os.getpid(), "port": self.server.server_port})
        elif path in ("/.well-known/agent-card.json", "/.well-known/agent.json"):
            self._send_json(200, self.server.card)
        else:
            self._send_json(404, {"error": "not_found", "path": path})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path != "/":
            self._send_json(404, {"error": "not_found", "path": path})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length < 0 or length > 1024 * 1024:
            self._send_json(200, rpc_error(None, ERR_INVALID_REQUEST, "请求体长度不合法"))
            return
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.server.logger.info("收到无法解析的请求体")
            self._send_json(200, rpc_error(None, ERR_PARSE, "JSON 解析失败"))
            return

        self.server.logger.info("收到 JSON-RPC 请求：\n%s", json.dumps(payload, ensure_ascii=False, indent=2))
        req_id = payload.get("id") if isinstance(payload, dict) else None
        if (
            not isinstance(payload, dict)
            or payload.get("jsonrpc") != "2.0"
            or not isinstance(payload.get("method"), str)
            or "id" not in payload
            or isinstance(payload.get("id"), (dict, list))
        ):
            self._send_json(200, rpc_error(req_id, ERR_INVALID_REQUEST, "无效的 JSON-RPC 请求"))
            return
        if payload["method"] != "message/send":
            self._send_json(200, rpc_error(req_id, ERR_METHOD_NOT_FOUND, "只支持 message/send"))
            return
        params = payload.get("params")
        message = params.get("message") if isinstance(params, dict) else None
        if not isinstance(message, dict):
            self._send_json(200, rpc_error(req_id, ERR_INVALID_PARAMS, "参数不合法：缺少 params.message"))
            return

        try:
            result = self.server.rpc_handler(message)
        except RpcError as exc:
            response = rpc_error(req_id, exc.code, exc.message, exc.data)
            self.server.logger.info("JSON-RPC 错误响应：\n%s", json.dumps(response, ensure_ascii=False, indent=2))
            self._send_json(200, response)
            return
        except Exception as exc:  # noqa: BLE001 - 服务边界必须把未知异常转成 JSON-RPC 错误
            self.server.logger.exception("处理请求时发生未捕获异常")
            response = rpc_error(req_id, ERR_INTERNAL, f"服务内部错误：{exc}")
            self._send_json(200, response)
            return

        response = rpc_ok(req_id, result)
        self.server.logger.info("返回 JSON-RPC 响应：\n%s", json.dumps(response, ensure_ascii=False, indent=2))
        self._send_json(200, response)


def run_service(*, service_name: str, host: str, port: int, card_path: Path, rpc_handler, logger: logging.Logger) -> None:
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("服务只允许绑定回环主机 127.0.0.1 或 localhost")
    card_url = f"http://{host}:{port}/"
    server = A2AServer(
        (host, port),
        service_name=service_name,
        card=load_agent_card(Path(card_path), card_url),
        rpc_handler=rpc_handler,
        logger=logger,
    )
    logger.info("服务启动：%s %s pid=%s", service_name, card_url, os.getpid())
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("收到中断，停止服务")
    finally:
        server.server_close()
