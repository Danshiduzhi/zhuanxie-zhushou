/* 转写助手 / Scribe · 前端逻辑 */
"use strict";

const $ = (id) => document.getElementById(id);
const TOKEN = window.__ZX_TOKEN || "";
const hasPyw = () => !!(window.pywebview && window.pywebview.api);

let state = { tasks: [], settings: null, hardware: null, dirs: {} };
let lastStateJSON = "";
let lastSettingsSig = "";
let currentView = "tasks";

/* ---------- 请求封装 ---------- */
async function api(path, opts = {}) {
  const headers = Object.assign({ "X-Token": TOKEN }, opts.headers || {});
  if (opts.body && !(opts.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const r = await fetch(path, Object.assign({}, opts, { headers }));
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
  return r.json();
}

/* ---------- 主题 ---------- */
const THEMES = ["system", "light", "dark"];
const THEME_ICON = { system: "i-sun", light: "i-sun", dark: "i-moon" };
const themeName = (mode) => ({
  system: t("themeNameSystem"), light: t("themeNameLight"), dark: t("themeNameDark"),
}[mode] || mode);

function applyTheme(mode) {
  document.documentElement.dataset.theme = mode;
  const btn = $("themeBtn");
  btn.querySelector("use").setAttribute("href",
    mode === "dark" ? "#i-moon" : mode === "light" ? "#i-sun" : "#i-gear");
  btn.title = t("themeTitle") + (LANG === "zh" ? "：" : ": ") + themeName(mode);
}

let themeMode = localStorage.getItem("zx-theme") || "system";
applyTheme(themeMode);

$("themeBtn").addEventListener("click", () => {
  themeMode = THEMES[(THEMES.indexOf(themeMode) + 1) % THEMES.length];
  localStorage.setItem("zx-theme", themeMode);
  applyTheme(themeMode);
  toast(t("themeToast") + themeName(themeMode));
});

/* ---------- 提示 ---------- */
let toastTimer = null;
function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2400);
}

/* ---------- 视图切换 ---------- */
function activateView(name) {
  if (!["tasks", "history", "settings"].includes(name)) return;
  document.querySelectorAll(".seg").forEach((b) =>
    b.classList.toggle("active", b.dataset.view === name));
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  currentView = name;
  $("view-" + name).classList.add("active");
  if (name === "settings") {
    fillSettings();
    lastSettingsSig = JSON.stringify(state.settings);
  }
}

document.querySelectorAll(".seg[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => activateView(btn.dataset.view));
});

// 支持 #settings / #history 深链（刷新后停留在同一页）
window.addEventListener("hashchange", () => {
  const h = location.hash.replace("#", "");
  if (h) activateView(h);
});
if (location.hash) {
  const h = location.hash.replace("#", "");
  if (["tasks", "history", "settings"].includes(h)) {
    setTimeout(() => activateView(h), 60);
  }
}
if (new URLSearchParams(location.search).get("view") === "donate") {
  setTimeout(() => $("donateModal").classList.remove("hidden"), 200);
}

/* ---------- 添加文件 ---------- */
const uploadQueue = [];
let uploading = false;
let currentXhr = null;
let picking = false;
let pickLockUntil = 0;

function showUpload(name, idx, total) {
  $("uploadName").textContent = tf("addingCount", { i: idx, n: total, name });
  $("uploadBar").style.width = "0%";
  $("uploadBox").classList.remove("hidden");
  $("dropZone").classList.add("busy");
}
function hideUpload() {
  $("uploadBox").classList.add("hidden");
  $("dropZone").classList.remove("busy");
}

function uploadOne(file, idx, total) {
  return new Promise((resolve) => {
    showUpload(file.name, idx, total);
    const xhr = new XMLHttpRequest();
    currentXhr = xhr;
    xhr.open("POST", "/api/upload");
    xhr.setRequestHeader("X-Token", TOKEN);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        $("uploadBar").style.width = Math.round((e.loaded / e.total) * 100) + "%";
      }
    };
    xhr.onload = () => {
      let ok = false;
      try { ok = !!(JSON.parse(xhr.responseText).added || []).length; } catch (e) {}
      resolve(ok);
    };
    xhr.onerror = () => resolve(false);
    xhr.onabort = () => resolve(false);
    const fd = new FormData();
    fd.append("file", file);
    xhr.send(fd);
  });
}

async function drainQueue() {
  if (uploading) return;
  uploading = true;
  const total = uploadQueue.length;
  let idx = 0;
  try {
    while (uploadQueue.length) {
      const f = uploadQueue.shift();
      idx += 1;
      const ok = await uploadOne(f, idx, total);
      toast(ok ? tf("added", { name: f.name }) : tf("addFail", { name: f.name }));
    }
  } finally {
    uploading = false;
    currentXhr = null;
    hideUpload();
    refresh(true);
  }
}

function enqueue(files) {
  const list = [...files];
  if (!list.length) return;
  list.forEach((f) => uploadQueue.push(f));
  toast(tf("received", { n: list.length }));
  drainQueue();
}

$("uploadCancel").addEventListener("click", () => {
  if (currentXhr) { try { currentXhr.abort(); } catch (e) {} }
  uploadQueue.length = 0;
  hideUpload();
  toast(t("toastCanceledAdd"));
});

$("pickBtn").addEventListener("click", async () => {
  if (uploading || picking || Date.now() < pickLockUntil) {
    toast(t("waitUpload"));
    return;
  }
  picking = true;
  try {
    if (hasPyw()) {
      try {
        const paths = await window.pywebview.api.choose_files();
        if (paths && paths.length) {
          await api("/api/tasks", {
            method: "POST",
            body: JSON.stringify({ paths }),
          });
          toast(tf("addedCount", { n: paths.length }));
          refresh(true);
        }
        return;
      } catch (e) { /* 回落到浏览器上传 */ }
    }
    $("fileInput").click();
  } finally {
    picking = false;
    pickLockUntil = Date.now() + 700;
  }
});

$("fileInput").addEventListener("change", (e) => {
  enqueue(e.target.files);
  e.target.value = "";
});

const dz = $("dropZone");
["dragover", "dragenter"].forEach((ev) =>
  dz.addEventListener(ev, (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  }));
["dragleave", "drop"].forEach((ev) =>
  dz.addEventListener(ev, (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
  }));
dz.addEventListener("drop", (e) => {
  const files = [...(e.dataTransfer.files || [])].filter((f) =>
    /\.(mp4|mkv|mov|avi|flv|webm|wmv|m4v|ts|mpg|mpeg|3gp|rmvb|mp3|m4a|aac|wav|flac|ogg|wma|amr)$/i
      .test(f.name));
  if (!files.length) { toast(t("toastNoFile")); return; }
  enqueue(files);
});

/* ---------- 状态轮询 ---------- */
let polling = false;
async function refresh(force = false) {
  if (polling) return;
  polling = true;
  try {
    const data = await api("/api/state");
    const sig = JSON.stringify([data.tasks, data.settings, data.hardware, data.dirs]);
    if (!force && sig === lastStateJSON) return;
    lastStateJSON = sig;
    state = data;
    renderAll();
  } catch (e) {
    if (e.message === "unauthorized") {
      toast(t("sessionExpired"));
    }
  } finally {
    polling = false;
  }
}
// 窗口不可见时暂停轮询, 回到前台立即刷一次
setInterval(() => { if (!document.hidden) refresh(); }, 1200);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh(true);
});
refresh(true);

/* ---------- 渲染 ---------- */
const STATUS_ICON = {
  queued: "i-clock", running: "i-refresh", done: "i-check",
  failed: "i-alert", interrupted: "i-alert", canceled: "i-x",
};

const SOURCE_KEY = {
  "语音置信度低": "srcLowConf", "AI校对": "srcProof", "画面字幕抽样": "srcOcr",
};

function fmtDuration(sec) {
  if (!sec) return "";
  const m = Math.round(sec / 60);
  if (m < 60) return tf("durMinutes", { m });
  return tf("durHours", { h: Math.floor(m / 60), m: m % 60 });
}

/** 从 stem（2026-08-31_15-30_理财咨询）拆出时间与内容标签 */
function splitStem(stem, fallbackName) {
  if (!stem) return { time: "", label: fallbackName || "" };
  const parts = stem.split("_");
  if (parts.length >= 3) {
    const date = parts[0];
    const time = parts[1].replace("-", ":");
    const label = parts.slice(2).join(" ");
    return { time: `${date.slice(5)} ${time}`, label };
  }
  return { time: "", label: stem };
}

/** 卡片副标题: 阶段/百分比/文件名, 重建与原地补丁共用同一逻辑 */
function subText(t, pct) {
  const status = t.status || "queued";
  const parts = [];
  if (status === "running") parts.push(`${stageName(t.stage || "")} ${pct}%`);
  else if (status === "done") parts.push((t.meta || {}).model || t("stageDone"));
  else if (status === "failed") parts.push(t("failProcessing"));
  else if (status === "canceled") parts.push(t("stageCanceled"));
  else if (status === "interrupted") parts.push(t("interruptedRetry"));
  else parts.push(t("stageQueued"));
  if (t.meta && t.meta.video && status !== "done") parts.push(t.meta.video);
  return parts.join(" · ");
}

function taskCard(t) {
  const { time, label } = splitStem(t.stem, t.video);
  const pct = Math.round((t.progress || 0) * 100);
  const status = t.status || "queued";
  const icon = STATUS_ICON[status] || "i-clock";
  const dur = fmtDuration((t.meta || {}).duration);
  const outs = t.outputs || {};

  const chips = [];
  if (time) chips.push(`<span class="chip time">${escapeHtml(time)}</span>`);
  if (dur) chips.push(`<span class="chip">${dur}</span>`);

  const subParts = [subText(t, pct)];

  const actions = [];
  if (status === "done") {
    if (outs.record) {
      actions.push(btn("open-doc", t.id, outs.record, "i-file", t("openDoc")));
    }
    actions.push(btn("open-folder", t.id, outs.folder || outs.record, "i-folder", t("openFolder")));
    actions.push(btn("delete", t.id, "", "i-trash", "", "danger"));
  } else if (status === "running") {
    actions.push(btn("cancel", t.id, "", "i-x", t("cancel")));
  } else if (status === "queued") {
    actions.push(btn("cancel", t.id, "", "i-x", t("cancel")));
  } else {
    actions.push(btn("retry", t.id, "", "i-refresh", t("retry")));
    actions.push(btn("delete", t.id, "", "i-trash", "", "danger"));
  }

  const doubts = (t.doubtful || []).slice(0, 5).map((d) => {
    const mark = d.verdict
      ? (d.verdict.includes("一致") && !d.verdict.includes("不")
          ? '<span class="ok">✓字幕</span>'
          : d.verdict.includes("不符") ? '<span class="bad">✗字幕</span>' : "")
      : "";
    return `<button class="doubt-chip" data-act="play" data-id="${t.id}" data-t="${escapeHtml(d.t)}">` +
      `<span class="t">${escapeHtml(d.t)}</span>${mark}${escapeHtml(d.text)}</button>`;
  }).join("");

  return `<div class="task" data-id="${escapeHtml(t.id)}">
    <div class="task-top">
      <div class="status-dot ${status}"><svg><use href="#${icon}"/></svg></div>
      <div class="task-main">
        <div class="task-title">
          <span class="label">${escapeHtml(label)}</span>${chips.join("")}
        </div>
        <div class="task-sub">${escapeHtml(subParts.join(" · "))}</div>
      </div>
      <div class="task-actions">${actions.join("")}</div>
    </div>
    ${status === "running" ? `<div class="task-progress"><div class="bar"><div class="bar-fill" style="width:${pct}%"></div></div></div>` : ""}
    ${t.error && status !== "done" ? `<div class="task-error">${escapeHtml(t.error)}</div>` : ""}
    ${doubts ? `<div class="doubts">${doubts}</div>` : ""}
  </div>`;
}

function btn(act, id, path, icon, text, extra = "") {
  return `<button class="btn tiny ${extra}" data-act="${act}" data-id="${id}" data-path="${escapeHtml(path || "")}" title="${escapeHtml(text || "")}">` +
    `<svg><use href="#${icon}"/></svg>${text ? `<span>${text}</span>` : ""}</button>`;
}

function escapeHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function editingSettings() {
  const el = document.activeElement;
  if (!el || !el.closest) return false;
  const tag = el.tagName;
  return !!el.closest("#view-settings") &&
    (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT");
}

let lastActiveSig = "";
let lastDoneSig = "";

function renderAll() {
  const tasks = (state.tasks || []).slice();
  const active = tasks.filter((t) => t.status !== "done");
  const done = tasks.filter((t) => t.status === "done")
    .sort((a, b) => (a.created || 0) - (b.created || 0));   // 时间升序：早的在上

  $("activeCount").textContent = active.length ? tf("countActive", { n: active.length }) : "";
  $("historyCount").textContent = done.length ? tf("countTotal", { n: done.length }) : "";

  // 进行中/已完成分别比对: 历史列表只在增删时重建; 进行中列表只有结构变化才重建,
  // 纯进度跳动走原地补丁(不重建按钮, 不打断 hover/点击)
  let rendered = false;
  const stripProgress = (list) => JSON.stringify(
    list.map((t) => Object.assign({}, t, { progress: 0 })));
  const aSig = stripProgress(active);
  if (aSig !== lastActiveSig) {
    lastActiveSig = aSig;
    $("taskList").innerHTML = active.length
      ? active.map(taskCard).join("")
      : `<div class="empty">${escapeHtml(t("emptyActive"))}</div>`;
    rendered = true;
    patchProgress(active);
  } else {
    patchProgress(active);
  }
  const dSig = JSON.stringify(done);
  if (dSig !== lastDoneSig) {
    lastDoneSig = dSig;
    $("historyList").innerHTML = done.length
      ? done.map(taskCard).join("")
      : `<div class="empty">${escapeHtml(t("emptyDone"))}</div>`;
    rendered = true;   // 历史卡片也有按钮, 重建后同样要绑事件
  }

  // 设置页只在设置真正变化时回填, 且用户正在输入时不打断
  if (currentView === "settings" && !editingSettings()) {
    const sig = JSON.stringify(state.settings);
    // 深链直接进设置页时, 首次渲染可能早于状态加载, 这里补一次
    const notFilled = !$("hwBox").textContent;
    if (sig !== lastSettingsSig || notFilled) {
      fillSettings();
      lastSettingsSig = sig;
    }
  }
  if (rendered) bindActions();
}

/** 只更新进度条宽度与副标题, 不重建 DOM */
function patchProgress(active) {
  for (const t of active) {
    if (t.status !== "running") continue;
    const el = document.querySelector(`.task[data-id="${CSS.escape(t.id)}"]`);
    if (!el) continue;
    const pct = Math.round((t.progress || 0) * 100);
    const bar = el.querySelector(".bar-fill");
    if (bar) bar.style.width = pct + "%";
    const sub = el.querySelector(".task-sub");
    if (sub) sub.textContent = subText(t, pct);
  }
}

/* ---------- 通用操作 ---------- */
function bindActions() {
  document.querySelectorAll("[data-act]").forEach((el) => {
    el.onclick = async (e) => {
      e.stopPropagation();
      const { act, id, path, t } = el.dataset;
      try {
        if (act === "retry") await api(`/api/tasks/${id}/retry`, { method: "POST" });
        else if (act === "cancel") await api(`/api/tasks/${id}/cancel`, { method: "POST" });
        else if (act === "delete") {
          await api(`/api/tasks/${id}/delete`, { method: "POST" });
          toast(t("toastDeleted"));
        } else if (act === "open-folder") await openPath(path);
        else if (act === "open-doc") await openFile(path);
        else if (act === "play") openPlayer(id, t);
      } catch (err) {
        toast(t("opFail") + err.message);
      }
      refresh(true);
    };
  });
}

async function openPath(path) {
  if (!path) { toast(t("noPath")); return; }
  if (hasPyw()) {
    try { await window.pywebview.api.show_in_folder(path); return; } catch (e) {}
  }
  await api("/api/open", { method: "POST", body: JSON.stringify({ path }) });
}

async function openFile(path) {
  if (!path) return;
  if (hasPyw()) {
    try { await window.pywebview.api.open_file(path); return; } catch (e) {}
  }
  await api("/api/open-file", { method: "POST", body: JSON.stringify({ path }) });
}

$("openDocsBtn").addEventListener("click", () => openPath(state.dirs && state.dirs.docs));
$("openRootBtn").addEventListener("click", () => openPath(state.dirs && state.dirs.root));

/* ---------- 试听 ---------- */
function openPlayer(taskId, t) {
  const audio = $("player");
  audio.src = `/api/audio/${taskId}?token=${encodeURIComponent(TOKEN)}`;
  const task = (state.tasks || []).find((x) => x.id === taskId);
  const d = ((task || {}).doubtful || []).find((x) => x.t === t);
  $("doubtDesc").textContent = d
    ? `[${d.t}] ${d.text}（${t(SOURCE_KEY[d.source]) || d.source || ""}）` : "";
  $("playerModal").classList.remove("hidden");
  // MM:SS 或 HH:MM:SS 都要换算成总秒数, 不能只取最后一段
  const sec = (t || "0").split(":").reduce((acc, x) => acc * 60 + (parseInt(x, 10) || 0), 0);
  audio.addEventListener("loadedmetadata", () => {
    audio.currentTime = Math.max(0, sec - 1);
    audio.play().catch(() => {});
  }, { once: true });
}

$("playerClose").addEventListener("click", () => {
  $("playerModal").classList.add("hidden");
  $("player").pause();
});

/* ---------- 打赏 ---------- */
$("donateBtn").addEventListener("click", () => {
  $("donateModal").classList.remove("hidden");
});
$("donateClose").addEventListener("click", () => {
  $("donateModal").classList.add("hidden");
});

/* ---------- 日志 ---------- */
$("logBtn").addEventListener("click", async () => {
  $("logModal").classList.remove("hidden");
  $("logText").textContent = t("logLoading");
  try {
    const r = await api("/api/log");
    $("logText").textContent = r.log || t("logEmpty");
    $("logText").scrollTop = $("logText").scrollHeight;
  } catch (e) {
    $("logText").textContent = t("logFail") + e.message;
  }
});
$("logClose").addEventListener("click", () => $("logModal").classList.add("hidden"));
document.querySelectorAll(".modal").forEach((m) => {
  m.addEventListener("click", (e) => {
    if (e.target === m) m.classList.add("hidden");
  });
});

/* ---------- 设置 ---------- */
const PROVIDER_BASES = {
  deepseek: "https://api.deepseek.com/v1",
  openai: "https://api.openai.com/v1",
  custom: "",
};
const PROVIDER_MODELS = {
  deepseek: "deepseek-chat",
  openai: "gpt-4o-mini",
  custom: "",
};

/** 执行计划说明, 按界面语言拼装（后端 text 只有中文） */
function planText(plan) {
  if (!plan || !plan.mode) return "—";
  const short = {
    speed: t("modeShortSpeed"), balanced: t("modeShortBalanced"), quality: t("modeShortQuality"),
  }[plan.mode] || plan.mode;
  const bits = [LANG === "zh" ? `${short}模式` : `${short} mode`];
  bits.push(`${t("planModel")} ${plan.tier || ""}`.trim());
  if (plan.batch) bits.push(`${t("planBatch")} ${plan.batch}`);
  const vm = { off: t("planOff"), doubt: t("planDoubt"), sample: t("planSample") }[plan.verify] || t("planOff");
  bits.push(LANG === "zh" ? `${t("planVerify")}${vm}` : `${t("planVerify")}: ${vm}`);
  if (!plan.proofread) bits.push(t("planNoProof"));
  if (!plan.summary) bits.push(t("planNoSummary"));
  return bits.join(" · ");
}

function fillSettings() {
  const s = state.settings;
  if (!s) return;
  const apiSec = s.api || {};
  $("setBaseUrl").value = apiSec.base_url || "";
  $("setApiKey").value = apiSec.api_key || "";
  $("setModel").value = apiSec.model || "";

  let provider = "custom";
  for (const [k, v] of Object.entries(PROVIDER_BASES)) {
    if (v && (apiSec.base_url || "").startsWith(v)) provider = k;
  }
  $("setProvider").value = provider;

  $("setMode").value = s.mode || "quality";
  const plan = state.plan || {};
  $("planBox").textContent = planText(plan);
  const tr = s.transcribe || {};
  $("setTier").value = tr.tier || "auto";
  $("setDevice").value = tr.device || "auto";
  $("setScene").value = tr.scene || "auto";
  $("setLang").value = tr.language || "zh";
  $("setHotwords").value = tr.hotwords || "";

  const out = s.output || {};
  $("setRename").checked = out.auto_rename !== false;
  $("setKeepSource").checked = out.keep_source !== false;
  $("setSummary").checked = out.summary !== false;
  $("setVerify").value = typeof out.verify_subtitle === "string"
    ? out.verify_subtitle : (out.verify_subtitle ? "doubt" : "off");
  $("setProofread").checked = out.proofread !== false;

  $("setWorkRoot").value = s.work_root || "";
  $("rootPath").textContent = (state.dirs && state.dirs.root) || "—";
  $("rootPath").title = (state.dirs && state.dirs.root) || "";

  const hw = state.hardware || {};
  const tierHint = hw.cuda
    ? t("hwTierGpu")
    : (hw.cores >= 8 && hw.ram_gb >= 16)
      ? t("hwTierCpuBig")
      : (hw.ram_gb >= 8 ? t("hwTierMid") : t("hwTierLow"));
  const gpuLine = hw.cuda
    ? `${escapeHtml(hw.gpu_name || t("hwGpu"))}` +
      (hw.vram_gb ? ` · ${hw.vram_gb} GB ${t("hwVram")}` : "")
    : t("hwNoGpu");
  $("hwBox").innerHTML =
    `<b>${t("hwMachine")}</b>：${gpuLine}` +
    ` · ${hw.cores || "?"} ${t("hwCores")} · ${hw.ram_gb || "?"} ${t("hwRam")}<br>` +
    `<b>${t("hwAdvice")}</b>：${tierHint}` +
    (hw.cuda && hw.vram_gb ? `　<b>${t("hwVram")}</b>：${hw.vram_gb} GB` : "");
}

$("setProvider").addEventListener("change", () => {
  const p = $("setProvider").value;
  if (PROVIDER_BASES[p]) $("setBaseUrl").value = PROVIDER_BASES[p];
  if (PROVIDER_MODELS[p]) $("setModel").value = PROVIDER_MODELS[p];
});

$("setMode").addEventListener("change", async () => {
  // 切模式后立刻拉一次计划说明, 不保存也能看到效果
  try {
    const r = await api("/api/plan?mode=" + encodeURIComponent($("setMode").value));
    $("planBox").textContent = t("switching") + planText(r);
  } catch (e) { /* 忽略 */ }
});

$("saveSettings").addEventListener("click", async () => {
  const s = JSON.parse(JSON.stringify(state.settings || {}));
  const provider = $("setProvider").value;
  s.api = {
    provider,
    base_url: $("setBaseUrl").value.trim() || PROVIDER_BASES[provider],
    api_key: $("setApiKey").value.trim(),
    model: $("setModel").value.trim() || PROVIDER_MODELS[provider],
  };
  s.transcribe = {
    tier: $("setTier").value,
    device: $("setDevice").value,
    scene: $("setScene").value,
    language: $("setLang").value,
    hotwords: $("setHotwords").value,
  };
  s.output = {
    auto_rename: $("setRename").checked,
    keep_source: $("setKeepSource").checked,
    summary: $("setSummary").checked,
    verify_subtitle: $("setVerify").value,
    proofread: $("setProofread").checked,
  };
  s.mode = $("setMode").value;
  s.work_root = $("setWorkRoot").value.trim();
  try {
    const r = await api("/api/settings", { method: "POST", body: JSON.stringify(s) });
    toast(t("toastSaved"));
    $("settingsHint").textContent = t("savedPrefix") + new Date().toLocaleTimeString();
    if (r.root && state.dirs) state.dirs.root = r.root;
    refresh(true);
  } catch (e) {
    toast(t("toastSaveFail") + e.message);
  }
});

/* ---------- 界面语言 ---------- */
$("setUiLang").addEventListener("change", () => {
  applyLang($("setUiLang").value);
});

// 语言切换后 app.js 动态内容也随之重绘
window.__onLangChange = () => {
  applyTheme(themeMode);
  lastActiveSig = lastDoneSig = lastStateJSON = lastSettingsSig = "";
  if (state.tasks) renderAll();
  // 焦点在下拉框上时 renderAll 会跳过回填, 这里强制按新语言重画设置页
  if (currentView === "settings" && state.settings) {
    fillSettings();
    lastSettingsSig = JSON.stringify(state.settings);
  }
};

// 首屏: 应用记住/系统推断的语言
applyLang(LANG);
