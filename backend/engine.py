# -*- coding: utf-8 -*-
"""转写引擎: 硬件自检、模型档位、音频提取、Whisper 转写"""
import gc
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import applog
from .naming import VIDEO_EXTS

TIERS = ["auto", "large-v3-turbo", "large-v3", "distil-large-v3",
         "medium", "small", "tiny"]
LOW_PROB_THRESHOLD = -1.0  # 平均对数概率低于此值视为"听不清"

# 国内网络: HuggingFace 直连不通时自动切换镜像
MIRROR = "https://hf-mirror.com"

_hw_cache = {}


class Canceled(Exception):
    """外部取消"""


def ffmpeg_path() -> str:
    """优先用软件自带的 ffmpeg (随包分发), 否则用系统 PATH 里的"""
    if getattr(sys, "frozen", False):
        exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        cand = Path(sys.executable).resolve().parent / exe
        if cand.exists():
            return str(cand)
    return shutil.which("ffmpeg") or "ffmpeg"


def detect_hardware(force: bool = False) -> dict:
    """硬件自检, 结果缓存(每 60 秒内不重复探测)"""
    if not force and _hw_cache and time.time() - _hw_cache.get("_t", 0) < 60:
        return {k: v for k, v in _hw_cache.items() if k != "_t"}
    hw = {"cuda": False, "cores": os.cpu_count() or 4, "ram_gb": 8,
          "gpu_name": "", "vram_gb": 0.0}
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            hw["cuda"] = True
            hw["gpu_name"] = "NVIDIA GPU"
    except Exception:
        pass

    # 显存: 优先 pynvml, 没有就用 nvidia-smi, 都没有则留 0(按保守策略处理)
    if hw["cuda"] and not hw["vram_gb"]:
        try:
            import pynvml
            pynvml.nvmlInit()
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode("utf-8", "replace")
            hw["gpu_name"] = name
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            hw["vram_gb"] = round(mem.total / 1024 ** 3, 1)
            pynvml.nvmlShutdown()
        except Exception:
            pass
    if hw["cuda"] and not hw["vram_gb"]:
        try:
            import subprocess
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10)
            line = (out.stdout or "").strip().splitlines()[0]
            name, mem_mb = [x.strip() for x in line.split(",")[:2]]
            hw["gpu_name"] = name
            hw["vram_gb"] = round(float(mem_mb) / 1024, 1)
        except Exception:
            pass

    try:
        import psutil
        hw["ram_gb"] = round(psutil.virtual_memory().total / 1024 ** 3)
    except Exception:
        pass
    hw["_t"] = time.time()
    _hw_cache.update(hw)
    return {k: v for k, v in hw.items() if k != "_t"}


def pick_tier(hw: dict, tier: str, device_pref: str = "auto") -> tuple:
    """返回 (模型名, 设备, 计算类型, 批量大小)

    批量大小 > 0 时走 faster-whisper 的批量推理, GPU 上吞吐通常提升 2~4 倍;
    CPU 上批量收益有限且更吃内存, 保持逐段推理(batch=0)。
    """
    use_cuda = bool(hw.get("cuda")) and device_pref != "cpu"
    if device_pref == "cuda" and not hw.get("cuda"):
        use_cuda = False
        applog.get().warning("设置为仅 GPU, 但未检测到可用的 CUDA 设备, 回退 CPU")

    vram = float(hw.get("vram_gb") or 0)

    if not use_cuda:
        if tier != "auto":
            return tier, "cpu", "int8", 0
        if hw.get("cores", 0) >= 8 and hw.get("ram_gb", 0) >= 16:
            # CPU 上 turbo 比 large-v3 快约 3 倍, 准确率接近, 更适合长音频
            return "large-v3-turbo", "cpu", "int8", 0
        if hw.get("ram_gb", 0) >= 8:
            return "distil-large-v3", "cpu", "int8", 0
        if hw.get("ram_gb", 0) >= 6:
            return "medium", "cpu", "int8", 0
        return "small", "cpu", "int8", 0

    # ---- GPU ----
    # 显存未知时按 6GB 保守估计
    est = vram if vram > 0 else 6.0
    if tier == "auto":
        model = "large-v3" if est >= 3.5 else "medium"
    else:
        model = tier

    # 大模型 fp16 常驻约 3GB; 显存紧张改用 int8_float16
    compute = "float16" if est >= 6.0 else "int8_float16"
    if model in ("medium", "small", "tiny", "distil-large-v3") and est < 3.0:
        compute = "int8_float16"

    if est >= 10:
        batch = 16
    elif est >= 6:
        batch = 8
    elif est >= 4:
        batch = 4
    else:
        batch = 1
    return model, "cuda", compute, batch


def _bypass_registry_proxy():
    """Windows 注册表可能残留失效的系统代理, 导致下载失败; 统一绕过"""
    os.environ.setdefault("NO_PROXY", "*")
    os.environ.setdefault("no_proxy", "*")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "600")


_cuda_dlls_ready = False
_dll_handles = []       # os.add_dll_directory 的返回值必须保活, 否则目录会失效


def _ensure_cuda_dlls():
    """把 nvidia 运行时库加入动态库搜索路径, 避免 ctranslate2 找不到 cublas。

    Windows 用 os.add_dll_directory + PATH; Linux/mac 用 LD_LIBRARY_PATH
    并预加载(libcublas 等是 ctranslate2 运行时 dlopen 的)。
    目录扫描只做一次, 避免每次加载模型重复扫描和泄漏 DLL 目录句柄。
    """
    global _cuda_dlls_ready
    if _cuda_dlls_ready:
        return
    _cuda_dlls_ready = True
    if os.name != "nt":
        if sys.platform.startswith("linux"):
            dirs = []
            bases = []
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                bases.append(Path(meipass))
            try:
                import site
                bases += [Path(b) for b in site.getsitepackages()]
            except Exception:
                pass
            for base in bases:
                nv = base / "nvidia"
                if not nv.is_dir():
                    continue
                for sub in nv.iterdir():
                    for name in ("lib", "bin"):
                        d = sub / name
                        if d.is_dir():
                            dirs.append(str(d))
            if dirs:
                cur = os.environ.get("LD_LIBRARY_PATH", "")
                missing = [d for d in dirs if d not in cur.split(":")]
                if missing:
                    os.environ["LD_LIBRARY_PATH"] = ":".join(missing + ([cur] if cur else []))
        return

    dirs = []
    bases = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(Path(meipass))
    try:
        import site
        bases += [Path(b) for b in site.getsitepackages()]
    except Exception:
        pass
    for base in bases:
        nv = base / "nvidia"
        if not nv.is_dir():
            continue
        for sub in nv.iterdir():
            b = sub / "bin"
            if b.is_dir():
                dirs.append(str(b))
    for d in dirs:
        try:
            _dll_handles.append(os.add_dll_directory(d))
        except Exception:
            pass
    if dirs:
        env_path = os.environ.get("PATH", "")
        missing = [d for d in dirs if d.lower() not in env_path.lower()]
        if missing:
            os.environ["PATH"] = os.pathsep.join(missing) + os.pathsep + env_path


_ensure_cuda_dlls()

# 模型加载很慢(GPU large-v3 常需数秒~数十秒), 批量队列里每个文件都重载完全浪费。
# 按 模型/设备/精度/线程 缓存, 保留最近两份(通常一份 GPU + 一份 CPU 回退)。
_MODEL_CACHE_MAX = 2
_model_cache: dict[tuple, object] = {}
_model_cache_lock = threading.Lock()
_load_lock = threading.Lock()   # 同一时刻只允许一个线程真正加载模型


def _release_model(model) -> None:
    try:
        del model
    finally:
        gc.collect()


def clear_model_cache() -> None:
    with _model_cache_lock:
        models = list(_model_cache.values())
        _model_cache.clear()
    while models:
        _release_model(models.pop())


def load_model(model_name: str, device: str, compute_type: str,
               local_dir: Path | None = None, cpu_threads: int = 0):
    """加载模型: 优先本地 models/ 目录(随包分发), 否则下载(直连失败换镜像)

    cpu_threads 必须传进构造函数 —— WhisperModel.transcribe() 不接受该参数。
    同一配置的模型会被缓存复用, 连续处理多个文件时不必反复加载。
    """
    from faster_whisper import WhisperModel

    key = (model_name, device, compute_type, int(cpu_threads),
           str(local_dir) if local_dir is not None else "")
    with _model_cache_lock:
        cached = _model_cache.pop(key, None)
        if cached is not None:
            _model_cache[key] = cached      # 命中后移到队尾, 最近使用
            return cached

    if device == "cuda":
        _ensure_cuda_dlls()

    kwargs = {"device": device, "compute_type": compute_type}
    if device == "cuda":
        kwargs["device_index"] = 0
    if cpu_threads:
        kwargs["cpu_threads"] = cpu_threads

    def remember(model):
        evicted = []
        with _model_cache_lock:
            _model_cache.pop(key, None)
            _model_cache[key] = model
            while len(_model_cache) > _MODEL_CACHE_MAX:
                oldest = next(iter(_model_cache))
                evicted.append(_model_cache.pop(oldest))
        while evicted:
            _release_model(evicted.pop())
        return model

    if local_dir is not None:
        local = Path(local_dir) / model_name
        if local.is_dir():
            # 加锁: 多 worker 并发时避免同一模型被加载两份(显存直接翻倍)
            with _load_lock:
                with _model_cache_lock:
                    if key in _model_cache:
                        return _model_cache[key]
                return remember(WhisperModel(str(local), **kwargs))
    _bypass_registry_proxy()
    attempts = [None, MIRROR, MIRROR]
    last_err = None
    for i, ep in enumerate(attempts):
        if ep:
            os.environ["HF_ENDPOINT"] = ep
        try:
            with _load_lock:
                with _model_cache_lock:
                    if key in _model_cache:
                        return _model_cache[key]
                return remember(WhisperModel(model_name, **kwargs))
        except Exception as e:
            last_err = e
            applog.get().warning("模型加载失败(第%d次): %s", i + 1, str(e)[:120])
            if i < len(attempts) - 1:
                print(f"  模型加载失败(第{i+1}次): {str(e)[:100]}\n  重试中...")
    raise RuntimeError(f"模型加载失败: {str(last_err)[:150]}")


def _run_ffmpeg(cmd: list, should_cancel=None, on_progress=None,
                duration: float = 0.0):
    """跑 ffmpeg, 支持取消与真实进度。

    注意: 不能把 stderr 接到 PIPE 后只 wait —— ffmpeg 会持续往 stderr 写进度,
    管道缓冲区写满后 ffmpeg 阻塞, 调用方永远等不到进程退出(表现为进度卡在几%)。
    这里把 stderr 重定向到临时文件, 同时用 -progress pipe:1 读取 stdout 拿进度。
    """
    import tempfile
    err_file = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=err_file, bufsize=1, text=True, encoding="utf-8",
            errors="replace")
        while True:
            if should_cancel and should_cancel():
                proc.kill()
                proc.wait()
                raise Canceled()
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                time.sleep(0.05)     # 退出前最后一段可能暂时没有输出, 别空转
                continue
            if on_progress and duration > 0:
                key, _, val = line.strip().partition("=")
                if key == "out_time_ms":
                    try:
                        sec = int(val) / 1_000_000
                        on_progress(max(0.0, min(0.99, sec / duration)))
                    except ValueError:
                        pass
        proc.wait()
        if on_progress:
            on_progress(1.0)
        if proc.returncode != 0:
            err_file.seek(0)
            msg = err_file.read().decode("utf-8", "replace")[-400:]
            raise RuntimeError(f"ffmpeg 失败 (code {proc.returncode}): {msg}")
        return proc.returncode
    finally:
        try:
            err_file.close()
        except Exception:
            pass


def probe_duration(path: Path) -> float:
    """读取媒体时长(秒), 失败返回 0"""
    try:
        r = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", str(path)],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30)
        for line in (r.stderr or "").splitlines():
            if "Duration:" in line:
                d = line.split("Duration:")[1].split(",")[0].strip()
                hh, mm, ss = d.split(":")
                return int(hh) * 3600 + int(mm) * 60 + float(ss)
    except Exception:
        pass
    return 0.0


def extract_audio(video: Path, wav_path: Path, mp3_path: Path,
                  should_cancel=None, progress_cb=None) -> tuple[float, str]:
    """提取 16kHz 单声道 wav(转写用) + mp3(交付用); 返回 (时长秒, 视频文件名)

    两路输出放在同一次 ffmpeg 调用里, 视频只解码一遍, 省掉一次完整解码开销。
    progress_cb: 0~1, 覆盖整段转换过程
    """
    ffmpeg = ffmpeg_path()
    total = probe_duration(video)
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(video),
           "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000",
           "-c:a", "pcm_s16le", "-progress", "pipe:1", str(wav_path),
           "-vn", "-map", "0:a:0", "-c:a", "libmp3lame", "-q:a", "3",
           str(mp3_path)]
    _run_ffmpeg(cmd, should_cancel, progress_cb, total)
    dur = total or probe_duration(wav_path)
    if progress_cb:
        progress_cb(1.0)
    return dur, video.name


def transcribe(wav_path: Path, model, language: str, hotwords: str,
               progress_cb=None, batch_size: int = 0,
               vad_parameters: dict | None = None,
               initial_prompt: str = "",
               condition_on_previous_text: bool = False,
               beam_size: int = 5, should_cancel=None):
    """转写 wav -> 分段列表; 进度按已识别段的时间戳估算 (0~1)

    batch_size > 0 时使用 faster-whisper 的批量推理(GPU 上吞吐提升明显),
    批量不可用或失败时自动退回逐段推理。
    """
    lang = None if language in ("auto", "", None) else language
    kw = {
        "language": lang,
        "vad_filter": True,
        "beam_size": max(1, int(beam_size)),
        # 长音频关掉跨段条件化: 前面一句错会传染后面, 还会引发循环幻觉
        "condition_on_previous_text": condition_on_previous_text,
    }
    if vad_parameters:
        kw["vad_parameters"] = vad_parameters
    if hotwords.strip():
        kw["hotwords"] = hotwords.strip()
    if initial_prompt.strip():
        kw["initial_prompt"] = initial_prompt.strip()

    segments = info = None
    if batch_size and batch_size > 0:
        try:
            from faster_whisper import BatchedInferencePipeline
            pipe = BatchedInferencePipeline(model=model)
            segments, info = pipe.transcribe(str(wav_path),
                                             batch_size=batch_size, **kw)
        except Exception as e:
            applog.get().warning("批量推理不可用, 回退逐段: %s", str(e)[:120])
            segments = None

    if segments is None:
        try:
            segments, info = model.transcribe(str(wav_path), **kw)
        except TypeError:
            kw.pop("hotwords", None)  # 旧版本不支持热词
            segments, info = model.transcribe(str(wav_path), **kw)

    total = info.duration
    result = []
    last_p = 0.0
    for seg in segments:
        # 批量推理按批吐结果, 每批之间响应取消; 不等整段音频跑完
        if should_cancel and should_cancel():
            raise Canceled()
        text = seg.text.strip()
        if text:
            doubt = seg.avg_logprob < LOW_PROB_THRESHOLD
            result.append({"start": round(seg.start, 2), "end": round(seg.end, 2),
                           "text": text, "doubt": doubt,
                           "doubt_reason": "语音置信度低" if doubt else ""})
        if progress_cb and total > 0:
            p = min(0.99, seg.end / total)
            if p - last_p >= 0.02 or p >= 0.99:
                last_p = p
                progress_cb(p)
    if progress_cb:
        progress_cb(1.0)
    return result, total
