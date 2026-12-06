/* Scribe · 手机端逻辑 */
"use strict";

const $ = (id) => document.getElementById(id);
const LS = {
  get: (k, d) => { try { const v = localStorage.getItem("zx-" + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set: (k, v) => { try { localStorage.setItem("zx-" + k, JSON.stringify(v)); } catch (e) {} },
};

/* ---------- 主题 ---------- */
const THEMES = ["system", "light", "dark"];
const themeName = (m) => ({ system: mt("themeSystem"), light: mt("themeLight"), dark: mt("themeDark") }[m] || m);
let theme = LS.get("theme", "system");

function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  $("themeBtn").querySelector("use").setAttribute("href",
    t === "dark" ? "#i-moon" : "#i-sun");
}
applyTheme(theme);
$("themeBtn").addEventListener("click", () => {
  theme = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
  LS.set("theme", theme);
  applyTheme(theme);
  toast(mt("toastTheme") + themeName(theme));
});

/* ---------- 提示 ---------- */
let toastTimer = null;
function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
}

/* ---------- 配置 ---------- */
const PRESETS = {
  siliconflow: { base: "https://api.siliconflow.cn/v1", model: "FunAudioLLM/SenseVoiceSmall" },
  openai: { base: "https://api.openai.com/v1", model: "whisper-1" },
  custom: { base: "", model: "" },
};

const cfg = {
  provider: LS.get("asrProvider", "siliconflow"),
  base: LS.get("asrBase", PRESETS.siliconflow.base),
  key: LS.get("asrKey", ""),
  model: LS.get("asrModel", PRESETS.siliconflow.model),
  lang: LS.get("asrLang", "zh"),
  llmBase: LS.get("llmBase", "https://api.deepseek.com/v1"),
  llmKey: LS.get("llmKey", ""),
  llmModel: LS.get("llmModel", "deepseek-chat"),
  proof: LS.get("optProof", true),
  summary: LS.get("optSummary", true),
  // 自建服务（电脑或服务器跑 Whisper）
  srvEnabled: LS.get("srvEnabled", false),
  srvUrl: LS.get("srvUrl", ""),
  srvToken: LS.get("srvToken", ""),
};

function fillSettings() {
  $("asrProvider").value = cfg.provider;
  $("asrBase").value = cfg.base;
  $("asrKey").value = cfg.key;
  $("asrModel").value = cfg.model;
  $("asrLang").value = cfg.lang;
  $("llmBase").value = cfg.llmBase;
  $("llmKey").value = cfg.llmKey;
  $("llmModel").value = cfg.llmModel;
  $("optProof").checked = cfg.proof;
  $("optSummary").checked = cfg.summary;
  $("srvUrl").value = cfg.srvUrl;
  $("srvToken").value = cfg.srvToken;
  $("srvEnabled").checked = cfg.srvEnabled;
}

$("asrProvider").addEventListener("change", () => {
  const p = $("asrProvider").value;
  if (PRESETS[p].base) { $("asrBase").value = PRESETS[p].base; $("asrModel").value = PRESETS[p].model; }
});

$("saveSetting").addEventListener("click", () => {
  cfg.provider = $("asrProvider").value;
  cfg.base = $("asrBase").value.trim();
  cfg.key = $("asrKey").value.trim();
  cfg.model = $("asrModel").value.trim();
  cfg.lang = $("asrLang").value;
  cfg.llmBase = $("llmBase").value.trim();
  cfg.llmKey = $("llmKey").value.trim();
  cfg.llmModel = $("llmModel").value.trim();
  cfg.proof = $("optProof").checked;
  cfg.summary = $("optSummary").checked;
  cfg.srvUrl = $("srvUrl").value.trim().replace(/\/+$/, "");
  cfg.srvToken = $("srvToken").value.trim();
  cfg.srvEnabled = $("srvEnabled").checked;
  Object.keys(cfg).forEach((k) => LS.set(k, cfg[k]));
  closeSheet();
  toast(mt("toastSaved"));
});

$("srvTest").addEventListener("click", async () => {
  const url = $("srvUrl").value.trim().replace(/\/+$/, "");
  const token = $("srvToken").value.trim();
  if (!url) { toast(mt("toastNeedUrl")); return; }
  try {
    const r = await fetch(url + "/healthz");
    if (!r.ok) throw new Error("HTTP " + r.status);
    const d = await r.json();
    let msg = mtf("toastConnOk", { v: d.version || "?" });
    if (token) {
      const r2 = await fetch(url + "/api/state", { headers: { "X-Token": token } });
      msg += r2.ok ? mt("toastTokenOk") : mt("toastTokenBad");
    }
    toast(msg);
  } catch (e) {
    toast(mt("toastConnFail") + (e.message || e));
  }
});

/* ---------- 抽屉 ---------- */
function openSheet() {
  fillSettings();
  $("sheet").classList.remove("hidden");
  $("sheetMask").classList.remove("hidden");
}
function closeSheet() {
  $("sheet").classList.add("hidden");
  $("sheetMask").classList.add("hidden");
}
$("settingBtn").addEventListener("click", openSheet);
$("sheetClose").addEventListener("click", closeSheet);
$("sheetMask").addEventListener("click", closeSheet);

/* ---------- 打赏 ---------- */
$("donateBtn").addEventListener("click", () => $("donateModal").classList.remove("hidden"));
$("donateClose").addEventListener("click", () => $("donateModal").classList.add("hidden"));
$("donateModal").addEventListener("click", (e) => {
  if (e.target === $("donateModal")) $("donateModal").classList.add("hidden");
});

/* ---------- 录音 ---------- */
let mediaRecorder = null;
let chunks = [];
let recording = false;
let recStart = 0;
let recTimer = null;
let currentJob = null;   // {xhr, abort}

function pickMime() {
  const cands = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/mpeg"];
  for (const m of cands) {
    if (window.MediaRecorder && MediaRecorder.isTypeSupported(m)) return m;
  }
  return "";
}

async function startRecording() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast(mt("toastNoRec"));
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mime = pickMime();
    mediaRecorder = mime ? new MediaRecorder(stream, { mimeType: mime })
                         : new MediaRecorder(stream);
    chunks = [];
    mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size) chunks.push(e.data);
    };
    mediaRecorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      const type = mediaRecorder.mimeType || "audio/webm";
      const ext = type.includes("mp4") ? "m4a" : type.includes("mpeg") ? "mp3" : "webm";
      const blob = new Blob(chunks, { type });
      if (blob.size < 2000) { toast(mt("toastTooShort")); return; }
      const name = mtf("recName", { stamp: stamp() }) + "." + ext;
      handleAudio(blob, name);
    };
    mediaRecorder.start(1000);
    recording = true;
    recStart = Date.now();
    $("recBtn").classList.add("recording");
    $("recHint").textContent = mt("recStop");
    recTimer = setInterval(tickClock, 200);
  } catch (e) {
    toast(mt("toastMicFail") + (e.message || e));
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
  recording = false;
  clearInterval(recTimer);
  $("recBtn").classList.remove("recording");
  $("recHint").textContent = mt("recStart");
}

function tickClock() {
  const s = Math.floor((Date.now() - recStart) / 1000);
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  $("recTime").textContent = `${mm}:${ss}`;
}

$("recBtn").addEventListener("click", () => {
  if (recording) stopRecording();
  else startRecording();
});

$("fileBtn").addEventListener("click", () => $("fileInput").click());
$("fileInput").addEventListener("change", (e) => {
  const f = e.target.files && e.target.files[0];
  e.target.value = "";
  if (f) handleAudio(f, f.name);
});

/* ---------- 处理流程 ---------- */
function stamp() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}`;
}

function showWork(name) {
  $("workPanel").classList.remove("hidden");
  $("workName").textContent = name;
  $("workPct").textContent = mt("preparing");
  $("workBar").style.width = "2%";
  $("recBtn").disabled = true;
}

function setWork(pct, label) {
  $("workBar").style.width = Math.round(pct * 100) + "%";
  $("workPct").textContent = label || Math.round(pct * 100) + "%";
}

function hideWork() {
  $("workPanel").classList.add("hidden");
  $("recBtn").disabled = false;
  currentJob = null;
}

async function handleAudio(blob, name) {
  if (cfg.srvEnabled && cfg.srvUrl) {
    return handleViaServer(blob, name);
  }
  if (!cfg.key) {
    toast(mt("toastNeedKey"));
    openSheet();
    return;
  }
  showWork(name);
  setWork(0.05, mt("uploading"));
  try {
    const text = await transcribe(blob, name);
    setWork(0.9, mt("organizing"));
    showResult(text, name);
    toast(mt("toastDone"));
  } catch (e) {
    toast(mt("toastFail") + (e.message || e));
  } finally {
    hideWork();
  }
}

/** 走自建服务：上传到电脑/服务器，那边跑 Whisper，这边轮询结果 */
async function handleViaServer(blob, name) {
  showWork(name);
  setWork(0.05, mt("uploadingServer"));
  let canceled = false;
  currentJob = { abort: () => { canceled = true; } };
  try {
    const fd = new FormData();
    fd.append("file", blob, name);
    const up = await fetch(cfg.srvUrl + "/api/upload", {
      method: "POST",
      headers: { "X-Token": cfg.srvToken },
      body: fd,
    });
    if (!up.ok) {
      const t = await up.text();
      throw new Error(mtf("errUpload", { status: up.status }) + " " + t.slice(0, 80));
    }
    const added = (await up.json()).added || [];
    if (!added.length) throw new Error(mt("errServerReject"));
    const id = added[0].id;

    let task = null;
    for (let i = 0; i < 7200; i++) {           // 最多等 3 小时
      if (canceled) throw new Error(mt("errCanceled"));
      await new Promise((r) => setTimeout(r, 1500));
      const st = await fetch(cfg.srvUrl + "/api/state", {
        headers: { "X-Token": cfg.srvToken },
      });
      if (!st.ok) throw new Error(mtf("errStatus", { status: st.status }));
      task = ((await st.json()).tasks || []).find((x) => x.id === id);
      if (!task) continue;
      setWork(Math.max(0.05, task.progress || 0), `${mStage(task.stage || "")} ${Math.round((task.progress || 0) * 100)}%`);
      if (task.status === "done") break;
      if (task.status === "failed") throw new Error(task.error || mt("errServerFail"));
      if (task.status === "canceled") throw new Error(mt("errServerCanceled"));
    }
    if (!task || task.status !== "done") throw new Error(mt("errWaitTimeout"));

    setWork(0.97, mt("fetching"));
    const txt = await fetch(`${cfg.srvUrl}/api/tasks/${id}/text`, {
      headers: { "X-Token": cfg.srvToken },
    });
    if (!txt.ok) throw new Error(mtf("errFetch", { status: txt.status }));
    const data = await txt.json();
    showResult(data.text || "", data.stem || name);
    toast(mt("toastServerDone"));
  } catch (e) {
    toast(mt("toastServerFail") + (e.message || e));
  } finally {
    hideWork();
  }
}

function transcribe(blob, filename) {
  return new Promise((resolve, reject) => {
    const fd = new FormData();
    fd.append("file", blob, filename);
    fd.append("model", cfg.model);
    if (cfg.lang && cfg.lang !== "auto") fd.append("language", cfg.lang);

    const xhr = new XMLHttpRequest();
    currentJob = xhr;
    xhr.open("POST", cfg.base.replace(/\/+$/, "") + "/audio/transcriptions");
    xhr.setRequestHeader("Authorization", "Bearer " + cfg.key);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) setWork(0.05 + (e.loaded / e.total) * 0.6, mtf("uploadingPct", { p: Math.round(e.loaded / e.total * 100) }));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const data = JSON.parse(xhr.responseText);
          const text = (data.text || data.result || "").trim();
          if (!text) return reject(new Error(mt("errEmpty")));
          resolve(text);
        } catch (err) {
          reject(new Error(mt("errFormat")));
        }
      } else {
        let msg = xhr.responseText.slice(0, 160);
        try { msg = JSON.parse(xhr.responseText).error?.message || msg; } catch (e) {}
        reject(new Error(`${xhr.status} ${msg}`));
      }
    };
    xhr.onerror = () => reject(new Error(mt("errNetwork")));
    xhr.onabort = () => reject(new Error(mt("errCanceled")));
    xhr.timeout = 10 * 60 * 1000;
    xhr.ontimeout = () => reject(new Error(mt("errTimeout")));
    setWork(0.55, mt("recognizing"));
    xhr.send(fd);
  });
}

$("cancelBtn").addEventListener("click", () => {
  if (currentJob) { try { currentJob.abort(); } catch (e) {} }
  hideWork();
  toast(mt("toastCanceled"));
});

/* ---------- 结果 ---------- */
let lastResult = { text: "", name: "" };

function showResult(text, name) {
  lastResult = { text, name };
  $("resultPanel").classList.remove("hidden");
  $("resultText").value = text;
  $("resultTitle").textContent = name;
  $("resultMeta").textContent = mtf("chars", { n: text.length });
  $("shareBtn").hidden = !(navigator.canShare);
  $("resultPanel").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("resultText").addEventListener("input", () => {
  lastResult.text = $("resultText").value;
  $("resultMeta").textContent = mtf("chars", { n: lastResult.text.length });
});

$("closeResult").addEventListener("click", () => $("resultPanel").classList.add("hidden"));

$("copyBtn").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(lastResult.text);
    toast(mt("toastCopied"));
  } catch (e) {
    $("resultText").select();
    document.execCommand("copy");
    toast("已复制");
  }
});

function saveFile() {
  const base = (lastResult.name || mt("fallbackName")).replace(/\.[^.]+$/, "");
  const fileName = base + mt("suffixDoc");
  // Android 原生壳: WebView 不支持 <a download>, 交给原生写文件
  if (window.ZXAndroid && typeof window.ZXAndroid.saveText === "function") {
    const ok = window.ZXAndroid.saveText(fileName, lastResult.text);
    if (ok) return;
  }
  const blob = new Blob([lastResult.text], { type: "text/plain;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  toast(mt("toastSavedFile"));
}
$("saveBtn").addEventListener("click", saveFile);

$("shareBtn").addEventListener("click", async () => {
  try {
    const base = (lastResult.name || "转写结果").replace(/\.[^.]+$/, "");
    const file = new File([lastResult.text], base + mt("suffixDoc"), { type: "text/plain" });
    await navigator.share({ files: [file], title: mt("resultTitle") });
  } catch (e) { /* 用户取消 */ }
});

/* ---------- AI 整理 ---------- */
const PROOF_SYS = `你是专业文字校对员。修正错别字与同音字、补全标点、理顺断句，保持原意与顺序，不要增删内容。
直接输出修正后的全文，不要任何解释。`;

const SUM_SYS = `你是内容提炼助手。请基于给定文本输出中文 Markdown 总结，结构：
# 标题
## 一句话摘要
## 核心要点
- 不超过 8 条
## 行动项
- 没有则写"无"
要求：只基于原文，保留关键数字与人名。`;

async function chat(system, user, maxTokens = 3000) {
  if (!cfg.llmKey) throw new Error(mt("errNoKey"));
  const base = (cfg.llmBase || "https://api.deepseek.com/v1").replace(/\/+$/, "");
  const res = await fetch(base + "/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": "Bearer " + cfg.llmKey,
    },
    body: JSON.stringify({
      model: cfg.llmModel || "deepseek-chat",
      messages: [
        { role: "system", content: system },
        { role: "user", content: user },
      ],
      temperature: 0.3,
      max_tokens: maxTokens,
    }),
  });
  if (!res.ok) {
    let msg = res.status + "";
    try { msg = (await res.json()).error?.message || msg; } catch (e) {}
    throw new Error(msg);
  }
  const data = await res.json();
  return data.choices[0].message.content.trim();
}

$("aiBtn").addEventListener("click", async () => {
  if (!cfg.llmKey) {
    toast(mt("toastAiNeedKey"));
    openSheet();
    return;
  }
  const original = lastResult.text;
  const btn = $("aiBtn");
  btn.disabled = true;
  try {
    let text = original;
    if (cfg.proof) {
      btn.querySelector("span").textContent = mt("proofing");
      text = await chat(PROOF_SYS, text, 4000);
      $("resultText").value = text;
      lastResult.text = text;
    }
    if (cfg.summary) {
      btn.querySelector("span").textContent = mt("summarizing");
      const sum = await chat(SUM_SYS, text, 2000);
      $("resultText").value = text + "\n\n---\n\n" + sum;
      lastResult.text = $("resultText").value;
    }
    $("resultMeta").textContent = `${lastResult.text.length} 字`;
    toast(mt("toastAiDone"));
  } catch (e) {
    toast(mt("toastAiFail") + (e.message || e));
  } finally {
    btn.disabled = false;
    btn.querySelector("span").textContent = mt("aiOrganize");
  }
});

/* ---------- PWA ---------- */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  });
}


/* ---------- 界面语言 ---------- */
$("uiLang").addEventListener("change", () => applyMobileLang($("uiLang").value));

window.__onMobileLangChange = () => {
  applyTheme(theme);
  $("recHint").textContent = recording ? mt("recStop") : mt("recStart");
  if (lastResult.text) $("resultMeta").textContent = mtf("chars", { n: lastResult.text.length });
};

applyMobileLang(MLANG);
