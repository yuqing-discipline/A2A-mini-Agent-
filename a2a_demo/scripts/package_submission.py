"""Build a clean submission archive from a2a_demo (optional helper)."""
import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NAME = "a2a_demo_submission"

INCLUDE_DIRS = [
    "analyst",
    "planner",
    "common",
    "tests",
    "scripts",
    "evidence/run1",
    "evidence/run2",
]
INCLUDE_FILES = [
    "README.md",
    "问题说明.md",
    "requirements.txt",
    "start_demo.py",
    "run_demo.bat",
    "demo_client.py",
    "evidence/demo_evidence.png",
]
OPTIONAL_FILES = [
    "evidence/start_demo_terminal.png",
    "evidence/start_demo_recording.mp4",
]
SKIP_PARTS = {"__pycache__", ".pytest_cache"}


def should_skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts) or path.suffix in {".pyc", ".pyo"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成干净的提交压缩包")
    parser.add_argument(
        "--name",
        default=DEFAULT_NAME,
        help="zip 文件名（不含 .zip），例如 Q03_张三；默认 a2a_demo_submission",
    )
    args = parser.parse_args(argv)
    stem = Path(args.name).name.removesuffix(".zip")
    if not stem:
        raise SystemExit("压缩包文件名不能为空")
    out = ROOT / "dist" / f"{stem}.zip"

    files: list[Path] = []
    for name in INCLUDE_FILES:
        path = ROOT / name
        if not path.is_file():
            raise SystemExit(f"缺少提交文件：{name}")
        files.append(path)
    for name in OPTIONAL_FILES:
        path = ROOT / name
        if path.is_file():
            files.append(path)
    for dirname in INCLUDE_DIRS:
        base = ROOT / dirname
        if not base.is_dir():
            raise SystemExit(f"缺少提交目录：{dirname}")
        files.extend(p for p in base.rglob("*") if p.is_file() and not should_skip(p))

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, Path("a2a_demo") / path.relative_to(ROOT))
    print(f"已生成 {out}（{len(files)} 个文件，{out.stat().st_size} 字节）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
