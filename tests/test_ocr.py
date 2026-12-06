# -*- coding: utf-8 -*-
"""画面字幕核对（抽帧 + OCR）测试

自建一段带硬字幕的视频, 验证 OCR 能读出字幕并给出正确判定。
没有 ffmpeg / 中文字体 / OCR 组件时自动跳过。
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:                      # Windows 控制台默认 cp1252, 打印中文会崩
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from backend import ocrcheck  # noqa: E402

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
TEXT = "今天我们来讨论转写助手的进度条问题"


def find_font():
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            return f
    return None


def make_video(path: Path, font: str) -> bool:
    ff = shutil.which("ffmpeg")
    if not ff:
        return False
    # ffmpeg 的 fontfile 需要正斜杠; Windows 盘符冒号要转义
    font_arg = font.replace("\\", "/").replace(":", r"\:")
    vf = ("drawtext=fontfile='{f}':text='{t}':fontcolor=white:"
          "fontsize=44:x=(w-text_w)/2:y=h-110").format(f=font_arg, t=TEXT)
    cmd = [ff, "-y", "-loglevel", "error",
           "-f", "lavfi", "-i", "color=c=0x101010:s=1280x720:d=6",
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", str(path)]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=90).returncode == 0
    except Exception:
        return False


def main():
    if not ocrcheck.available():
        print("跳过: 未安装 rapidocr_onnxruntime / opencv")
        return 0
    font = find_font()
    if not font:
        print("跳过: 找不到中文字体")
        return 0

    tmp = Path(tempfile.mkdtemp(prefix="zx-ocrtest-"))
    video = tmp / "sub.mp4"
    if not make_video(video, font):
        print("跳过: ffmpeg 不可用或生成失败")
        return 0

    passed, failed = [], []

    def check(name, cond, detail=""):
        (passed if cond else failed).append(name)
        print(("  ok   " if cond else "  FAIL ") + name + (f"  [{detail}]" if not cond else ""))

    seg_ok = {"start": 2, "end": 4, "text": TEXT}
    res = ocrcheck.verify_segment(video, seg_ok, tmp)
    check("OCR 读出字幕", TEXT in res["ocr_text"], res["ocr_text"][:40])
    check("相同文本判定一致", res["verdict"] == "与画面字幕一致", res["verdict"])
    check("相似度接近 1", res["ocr_sim"] > 0.9, str(res["ocr_sim"]))

    seg_bad = {"start": 2, "end": 4, "text": "完全不同的一段错误内容"}
    res2 = ocrcheck.verify_segment(video, seg_bad, tmp)
    check("不同文本判定不符", res2["verdict"] == "与画面字幕不符", res2["verdict"])

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n通过 {len(passed)} 项, 失败 {len(failed)} 项")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
