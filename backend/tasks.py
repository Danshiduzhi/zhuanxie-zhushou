# -*- coding: utf-8 -*-
"""任务队列与持久化: 单线程顺序处理, 状态落盘, 支持断点续跑与中途取消"""
import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import applog, docgen, engine, proofread
from .naming import VIDEO_EXTS, canonical_stem, load_json, save_json, ts

STAGES = ("待处理", "提取音频", "转写中", "AI校对", "总结提炼", "生成文档", "完成")
TERMINAL = ("done", "failed", "canceled")


class TaskCanceled(Exception):
    """用户取消, 用于打断阶段流程"""


def _is_oom(e: Exception) -> bool:
    """判断是否为显存/内存不足, 用于决定是否回退 CPU 重试"""
    msg = str(e).lower()
    keys = ("out of memory", "outofmemory", "cuda error", "cublas",
            "insufficient memory", "allocation failed", "cudnn")
    return any(k in msg for k in keys)


def _norm_created(v) -> float:
    """历史任务的 created 是字符串("2026-08-22 09:01:00"), 新任务是时间戳, 统一成 float"""
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return time.mktime(time.strptime(v, fmt))
            except ValueError:
                continue
    return 0.0


class Worker:
    def __init__(self, dirs: dict, settings: dict, on_settings_saved=None):
        self.dirs = dirs
        self.settings = settings
        self.on_settings_saved = on_settings_saved
        self.log = applog.get()
        self._lock = threading.RLock()
        self._wake_evt = threading.Event()
        self._last_progress_save = 0.0
        self._tasks = load_json(dirs["tasks"], [])
        for t in self._tasks:
            t.setdefault("is_copy", False)
            t.setdefault("cancel", False)
            t["created"] = _norm_created(t.get("created"))
            if t.get("status") in ("running", "queued"):
                t["status"] = "interrupted"
                t["error"] = "程序中断, 可重试"
        self._stop = False
        self._worker = None
        self._workers = []

    # ---------- 位置 ----------
    @property
    def dir_video(self) -> Path:
        return self.dirs["video"]

    @property
    def dir_out(self) -> Path:
        return self.dirs["docs"]

    def relocate(self, dirs: dict):
        """工作目录切换后刷新路径"""
        self.dirs = dirs

    # ---------- 配置 ----------
    def save_settings(self, new: dict):
        with self._lock:
            self.settings = new
        if self.on_settings_saved:
            self.on_settings_saved(new)

    # ---------- 任务管理 ----------
    def _save(self):
        save_json(self.dirs["tasks"], self._tasks)

    def list_tasks(self):
        with self._lock:
            return [dict(t) for t in self._tasks]

    def get_task(self, task_id: str):
        with self._lock:
            for t in self._tasks:
                if t["id"] == task_id:
                    return t
            return None

    def add_paths(self, paths: list[str], is_copy: bool = False) -> list[dict]:
        added = []
        with self._lock:
            for p in paths:
                vp = Path(p)
                if not vp.exists() or vp.suffix.lower() not in VIDEO_EXTS:
                    continue
                task = {"id": "t_" + uuid.uuid4().hex[:10],
                        "video": vp.name, "video_path": str(vp), "is_copy": is_copy,
                        "stem": "", "created": time.time(),
                        "status": "queued", "stage": STAGES[0], "progress": 0.0,
                        "error": None, "outputs": {}, "doubtful": [],
                        "meta": {}, "cancel": False}
                self._tasks.append(task)
                added.append(dict(task))
            self._save()
        self._wake()
        return added

    def retry(self, task_id: str):
        with self._lock:
            t = self.get_task(task_id)
            if t:
                t.update(status="queued", stage=STAGES[0], progress=0.0,
                         error=None, cancel=False)
                self._save()
        self._wake()

    def cancel(self, task_id: str):
        with self._lock:
            t = self.get_task(task_id)
            if not t:
                return
            t["cancel"] = True
            if t["status"] in ("queued", "interrupted"):
                t["status"] = "canceled"
                t["stage"] = "已取消"
            elif t["status"] == "running":
                t["cancel_stage"] = t.get("stage")   # 记下取消时所处阶段
                t["stage"] = "正在取消"
            self._save()

    def delete(self, task_id: str):
        with self._lock:
            self._tasks = [t for t in self._tasks if t["id"] != task_id]
            self._save()

    # ---------- 状态更新 ----------
    def _update(self, task, status=None, stage=None, progress=None, error=None,
                meta=None, save=True):
        with self._lock:
            if status:
                task["status"] = status
            if stage:
                task["stage"] = stage
            if progress is not None:
                task["progress"] = round(progress, 3)
            if error is not None:
                task["error"] = error
            if meta:
                task["meta"].update(meta)
            if save:
                self._save()

    def _check_cancel(self, task):
        if task.get("cancel"):
            raise TaskCanceled()

    def _progress_cb(self, task, base: float = 0.0, span: float = 1.0):
        """把子任务 0~1 的进度映射到整体区间的 base ~ base+span, 并节流写盘"""
        last = {"t": 0.0}

        def cb(p):
            self._check_cancel(task)
            now = time.time()
            if now - last["t"] > 0.4 or p >= 1:
                last["t"] = now
                self._advance(task,
                              base + max(0.0, min(1.0, p)) * span)
        return cb

    def _advance(self, task, value: float):
        """只增不减地推进进度, 避免心跳估算与真实回调互相覆盖造成倒退

        中间进度只改内存, 落盘按 2 秒节流 —— 界面读的是内存值不受影响,
        而长时间转写不再每 0.4 秒重写一次 tasks.json(状态/阶段变化仍立即落盘)。
        """
        with self._lock:
            if value <= (task.get("progress") or 0):
                return
            task["progress"] = round(min(0.99, value), 3)
            now = time.time()
            if now - self._last_progress_save >= 2.0:
                self._last_progress_save = now
                self._save()

    def _bump(self, task, value: float):
        """心跳用: 在 99% 以内单调推进"""
        self._advance(task, value)

    def _heartbeat(self, task, base: float, span: float, est_seconds: float,
                   stop: threading.Event):
        """批量推理不会边跑边吐结果, 靠时间估算让进度条动起来"""
        t0 = time.time()
        told = False
        while not stop.wait(1.0):
            if task.get("cancel"):
                # 批量推理无法中途打断, 只能等当前批次收尾; 先给用户一个明确反馈
                if not told:
                    told = True
                    self._update(task, stage="正在取消（等本批转写结束）", save=True)
                return
            elapsed = time.time() - t0
            frac = min(0.92, elapsed / max(est_seconds, 1.0))
            self._bump(task, base + span * frac)

    # ---------- 执行 ----------
    def start(self, workers: int = 1):
        """启动处理线程; 桌面端 1 个, 服务器端可多开"""
        if self._worker and self._worker.is_alive():
            return
        self._workers = [threading.Thread(target=self._loop, daemon=True)
                         for _ in range(max(1, workers))]
        for t in self._workers:
            t.start()
        self._worker = self._workers[0] if self._workers else None

    def stop(self):
        self._stop = True
        self._wake_evt.set()

    def _wake(self):
        self._wake_evt.set()
        self.start()

    def _claim(self):
        """原子领取一个排队任务(多线程下不会重复领取)"""
        with self._lock:
            for t in self._tasks:
                if t["status"] == "queued":
                    t["status"] = "running"
                    t["stage"] = STAGES[0]
                    t["progress"] = 0.0
                    self._save()
                    return t
        return None

    def _loop(self):
        while not self._stop:
            task = self._claim()
            if task is None:
                self._wake_evt.wait(1.0)   # 新任务入队时立即唤醒, 不再空等一秒
                self._wake_evt.clear()
                continue
            try:
                self._run(task)
            except (TaskCanceled, engine.Canceled, proofread.Canceled):
                self._finalize_canceled(task)
            except Exception as e:
                self.log.exception("任务失败: %s", task.get("video"))
                self._update(task, status="failed", stage="失败", error=str(e)[:500])
            time.sleep(0.3)

    def _finalize_canceled(self, task):
        failed_stage = task.get("cancel_stage") or task.get("stage") or "处理"
        self._cleanup_intermediate(task)
        self._update(task, status="canceled", stage="已取消",
                     error=f"已在「{failed_stage}」阶段取消")
        self.log.info("任务已取消: %s", task.get("video"))

    def _run(self, task: dict):
        self._update(task, status="running", error=None, stage=STAGES[0])
        s = self.settings
        self._plan = None
        video = Path(task["video_path"])
        if not video.exists():
            raise RuntimeError(f"源文件不存在: {video.name}")
        stem, mtime = canonical_stem(video)
        task["stem"] = stem
        out_dir = self.dir_out / stem
        out_dir.mkdir(parents=True, exist_ok=True)
        wav = self.dirs["audio"] / f"{stem}.wav"
        mp3 = out_dir / f"{stem}_音频.mp3"
        meta = {"video": video.name, "mtime": mtime.strftime("%Y-%m-%d %H:%M")}
        hw = engine.detect_hardware()
        from . import policy
        plan = policy.resolve(s, hw)
        self._plan = plan
        meta_plan = {"mode": plan["mode"], "tier": plan["tier"],
                     "verify": plan["verify"]}
        tr = s.get("transcribe", {})
        model_name, device, compute, batch = engine.pick_tier(
            hw, plan["tier"], plan["device"])
        batch = plan.get("batch", batch)
        seg_cache = self.dirs["text"] / f"{stem}.segments.json"
        cache_key = f"{model_name}({device})"

        self._check_cancel(task)

        # 阶段缓存: 同文件同模型 -> 复用转写结果, 省去重复识别
        cached = None
        if seg_cache.exists():
            try:
                c = load_json(seg_cache)
                if c.get("meta", {}).get("model") == cache_key and c.get("segments"):
                    cached = c
            except Exception:
                cached = None

        if cached:
            segments, total = cached["segments"], cached["meta"].get("duration", 0)
            meta.update({k: v for k, v in cached["meta"].items() if k != "model"})
            meta["model"] = cache_key
            meta["duration"] = total
            # 清理幻觉重复(静音循环刷屏), 统计写进 meta
            try:
                from . import postprocess as _pp
                segments, dup_stats = _pp.clean_segments(segments)
                if any(dup_stats.values()):
                    meta["dup_clean"] = dup_stats
                    self.log.info("重复清理: %s", dup_stats)
            except Exception as e:
                self.log.warning("重复清理失败: %s", e)
            # 只推进到转写结束位置(70%), 后面还有校对/总结/文档, 不能提前显示 100%
            self._update(task, stage="转写复用", progress=0.70)
            self.log.info("复用转写缓存: %s", stem)
        else:
            # 1. 提取音频 (进度 3% ~ 8%)
            self._update(task, stage=STAGES[1], progress=0.03)
            self._check_cancel(task)
            last_t = {"t": 0.0}

            def extract_cb(p):
                self._check_cancel(task)
                now = time.time()
                if now - last_t["t"] > 0.4 or p >= 1:
                    last_t["t"] = now
                    self._update(task, progress=0.03 + p * 0.05, save=True)

            duration, _ = engine.extract_audio(
                video, wav, mp3,
                should_cancel=lambda: bool(task.get("cancel")),
                progress_cb=extract_cb)
            meta["duration"] = duration
            self._check_cancel(task)

            # 2. 转写 (整体进度 8% ~ 70%)
            self._update(task, stage=STAGES[2], progress=0.08)
            cpu_threads = 0
            if device == "cpu":
                cpu_threads = max(2, (os.cpu_count() or 4) - 2)
            model = engine.load_model(model_name, device, compute,
                                      local_dir=self._models_dir(),
                                      cpu_threads=cpu_threads)
            cb = self._progress_cb(task, base=0.08, span=0.62)
            # 批量推理不吐中间结果, 用时间估算驱动进度条;
            # 估算按 8 倍实时(GPU large-v3 经验值), 真实进度到达时自动接管
            stop_hb = threading.Event()
            # GPU large-v3 约 8 倍实时, CPU 约 1.2 倍实时; 估算只是让进度条平滑
            speed = 8.0 if device == "cuda" else 1.2
            est = max(8.0, float(meta.get("duration") or 0) / speed)
            threading.Thread(target=self._heartbeat,
                             args=(task, 0.08, 0.62, est, stop_hb),
                             daemon=True).start()
            scene = plan.get("scene", "auto")
            from . import postprocess
            vad = postprocess.vad_params(
                scene if scene != "auto" else "default",
                tr.get("vad_overrides") or {})
            prompt = postprocess.build_prompt(
                scene if scene != "auto" else "default", plan.get("hotwords", ""))
            try:
                segments, total = engine.transcribe(
                    wav, model, plan.get("language", "zh"),
                    plan.get("hotwords", ""), cb, batch_size=batch,
                    vad_parameters=vad, initial_prompt=prompt,
                    beam_size=plan.get("beam_size", 5),
                    should_cancel=lambda: bool(task.get("cancel")))
            except Exception as e:
                # 显存不足: 退回 CPU 重跑, 不直接判失败
                if device == "cuda" and _is_oom(e):
                    self.log.warning("GPU 显存不足, 回退 CPU: %s", str(e)[:120])
                    meta["gpu_fallback"] = "显存不足, 已回退 CPU"
                    device, compute, batch = "cpu", "int8", 0
                    # 缓存键必须反映真实执行设备, 否则下次启动会把 CPU 结果当成 GPU 结果
                    cache_key = f"{model_name}({device})"
                    cpu_threads = max(2, (os.cpu_count() or 4) - 2)
                    model = engine.load_model(model_name, "cpu", "int8",
                                              local_dir=self._models_dir(),
                                              cpu_threads=cpu_threads)
                    # 原来的心跳按 GPU 速度估算, 回退后重新按 CPU 速度推进
                    stop_hb.set()
                    stop_hb = threading.Event()
                    cpu_est = max(8.0, float(meta.get("duration") or 0) / 1.2)
                    threading.Thread(target=self._heartbeat,
                                     args=(task, 0.08, 0.62, cpu_est, stop_hb),
                                     daemon=True).start()
                    segments, total = engine.transcribe(
                        wav, model, plan.get("language", "zh"),
                        plan.get("hotwords", ""), cb, batch_size=0,
                        beam_size=plan.get("beam_size", 5),
                        should_cancel=lambda: bool(task.get("cancel")))
                else:
                    raise
            finally:
                stop_hb.set()
            meta["model"] = cache_key
            meta["duration"] = total
            # 清理幻觉重复(静音循环刷屏), 统计写进 meta
            try:
                from . import postprocess as _pp
                segments, dup_stats = _pp.clean_segments(segments)
                if any(dup_stats.values()):
                    meta["dup_clean"] = dup_stats
                    self.log.info("重复清理: %s", dup_stats)
            except Exception as e:
                self.log.warning("重复清理失败: %s", e)
            # 立即落盘: 即使后续步骤失败也不用重跑识别 (meta 必须带 model,
            # 否则下次启动缓存判定失败会白跑一遍)
            save_json(seg_cache, {"stem": stem, "meta": meta,
                                  "segments": segments, "doubtful": []})
            if not segments:
                self._finish(task, stem, out_dir, mp3, segments, total, meta, None, [])
                return

        self._check_cancel(task)

        # 3. AI 校对
        api_key = (s["api"].get("api_key") or "").strip()
        use_proof = bool(api_key) and bool(plan.get("proofread", True))
        corrected = None
        llm_doubts = []
        if use_proof:
            self._update(task, stage=STAGES[3], progress=0.75)
            try:
                corrected, llm_doubts = proofread.proofread(
                    segments, total, s, s["transcribe"].get("hotwords", ""),
                    should_cancel=lambda: bool(task.get("cancel")))
            except TaskCanceled:
                raise
            except Exception as e:
                meta["proofread_error"] = str(e)[:150]
                self.log.warning("AI 校对失败: %s", e)

        self._check_cancel(task)

        # 4. 生成文档
        self._update(task, stage=STAGES[5], progress=0.9)
        self._finish(task, stem, out_dir, mp3, segments, total, meta,
                     corrected, llm_doubts, llm_api_ok=bool(api_key))

    def _models_dir(self) -> Path:
        """模型目录: 优先程序目录(安装包自带), 其次数据目录(用户下载)"""
        from . import paths as _paths
        return _paths.models_dir()


    def _rename_by_keywords(self, task, stem, out_dir, text, total, meta):
        """转写完成后用关键词重命名输出目录与文件

        只在以下情况跳过: 开关关闭 / 提不出词 / 新目录已存在(避免覆盖)
        """
        if not self.settings.get("output", {}).get("auto_rename", True):
            return stem, out_dir
        try:
            from . import keywords as kwmod
            from .naming import build_stem
            from datetime import datetime

            words = kwmod.extract(
                text, self.settings,
                int(self.settings.get("output", {}).get("keyword_count", 3) or 3),
                should_cancel=lambda: bool(task.get("cancel")))
            if not words:
                return stem, out_dir

            mtime = datetime.strptime(meta.get("mtime", ""), "%Y-%m-%d %H:%M")                 if meta.get("mtime") else datetime.now()
            new_stem = build_stem(mtime, words)
            if new_stem == stem:
                return stem, out_dir
            new_dir = self.dir_out / new_stem
            if new_dir.exists():
                self.log.info("目标目录已存在, 跳过重命名: %s", new_stem)
                return stem, out_dir

            out_dir.rename(new_dir)
            for f in list(new_dir.iterdir()):
                if f.is_file() and f.name.startswith(stem):
                    f.rename(new_dir / (new_stem + f.name[len(stem):]))
            # 03_转写 里的同名缓存与文本也一起改
            for d in (self.dirs["text"],):
                for f in list(Path(d).glob(f"{stem}.*")):
                    if f.is_file():
                        f.rename(f.with_name(new_stem + f.name[len(stem):]))

            outs = dict(task.get("outputs") or {})
            for k, v in list(outs.items()):
                if not v:
                    continue
                pv = Path(v)
                if pv.name.startswith(stem):
                    outs[k] = str(pv.parent / (new_stem + pv.name[len(stem):]))
            outs["folder"] = str(new_dir)
            task["outputs"] = outs
            task["stem"] = new_stem
            meta["keywords"] = words
            self.log.info("按关键词重命名: %s -> %s", stem, new_stem)
            return new_stem, new_dir
        except Exception as e:
            self.log.warning("关键词重命名失败, 保留原名: %s", e)
            return stem, out_dir

    def _verify_subtitles(self, task, segments, doubtful, total, meta):
        """画面字幕核对: 模式 off / doubt(仅存疑) / sample(全片抽样)"""
        plan = getattr(self, "_plan", None) or {}
        vmode = plan.get("verify", "off")
        if vmode == "off" or not self.settings.get("output", {}).get("ocr_enabled", True):
            return doubtful
        try:
            from . import ocrcheck
            if not ocrcheck.available():
                meta["ocr_skip"] = "未安装 rapidocr_onnxruntime, 已跳过画面字幕核对"
                return doubtful
            video_path = Path(task["video_path"])
            self._update(task, stage="画面字幕核对", progress=0.92)
            if doubtful:
                ocrcheck.verify_doubtful(
                    video_path, segments, doubtful, total=total,
                    should_cancel=lambda: bool(task.get("cancel")))
            if vmode == "sample":
                conflicts = ocrcheck.verify_sampled(
                    video_path, segments, total,
                    interval=float(self.settings.get("output", {})
                                   .get("ocr_sample_sec", 60) or 60),
                    should_cancel=lambda: bool(task.get("cancel")))
                seen = {(d.get("t"), (d.get("text") or "")[:20]) for d in doubtful}
                for c in conflicts:
                    if (c["t"], c["text"][:20]) in seen:
                        continue
                    doubtful.append(c)
                meta["ocr_sample_conflicts"] = len(conflicts)
        except Exception as e:
            meta["ocr_error"] = str(e)[:150]
            self.log.warning("画面字幕核对失败: %s", e)
        return doubtful

    def _finish(self, task, stem, out_dir, mp3, segments, total, meta,
                corrected, llm_doubts, llm_api_ok=False):
        plan = getattr(self, "_plan", None) or {}
        fmt_ts = ts
        doubtful = []
        for seg in segments:
            if seg.get("doubt"):
                doubtful.append({"t": fmt_ts(seg["start"], total),
                                 "text": seg["text"][:80],
                                 "source": "语音置信度低"})
        for d in llm_doubts:
            if d.startswith("[") and "]" in d:
                t, txt = d[1:].split("]", 1)
            else:
                t, txt = "", d
            doubtful.append({"t": t.strip(), "text": txt.strip()[:80],
                             "source": "AI校对"})

        doubtful = self._verify_subtitles(task, segments, doubtful, total, meta)

        # 转写稿 txt
        lines = [f"# 转录稿: {stem}", f"视频: {meta.get('video')}",
                 f"录制时间: {meta.get('mtime')}",
                 f"时长: {fmt_ts(total, total)}", f"模型: {meta.get('model')}", "---"]
        body = []
        for seg in segments:
            t = fmt_ts(seg["start"], total)
            mark = " [存疑]" if seg.get("doubt") else ""
            body.append(f"[{t}] {seg['text']}{mark}")
        lines += body or ["(无有效语音内容)"]
        lines += ["---", f"## 存疑片段(共 {len(doubtful)} 处)"]
        lines += [_doubt_line(i, d) for i, d in enumerate(doubtful)] or ["无"]
        txt_path = self.dirs["text"] / f"{stem}.txt"
        txt_path.write_text("\n".join(lines), encoding="utf-8")
        save_json(self.dirs["text"] / f"{stem}.segments.json",
                  {"stem": stem, "meta": meta, "segments": segments,
                   "doubtful": doubtful})

        rec_text = corrected if corrected else _segments_text(segments, total)
        rec = docgen.build_record_docx(
            stem, meta, rec_text, segments, doubtful,
            out_dir / f"{stem}_文字记录.docx")

        # 总结提炼 (受开关控制)
        sum_doc = None
        if llm_api_ok and plan.get("summary", True):
            self._update(task, stage=STAGES[4], progress=0.95)
            try:
                md = proofread.summarize(
                    corrected or _segments_text(segments, total), self.settings)
                sum_doc = docgen.md_to_docx(md, out_dir / f"{stem}_总结提炼.docx")
            except Exception as e:
                meta["summary_error"] = str(e)[:150]
                self.log.warning("总结生成失败: %s", e)

        srt = docgen.build_srt(segments, total, out_dir / f"{stem}.srt")

        task["outputs"] = {"record": str(rec),
                           "audio": str(mp3) if Path(mp3).exists() else None,
                           "summary": str(sum_doc) if sum_doc else None,
                           "srt": str(srt), "txt": str(txt_path),
                           "folder": str(out_dir)}
        task["doubtful"] = doubtful
        # 先清理再落盘: 避免任务结束后 tasks.json 仍指向已删除的 mp3/上传副本
        self._cleanup_intermediate(task)
        self._update(task, status="done", stage=STAGES[6], progress=1.0, meta=meta)
        self.log.info("转写完成: %s -> %s", stem, out_dir)

    def _cleanup_intermediate(self, task):
        """收尾清理: 中间 wav 总是删; 不保留源文件时再删上传副本与 mp3"""
        stem = task.get("stem") or ""
        if stem:
            wav = self.dirs["audio"] / f"{stem}.wav"
            try:
                if wav.exists():
                    wav.unlink()
            except OSError:
                pass
        keep = self.settings.get("output", {}).get("keep_source", True)
        if keep:
            return
        outs = task.get("outputs") or {}
        # 按规范名推导 mp3, 这样取消在生成 outputs 之前也能清掉中间音频
        mp3 = (self.dir_out / stem / f"{stem}_音频.mp3") if stem else None
        if mp3 and mp3.exists():
            try:
                mp3.unlink()
            except OSError:
                pass
        if outs:
            outs["audio"] = None
            task["outputs"] = outs
        if task.get("is_copy"):
            vp = Path(task.get("video_path", ""))
            try:
                if vp.exists() and vp.parent == self.dir_video:
                    vp.unlink()
            except OSError:
                pass


def _segments_text(segments: list, total: float) -> str:
    lines = []
    for seg in segments:
        t = ts(seg["start"], total)
        mark = " [存疑]" if seg.get("doubt") else ""
        lines.append(f"[{t}] {seg['text']}{mark}")
    return "\n".join(lines)


def _doubt_line(i: int, d: dict) -> str:
    """存疑条目的一行文字, 带上画面字幕核对结论"""
    extra = ""
    if d.get("verdict"):
        extra = f"（{d['verdict']}：{d.get('ocr_text') or '—'}）"
    return f"{i+1}. [{d['t']}] {d['text']}{extra}"
