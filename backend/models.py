# -*- coding: utf-8 -*-
"""识别模型清单与校验

模型体积远超 GitHub 单文件限制(2 GB), 因此分两处存放:
  - 程序仓库: 只放清单 models.manifest.json(体积/哈希/下载地址)
  - 模型仓库: HuggingFace Hub(支持大文件、断点续传), 或随安装包分发

本模块负责: 查清单、算哈希、校验本地模型是否完整。
"""
import hashlib
import json
from pathlib import Path

from . import applog

# 已知模型: 名称 -> 说明(HF 仓库供下载失败时兜底)
CATALOG = {
    "large-v3": {
        "repo": "Systran/faster-whisper-large-v3",
        "size_gb": 2.95,
        "note": "最准，中文首选",
    },
    "large-v3-turbo": {
        "repo": "deepdml/faster-whisper-large-v3-turbo-ct2",
        "size_gb": 1.62,
        "note": "large-v3 的蒸馏加速版，快约 3 倍，准确率接近",
    },
    "distil-large-v3": {
        "repo": "Systran/faster-distil-whisper-large-v3",
        "size_gb": 1.51,
        "note": "英文优先，中文一般",
    },
    "medium": {"repo": "Systran/faster-whisper-medium", "size_gb": 1.53,
               "note": "均衡"},
    "small": {"repo": "Systran/faster-whisper-small", "size_gb": 0.48,
              "note": "快，准确率一般"},
    "tiny": {"repo": "Systran/faster-whisper-tiny", "size_gb": 0.08,
             "note": "极速，仅应急"},
}

MANIFEST_NAME = "models.manifest.json"
REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.json")


def sha256_file(path: Path, chunk: int = 8 * 1024 * 1024,
                should_cancel=None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            if should_cancel and should_cancel():
                raise RuntimeError("已取消")
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def dir_stats(path: Path) -> dict:
    """统计目录内文件数量与总字节"""
    total, count = 0, 0
    if path.is_dir():
        for f in path.rglob("*"):
            if f.is_file():
                total += f.stat().st_size
                count += 1
    return {"files": count, "bytes": total}


def verify_dir(path: Path) -> tuple[bool, str]:
    """粗校验: 关键文件是否齐全、大小是否正常"""
    if not path.is_dir():
        return False, f"目录不存在: {path}"
    missing = [f for f in REQUIRED_FILES if not (path / f).exists()]
    if missing:
        return False, "缺少文件: " + ", ".join(missing)
    model_bin = path / "model.bin"
    size_gb = model_bin.stat().st_size / 1024 ** 3
    if size_gb < 0.05:
        return False, f"model.bin 异常小({size_gb:.2f} GB)，可能下载不完整"
    return True, f"OK ({size_gb:.2f} GB)"


def build_manifest(models_root: Path, names: list | None = None) -> dict:
    """为本地模型目录生成清单(含 sha256, 大文件耗时较长)"""
    out = {"generated": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
           "models": {}}
    names = names or [d.name for d in Path(models_root).iterdir() if d.is_dir()]
    for name in names:
        d = Path(models_root) / name
        ok, msg = verify_dir(d)
        entry = {"path": name, "valid": ok, "message": msg,
                 "files": {}, "catalog": CATALOG.get(name, {})}
        for f in sorted(d.glob("*")):
            if f.is_file():
                entry["files"][f.name] = {
                    "size": f.stat().st_size,
                    "sha256": sha256_file(f),
                }
        out["models"][name] = entry
        applog.get().info("清单已记录 %s: %s", name, msg)
    return out


def save_manifest(models_root: Path, manifest: dict) -> Path:
    p = Path(models_root).parent / MANIFEST_NAME
    p.write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    return p


def load_manifest(models_root: Path) -> dict:
    p = Path(models_root).parent / MANIFEST_NAME
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------- 总结模型推荐 ----------
#
# 3B(q4 ≈ 2 GB 显存) 可与 Whisper large-v3(≈3 GB) 共存;
# 7B(q4 ≈ 4.5 GB) 只能独占显存, 必须先卸载 Whisper 再加载, 即"串行"。
# CPU 上跑 7B 约 4~6 tok/s, 一篇总结要 5 分钟上下, 不推荐。

SUMMARY_MODELS = {
    "3b": {"name": "Qwen2.5-3B-Instruct-q4", "vram_gb": 2.0, "disk_gb": 2.0,
           "note": "可与转写模型共存"},
    "7b": {"name": "Qwen2.5-7B-Instruct-q4", "vram_gb": 4.5, "disk_gb": 4.2,
           "note": "需独占显存, 串行运行"},
}


def recommend_summary_model(hw: dict, free_disk_gb: float = 0) -> dict:
    """按硬件推荐要不要装 7B

    返回 {level, model, reason}
      level: strong_yes / optional / no
    """
    cuda = bool(hw.get("cuda"))
    vram = float(hw.get("vram_gb") or 0)
    ram = float(hw.get("ram_gb") or 0)
    cores = int(hw.get("cores") or 0)
    need_disk = SUMMARY_MODELS["7b"]["disk_gb"]

    if free_disk_gb and free_disk_gb < need_disk:
        return {"level": "no", "model": "3b",
                "reason": f"磁盘剩余不足 {need_disk:.0f} GB，建议先用 3B"}

    if not cuda:
        if cores >= 12 and ram >= 16 and (not free_disk_gb or free_disk_gb >= need_disk):
            return {"level": "optional", "model": "3b",
                    "reason": "无独显：7B 在 CPU 上约 5 分钟一篇，可用但慢，默认建议 3B"}
        return {"level": "no", "model": "3b",
                "reason": "无独显且 CPU/内存一般，建议只用 3B"}

    if vram >= 12:
        return {"level": "strong_yes", "model": "7b",
                "reason": f"{vram:.0f} GB 显存：7B 可与转写模型共存，推荐安装"}
    if vram >= 8:
        return {"level": "optional", "model": "3b",
                "reason": f"{vram:.0f} GB 显存：7B 需独占显存（转写暂停 1~2 分钟），可按需选装"}
    if vram >= 6:
        return {"level": "no", "model": "3b",
                "reason": f"{vram:.0f} GB 显存：装 7B 会挤掉转写模型，建议 3B"}
    return {"level": "no", "model": "3b",
            "reason": f"{vram:.0f} GB 显存偏小，建议 3B 或改用云端 API"}
