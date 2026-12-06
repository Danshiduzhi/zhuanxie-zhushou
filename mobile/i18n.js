/* Scribe · 手机端界面文案（中英双语） */
"use strict";

const MI18N = {
  zh: {
    appName: "Scribe",
    themeTitle: "主题", settingTitle: "设置", uiLang: "界面语言", uiLangLabel: "语言",
    recStart: "点击开始录音", recStop: "正在录音，点击停止",
    pickMedia: "选择音视频", donate: "打赏",
    processing: "处理中…", preparing: "准备中…", cancel: "取消",
    resultTitle: "转写结果", copy: "复制", save: "保存", share: "分享", aiOrganize: "AI 整理",
    settings: "设置", groupAsr: "语音识别", provider: "服务商", baseUrl: "接口地址",
    apiKey: "API Key", model: "模型", language: "语言",
    providerSf: "硅基流动 SiliconFlow", providerOpenai: "OpenAI",
    providerCustom: "自定义（OpenAI 兼容）",
    langZh: "中文", langEn: "英文", langJa: "日文", langAuto: "自动",
    groupAI: "AI 整理（可选）", addr: "地址", key: "Key",
    proof: "智能校对", proofDesc: "修正错别字、补标点",
    summary: "生成总结", summaryDesc: "摘要、要点、行动项",
    groupServer: "自建服务（可选，填了就用电脑/服务器跑）",
    token: "令牌", srvUse: "使用自建服务转写",
    srvUseDesc: "开启后录音上传到自己的电脑/服务器，用本地大模型识别",
    testConn: "测试连接", saveSettings: "保存设置",
    foot: "所有 Key 只保存在本机浏览器，不会上传到任何服务器。录音与识别直接调用你选择的 API 服务。",
    support: "支持一下", donateSub: "如果它帮你省下了时间，一杯咖啡就是支持。",
    donateFoot: "感谢你的支持 ♥",
    themeSystem: "跟随系统", themeLight: "浅色", themeDark: "深色",
    toastTheme: "主题：", toastSaved: "设置已保存", toastNeedUrl: "先填地址",
    toastConnOk: "服务正常 · v{v}", toastTokenOk: " · 令牌有效", toastTokenBad: " · 令牌无效",
    toastConnFail: "连不上：", toastNoRec: "当前浏览器不支持录音，请改用「选择音视频」",
    toastTooShort: "录音太短，已取消", toastMicFail: "无法访问麦克风：",
    toastNeedKey: "请先点右上角设置，填入识别 API Key", toastDone: "转写完成",
    toastFail: "转写失败：", toastCanceled: "已取消", toastServerDone: "转写完成（服务器）",
    toastServerFail: "服务器转写失败：", toastCopied: "已复制",
    toastSavedFile: "已保存到「下载/文件」", toastAiNeedKey: "AI 整理需要先配置 Key",
    toastAiDone: "AI 整理完成", toastAiFail: "AI 整理失败：",
    uploading: "上传中…", uploadingPct: "上传 {p}%", recognizing: "识别中…",
    uploadingServer: "上传到服务器…", fetching: "取回结果…", organizing: "整理文本…",
    proofing: "校对中…", summarizing: "总结中…",
    chars: "{n} 字", recName: "录音_{stamp}", fallbackName: "转写结果",
    suffixDoc: "_文字记录.txt",
    errEmpty: "识别结果为空", errFormat: "返回格式异常", errNetwork: "网络错误",
    errTimeout: "超时", errCanceled: "已取消", errNoKey: "未配置 AI Key",
    errServerReject: "服务器未接受该文件", errServerFail: "服务器转写失败",
    errServerCanceled: "服务器端已取消", errWaitTimeout: "等待超时",
    errUpload: "上传失败 {status}", errStatus: "状态查询失败 {status}",
    errFetch: "取回结果失败 {status}",
    stageQueued: "排队中", stageRunning: "处理中", stageDone: "已完成",
    stageFailed: "失败", stageInterrupted: "已中断", stageCanceled: "已取消",
  },
  en: {
    appName: "Scribe",
    themeTitle: "Theme", settingTitle: "Settings", uiLang: "Interface language", uiLangLabel: "Language",
    recStart: "Tap to record", recStop: "Recording — tap to stop",
    pickMedia: "Choose media", donate: "Tip",
    processing: "Processing…", preparing: "Preparing…", cancel: "Cancel",
    resultTitle: "Transcript", copy: "Copy", save: "Save", share: "Share", aiOrganize: "AI polish",
    settings: "Settings", groupAsr: "Speech recognition", provider: "Provider", baseUrl: "Base URL",
    apiKey: "API key", model: "Model", language: "Language",
    providerSf: "SiliconFlow", providerOpenai: "OpenAI",
    providerCustom: "Custom (OpenAI compatible)",
    langZh: "Chinese", langEn: "English", langJa: "Japanese", langAuto: "Auto",
    groupAI: "AI polish (optional)", addr: "Base URL", key: "Key",
    proof: "Smart proofreading", proofDesc: "Fix typos and punctuation",
    summary: "Generate summary", summaryDesc: "Abstract, key points, action items",
    groupServer: "Self-hosted server (optional — run on your PC/server)",
    token: "Token", srvUse: "Transcribe via self-hosted server",
    srvUseDesc: "Uploads the recording to your own PC/server and runs the local model there",
    testConn: "Test connection", saveSettings: "Save settings",
    foot: "Keys stay in this browser and are never uploaded. Audio goes directly to the API you chose.",
    support: "Support this project", donateSub: "If it saved you time, a coffee keeps it going.",
    donateFoot: "Thank you ♥",
    themeSystem: "System", themeLight: "Light", themeDark: "Dark",
    toastTheme: "Theme: ", toastSaved: "Settings saved", toastNeedUrl: "Enter a URL first",
    toastConnOk: "Service OK · v{v}", toastTokenOk: " · token valid", toastTokenBad: " · token invalid",
    toastConnFail: "Cannot connect: ", toastNoRec: "Recording is not supported here — use “Choose media”",
    toastTooShort: "Recording too short — canceled", toastMicFail: "Microphone unavailable: ",
    toastNeedKey: "Open Settings and enter a speech API key first", toastDone: "Transcription done",
    toastFail: "Transcription failed: ", toastCanceled: "Canceled", toastServerDone: "Transcription done (server)",
    toastServerFail: "Server transcription failed: ", toastCopied: "Copied",
    toastSavedFile: "Saved to Downloads", toastAiNeedKey: "Configure an AI key first",
    toastAiDone: "AI polish done", toastAiFail: "AI polish failed: ",
    uploading: "Uploading…", uploadingPct: "Uploading {p}%", recognizing: "Recognizing…",
    uploadingServer: "Uploading to server…", fetching: "Fetching result…", organizing: "Formatting text…",
    proofing: "Proofreading…", summarizing: "Summarizing…",
    chars: "{n} chars", recName: "recording_{stamp}", fallbackName: "Transcript",
    suffixDoc: "_transcript.txt",
    errEmpty: "Empty recognition result", errFormat: "Unexpected response format", errNetwork: "Network error",
    errTimeout: "Timed out", errCanceled: "Canceled", errNoKey: "AI key not configured",
    errServerReject: "Server rejected the file", errServerFail: "Server transcription failed",
    errServerCanceled: "Canceled on server", errWaitTimeout: "Timed out waiting",
    errUpload: "Upload failed {status}", errStatus: "Status query failed {status}",
    errFetch: "Failed to fetch result {status}",
    stageQueued: "Queued", stageRunning: "Running", stageDone: "Done",
    stageFailed: "Failed", stageInterrupted: "Interrupted", stageCanceled: "Canceled",
  },
};

const M_STAGE_EN = {
  "待处理": "Queued", "提取音频": "Extracting audio", "转写中": "Transcribing",
  "AI校对": "Proofreading", "总结提炼": "Summarizing", "生成文档": "Writing docs",
  "画面字幕核对": "Subtitle check", "转写复用": "Reusing transcript",
  "完成": "Done", "失败": "Failed", "已取消": "Canceled",
  "正在取消（等本批转写结束）": "Canceling",
};

let MLANG = localStorage.getItem("zx-lang") ||
  ((navigator.language || "zh").toLowerCase().startsWith("zh") ? "zh" : "en");

function mt(key, fallback) {
  const d = MI18N[MLANG] || MI18N.zh;
  return d[key] !== undefined ? d[key] : (fallback !== undefined ? fallback : key);
}

function mtf(key, vars) {
  return String(mt(key)).replace(/\{(\w+)\}/g, (m, k) =>
    vars && vars[k] !== undefined ? vars[k] : m);
}

function mStage(zh) {
  if (MLANG === "zh" || !zh) return zh || "";
  return M_STAGE_EN[zh] || zh;
}

function applyMobileLang(lang) {
  MLANG = MI18N[lang] ? lang : "zh";
  localStorage.setItem("zx-lang", MLANG);
  document.documentElement.lang = MLANG === "zh" ? "zh-CN" : "en";

  document.querySelectorAll("[data-mi18n]").forEach((el) => {
    el.textContent = mt(el.getAttribute("data-mi18n"));
  });
  document.querySelectorAll("[data-mi18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", mt(el.getAttribute("data-mi18n-placeholder")));
  });
  document.querySelectorAll("[data-mi18n-title]").forEach((el) => {
    el.title = mt(el.getAttribute("data-mi18n-title"));
    el.setAttribute("aria-label", el.title);
  });
  const sel = document.getElementById("uiLang");
  if (sel) sel.value = MLANG;
  document.title = mt("appName");

  if (typeof window.__onMobileLangChange === "function") window.__onMobileLangChange();
}
