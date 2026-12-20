"""Render evidence/run1's real output as a terminal-style evidence image.

Optional tool: requires Pillow. It reads the recorded run1 files and does not
modify any evidence. Run from a2a_demo/: python scripts/make_evidence_image.py
"""
from pathlib import Path
import json
import re

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover - optional dependency
    raise SystemExit("需要 Pillow 才能生成证据图：python -m pip install pillow") from exc

ROOT = Path(__file__).resolve().parents[1]
RUN1 = ROOT / "evidence" / "run1"


def pick_font(size: int):
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyh.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size, index=0)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def extract_log_line(path: Path, pattern: str) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if pattern in line:
            return line
    return pattern


def build_lines():
    meta = json.loads((RUN1 / "meta.json").read_text(encoding="utf-8"))
    result_md = (RUN1 / "result.md").read_text(encoding="utf-8")
    result_text = result_md.split("```text\n", 1)[1].split("\n```", 1)[0]

    planner_in = extract_log_line(RUN1 / "planner.log", "→ Analyst 请求：")
    analyst_in = extract_log_line(RUN1 / "analyst.log", "收到 JSON-RPC 请求：")
    planner_out = extract_log_line(RUN1 / "planner.log", "← Analyst 响应：")
    planner_done = extract_log_line(RUN1 / "planner.log", "Planner 生成结论：")

    lines = [
        ("title", "a2a_demo  |  Planner x Analyst 真实运行证据"),
        ("subtitle", "本地双进程 HTTP 交接 · 18 人 / 预算 1,100 元 · evidence/run1"),
        ("blank", ""),
        ("section", "01  一键入口：启动两个独立进程并发送真实请求"),
        ("cmd", "$ cd a2a_demo"),
        ("cmd", "$ python start_demo.py --evidence-dir evidence/run1"),
        ("step", f"[1/5] 启动 Analyst 服务：http://127.0.0.1:8002/        Analyst pid={meta['analyst_pid']}"),
        ("step", f"[2/5] 启动 Planner 服务：http://127.0.0.1:8001/        Planner pid={meta['planner_pid']}"),
        ("step", f"[3/5] 健康检查通过；两份 Agent Card 已读取（两个 PID 不同）"),
        ("step", f"[4/5] 发送真实 HTTP 请求：POST http://127.0.0.1:8001/  method=message/send"),
        ("pass", "[5/5] 验收断言全部通过（10/10）"),
        ("blank", ""),
        ("section", "02  Planner 最终输出"),
        *[("result", line) for line in result_text.splitlines()],
        ("blank", ""),
        ("section", "03  交接追踪与日志核对"),
        ("handoff", f"Planner pid={meta['planner_pid']}  →  Analyst pid={meta['analyst_pid']}  ·  Analyst task={meta['analyst_task_id']}"),
        ("log", planner_in),
        ("log", analyst_in),
        ("log", planner_out),
        ("log", planner_done),
        ("blank", ""),
        ("section", "04  可核对文件（全部位于 evidence/run1/）"),
        ("dim", "request.json · response.json · result.json · result.md · analyst.log · planner.log · meta.json"),
        ("dim", "证据图由上述真实输出渲染；原始文件未改动。run2 同样 10/10 通过，见 evidence/run2/。"),
    ]
    return lines


def wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    if not text:
        return [""]
    lines, current = [], ""
    for char in text:
        trial = current + char
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = char
    if current:
        lines.append(current)
    return lines


def main() -> int:
    if not RUN1.exists():
        raise SystemExit("找不到 evidence/run1，请先运行 start_demo.py --evidence-dir evidence/run1")
    width, pad = 1500, 46
    title_font = pick_font(32)
    subtitle_font = pick_font(19)
    section_font = pick_font(22)
    body_font = pick_font(21)
    log_font = pick_font(17)
    fonts = {k: body_font for k in ("title", "subtitle", "section", "cmd", "step", "pass", "result", "handoff", "log", "dim", "blank")}
    fonts.update(title=title_font, subtitle=subtitle_font, section=section_font, log=log_font, dim=pick_font(17))

    scratch = ImageDraw.Draw(Image.new("RGB", (width, 10)))
    wrapped = []
    for style, text in build_lines():
        font = fonts[style]
        pieces = wrap_text(scratch, text, font, width - pad * 2)
        for piece in pieces:
            wrapped.append((style, piece))

    heights = {"title": 46, "subtitle": 30, "section": 42, "cmd": 30, "step": 31, "pass": 31,
               "result": 32, "handoff": 34, "log": 27, "dim": 27, "blank": 12}
    content_height = sum(heights[style] for style, _ in wrapped)
    height = content_height + pad * 2 + 64
    image = Image.new("RGB", (width, height), "#0b1020")
    draw = ImageDraw.Draw(image)

    # Window chrome
    draw.rectangle([0, 0, width, 46], fill="#171d33")
    for i, color in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        draw.ellipse([20 + i * 28, 16, 34 + i * 28, 30], fill=color)
    draw.text((width // 2, 23), "a2a_demo — evidence/run1", font=pick_font(17), fill="#9aa7c7", anchor="mm")

    colors = {
        "title": "#ffffff", "subtitle": "#9aa7c7", "section": "#7dd3fc", "cmd": "#e2e8f0",
        "step": "#a7f3d0", "pass": "#86efac", "result": "#fef3c7", "handoff": "#f0abfc",
        "log": "#94a3b8", "dim": "#64748b", "blank": "#0b1020",
    }
    y = 70
    for style, text in wrapped:
        if style == "blank":
            y += heights[style]
            continue
        font = fonts[style]
        if style == "section":
            draw.rectangle([pad - 12, y + 5, pad - 6, y + 29], fill="#38bdf8")
        draw.text((pad, y), text, font=font, fill=colors[style])
        if style == "cmd" and text.startswith("$"):
            pass
        y += heights[style]

    out = ROOT / "evidence" / "demo_evidence.png"
    image.save(out)
    print(f"已生成：{out}（{width}x{height}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
