# -*- coding: utf-8 -*-
"""把本地识别模型推到 HuggingFace Hub, 并生成本地清单

为什么不用 GitHub 存模型
------------------------
GitHub 单文件硬上限 2 GB（Release 资产）/ 100 MB（普通仓库），
large-v3 的 model.bin 就有 2.95 GB，怎么压都放不进去；
Git LFS 单文件上限同样是 2 GB，免费额度只有 1 GB 存储。

HuggingFace Hub 对模型就是本职：不限制单文件大小、支持断点续传、
国内可用 hf-mirror 镜像加速，并且程序运行时本来就从 HF 拉模型。

用法
----
    # 1. 先登录（一次即可）
    huggingface-cli login          # 或者设置环境变量 HF_TOKEN

    # 2. 建仓库并上传
    python tools/push_models.py --repo <用户名>/zhuanxie-models --model large-v3-turbo

    # 3. 只生成清单，不上传
    python tools/push_models.py --manifest-only

上传完成后，把生成的 models.manifest.json 一起提交到主仓库，
别人就能按清单校验下载下来的模型是否完整。
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import models  # noqa: E402


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def main():
    ap = argparse.ArgumentParser(description="上传模型到 HuggingFace Hub")
    ap.add_argument("--repo", default="", help="形如 用户名/zhuanxie-models")
    ap.add_argument("--model", default="", help="模型目录名, 默认全部")
    ap.add_argument("--models-root", default=str(ROOT / "models"))
    ap.add_argument("--private", action="store_true", help="创建私有仓库")
    ap.add_argument("--manifest-only", action="store_true", help="只生成清单")
    ap.add_argument("--token", default=os.environ.get("HF_TOKEN", ""),
                    help="HF token, 默认取环境变量 HF_TOKEN")
    args = ap.parse_args()

    root = Path(args.models_root)
    if not root.is_dir():
        print(f"模型目录不存在: {root}")
        return 1

    names = [args.model] if args.model else [
        d.name for d in root.iterdir() if d.is_dir()]
    if not names:
        print("没有可用的模型目录")
        return 1

    for name in names:
        ok, msg = models.verify_dir(root / name)
        print(f"[校验] {name}: {'OK' if ok else '异常'} - {msg}")
        if not ok:
            print("  跳过该模型")
            names.remove(name) if name in names else None

    print("\n[清单] 计算 sha256（大模型需要一两分钟）...")
    manifest = models.build_manifest(root, names)
    path = models.save_manifest(root, manifest)
    print(f"  已写入 {path}")
    for name, info in manifest["models"].items():
        size = sum(f["size"] for f in info["files"].values())
        print(f"  - {name}: {human(size)}, {len(info['files'])} 个文件")

    if args.manifest_only:
        return 0

    if not args.repo:
        print("\n未指定 --repo，仅生成清单。上传请加 --repo <用户名>/<仓库名>")
        return 0

    try:
        from huggingface_hub import HfApi, create_repo
    except ImportError:
        print("\n缺少 huggingface_hub: pip install huggingface_hub")
        return 1

    token = args.token or None
    api = HfApi(token=token)
    print(f"\n[仓库] 准备 {args.repo}")
    try:
        create_repo(args.repo, repo_type="model", private=args.private,
                    exist_ok=True, token=token)
    except Exception as e:
        print(f"  创建失败: {e}")
        return 1

    for name in names:
        src = root / name
        print(f"[上传] {name} -> {args.repo}/{name}")
        try:
            api.upload_folder(
                folder_path=str(src),
                path_in_repo=name,
                repo_id=args.repo,
                repo_type="model",
                commit_message=f"add {name}",
                ignore_patterns=["*.lock", ".cache/*"],
            )
            print("  完成")
        except Exception as e:
            print(f"  失败: {e}")
            return 1

    print("\n完成。下载地址示例：")
    for name in names:
        print(f"  https://huggingface.co/{args.repo}/tree/main/{name}")
    print("\n国内加速：设置环境变量 HF_ENDPOINT=https://hf-mirror.com")
    return 0


if __name__ == "__main__":
    sys.exit(main())
