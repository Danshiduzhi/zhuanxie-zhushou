# -*- coding: utf-8 -*-
"""画面字幕核对: 抽帧 + OCR, 用视频里烧录的字幕复核不确定的转写片段

思路
----
ASR 听不清的词, 往往字幕里写得很清楚。对每个 [存疑] 片段:
  1. 用 ffmpeg 在片段中点抽一帧
  2. 裁掉上部, 只留下方字幕区(默认下方 30%)
  3. RapidOCR 识别文字
  4. 与 ASR 原文做字符级相似度比较
  5. 给出判定: 一致 / 部分一致 / 不符 / 未检出字幕

依赖 rapidocr_onnxruntime 与 opencv, 未安装时功能自动禁用, 不影响转写主流程。
"""
import re
import subprocess
import tempfile
from pathlib import Path

from . import applog

_engine = None
_engine_failed = False

# 判定阈值(字符级相似度)
SIM_AGREE = 0.60
SIM_PARTIAL = 0.30


def available() -> bool:
    """OCR 组件是否可用"""
    global _engine_failed
    if _engine_failed:
        return False
    try:
        import cv2  # noqa: F401
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _get_engine():
    global _engine, _engine_failed
    if _engine is not None:
        return _engine
    if _engine_failed:
        return None
    try:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
        return _engine
    except Exception as e:
        _engine_failed = True
        applog.get().warning("OCR 引擎初始化失败, 画面字幕核对将跳过: %s", e)
        return None


def _norm(text: str) -> str:
    """去掉标点与空白, 只留文字和数字, 便于比较"""
    return re.sub(r"[^\w\u4e00-\u9fff]", "", text or "").lower()


def similarity(a: str, b: str) -> float:
    """字符级相似度 0~1"""
    import difflib
    x, y = _norm(a), _norm(b)
    if not x or not y:
        return 0.0
    return difflib.SequenceMatcher(None, x, y).ratio()


def _grab_frame(video: Path, seconds: float, out_png: Path,
                bottom_ratio: float = 0.30) -> bool:
    """抽一帧并裁出字幕区"""
    try:
        import cv2
    except Exception:
        return False
    ffmpeg = None
    try:
        from .engine import ffmpeg_path
        ffmpeg = ffmpeg_path()
    except Exception:
        return False
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error",
           "-ss", f"{max(0.0, seconds):.2f}", "-i", str(video),
           "-frames:v", "1", "-y", str(out_png)]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=30)
        if r.returncode != 0 or not out_png.exists():
            return False
        img = cv2.imread(str(out_png))
        if img is None:
            return False
        h, w = img.shape[:2]
        crop = img[int(h * (1 - bottom_ratio)):, :]
        # 放大一点有助于小字识别
        crop = cv2.resize(crop, None, fx=1.6, fy=1.6,
                          interpolation=cv2.INTER_CUBIC)
        cv2.imwrite(str(out_png), crop)
        return True
    except Exception as e:
        applog.get().debug("抽帧失败 %.1fs: %s", seconds, e)
        return False


def _ocr_text(png: Path) -> str:
    engine = _get_engine()
    if engine is None or not png.exists():
        return ""
    try:
        result, _ = engine(str(png))
        if not result:
            return ""
        return " ".join(line[1] for line in result if len(line) > 1)
    except Exception as e:
        applog.get().debug("OCR 失败: %s", e)
        return ""


def verify_segment(video: Path, seg: dict, tmp_dir: Path,
                   bottom_ratio: float = 0.30) -> dict:
    """核对单个片段, 返回 {ocr_text, ocr_sim, verdict}"""
    mid = (float(seg.get("start", 0)) + float(seg.get("end", 0))) / 2
    png = tmp_dir / f"ocr_{abs(hash((str(video), round(mid, 2)))) % 10**8}.png"
    if not _grab_frame(video, mid, png, bottom_ratio):
        return {"ocr_text": "", "ocr_sim": 0.0, "verdict": "抽帧失败"}
    text = _ocr_text(png)
    try:
        png.unlink()
    except OSError:
        pass
    if not text.strip():
        return {"ocr_text": "", "ocr_sim": 0.0, "verdict": "未检出字幕"}

    sim = similarity(seg.get("text", ""), text)
    if sim >= SIM_AGREE:
        verdict = "与画面字幕一致"
    elif sim >= SIM_PARTIAL:
        verdict = "与画面字幕部分一致"
    else:
        verdict = "与画面字幕不符"
    return {"ocr_text": text.strip()[:120], "ocr_sim": round(sim, 3),
            "verdict": verdict}


def detect_subtitles(video: Path, probes: int = 3, bottom_ratio: float = 0.30) -> bool:
    """探测视频底部有没有烧录字幕: 抽几个点, 任一命中即认为有"""
    if not available():
        return False
    tmp_dir = Path(tempfile.mkdtemp(prefix="zx-probe-"))
    try:
        dur = 0.0
        try:
            from .engine import probe_duration
            dur = probe_duration(video)
        except Exception:
            dur = 0.0
        if dur <= 0:
            return False
        hits = 0
        for i in range(probes):
            t = dur * (i + 1) / (probes + 1)
            png = tmp_dir / f"probe_{i}.png"
            if not _grab_frame(video, t, png, bottom_ratio):
                continue
            if _ocr_text(png).strip():
                hits += 1
            try:
                png.unlink()
            except OSError:
                pass
        applog.get().info("字幕探测: %d/%d 帧命中", hits, probes)
        return hits > 0
    finally:
        try:
            for f in tmp_dir.glob("*.png"):
                f.unlink()
            tmp_dir.rmdir()
        except Exception:
            pass


def verify_sampled(video: Path, segments: list, total: float,
                   interval: float = 60.0, bottom_ratio: float = 0.30,
                   max_items: int = 80, should_cancel=None) -> list:
    """全片抽样核对: 每 interval 秒抽一帧, 与覆盖该时刻的分段比对

    返回冲突项列表 [{t, text, ocr_text, ocr_sim, verdict}]
    先探测有无字幕, 没有直接返回空, 避免空跑。
    """
    if not available() or total <= 0 or not segments:
        return []
    if not detect_subtitles(video, 3, bottom_ratio):
        return []

    conflicts = []
    seen_seg = set()          # 同一分段多个采样点只报一次
    tmp_dir = Path(tempfile.mkdtemp(prefix="zx-sample-"))
    n = 0
    try:
        t = interval / 2
        while t < total and n < max_items:
            if should_cancel and should_cancel():
                break
            seg = _segment_at(segments, t)
            if seg is None or seg.get("start") in seen_seg:
                t += interval
                continue
            seen_seg.add(seg.get("start"))
            png = tmp_dir / f"s_{n}.png"
            if _grab_frame(video, t, png, bottom_ratio):
                text = _ocr_text(png)
                if text.strip():
                    sim = similarity(seg.get("text", ""), text)
                    if sim < SIM_AGREE:
                        conflicts.append({
                            "t": _fmt(seg.get("start", 0), total),
                            "text": (seg.get("text") or "")[:80],
                            "ocr_text": text.strip()[:120],
                            "ocr_sim": round(sim, 3),
                            "verdict": ("与画面字幕部分一致" if sim >= SIM_PARTIAL
                                        else "与画面字幕不符"),
                            "source": "画面字幕抽样",
                        })
                try:
                    png.unlink()
                except OSError:
                    pass
            n += 1
            t += interval
        applog.get().info("全片抽样: %d 帧, 冲突 %d 条", n, len(conflicts))
        return conflicts
    finally:
        try:
            for f in tmp_dir.glob("*.png"):
                f.unlink()
            tmp_dir.rmdir()
        except Exception:
            pass


def _segment_at(segments: list, t: float):
    """找覆盖时刻 t 的分段"""
    for seg in segments:
        if seg.get("start", 0) <= t <= seg.get("end", 0):
            return seg
    return None


def verify_doubtful(video: Path, segments: list, doubtful: list, total: float = 0,
                    max_items: int = 30, bottom_ratio: float = 0.30,
                    should_cancel=None) -> list:
    """对存疑片段批量核对, 结果原地写回 doubtful 条目并返回

    只处理 doubtful 里的条目; 用出现时间匹配回原始分段(取文本/起止)。
    """
    if not available() or not doubtful:
        return doubtful

    # 建立 时间 -> 分段 的索引, 便于按存疑条目的时间戳找到原文
    by_time = {}
    for seg in segments:
        by_time.setdefault(_fmt(seg.get("start", 0), total), seg)

    tmp_dir = Path(tempfile.mkdtemp(prefix="zx-ocr-"))
    done = 0
    try:
        for item in doubtful:
            if should_cancel and should_cancel():
                break
            if done >= max_items:
                break
            seg = by_time.get(item.get("t", ""))
            if not seg:
                continue
            if should_cancel and should_cancel():
                break
            res = verify_segment(video, seg, tmp_dir, bottom_ratio)
            item.update(res)
            done += 1
            applog.get().info("字幕核对 %s: %s (%.2f)",
                              item.get("t"), res["verdict"], res["ocr_sim"])
    finally:
        try:
            for f in tmp_dir.glob("*.png"):
                f.unlink()
            tmp_dir.rmdir()
        except Exception:
            pass
    return doubtful


def _fmt(sec: float, total: float) -> str:
    from .naming import ts
    return ts(sec, total)
