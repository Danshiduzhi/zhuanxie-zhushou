# -*- coding: utf-8 -*-
"""转写质量基准

标准 CER 在中文 ASR 上有两个坑: 平均值会掩盖局部崩坏, 标点/数字差异会虚高误差。
所以这里用「标准 CER + 四项针对性保障」:

  1. 分段 CER: 30 秒一窗, 报 P50 / P95 / 最大值
  2. 专名错字率: 只统计含术语的片段(术语从热词表来)
  3. 数字准确率: 抽出数字逐个比对
  4. 幻觉率: 重复 n-gram 占比 + 相邻重复段数

没有参考文本时, 退化为「自一致性」: 同一音频跑两遍, 互算 CER 作为稳定性指标,
同时报告平均置信度与重复率。

用法:
  python tools/benchmark.py 音频.wav --ref 参考文本.txt
  python tools/benchmark.py 音频.wav --ref ref.txt --scene meeting --model large-v3
  python tools/benchmark.py 音频.wav              # 无参考, 只测速度与稳定性
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from backend import engine, postprocess  # noqa: E402


# ---------- 文本归一化 ----------

PUNCT = re.compile(r"[\s，。！？、；：\"'（）《》【】,.!?;:()\[\]<>—\-…·]+")


def to_halfwidth(s: str) -> str:
    out = []
    for ch in s:
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def normalize(s: str) -> str:
    """全角转半角 + 去标点空白 + 英文小写。中文数字不转, 避免误判"""
    return PUNCT.sub("", to_halfwidth(s or "")).lower()


def edit_distance(a: str, b: str) -> int:
    """字符级编辑距离（滚动数组, O(len(b)) 空间）"""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(ref: str, hyp: str) -> float:
    r, h = normalize(ref), normalize(hyp)
    if not r:
        return 0.0 if not h else 1.0
    return edit_distance(r, h) / len(r)


# ---------- 针对性保障 ----------

def split_by_time(segments: list, window: float = 30.0) -> list[str]:
    """按时间窗把分段拼成文本块, 用于分段 CER"""
    buckets, cur, start = [], [], None
    for seg in segments:
        t = float(seg.get("start", 0))
        if start is None:
            start = t
        if t - start >= window and cur:
            buckets.append("".join(cur))
            cur, start = [], t
        cur.append(seg.get("text", ""))
    if cur:
        buckets.append("".join(cur))
    return buckets


def percentile(values: list, p: float) -> float:
    if not values:
        return 0.0
    vs = sorted(values)
    k = max(0, min(len(vs) - 1, int(round((p / 100) * (len(vs) - 1)))))
    return vs[k]


def segment_cer_stats(ref_text: str, segments: list, window: float = 30.0) -> dict:
    hyp_blocks = split_by_time(segments, window)
    # 参考文本按同等比例切块, 保证可比
    n = len(hyp_blocks)
    if n == 0:
        return {"p50": 0.0, "p95": 0.0, "max": 0.0, "windows": 0}
    size = max(1, len(normalize(ref_text)) // n)
    ref_blocks, pos = [], 0
    nr = normalize(ref_text)
    for i in range(n):
        ref_blocks.append(nr[pos:pos + size] if i < n - 1 else nr[pos:])
        pos += size
    vals = [cer(r, h) for r, h in zip(ref_blocks, hyp_blocks)]
    return {"p50": round(percentile(vals, 50), 4),
            "p95": round(percentile(vals, 95), 4),
            "max": round(max(vals), 4), "windows": n}


NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def number_accuracy(ref_text: str, hyp_text: str) -> dict:
    r = NUM_RE.findall(normalize(ref_text))
    h = NUM_RE.findall(normalize(hyp_text))
    if not r:
        return {"total": 0, "hit": 0, "rate": 1.0}
    hit = sum(1 for x in r if x in h)
    return {"total": len(r), "hit": hit, "rate": round(hit / len(r), 4)}


def term_error_rate(terms: list, segments: list, ref_text: str) -> dict:
    """术语错字率: 只看含术语的段落"""
    terms = [t.strip() for t in terms if t.strip()]
    if not terms:
        return {"terms": 0, "segments": 0, "error_rate": None}
    hit_segs = [s for s in segments if any(t in s.get("text", "") for t in terms)]
    if not ref_text:
        return {"terms": len(terms), "segments": len(hit_segs), "error_rate": None}
    # 用整体 CER 近似: 参考里出现的术语若在转写中缺失/写错, 计入错误
    bad = 0
    hyp = "".join(s.get("text", "") for s in segments)
    for t in terms:
        if t in ref_text and t not in hyp:
            bad += 1
    return {"terms": len(terms), "segments": len(hit_segs),
            "error_rate": round(bad / max(1, len(terms)), 4)}


def hallucination_stats(segments: list) -> dict:
    text = "".join(s.get("text", "") for s in segments)
    rep = postprocess.repetition_ratio(text)
    _, stats = postprocess.clean_segments(segments)
    return {"repeat_ratio": round(rep, 4),
            "dup_segments": stats.get("merged", 0) + stats.get("trimmed", 0)}


# ---------- 主流程 ----------

def transcribe_once(audio: Path, model_name: str, device_pref: str,
                    scene: str, language: str, hotwords: str,
                    temperature: float | None = None) -> tuple[list, dict]:
    hw = engine.detect_hardware(force=True)
    m, dev, comp, batch = engine.pick_tier(hw, model_name, device_pref)
    cpu_threads = max(2, (__import__("os").cpu_count() or 4) - 2) if dev == "cpu" else 0
    model = engine.load_model(m, dev, comp,
                              local_dir=ROOT / "models", cpu_threads=cpu_threads)
    vad = postprocess.vad_params(scene)
    prompt = postprocess.build_prompt(scene, hotwords)

    t0 = time.time()
    segs, total = engine.transcribe(
        audio, model, language, hotwords, None, batch_size=batch,
        vad_parameters=vad, initial_prompt=prompt)
    cost = time.time() - t0
    segs, dup = postprocess.clean_segments(segs)
    info = {"model": m, "device": dev, "compute": comp, "batch": batch,
            "audio_sec": round(total, 1), "cost_sec": round(cost, 1),
            "rtf": round(cost / total, 2) if total else 0,
            "segments": len(segs), "dup_clean": dup}
    return segs, info


def main():
    ap = argparse.ArgumentParser(description="转写质量基准")
    ap.add_argument("audio")
    ap.add_argument("--ref", default="", help="参考文本（有则算 CER）")
    ap.add_argument("--scene", default="default",
                    choices=list(postprocess.SCENES.keys()))
    ap.add_argument("--model", default="auto")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--language", default="zh")
    ap.add_argument("--hotwords", default="")
    ap.add_argument("--repeat", type=int, default=1,
                    help="重复跑的遍数，>1 时算自一致性")
    ap.add_argument("--json", default="", help="把结果写到指定 json")
    args = ap.parse_args()

    audio = Path(args.audio)
    if not audio.exists():
        print(f"音频不存在: {audio}")
        return 1

    runs, last_segs = [], None
    for i in range(max(1, args.repeat)):
        print(f"\n[第 {i+1} 遍] 转写中…")
        segs, info = transcribe_once(audio, args.model, args.device,
                                     args.scene, args.language, args.hotwords)
        print(f"  模型 {info['model']}/{info['device']} · "
              f"{info['audio_sec']:.0f}s 音频用 {info['cost_sec']:.1f}s · "
              f"RTF {info['rtf']} · {info['segments']} 段")
        runs.append((segs, info))
        last_segs = segs

    result = {"audio": str(audio), "scene": args.scene, "runs": [r[1] for r in runs]}
    hyp_text = "".join(s.get("text", "") for s in last_segs)

    if args.ref:
        ref_text = Path(args.ref).read_text(encoding="utf-8")
        print("\n[质量指标]")
        base = cer(ref_text, hyp_text)
        print(f"  CER（标准）      {base:.4f}")
        seg = segment_cer_stats(ref_text, last_segs)
        print(f"  分段 CER          P50 {seg['p50']:.4f} / P95 {seg['p95']:.4f} / "
              f"最大 {seg['max']:.4f}（{seg['windows']} 窗）")
        num = number_accuracy(ref_text, hyp_text)
        print(f"  数字准确率        {num['hit']}/{num['total']} = {num['rate']:.2%}")
        terms = [w for w in re.split(r"[\n,，、;；]+", args.hotwords) if w.strip()]
        if terms:
            te = term_error_rate(terms, last_segs, ref_text)
            print(f"  术语错误率        {te['error_rate']:.2%}（{te['terms']} 个术语）")
        hal = hallucination_stats(last_segs)
        print(f"  重复 n-gram 占比   {hal['repeat_ratio']:.2%}")
        print(f"  清理掉的重复段     {hal['dup_segments']} 段")
        result.update({"cer": round(base, 4), "segment_cer": seg,
                       "number": num, "hallucination": hal})

    if args.repeat > 1:
        print("\n[自一致性]")
        pairs = []
        for i in range(len(runs) - 1):
            a = "".join(s.get("text", "") for s in runs[i][0])
            b = "".join(s.get("text", "") for s in runs[i + 1][0])
            pairs.append(round(cer(a, b), 4))
        print(f"  相邻两遍互算 CER  {pairs}")
        print("  （越低越稳定；>0.15 说明解码不稳定，长音频尤其要看这个）")
        result["self_cer"] = pairs

    if args.json:
        Path(args.json).write_text(
            json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n结果已写入 {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
