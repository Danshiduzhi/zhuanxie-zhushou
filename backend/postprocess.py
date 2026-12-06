# -*- coding: utf-8 -*-
"""转写后处理与场景参数

两件事:
1. 按素材类型给 VAD / 解码参数预设（不写死一套）
2. 清理 Whisper 长音频常见的幻觉重复

幻觉的典型形态:
  - 相邻多段文本完全相同（静音段循环输出"谢谢观看"）
  - 单段内部同一句重复十几遍
两者都会污染文档和存疑统计, 且会让 CER 变差。
"""
import re

from . import applog

# 场景 -> VAD 参数
# 阈值越低越容易判成语音(嘈杂环境用), 静音时长越短切得越碎
SCENES = {
    "default": {"threshold": 0.50, "min_silence_duration_ms": 500,
                "speech_pad_ms": 400, "note": "通用"},
    "meeting": {"threshold": 0.45, "min_silence_duration_ms": 600,
                "speech_pad_ms": 500, "note": "会议/多人讨论, 停顿换人说"},
    "lecture": {"threshold": 0.40, "min_silence_duration_ms": 800,
                "speech_pad_ms": 500, "note": "讲课/讲座, 长句与板书停顿"},
    "interview": {"threshold": 0.35, "min_silence_duration_ms": 400,
                  "speech_pad_ms": 400, "note": "采访/对话, 语速快、音量不稳"},
    "noisy": {"threshold": 0.30, "min_silence_duration_ms": 300,
              "speech_pad_ms": 300, "note": "嘈杂/远场, 宁可多切"},
}

# 场景 -> 提示词风格(配合热词一起给模型)
SCENE_PROMPT = {
    "default": "以下是简体中文的语音转写，请使用规范标点。",
    "meeting": "以下是简体中文的会议记录，可能有多人交替发言，请使用规范标点。",
    "lecture": "以下是简体中文的课程讲授，可能包含专业术语与数字，请使用规范标点。",
    "interview": "以下是简体中文的采访对话，语速较快，请使用规范标点。",
    "noisy": "以下是简体中文的现场录音，可能有背景噪声，请使用规范标点。",
}


def vad_params(scene: str, overrides: dict | None = None) -> dict:
    """场景 -> faster-whisper 的 vad_parameters"""
    base = dict(SCENES.get(scene) or SCENES["default"])
    base.pop("note", None)
    if overrides:
        for k, v in overrides.items():
            if k in base and isinstance(v, (int, float)):
                base[k] = v
    return base


def build_prompt(scene: str, hotwords: str) -> str:
    """initial_prompt: 场景风格 + 术语表, 与 hotwords 双通道并行"""
    style = SCENE_PROMPT.get(scene) or SCENE_PROMPT["default"]
    words = [w.strip() for w in re.split(r"[\n,，、;；]+", hotwords or "") if w.strip()]
    if words:
        return style + "术语写法参考：" + "、".join(words[:50]) + "。"
    return style


def _norm(text: str) -> str:
    return re.sub(r"[\s，。！？、；：\"'（）《》【】,.!?;:()\[\]<>-]+", "", text or "")


def clean_segments(segments: list, min_dup_len: int = 6) -> tuple[list, dict]:
    """清洗幻觉重复, 返回 (清洗后分段, 统计)

    规则(保守, 避免误删正常口语):
      1. 相邻段归一后完全相同且长度 >= min_dup_len -> 只保留第一条
      2. 单段内部同一子句重复 >= 3 次且占比 > 50% -> 保留一次
    """
    stats = {"merged": 0, "trimmed": 0, "dropped": 0}
    out = []
    prev_norm = None

    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        norm = _norm(text)

        # 规则 1: 相邻重复段
        if prev_norm is not None and norm and norm == prev_norm and len(norm) >= min_dup_len:
            stats["merged"] += 1
            # 把时间范围并到上一段, 不新增
            if out:
                out[-1]["end"] = max(out[-1].get("end", 0), seg.get("end", 0))
            continue

        # 规则 2: 段内重复子句
        fixed, trimmed = _trim_internal_repeat(text)
        if trimmed:
            stats["trimmed"] += 1
            seg = dict(seg)
            seg["text"] = fixed
            norm = _norm(fixed)

        out.append(seg)
        prev_norm = norm

    return out, stats


def _trim_internal_repeat(text: str, min_times: int = 3) -> tuple[str, bool]:
    """单段里同一子句刷屏时截断, 只留一轮"""
    parts = re.split(r"(?<=[。！？!?])", text)
    parts = [p for p in parts if p.strip()]
    if len(parts) < min_times:
        return text, False
    seen = {}
    for p in parts:
        k = _norm(p)
        if len(k) >= 3:
            seen[k] = seen.get(k, 0) + 1
    if not seen:
        return text, False
    top_key, top_n = max(seen.items(), key=lambda kv: kv[1])
    if top_n < min_times:
        return text, False
    kept, dropped, hit = [], 0, False
    for p in parts:
        if _norm(p) == top_key:
            if not hit:
                kept.append(p)
                hit = True
            else:
                dropped += 1
        else:
            kept.append(p)
    if dropped < min_times - 1:
        return text, False
    applog.get().info("段落内重复 %d 次, 已截断: %s", dropped, top_key[:20])
    return "".join(kept), True


def repetition_ratio(text: str, n: int = 3) -> float:
    """n-gram 重复率, 用于质量指标(1.0 表示全是重复)"""
    chars = _norm(text)
    if len(chars) < n * 2:
        return 0.0
    grams = [chars[i:i + n] for i in range(len(chars) - n + 1)]
    if not grams:
        return 0.0
    return 1.0 - len(set(grams)) / len(grams)
