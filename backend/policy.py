# -*- coding: utf-8 -*-
"""运行模式 → 执行计划

用户只需要选一个模式（速度 / 均衡 / 质量），其余参数由这里派生。

为什么要有这一层
----------------
之前 8 个参数散在 transcribe / output 两处，组合出的"质量"可能是
"大模型 + 关校对 + 关总结"，用户以为在提质其实在降质。
把派生逻辑收在一处，执行层只吃 plan，不再直接读设置。
"""
from . import engine

MODES = ("speed", "balanced", "quality")

# 模式 -> 执行计划
# batch: 批量推理大小(0=逐段); beam: 解码宽度; verify: 字幕核对档位
PRESETS = {
    "speed": {
        "label": "速度",
        "tier": "small",            # 模型档位; GPU 上会被 turbo 覆盖，见 resolve()
        "gpu_tier": "large-v3-turbo",
        "batch": 4,
        "beam_size": 1,
        "verify": "off",
        "proofread": False,
        "summary": False,
        "scene": "auto",
    },
    "balanced": {
        "label": "均衡",
        "tier": "large-v3-turbo",
        "gpu_tier": "large-v3-turbo",
        "batch": 8,
        "beam_size": 5,
        "verify": "doubt",
        "proofread": True,
        "summary": True,
        "scene": "auto",
    },
    "quality": {
        "label": "质量",
        "tier": "large-v3",
        "gpu_tier": "large-v3",
        "batch": 8,
        "beam_size": 5,
        "verify": "sample",         # 存疑 + 全片抽样
        "proofread": True,
        "summary": True,
        "scene": "auto",
    },
}

# 用户高级设置里显式改过的项, 优先级高于模式派生
OVERRIDABLE = ("tier", "device", "scene", "language", "hotwords",
               "verify", "proofread", "summary", "batch", "beam_size")


def resolve(settings: dict, hw: dict | None = None) -> dict:
    """把 settings 合成一份执行计划

    优先级: 高级设置显式值 > 模式预设 > 硬件自适应
    """
    s = settings or {}
    tr = s.get("transcribe", {}) or {}
    out = s.get("output", {}) or {}

    mode = s.get("mode") or tr.get("preset") or "quality"
    if mode not in MODES:
        mode = "quality"
    plan = dict(PRESETS[mode])
    plan["mode"] = mode

    hw = hw or engine.detect_hardware()
    has_gpu = bool(hw.get("cuda"))

    # 模式给的档位; 速度模式在 GPU 上用 turbo（small 在 GPU 上反而更慢且更不准）
    tier = plan["gpu_tier"] if (has_gpu and mode == "speed") else plan["tier"]
    if tr.get("tier") and tr["tier"] != "auto":
        tier = tr["tier"]          # 用户手动指定档位
    plan["tier"] = tier
    plan["device"] = tr.get("device", "auto") or "auto"
    plan["language"] = tr.get("language", "zh") or "zh"
    plan["hotwords"] = tr.get("hotwords", "") or ""
    plan["scene"] = tr.get("scene", "auto") or "auto"

    # 字幕核对: 用户显式设置覆盖模式预设
    v = out.get("verify_subtitle", None)
    if isinstance(v, bool):        # 旧配置兼容（迁移层也会处理）
        v = "doubt" if v else "off"
    if v in ("off", "doubt", "sample"):
        plan["verify"] = v

    for key in ("proofread", "summary"):
        val = out.get(key)
        if isinstance(val, bool):      # None 表示跟随模式
            plan[key] = val

    if isinstance(tr.get("batch"), int):
        plan["batch"] = tr["batch"]
    if isinstance(tr.get("beam_size"), int):
        plan["beam_size"] = tr["beam_size"]

    # 显存极小或无 GPU 时降批量
    if not has_gpu:
        plan["batch"] = 0
    return plan


def describe(plan: dict) -> str:
    """给界面用的一句话说明"""
    label = PRESETS.get(plan.get("mode", "quality"), {}).get("label", "")
    bits = [f"{label}模式", f"模型 {plan.get('tier')}"]
    if plan.get("batch"):
        bits.append(f"批量 {plan['batch']}")
    bits.append("字幕核对" + {"off": "关", "doubt": "存疑", "sample": "全片"}.get(
        plan.get("verify", "off"), "关"))
    if not plan.get("proofread"):
        bits.append("无 AI 校对")
    if not plan.get("summary"):
        bits.append("无总结")
    return " · ".join(bits)
