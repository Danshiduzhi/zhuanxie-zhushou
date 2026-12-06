# -*- coding: utf-8 -*-
"""核心逻辑回归测试（不依赖模型与网络）

运行: python tests/test_core.py
"""
import json
import shutil
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:                      # Windows 控制台默认 cp1252, 打印中文会崩
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from backend import config, docgen, engine, naming, paths, proofread  # noqa: E402
from backend.tasks import Worker, _is_oom, _norm_created  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


def test_naming():
    cases = {
        "20260822_测试录音": "测试录音",
        "录屏 2026-08-31 15-30 产品评审会": "产品评审会",
        "VID_20260831_153012": "未命名",
        "1080p_理财咨询_20260831_x264": "理财咨询",
        "会议录音_最终版_copy": "会议录音 最终版",
    }
    for src, want in cases.items():
        got = naming.clean_label(src)
        check(f"clean_label({src!r})", got == want, f"得到 {got!r}")

    stem, mtime = naming.canonical_stem(Path(__file__).resolve())
    check("canonical_stem 含日期前缀", stem[:10].count("-") == 2, stem)
    check("ts 短格式", naming.ts(75, 300) == "01:15")
    check("ts 长格式", naming.ts(3675, 4000) == "01:01:15")


def test_config():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "config.json"
        cfg = config.default_settings()
        cfg["api"]["api_key"] = "sk-test-123"
        config.save(p, cfg)
        raw = json.loads(p.read_text(encoding="utf-8"))
        check("密钥不明文落盘", raw["api"]["api_key"] != "sk-test-123", raw["api"]["api_key"][:16])
        back = config.load(p)
        check("密钥可解密还原", back["api"]["api_key"] == "sk-test-123", back["api"]["api_key"][:16])
        check("默认包含 device", back["transcribe"].get("device") == "auto")
        check("旧版 diarize 被移除", "diarize" not in back)

        # 历史明文配置兼容
        p.write_text(json.dumps({"api": {"api_key": "plain-key"}}), encoding="utf-8")
        check("兼容历史明文", config.load(p)["api"]["api_key"] == "plain-key")


def test_tasks_helpers():
    check("created 浮点原样", _norm_created(123.5) == 123.5)
    check("created 字符串转时间戳", _norm_created("2026-08-22 09:01:00") > 1_700_000_000)
    check("created 非法值归零", _norm_created(None) == 0.0)
    check("OOM 识别", _is_oom(RuntimeError("CUDA out of memory")) is True)
    check("非 OOM 不误判", _is_oom(RuntimeError("file not found")) is False)


def test_json_atomic_and_progress():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "tasks.json"
        naming.save_json(p, {"a": 1})
        check("JSON 落盘可读回", naming.load_json(p) == {"a": 1})
        check("不残留临时文件", not p.with_name(p.name + ".tmp").exists())

        worker = Worker(paths.ensure(Path(d)), config.default_settings())
        task = {"progress": 0.5}
        worker._advance(task, 0.4)
        check("进度不倒退", task["progress"] == 0.5, str(task["progress"]))
        worker._advance(task, 0.6)
        check("进度正常前进", task["progress"] == 0.6, str(task["progress"]))
        worker._advance(task, 1.0)
        check("处理中进度封顶 99%", task["progress"] == 0.99, str(task["progress"]))


def test_proofread():
    segs = [{"start": 0, "end": 2, "text": "第一行", "doubt": False},
            {"start": 2, "end": 4, "text": "第二行", "doubt": True},
            {"start": 4, "end": 6, "text": "第三行", "doubt": False}]
    corrected = "[00:00] 第一行改\n[00:02] 第二行改 [存疑]"
    merged = proofread.merge_corrected(segs, 10, corrected)
    lines = merged.splitlines()
    check("对齐后行数不变", len(lines) == 3, str(len(lines)))
    check("缺行回退原文", "第三行" in lines[2], lines[2])
    check("存疑标记保留", "[存疑]" in lines[1], lines[1])

    chunks = proofread._split_chunks([{"text": "x" * 100}] * 50, 4000)
    check("分块非空且总量守恒", sum(len(c) for c in chunks) == 50, str(len(chunks)))
    parts = proofread._split_by_chars("a" * 100 + "\n" + "b" * 100, 120)
    check("长文切分", len(parts) >= 2, str(len(parts)))

    body, doubts = proofread._parse_corrected(
        "[00:01] 正文\n【存疑清单】\n[00:05] 这里听不清\n无")
    check("校对正文保留", body == "[00:01] 正文", body)
    check("存疑时间戳保留", doubts == ["[00:05] 这里听不清"], str(doubts))


def test_pick_tier():
    gpu_8 = {"cuda": True, "vram_gb": 8, "cores": 8, "ram_gb": 16}
    gpu_4 = {"cuda": True, "vram_gb": 4, "cores": 8, "ram_gb": 16}
    cpu_strong = {"cuda": False, "vram_gb": 0, "cores": 16, "ram_gb": 32}
    cpu_weak = {"cuda": False, "vram_gb": 0, "cores": 4, "ram_gb": 6}

    m, dev, comp, batch = engine.pick_tier(gpu_8, "auto")
    check("8G 显存用 GPU + large-v3", (m, dev, comp) == ("large-v3", "cuda", "float16"), f"{m}/{dev}/{comp}")
    check("8G 显存批量=8", batch == 8, str(batch))

    m2, dev2, comp2, batch2 = engine.pick_tier(gpu_4, "auto")
    check("4G 显存降精度", comp2 == "int8_float16", comp2)
    check("4G 显存批量=4", batch2 == 4, str(batch2))

    m3, dev3, comp3, batch3 = engine.pick_tier(cpu_strong, "auto")
    check("强 CPU 用 turbo/int8", (m3, dev3, comp3) == ("large-v3-turbo", "cpu", "int8"),
          f"{m3}/{dev3}/{comp3}")
    check("CPU 不开批量", batch3 == 0, str(batch3))

    _, dev4, _, _ = engine.pick_tier(cpu_weak, "auto")
    check("弱机仍走 CPU", dev4 == "cpu")

    _, dev5, _, batch5 = engine.pick_tier(gpu_8, "auto", "cpu")
    check("强制 CPU 生效", dev5 == "cpu" and batch5 == 0, f"{dev5}/{batch5}")

    _, dev6, _, _ = engine.pick_tier(cpu_strong, "auto", "cuda")
    check("无显卡时强制 GPU 自动回退", dev6 == "cpu", dev6)

    m7, _, _, _ = engine.pick_tier(gpu_8, "medium")
    check("手动档位优先", m7 == "medium", m7)


def test_docgen():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "a.srt"
        segs = [{"start": 0.0, "end": 2.5, "text": "你好"},
                {"start": 2.5, "end": 5.0, "text": "世界"}]
        docgen.build_srt(segs, 5, out)
        content = out.read_text(encoding="utf-8")
        check("srt 序号", content.startswith("1\n"), content[:20])
        check("srt 时间格式", "00:00:00.000 --> 00:00:02.500" in content, content[:60])
        check("srt 文本", "你好" in content and "世界" in content)

        # 毫秒四舍五入不能出现 60.000
        docgen.build_srt([{"start": 59.9994, "end": 60.0, "text": "x"}], 61,
                         out)
        content = out.read_text(encoding="utf-8")
        check("srt 跨分钟时间正确", "00:00:59.999 --> 00:01:00.000" in content,
              content[:60])


def test_model_cache():
    class FakeWhisper:
        created = 0

        def __init__(self, *args, **kwargs):
            type(self).created += 1

    fake = types.ModuleType("faster_whisper")
    fake.WhisperModel = FakeWhisper
    old = sys.modules.get("faster_whisper")
    sys.modules["faster_whisper"] = fake
    engine.clear_model_cache()
    try:
        a = engine.load_model("large-v3", "cpu", "int8", cpu_threads=4)
        b = engine.load_model("large-v3", "cpu", "int8", cpu_threads=4)
        check("同配置模型复用", a is b and FakeWhisper.created == 1,
              str(FakeWhisper.created))
        c = engine.load_model("large-v3", "cpu", "int8", cpu_threads=2)
        check("不同线程数另建模型", c is not a and FakeWhisper.created == 2,
              str(FakeWhisper.created))
    finally:
        engine.clear_model_cache()
        if old is None:
            sys.modules.pop("faster_whisper", None)
        else:
            sys.modules["faster_whisper"] = old


def test_cleanup():
    with tempfile.TemporaryDirectory() as d:
        dirs = paths.ensure(Path(d))
        worker = Worker(dirs, config.default_settings())
        worker.settings["output"]["keep_source"] = False
        stem = "2026-01-01_00-00_test"
        wav = Path(dirs["audio"]) / f"{stem}.wav"
        wav.write_bytes(b"wav")
        out = Path(dirs["docs"]) / stem
        out.mkdir(parents=True)
        mp3 = out / f"{stem}_音频.mp3"
        mp3.write_bytes(b"mp3")
        task = {"stem": stem, "outputs": {"audio": str(mp3)}, "is_copy": False}
        worker._cleanup_intermediate(task)
        check("清理中间 wav", not wav.exists())
        check("不保留时不删源文件但删 mp3", not mp3.exists())
        check("清理后不再暴露音频", task["outputs"]["audio"] is None)


def test_extract_audio():
    src = ROOT / "testdata" / "speech.wav"
    ffmpeg = engine.ffmpeg_path()
    if not src.exists() or not (Path(ffmpeg).exists() or shutil.which(ffmpeg)):
        print("  skip 无测试音频或 ffmpeg")
        return
    with tempfile.TemporaryDirectory() as d:
        wav, mp3 = Path(d) / "a.wav", Path(d) / "a.mp3"
        seen = []
        dur, name = engine.extract_audio(src, wav, mp3, progress_cb=seen.append)
        check("单次解码产出 wav", wav.exists() and wav.stat().st_size > 0)
        check("单次解码产出 mp3", mp3.exists() and mp3.stat().st_size > 0)
        check("返回时长", dur > 0, str(dur))
        check("进度收尾到 1", bool(seen) and seen[-1] == 1.0, str(seen[-3:]))
        check("进度单调", all(b >= a for a, b in zip(seen, seen[1:])), str(seen[:8]))


def test_ocrcheck():
    from backend import ocrcheck
    a = "今天我们来讨论转写助手的进度条问题"
    b = "今天我们来讨论转写助手的进度条问题。"
    c = "完全不同的一段内容"
    check("字幕相似度-几乎相同", ocrcheck.similarity(a, b) > 0.9,
          f"{ocrcheck.similarity(a, b):.2f}")
    check("字幕相似度-不同", ocrcheck.similarity(a, c) < 0.35,
          f"{ocrcheck.similarity(a, c):.2f}")
    check("归一化去标点", ocrcheck._norm("你好，世界！") == "你好世界")
    check("空串相似度为0", ocrcheck.similarity("", a) == 0.0)


def test_models_catalog():
    from backend import models
    check("模型清单含 turbo", "large-v3-turbo" in models.CATALOG)
    check("每个模型都有仓库", all(m.get("repo") for m in models.CATALOG.values()))
    ok, msg = models.verify_dir(Path("不存在的目录"))
    check("缺失目录被识别", ok is False, msg)


def test_postprocess():
    from backend import postprocess
    segs = [
        {"start": 0, "end": 3, "text": "第一段正常内容在这里"},
        {"start": 3, "end": 6, "text": "谢谢观看谢谢观看"},
        {"start": 6, "end": 9, "text": "谢谢观看谢谢观看"},
        {"start": 9, "end": 12, "text": "结尾还有一句正常的话"},
    ]
    out, stats = postprocess.clean_segments(segs)
    check("相邻重复段被合并", len(out) == 3, str(len(out)))
    check("合并计数", stats["merged"] == 1, str(stats))

    # 段内重复子句
    s2 = [{"start": 0, "end": 10,
           "text": "大家好。" * 6 + "今天讲三件事。"}]
    out2, st2 = postprocess.clean_segments(s2)
    check("段内重复被截断", out2[0]["text"].count("大家好。") == 1,
          out2[0]["text"][:40])
    check("截断计数", st2["trimmed"] == 1, str(st2))

    # 正常口语重复不应被删（短于阈值）
    s3 = [{"start": 0, "end": 1, "text": "对对对"},
          {"start": 1, "end": 2, "text": "对对对"}]
    out3, _ = postprocess.clean_segments(s3)
    check("短重复不误删", len(out3) == 2, str(len(out3)))

    vad = postprocess.vad_params("meeting")
    check("会议场景阈值", vad["threshold"] == 0.45, str(vad))
    check("未知场景回落默认", postprocess.vad_params("xxx")["threshold"] == 0.5)
    prompt = postprocess.build_prompt("lecture", "李华" + chr(10) + "Transformer")
    check("提示词含术语", "李华" in prompt and "Transformer" in prompt, prompt[:60])
    check("重复率计算", postprocess.repetition_ratio("abcabcabc") > 0.5)


def test_summary_recommend():
    from backend.models import recommend_summary_model as rec
    gpu8 = {"cuda": True, "vram_gb": 8, "ram_gb": 16, "cores": 20}
    gpu16 = {"cuda": True, "vram_gb": 16, "ram_gb": 32, "cores": 16}
    gpu4 = {"cuda": True, "vram_gb": 4, "ram_gb": 16, "cores": 8}
    cpu = {"cuda": False, "vram_gb": 0, "ram_gb": 32, "cores": 16}

    d = rec(gpu8)
    check("8G 显存=可选且默认 3b",
          d["level"] == "optional" and d["model"] == "3b", str(d))
    d = rec(gpu16)
    check("16G 显存=推荐 7b",
          d["level"] == "strong_yes" and d["model"] == "7b", str(d))
    d = rec(gpu4)
    check("4G 显存不建议 7b", d["level"] == "no", str(d))
    d = rec(cpu)
    check("无独显不推荐 7b", d["level"] in ("optional", "no"), str(d))
    d = rec(gpu16, free_disk_gb=2)
    check("磁盘不足否决 7b",
          d["level"] == "no" and "磁盘" in d["reason"], str(d))
    check("推荐都带理由", all(rec(h)["reason"] for h in (gpu8, gpu16, gpu4, cpu)))


def test_keywords():
    from backend import keywords
    from backend.naming import build_stem
    from datetime import datetime

    t1 = ("年金险的核心是锁定长期利率。很多客户关心增额终身寿和年金险的区别。"
          "增额终身寿侧重资产传承。理财规划里保险只是一环。年金险侧重养老现金流。"
          "增额终身寿的回本周期要看现金价值表。")
    words = keywords.extract_by_stats(t1, 3)
    check("提到年金险", any("年金险" in w for w in words), str(words))
    check("无零碎虚词", all(not w.endswith(("的", "是", "在")) for w in words), str(words))
    check("词数不超过 3", len(words) <= 3, str(words))

    m = datetime(2026, 12, 5, 22, 30)
    stem = build_stem(m, ["年金险", "理财规划"])
    check("命名含关键词", stem == "2026-12-05_22-30_年金险-理财规划", stem)
    fallback = build_stem(m, [], "20260822_测试录音")
    check("无词回落原文件名", fallback.endswith("测试录音"), fallback)
    check("禁用字符过滤", "//" not in keywords.build_suffix(["a/b", "c"]))


def main():
    for fn in (test_naming, test_config, test_tasks_helpers,
               test_json_atomic_and_progress, test_proofread, test_pick_tier,
               test_model_cache, test_cleanup, test_docgen, test_extract_audio,
               test_cmd_bbox, test_ocrcheck, test_models_catalog, test_postprocess)         if False else (test_naming, test_config, test_tasks_helpers,
               test_json_atomic_and_progress, test_proofread, test_pick_tier,
               test_model_cache, test_cleanup, test_docgen, test_extract_audio,
               test_ocrcheck, test_models_catalog, test_postprocess,
               test_summary_recommend, test_keywords):
        print(f"\n[{fn.__name__}]")
        fn()
    print(f"\n通过 {len(PASS)} 项, 失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项: " + ", ".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
