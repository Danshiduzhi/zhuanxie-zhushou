# -*- coding: utf-8 -*-
"""Flask API: 任务/设置/上传/试听/打开文件夹

本机服务只为当前用户服务, 但仍加一次性令牌:
其他进程或恶意网页即使用端口扫到了, 没有令牌也调不动接口。
"""
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from . import applog, config, engine, paths
from .tasks import Worker

# 打包后前端页面从解包目录读取, 源码模式从项目目录读取
if getattr(sys, "frozen", False):
    FRONTEND = Path(getattr(sys, "_MEIPASS", "")) / "frontend"
else:
    FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

from .version import __version__ as APP_VERSION  # 单一版本来源


def _plan_info(settings: dict) -> dict:
    """当前模式派生出的执行计划, 给界面显示用"""
    try:
        from . import policy
        plan = policy.resolve(settings)
        return {"mode": plan["mode"], "tier": plan["tier"],
                "verify": plan["verify"], "batch": plan["batch"],
                "proofread": plan["proofread"], "summary": plan["summary"],
                "text": policy.describe(plan)}
    except Exception:
        return {}


def create_app(dirs: dict, worker: Worker, token: str) -> Flask:
    app = Flask(__name__, static_folder=str(FRONTEND), static_url_path="/static")
    # 本机服务: 限制单个上传体积, 避免误拖超大文件把磁盘写满
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024 * 1024
    log = applog.get()
    # 页面只在启动时读一次; 令牌固定, 不必每次请求都读盘 + 字符串替换
    try:
        index_html = (FRONTEND / "index.html").read_text(encoding="utf-8").replace(
            "</head>", f'<script>window.__ZX_TOKEN="{token}";</script></head>')
    except OSError:
        index_html = ""

    def _allowed_roots():
        """允许打开的范围: 当前工作目录 + 程序目录(工作目录可能被用户改过)"""
        return {Path(dirs["root"]).resolve(), Path(paths.app_dir()).resolve()}

    def public(t):
        outs = t.get("outputs") or {}
        return {
            "id": t["id"], "video": t["video"], "stem": t["stem"],
            "created": t["created"], "status": t["status"], "stage": t["stage"],
            "progress": t["progress"], "error": t.get("error"),
            "outputs": outs, "doubtful": t.get("doubtful") or [],
            "meta": t.get("meta") or {},
        }

    # ---------- 鉴权 ----------
    OPEN_PATHS = {"/", "/index.html", "/style.css", "/app.js", "/favicon.ico",
                  "/donate.png", "/healthz"}

    @app.before_request
    def _check_token():
        if request.path in OPEN_PATHS or request.path.startswith("/static/"):
            return None
        if request.path.startswith("/api/"):
            sent = request.headers.get("X-Token") or request.args.get("token", "")
            if sent != token:
                return jsonify({"error": "unauthorized"}), 401
        return None

    # ---------- 页面 ----------
    @app.route("/")
    def index():
        # 令牌已注入, 前端所有请求带上
        if not index_html:
            return "前端页面缺失, 请重新安装", 500
        return index_html

    @app.get("/style.css")
    def _css():
        return send_from_directory(FRONTEND, "style.css")

    @app.get("/app.js")
    def _js():
        return send_from_directory(FRONTEND, "app.js")

    @app.get("/i18n.js")
    def _i18n():
        return send_from_directory(FRONTEND, "i18n.js")

    @app.get("/donate.png")
    def _donate():
        f = FRONTEND / "donate.png"
        if f.exists():
            return send_from_directory(FRONTEND, "donate.png")
        return "", 204

    # ---------- 状态 ----------
    @app.get("/healthz")
    def healthz():
        """给负载均衡/容器健康检查用, 不需要令牌"""
        tasks = worker.list_tasks()
        return jsonify({
            "ok": True,
            "version": APP_VERSION,
            "tasks": {st: sum(1 for t in tasks if t["status"] == st)
                      for st in ("queued", "running", "done", "failed", "canceled")},
        })

    @app.after_request
    def _cors(resp):
        """允许手机端 PWA 直接调用本服务"""
        resp.headers.setdefault("Access-Control-Allow-Origin", "*")
        resp.headers.setdefault("Access-Control-Allow-Headers", "Content-Type, X-Token")
        resp.headers.setdefault("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        resp.headers.setdefault("Access-Control-Max-Age", "86400")
        return resp

    @app.route("/api/<path:_any>", methods=["OPTIONS"])
    def _preflight(_any):
        return ("", 204)

    @app.get("/api/state")
    def state():
        tasks = sorted(worker.list_tasks(),
                       key=lambda t: float(t.get("created") or 0))
        return jsonify({
            "tasks": [public(t) for t in tasks],
            "settings": worker.settings,
            "hardware": engine.detect_hardware(),
            "dirs": {"root": str(dirs["root"]), "docs": str(dirs["docs"])},
            "version": APP_VERSION,
            "plan": _plan_info(worker.settings),
        })

    # ---------- 设置 ----------
    @app.get("/api/plan")
    def plan_preview():
        """切换模式时预览执行计划, 不落盘"""
        mode = request.args.get("mode", "")
        s = dict(worker.settings or {})
        if mode in ("speed", "balanced", "quality"):
            s["mode"] = mode
        return jsonify(_plan_info(s))

    @app.post("/api/settings")
    def save_settings():
        data = request.get_json(force=True) or {}
        old_cfg = dict(worker.settings or {})
        merged = config._merge_defaults({**old_cfg, **data})
        worker.save_settings(merged)
        # 正常情况下 Worker 的回调已经落盘; 测试/嵌入场景没有回调时兜底
        if not worker.on_settings_saved:
            config.save(Path(dirs["config"]), merged)

        # 工作目录变更: 重新建目录并切换
        new_root = (merged.get("work_root") or "").strip()
        target = Path(new_root).expanduser().resolve() if new_root else Path(dirs["root"])
        if target != Path(dirs["root"]).resolve():
            new_dirs = paths.ensure(target)
            dirs.update(new_dirs)
            worker.relocate(new_dirs)
            log.info("工作目录切换到 %s", target)
        return jsonify({"ok": True, "root": str(dirs["root"])})

    # ---------- 任务 ----------
    @app.post("/api/tasks")
    def add_tasks():
        data = request.get_json(force=True) or {}
        added = worker.add_paths(data.get("paths", []))
        log.info("添加任务 %d 个", len(added))
        return jsonify({"added": [public(t) for t in added]})

    @app.post("/api/upload")
    def upload():
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify({"error": "未收到文件"}), 400
        # Windows 浏览器可能传 "C:\x\a.mp4"; 统一按两种分隔符取文件名
        name = Path(f.filename.replace("\\", "/")).name or "upload"
        target = Path(dirs["video"]) / name
        if target.exists():
            target = Path(dirs["video"]) / f"{target.stem}_{int(time.time())}{target.suffix}"
        f.save(str(target))
        added = worker.add_paths([str(target)], is_copy=True)
        log.info("上传文件: %s", name)
        return jsonify({"added": [public(t) for t in added]})

    @app.post("/api/tasks/<task_id>/retry")
    def retry(task_id):
        worker.retry(task_id)
        return jsonify({"ok": True})

    @app.post("/api/tasks/<task_id>/cancel")
    def cancel(task_id):
        worker.cancel(task_id)
        return jsonify({"ok": True})

    @app.post("/api/tasks/<task_id>/delete")
    def delete(task_id):
        worker.delete(task_id)
        return jsonify({"ok": True})

    @app.post("/api/tasks/clear")
    def clear():
        """批量删除终态任务记录"""
        data = request.get_json(force=True) or {}
        states = set(data.get("statuses") or ["failed", "canceled", "interrupted"])
        for t in worker.list_tasks():
            if t["status"] in states:
                worker.delete(t["id"])
        return jsonify({"ok": True})

    @app.get("/api/tasks/<task_id>/text")
    def task_text(task_id):
        """给手机端取转写正文用"""
        t = worker.get_task(task_id)
        if not t:
            return jsonify({"error": "任务不存在"}), 404
        txt = (t.get("outputs") or {}).get("txt")
        if not txt or not Path(txt).exists():
            return jsonify({"error": "尚无转写结果", "status": t["status"],
                            "stage": t["stage"]}), 409
        body = Path(txt).read_text(encoding="utf-8", errors="replace")
        # 去掉 txt 头部的元信息块, 只留正文
        if "---" in body:
            body = body.split("---", 1)[1]
        if "## 存疑片段" in body:
            body = body.split("## 存疑片段")[0]
        return jsonify({"text": body.strip(), "stem": t.get("stem"),
                        "status": t["status"]})

    @app.get("/api/audio/<task_id>")
    def audio(task_id):
        t = worker.get_task(task_id)
        if not t or not (t.get("outputs") or {}).get("audio"):
            return jsonify({"error": "无音频"}), 404
        path = t["outputs"]["audio"]
        if not Path(path).exists():
            return jsonify({"error": "音频已删除"}), 404
        return send_from_directory(os.path.dirname(path),
                                   os.path.basename(path), conditional=True)

    # ---------- 打开位置 ----------
    def _in_roots(p: Path) -> bool:
        rp = p.resolve()
        return any(rp == r or r in rp.parents for r in _allowed_roots())

    @app.post("/api/open")
    def open_path():
        """在文件管理器中打开文件或所在文件夹"""
        data = request.get_json(force=True) or {}
        raw = data.get("path", "")
        if not raw:
            return jsonify({"error": "缺少路径"}), 400
        target = Path(raw)
        if not _in_roots(target):
            return jsonify({"error": "路径不在允许范围"}), 403
        folder = target if target.is_dir() else target.parent
        if not folder.exists():
            return jsonify({"error": "路径不存在"}), 404
        try:
            system = platform.system()
            if system == "Windows":
                if target.is_file():
                    subprocess.Popen(["explorer", "/select,", str(target)])
                else:
                    os.startfile(str(folder))  # noqa: S606
            elif system == "Darwin":
                if target.is_file():
                    subprocess.Popen(["open", "-R", str(target)])
                else:
                    subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as e:
            log.warning("打开路径失败: %s", e)
            return jsonify({"error": str(e)}), 500
        return jsonify({"ok": True})

    @app.post("/api/open-file")
    def open_file():
        """用系统默认程序打开单个文件(Word/字幕)"""
        data = request.get_json(force=True) or {}
        target = Path(data.get("path", ""))
        if not target.exists() or not _in_roots(target):
            return jsonify({"error": "文件不存在"}), 404
        try:
            if platform.system() == "Windows":
                os.startfile(str(target))  # noqa: S606
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except Exception as e:
            return jsonify({"error": str(e)}), 500
        return jsonify({"ok": True})

    # ---------- 日志 ----------
    @app.get("/api/log")
    def log_tail():
        return jsonify({"log": applog.tail(Path(dirs["log_file"]), 300),
                        "file": str(dirs["log_file"])})

    return app
