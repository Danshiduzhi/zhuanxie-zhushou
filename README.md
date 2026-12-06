# Scribe · 转写助手

**English** | [中文](#中文) | [技术手册](docs/技术手册.md) | [GitHub 项目主页](https://github.com/Danshiduzhi/zhuanxie-zhushou)

Scribe turns video and audio into text and Word documents. Desktop transcription runs
fully offline with faster-whisper; there is also a mobile web/PWA client.

- **Desktop**: local offline ASR (faster-whisper) → `文字记录.docx` + `总结提炼.docx` + `音频.mp3` + `.srt`
- **Mobile**: record or pick a file, call your own speech API, get text immediately (iOS / Android)
- **Bilingual UI**: 简体中文 / English, switchable in Settings

## Install (Windows)

Download `Scribe_Setup_2.3.exe` and run it. It installs per-user and needs **no administrator rights**.

- With the offline model selected, the installer is ~3.3 GB and works without network
- Without it, the app is smaller and downloads the model on first transcription

User data (media, documents, settings, logs) lives in a separate folder:

```
%LOCALAPPDATA%\Scribe\
├ 01_视频    02_音频    03_转写    04_文档
├ config.json      ← settings (API key encrypted with Windows DPAPI)
├ logs\app.log     ← runtime log (also viewable in the app)
└ data\tasks.json  ← task records
```

Uninstalling the app does not delete this folder.

## Features

| Feature | Description |
|---|---|
| Local ASR | Bundled large-v3, fully offline |
| GPU acceleration | Detects VRAM (NVML / nvidia-smi); 8 GB runs large-v3 fp16 with batched inference (~8× realtime); falls back to CPU when short on VRAM |
| Running modes | Speed / Balanced / Quality — one choice derives model tier, batching, subtitle check and AI options |
| Vocabulary | Names and technical terms, noticeably fewer proper-noun errors |
| Proofreading | Optional; fixes homophones, punctuation and terminology (needs API key) |
| Summary | Optional; abstract, key points, details, action items |
| Doubt marking | Low-confidence spans marked `[存疑]`, summarized at the end, click to preview |
| On-screen subtitle check | Frame OCR cross-check against burned-in subtitles (optional, needs rapidocr) |
| Keyword naming | Extracts keywords from the transcript and renames the output folder and documents |
| Keep source | Can be turned off to delete source media after transcription |
| Resume | Transcripts are cached; reruns don't recompute |
| Queue | Drag multiple files, serial processing, live progress, cancel |

## Output layout

```
04_文档/2026-08-31_15-30_理财咨询/
├ 2026-08-31_15-30_理财咨询_文字记录.docx
├ 2026-08-31_15-30_理财咨询_总结提炼.docx
├ 2026-08-31_15-30_理财咨询_音频.mp3
└ 2026-08-31_15-30_理财咨询.srt
```

## Develop

```bash
python app.py                 # dev mode (native window)
python app.py --no-window     # server only, http://127.0.0.1:8765
python app.py --portable      # portable: data stays next to the program
python app.py --view settings # open a specific page
python pipeline.py all        # batch-process 01_视频/
```

## Test

```bash
python tests/test_core.py                       # pure logic, 80+ checks, no model/network
python tests/test_e2e.py 音频.wav [长音频.m4a]   # end-to-end, 11 checks
```

The E2E suite creates its own data folder, starts the server, submits tasks and verifies
artifacts, monotonic progress and cancellation. See [`tests/README.md`](tests/README.md).

## Cross-platform

| Platform | Status | Notes |
|---|---|---|
| Windows 10/11 | Full | One-click installer; CUDA libraries bundled |
| Linux | Full | Data in `~/.local/share/Scribe`; CUDA via `LD_LIBRARY_PATH` (pip nvidia packages auto-detected) |
| macOS | Full | Data in `~/Library/Application Support/Scribe`; Apple Silicon uses CPU (native arm64 CTranslate2) |

Desktop features are not trimmed on any platform.

## Build

```bash
tools\build_installer.bat
```

PyInstaller onedir → copy ffmpeg → Inno Setup installer.
Output: `dist\Scribe_Setup_2.3.exe` (`installer\scribe_slim.iss` builds the slim variant).

## Mobile

See [`mobile/README.md`](mobile/README.md). Pure frontend PWA; deploy to GitHub Pages and add to home screen.

## Cost (per hour of audio)

| Step | Cost |
|---|---|
| Local ASR | Free |
| AI proofreading (optional) | ~¥0.1–0.3 |
| Summary (optional) | ~¥0.05 |

## Changelog

Full history from v1.3 to v2.3 in [`CHANGELOG.md`](CHANGELOG.md).

**v2.3**
- Product renamed to **Scribe** (转写助手 kept as the Chinese name); data folder migrates automatically
- Bilingual UI (简体中文 / English) with an in-app language switch
- Bilingual Windows installer (English / 简体中文)

**v2.2**
- Running modes (Speed / Balanced / Quality) replace 18 scattered parameters
- Keyword-based output naming

**v2.1**
- On-screen subtitle check: frame OCR against burned-in subtitles
- Three deployment shapes: mobile / desktop / server (Docker, systemd)
- large-v3-turbo tier; model upload script and manifest

**v2.0**
- Performance: model reuse across the queue, single-pass decode, atomic task state, monotonic progress
- UI rebuilt: light / dark / system themes, unified icons and press feedback
- App and data directories separated; DPAPI-encrypted keys
- Fixed: cancel while running, cache invalidation, hard-coded language, long-summary overflow
- Speaker diarization removed (smaller installer)
- Donation entry, history sorted ascending, runtime log viewer

**v1.3** First stable release of the local transcription pipeline

---

## 中文

Scribe（转写助手）把视频 / 录音转成文字与 Word 文档。桌面端用 faster-whisper 本地离线识别，
另附手机端网页版。

- **电脑版**：本地离线识别，输出 `文字记录.docx` + `总结提炼.docx` + `音频.mp3` + `.srt`，一键安装
- **手机版**：录音或选文件，调用你自己配置的语音识别 API，即时出文字（iOS / Android 通用）
- **双语界面**：设置页可切换 简体中文 / English

### 安装（Windows）

下载 `Scribe_Setup_2.3.exe`，双击安装。默认装到当前用户目录，**不需要管理员权限**。

- 勾选「离线识别模型」安装包约 3.3 GB，装完断网可用
- 不勾选则程序较小，首次转写时自动联网下载模型

用户数据（视频、音频、文档、配置、日志）单独放在：

```
%LOCALAPPDATA%\Scribe\
├ 01_视频    02_音频    03_转写    04_文档
├ config.json      ← 设置（API Key 用 Windows DPAPI 加密）
├ logs\app.log     ← 运行日志（界面右上角可查看）
└ data\tasks.json  ← 任务记录
```

卸载程序不会删除这个目录，数据可保留。旧版 `%LOCALAPPDATA%\转写助手` 会在首次启动时自动迁移。

### 功能

| 功能 | 说明 |
|---|---|
| 本地识别 | 内置 large-v3，完全离线 |
| 显卡加速 | 自动读显存（NVML / nvidia-smi），8 GB 显存跑 large-v3 fp16 + 批量推理，吞吐约 8 倍实时；显存不足自动回退 CPU |
| 运行模式 | 速度 / 均衡 / 质量，选一个即可自动决定模型、批量、字幕核对与 AI 选项 |
| 热词表 | 人名、术语，显著降低专名错字 |
| 智能校对 | 可选，修正同音错字、补标点、统一术语（需 API Key） |
| 生成总结 | 可选，摘要 / 要点 / 详解 / 行动项 |
| 存疑标注 | 置信度低处标 `[存疑]`，文末汇总，点击可试听 |
| 画面字幕核对 | 对存疑片段抽帧 OCR，用画面里烧录的字幕复核（可选，需 rapidocr） |
| 关键词命名 | 从正文提取关键词，重命名输出文件夹与文档 |
| 保留源文件 | 可关，关掉后转写完成即删除源视频与音频，只留文档 |
| 断点续跑 | 识别结果落盘复用，重跑不重复计算 |
| 批量队列 | 拖拽多个文件，串行处理，实时进度，可取消 |

### 输出结构

```
04_文档/2026-08-31_15-30_理财咨询/
├ 2026-08-31_15-30_理财咨询_文字记录.docx
├ 2026-08-31_15-30_理财咨询_总结提炼.docx
├ 2026-08-31_15-30_理财咨询_音频.mp3
└ 2026-08-31_15-30_理财咨询.srt
```

### 开发

```bash
python app.py                 # 开发模式启动（原生窗口）
python app.py --no-window     # 只起服务 http://127.0.0.1:8765
python app.py --portable      # 绿色模式：数据跟随程序目录
python app.py --view settings # 启动直接打开指定页
python pipeline.py all        # 命令行批量处理 01_视频/
```

### 测试

```bash
python tests/test_core.py                      # 纯逻辑，80+ 项，不需要模型和网络
python tests/test_e2e.py 音频.wav [长音频.m4a]  # 端到端，11 项
```

端到端会自建数据目录、起服务、提交任务，校验产物齐全、进度单调、运行中可取消。
详见 [`tests/README.md`](tests/README.md)。

### 跨平台

| 平台 | 状态 | 说明 |
|---|---|---|
| Windows 10/11 | 完整支持 | 一键安装包；CUDA 库随包分发 |
| Linux | 完整支持 | 数据在 `~/.local/share/Scribe`；CUDA 库走 `LD_LIBRARY_PATH`（pip 安装的 nvidia 包自动识别） |
| macOS | 完整支持 | 数据在 `~/Library/Application Support/Scribe`；Apple Silicon 走 CPU（CTranslate2 原生 arm64） |

桌面端三平台功能一致：本地模型、热词、AI 校对、总结、存疑试听、四件套输出、断点续跑都没有裁剪。

### 打包

```bash
tools\build_installer.bat
```

流程：PyInstaller 打 onedir → 复制 ffmpeg → Inno Setup 生成安装包。
产物：`dist\Scribe_Setup_2.3.exe`（精简版用 `installer\scribe_slim.iss`）。

### 手机端

见 [`mobile/README.md`](mobile/README.md)。纯前端 PWA，部署到 GitHub Pages 后加到主屏幕即可。

### 费用（每 1 小时音频）

| 环节 | 费用 |
|---|---|
| 本地识别 | 免费 |
| AI 校对（可关） | 约 0.1~0.3 元 |
| 总结（可关） | 约 0.05 元 |

### 更新记录

完整版本改动见 [`CHANGELOG.md`](CHANGELOG.md)（v1.3 → v2.3）。

**v2.3**
- 产品更名 **Scribe**（保留中文名「转写助手」），旧数据目录自动迁移
- 界面中英双语，设置页可切换
- Windows 安装包双语（English / 简体中文）

**v2.2**
- 三档运行模式（速度 / 均衡 / 质量）替代 18 个零散参数
- 按内容关键词给输出文件命名

**v2.1**
- 画面字幕核对：存疑片段抽帧 OCR，用画面字幕复核
- 三种部署形态：手机 / 桌面 / 服务器（Docker、systemd）
- 新增 large-v3-turbo 档位；模型上传脚本与清单

**v2.0**
- 性能：批量队列复用已加载模型；音视频单次解码；任务状态原子落盘；进度只增不减
- 界面重做：浅色 / 深色 / 跟随系统三种主题，图标与按压反馈统一
- 数据目录与程序分离，可装到无写权限目录；密钥 DPAPI 加密
- 修复：运行中任务无法取消、缓存二次失效、语言参数写死、长文总结超上下文
- 移除说话人区分（改用纯识别，减小安装包体积）
- 新增打赏入口、历史按时间升序、运行日志查看

**v1.3** 视频/音频本地转写系统首个正式版
