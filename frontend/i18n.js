/* 转写助手 / Scribe · 界面文案（中英双语） */
"use strict";

const I18N = {
  zh: {
    appName: "转写助手",
    appSub: "音视频 → 文字",
    tabTasks: "任务", tabHistory: "历史", tabSettings: "设置", tabDonate: "打赏",
    themeTitle: "切换主题", logBtnTitle: "查看日志",
    dropTitle: "把视频或录音拖到这里",
    dropSub: "支持 mp4、mov、mkv、mp3、wav 等常见格式，可一次添加多个",
    pickFile: "选择文件",
    uploading: "正在添加", cancel: "取消",
    sectionActive: "进行中", sectionDone: "已完成",
    openFolder: "位置", openDoc: "打开记录", retry: "重试", delete: "删除",
    emptyActive: "还没有进行中的任务", emptyDone: "还没有完成的任务",
    modeTitle: "运行模式", modeHint: "选一个即可，细节自动决定", modeLabel: "模式",
    modeSpeed: "速度 · 快，少量校对",
    modeBalanced: "均衡 · 推荐日常",
    modeQuality: "质量 · 最准，含全片字幕核对",
    advanced: "高级设置", advancedHint: "不改也能正常用",
    cardRecognize: "识别", cardAI: "AI 增强", cardOutput: "输出",
    tier: "模型档位", scene: "素材类型", device: "加速方式", language: "语言", hotwords: "热词表",
    tierAuto: "自动（按电脑性能）",
    tierLarge: "large-v3 · 最准",
    tierDistil: "distil-large-v3 · 准且快",
    tierMedium: "medium · 均衡",
    tierSmall: "small · 快",
    tierTiny: "tiny · 极速",
    sceneAuto: "自动（按通用参数）", sceneMeeting: "会议 / 多人讨论",
    sceneLecture: "讲课 / 讲座", sceneInterview: "采访 / 对话", sceneNoisy: "嘈杂 / 远场",
    deviceAuto: "自动（有显卡就用显卡）", deviceCuda: "仅 GPU（NVIDIA）", deviceCpu: "仅 CPU",
    langZh: "中文", langEn: "英文", langJa: "日文", langKo: "韩文", langAuto: "自动检测",
    hotwordsPh: "人名、专业术语，每行一个\n例：李华\nTransformer",
    provider: "服务商", providerCustom: "自定义", baseUrl: "接口地址", apiKey: "API Key", model: "模型",
    aiHint: "需要配置 API Key，不配置也能正常转写",
    proofread: "智能校对", proofreadDesc: "修正同音错字、补标点、统一术语",
    summary: "生成总结", summaryDesc: "摘要、要点、详解、行动项",
    verify: "画面字幕核对", verifyDesc: "抽帧 OCR，用画面里烧录的字幕复核（需 rapidocr）",
    verifyOff: "关闭", verifyDoubt: "仅存疑片段", verifySample: "存疑 + 全片抽样",
    rename: "按内容关键词命名", renameDesc: "转写完成后从正文提取关键词，重命名输出文件夹与文档",
    keepSource: "保留源视频与录音", keepSourceDesc: "关闭后转写完成即删除源文件，只保留文档与字幕",
    workRoot: "工作目录", workRootPh: "默认：用户数据目录", currentDir: "当前目录", open: "打开",
    save: "保存设置", savedAt: "已保存",
    doubtTitle: "存疑片段试听", close: "关闭",
    logTitle: "运行日志", logLoading: "加载中…", logEmpty: "（暂无日志）", logFail: "读取失败：",
    donateTitle: "支持一下", donateTitle2: "如果它帮你省下了时间",
    donateSub: "转写助手一直免费、离线运行。一杯咖啡，就是对这个项目的支持。",
    donateFoot: "感谢你的支持 ♥", qrHint: "收款码待放入",
    language_ui: "界面语言", uiLangLabel: "语言", language_ui_hint: "立即生效，也可跟随系统",
    stageQueued: "排队中", stageRunning: "处理中", stageDone: "已完成",
    stageFailed: "失败", stageInterrupted: "已中断", stageCanceled: "已取消",
    adding: "正在添加", addingCount: "正在添加 ({i}/{n})：{name}",
    received: "已接收 {n} 个文件，正在逐个添加…",
    added: "已添加：{name}", addFail: "添加失败：{name}", addedCount: "已添加 {n} 个任务",
    toastDeleted: "已删除任务记录", toastCanceledAdd: "已取消添加",
    toastSaved: "设置已保存", toastSaveFail: "保存失败：",
    themeNameSystem: "跟随系统", themeNameLight: "浅色", themeNameDark: "深色",
    themeToast: "主题：", toastNoFile: "没有可处理的音视频文件",
    waitUpload: "正在添加文件，请稍候…", noPath: "没有可打开的位置",
    opFail: "操作失败：", sessionExpired: "连接已失效，请重新打开软件",
    countActive: "{n} 个", countTotal: "共 {n} 个",
    durMinutes: "{m} 分钟", durHours: "{h} 小时 {m} 分",
    failProcessing: "处理失败", interruptedRetry: "程序中断，可重试",
    hwMachine: "本机", hwNoGpu: "无独显", hwAdvice: "建议档位", hwCores: "核",
    hwRam: "GB 内存", hwVram: "显存", hwGpu: "NVIDIA 显卡",
    hwTierGpu: "large-v3（GPU 加速）", hwTierCpuBig: "large-v3（CPU）",
    hwTierMid: "distil-large-v3", hwTierLow: "medium 或 small",
    switching: "切换后：", savedPrefix: "已保存 ",
    planMode: "模式", planModel: "模型", planBatch: "批量", planVerify: "字幕核对",
    modeShortSpeed: "速度", modeShortBalanced: "均衡", modeShortQuality: "质量",
    planOff: "关", planDoubt: "存疑", planSample: "全片", planNoProof: "无 AI 校对", planNoSummary: "无总结",
    srcLowConf: "语音置信度低", srcProof: "AI 校对", srcOcr: "画面字幕抽样",
    openFolderBtn: "输出文件夹",
  },
  en: {
    appName: "Scribe",
    appSub: "Audio & video to text",
    tabTasks: "Tasks", tabHistory: "History", tabSettings: "Settings", tabDonate: "Tip",
    themeTitle: "Switch theme", logBtnTitle: "View log",
    dropTitle: "Drop a video or audio file here",
    dropSub: "mp4, mov, mkv, mp3, wav and more — multiple files supported",
    pickFile: "Choose files",
    uploading: "Adding", cancel: "Cancel",
    sectionActive: "In progress", sectionDone: "Completed",
    openFolder: "Open", openDoc: "Open doc", retry: "Retry", delete: "Delete",
    emptyActive: "No tasks in progress", emptyDone: "No completed tasks yet",
    modeTitle: "Running mode", modeHint: "Pick one — details follow automatically", modeLabel: "Mode",
    modeSpeed: "Speed · fastest, light correction",
    modeBalanced: "Balanced · recommended",
    modeQuality: "Quality · most accurate, full subtitle check",
    advanced: "Advanced", advancedHint: "Optional — defaults work fine",
    cardRecognize: "Recognition", cardAI: "AI enhancement", cardOutput: "Output",
    tier: "Model tier", scene: "Source type", device: "Acceleration", language: "Language", hotwords: "Vocabulary",
    tierAuto: "Auto (match this PC)",
    tierLarge: "large-v3 · most accurate",
    tierDistil: "distil-large-v3 · accurate & fast",
    tierMedium: "medium · balanced",
    tierSmall: "small · fast",
    tierTiny: "tiny · fastest",
    sceneAuto: "Auto (general)", sceneMeeting: "Meeting / discussion",
    sceneLecture: "Lecture", sceneInterview: "Interview", sceneNoisy: "Noisy / far-field",
    deviceAuto: "Auto (use GPU when available)", deviceCuda: "GPU only (NVIDIA)", deviceCpu: "CPU only",
    langZh: "Chinese", langEn: "English", langJa: "Japanese", langKo: "Korean", langAuto: "Auto detect",
    hotwordsPh: "Names and technical terms, one per line\ne.g. Transformer",
    provider: "Provider", providerCustom: "Custom", baseUrl: "Base URL", apiKey: "API key", model: "Model",
    aiHint: "Needs an API key — transcription works without it",
    proofread: "Smart proofreading", proofreadDesc: "Fix homophones, punctuation and terminology",
    summary: "Generate summary", summaryDesc: "Abstract, key points, details, action items",
    verify: "On-screen subtitle check", verifyDesc: "Frame OCR cross-check against burned-in subtitles (needs rapidocr)",
    verifyOff: "Off", verifyDoubt: "Uncertain segments", verifySample: "Uncertain + full sampling",
    rename: "Name by keywords", renameDesc: "Extract keywords from the transcript and rename outputs",
    keepSource: "Keep source media", keepSourceDesc: "If off, source video/audio is deleted after transcription",
    workRoot: "Working folder", workRootPh: "Default: user data folder", currentDir: "Current folder", open: "Open",
    save: "Save settings", savedAt: "Saved",
    doubtTitle: "Uncertain segment preview", close: "Close",
    logTitle: "Runtime log", logLoading: "Loading…", logEmpty: "(no log yet)", logFail: "Failed to read: ",
    donateTitle: "Support this project", donateTitle2: "If it saved you time",
    donateSub: "Scribe is free and runs offline. A coffee keeps this project going.",
    donateFoot: "Thank you ♥", qrHint: "Donation QR code goes here",
    language_ui: "Interface language", uiLangLabel: "Language", language_ui_hint: "Applies immediately; follows system by default",
    stageQueued: "Queued", stageRunning: "Running", stageDone: "Done",
    stageFailed: "Failed", stageInterrupted: "Interrupted", stageCanceled: "Canceled",
    adding: "Adding", addingCount: "Adding ({i}/{n}): {name}",
    received: "Added {n} file(s), uploading one by one…",
    added: "Added: {name}", addFail: "Failed to add: {name}", addedCount: "Added {n} task(s)",
    toastDeleted: "Task record deleted", toastCanceledAdd: "Adding canceled",
    toastSaved: "Settings saved", toastSaveFail: "Save failed: ",
    themeNameSystem: "System", themeNameLight: "Light", themeNameDark: "Dark",
    themeToast: "Theme: ", toastNoFile: "No supported media files",
    waitUpload: "Adding files, please wait…", noPath: "Nothing to open",
    opFail: "Action failed: ", sessionExpired: "Connection lost — please reopen the app",
    countActive: "{n} active", countTotal: "{n} total",
    durMinutes: "{m} min", durHours: "{h} h {m} min",
    failProcessing: "Processing failed", interruptedRetry: "Interrupted — retry available",
    hwMachine: "This PC", hwNoGpu: "No dedicated GPU", hwAdvice: "Suggested tier", hwCores: "cores",
    hwRam: "GB RAM", hwVram: "VRAM", hwGpu: "NVIDIA GPU",
    hwTierGpu: "large-v3 (GPU)", hwTierCpuBig: "large-v3 (CPU)",
    hwTierMid: "distil-large-v3", hwTierLow: "medium or small",
    switching: "After switching: ", savedPrefix: "Saved ",
    planMode: "mode", planModel: "model", planBatch: "batch", planVerify: "subtitle check",
    modeShortSpeed: "Speed", modeShortBalanced: "Balanced", modeShortQuality: "Quality",
    planOff: "off", planDoubt: "uncertain", planSample: "full", planNoProof: "no AI proofreading", planNoSummary: "no summary",
    srcLowConf: "low speech confidence", srcProof: "AI proofreading", srcOcr: "on-screen subtitle sampling",
    openFolderBtn: "Output folder",
  },
};

// 后端阶段名（中文）-> 英文
const STAGE_EN = {
  "待处理": "Queued", "提取音频": "Extracting audio", "转写中": "Transcribing",
  "AI校对": "Proofreading", "总结提炼": "Summarizing", "生成文档": "Writing docs",
  "画面字幕核对": "Subtitle check", "转写复用": "Reusing transcript",
  "处理": "Processing", "完成": "Done", "失败": "Failed", "已取消": "Canceled",
  "正在取消（等本批转写结束）": "Canceling (finishing batch)",
};

let LANG = localStorage.getItem("zx-lang") ||
  ((navigator.language || "zh").toLowerCase().startsWith("zh") ? "zh" : "en");

function t(key, fallback) {
  const d = I18N[LANG] || I18N.zh;
  return d[key] !== undefined ? d[key] : (fallback !== undefined ? fallback : key);
}

/** t + {占位符} 替换 */
function tf(key, vars) {
  return String(t(key)).replace(/\{(\w+)\}/g, (m, k) =>
    vars && vars[k] !== undefined ? vars[k] : m);
}

function stageName(zh) {
  if (LANG === "zh" || !zh) return zh || "";
  return STAGE_EN[zh] || zh;
}

function applyLang(lang) {
  LANG = I18N[lang] ? lang : "zh";
  localStorage.setItem("zx-lang", LANG);
  document.documentElement.lang = LANG === "zh" ? "zh-CN" : "en";

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.getAttribute("data-i18n"));
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    el.title = t(el.getAttribute("data-i18n-title"));
    el.setAttribute("aria-label", el.title);
  });
  const sel = document.getElementById("setUiLang");
  if (sel) sel.value = LANG;
  document.title = t("appName");

  // 让 app.js 重绘动态内容（任务卡、硬件信息、计划说明等）
  if (typeof window.__onLangChange === "function") window.__onLangChange();
}
