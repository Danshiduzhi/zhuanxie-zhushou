# -*- coding: utf-8 -*-
"""把源码打成一个可直接交付的工程项目压缩包

只打包 git 已跟踪的文件（自动排除 models/、dist/、data/、日志、隐私材料），
并在包内附 MANIFEST.txt，记录版本、提交号、文件清单与构建时间。

用法:
    python tools/make_project_package.py
    python tools/make_project_package.py --out dist
"""
import argparse
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.version import __version__  # noqa: E402

# 这些即使被跟踪也排除（体积大或与源码无关）
EXCLUDE_PREFIX = (
    "dist/", "build/", "models/", "data/", "logs/",
    "01_视频/", "02_音频/", "03_转写/", "04_文档/",
    "软著材料/", "项目材料/",
)
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".zip", ".exe", ".apk", ".docx")
EXCLUDE_EXACT = {".env", "app.url", "config.json", "debug.log"}


def git_files() -> list[str]:
    """git 已跟踪的文件（Unix 风格路径）"""
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise SystemExit("需要在 git 仓库内运行: " + (out.stderr or "")[:200])
    return [line.strip() for line in out.stdout.splitlines() if line.strip()]


def git_rev() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else "unknown"


def should_skip(path: str) -> bool:
    if path in EXCLUDE_EXACT:
        return True
    if any(path.startswith(p) for p in EXCLUDE_PREFIX):
        return True
    if path.endswith(EXCLUDE_SUFFIX):
        return True
    return False


def main():
    ap = argparse.ArgumentParser(description="打包源码工程项目")
    ap.add_argument("--out", default=str(ROOT / "dist"), help="输出目录")
    ap.add_argument("--name", default="", help="包名前缀")
    args = ap.parse_args()

    files = [f for f in git_files() if not should_skip(f)]
    if not files:
        raise SystemExit("没有可打包的文件")

    name = args.name or f"Scribe_v{__version__}_源码工程"
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{name}.zip"

    manifest_lines = [
        f"项目: Scribe (转写助手, Transcription Assistant)",
        f"版本: v{__version__}",
        f"提交: {git_rev()}",
        f"打包时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"文件数: {len(files)}",
        "",
        "包含:",
        "  app.py / pipeline.py      启动器与命令行入口",
        "  backend/                  后端（引擎、队列、文档、校对、OCR、配置）",
        "  frontend/                 桌面端界面（原生 HTML/CSS/JS）",
        "  mobile/                   手机端 PWA",
        "  android/                  Android 工程与构建脚本",
        "  installer/                Inno Setup 安装包脚本",
        "  deploy/                   systemd unit",
        "  tools/                    构建与运维脚本",
        "  tests/                    回归测试",
        "  docs/                     部署文档",
        "  Dockerfile / compose      服务器模式镜像",
        "",
        "未包含（体积或隐私原因）:",
        "  models/  识别模型（2.9 GB，用 tools/push_models.py 分发）",
        "  dist/    构建产物（安装包、APK）",
        "  软著材料/ 项目材料/  含个人信息的申请材料",
        "",
        "文件清单:",
    ]

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            src = ROOT / f
            if not src.exists():
                continue
            z.write(src, f"{name}/{f}")
            manifest_lines.append(f"  {f}  ({src.stat().st_size} B)")
        z.writestr(f"{name}/MANIFEST.txt", "\n".join(manifest_lines) + "\n")

    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"已生成: {zip_path}")
    print(f"文件数: {len(files)}  压缩包: {size_mb:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
