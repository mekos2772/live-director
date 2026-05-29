// ============================================================
//  Live Director — main.js (vanilla, no deps)
// ============================================================
const API = "http://127.0.0.1:8787";

const State = {
  state: null,
  drivers: null,
  jukebox: null,
  settings: null,
  profiles: null,
  presets: null,
  voices: [],
  vtsConnected: false,
  dycastPhase: "idle",
  dycastRoom: "",
  activityTab: "messages",
  activity: { events: [], decisions: [], outputs: [], viewers: [] },
  // Cached hashes — re-render only when underlying data actually changes.
  _hash: { feed: "", queue: "", preset: "", profile: "", voices: "" },
};

const $ = (s, ctx = document) => ctx.querySelector(s);
const $$ = (s, ctx = document) => Array.from(ctx.querySelectorAll(s));

// ─── HTTP helpers ─────────────────────────────────────────────
async function jget(path) {
  try {
    const r = await fetch(API + path, { cache: "no-store" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } catch (e) { return null; }
}
async function jpost(path, body) {
  try {
    const r = await fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } catch (e) { toast(`请求失败: ${e.message}`, "err"); return null; }
}
async function jdel(path) {
  try {
    const r = await fetch(API + path, { method: "DELETE" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } catch (e) { toast(`删除失败: ${e.message}`, "err"); return null; }
}

// ─── Toast ────────────────────────────────────────────────────
function toast(message, kind = "") {
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.textContent = message;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

// ─── Formatters ───────────────────────────────────────────────
function fmtUptime(seconds) {
  if (!seconds || seconds < 0) return "00:00:00";
  const s = Math.floor(seconds % 60);
  const m = Math.floor((seconds / 60) % 60);
  const h = Math.floor(seconds / 3600);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(h)}:${p(m)}:${p(s)}`;
}
function fmtTime(ts) {
  if (!ts) return "";
  const d = typeof ts === "number" ? new Date(ts * 1000) : new Date(ts);
  if (isNaN(d.getTime())) return "";
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}
function clip(text, n = 80) {
  if (!text) return "";
  text = String(text);
  return text.length > n ? text.slice(0, n) + "…" : text;
}

// ─── Refresh tasks ────────────────────────────────────────────
async function refreshState() {
  const s = await jget("/state");
  if (!s) {
    setApiLamp(false);
    return;
  }
  setApiLamp(true);
  State.state = s;
  renderCharacter(s);
  renderIsland(s);
  renderDycast(s);
}
async function refreshDrivers() {
  const d = await jget("/drivers/status");
  if (!d) return;
  State.drivers = d;
  renderDriverLamps(d);
}
async function refreshActivity() {
  const a = await jget("/activity/recent?limit=40");
  if (!a) return;
  State.activity.events = a.events || [];
  State.activity.decisions = a.decisions || [];
  State.activity.outputs = a.outputs || [];
  // viewers fetched separately
  renderFeed();
}
async function refreshViewers() {
  const v = await jget("/viewers/top?limit=20");
  if (!v) return;
  State.activity.viewers = v.viewers || [];
  if (State.activityTab === "viewers") renderFeed();
}
async function refreshJukebox() {
  const j = await jget("/jukebox/state");
  if (!j) return;
  State.jukebox = j;
  renderJukebox(j);
}
async function refreshVts() {
  const v = await jget("/vtube/state");
  State.vtsConnected = !!(v && v.api_state);
  setVtsLamp(State.vtsConnected);
}
async function refreshSettings() {
  const s = await jget("/settings");
  if (!s) return;
  State.settings = s;
  paintSettings(s);
}
async function refreshProfiles() {
  const p = await jget("/control/profiles");
  if (!p) return;
  State.profiles = p;
  renderProfiles(p);
}
async function refreshPresets() {
  const p = await jget("/presets");
  if (!p) return;
  State.presets = p;
  renderPresets(p);
}
async function refreshVoices() {
  const v = await jget("/tts/voices");
  if (!v) return;
  State.voices = v.voices || [];
  paintVoices(State.voices);
}

// ─── Render: island & lamps ───────────────────────────────────
function setApiLamp(on) { setLamp("api", on ? "on" : "err"); }
function setVtsLamp(on) { setLamp("vts", on ? "on" : ""); }

function setLamp(key, kind) {
  $$(`.lamp[data-key="${key}"]`).forEach((el) => {
    el.classList.remove("on", "warn", "err");
    if (kind) el.classList.add(kind);
  });
}

function renderDriverLamps(d) {
  setLamp("lipsync", d.lipsync ? "on" : "");
  setLamp("expression", d.expression ? "on" : "");
  setLamp("motion", d.motion ? "on" : "");
  setLamp("idle_breath", d.idle_breath ? "on" : "");
}

function renderIsland(s) {
  $("#islandMode").textContent = s.mode || "—";
  $("#islandMode").dataset.mode = s.mode || "assist";
  $("#islandUptime").textContent = fmtUptime(s.uptime_seconds || 0);
  // TTS lamp from runtime state
  setLamp("tts", s.tts_busy ? "warn" : "on");
}

function renderCharacter(s) {
  $("#charMode").textContent = s.mode || "—";
  $("#charMode").dataset.mode = s.mode || "assist";
  $$(".mode-card").forEach((c) => c.classList.toggle("active", c.dataset.mode === s.mode));

  const lastAction = s.last_action || (s.last_decision && s.last_decision.action_name);
  $("#charAction").textContent = lastAction || "—";

  const ttsText = (s.last_tts && (s.last_tts.text || s.last_tts.tts_text)) ||
    (s.last_decision && s.last_decision.tts_text);
  $("#charTts").textContent = ttsText ? ttsText : "（空闲）";
  $("#charTts").classList.toggle("active", !!s.tts_busy);

  $("#charUptime").textContent = fmtUptime(s.uptime_seconds || 0);
}

function renderDycast(s) {
  // dycast pill on island
  const dycastOn = !!(s.dycast_messages && s.dycast_messages > 0) || State.dycastPhase === "connected";
  setLamp("dycast", State.dycastPhase === "connected" ? "on" :
                    State.dycastPhase === "connecting" || State.dycastPhase === "reconnecting" ? "warn" :
                    State.dycastPhase === "error" ? "err" : "");

  // panel
  const pill = $("#dycastStatus");
  pill.classList.remove("connected", "connecting", "error");
  let txt = "未连接";
  if (State.dycastPhase === "connected") { pill.classList.add("connected"); txt = `已连接 · 房间 ${State.dycastRoom}`; }
  else if (State.dycastPhase === "connecting") { pill.classList.add("connecting"); txt = "连接中…"; }
  else if (State.dycastPhase === "reconnecting") { pill.classList.add("connecting"); txt = "重连中…"; }
  else if (State.dycastPhase === "error") { pill.classList.add("error"); txt = "连接失败"; }
  else if (State.dycastPhase === "closed") { txt = "已断开"; }
  $(".dycast-text", pill).textContent = txt;
  $("#dycastBtn").textContent = (State.dycastPhase === "connected" || State.dycastPhase === "connecting") ? "断开" : "连接";

  const meta = [];
  if (s.dycast_messages !== undefined) meta.push(`msgs=${s.dycast_messages}`);
  if (s.last_relay && s.last_relay.method) meta.push(`last=${s.last_relay.method}`);
  const lastError = s.last_error && (s.last_error.message || s.last_error.detail || s.last_error.error || s.last_error);
  if (lastError) meta.push(`err=${clip(lastError, 40)}`);
  $("#dycastMeta").textContent = meta.length ? meta.join("  ·  ") : "—";
}

// ─── Feed (activity tabs) ─────────────────────────────────────
function renderFeed() {
  const feed = $("#feed");
  const tab = State.activityTab;
  let items = [];

  if (tab === "messages") {
    items = (State.activity.events || []).slice(0, 40).map((e) => ({
      key: `m:${e.id ?? e.recorded_at ?? ""}:${e.recorded_at ?? ""}`,
      tag: (e.event_type || "evt").toLowerCase(),
      head: `${e.nickname || "—"}  ·  ${fmtTime(e.recorded_at)}`,
      body: e.event_type === "gift"
        ? `🎁 ${e.gift_name || "礼物"} × ${e.gift_count || 1}`
        : (e.content || ""),
      foot: e.platform || "",
    }));
  } else if (tab === "decisions") {
    items = (State.activity.decisions || []).slice(0, 40).map((d) => {
      const dd = d.decision || d;
      return {
        key: `d:${d.id ?? d.recorded_at ?? ""}:${d.recorded_at ?? ""}`,
        tag: dd.action_name || "decision",
        head: `${dd.reason || ""}  ·  ${fmtTime(d.recorded_at)}`,
        body: dd.tts_text || "(no tts)",
        foot: `intensity=${(dd.intensity ?? 0).toFixed(2)}  emotion=${dd.emotion || "neutral"}`,
      };
    });
  } else if (tab === "outputs") {
    items = (State.activity.outputs || []).slice(0, 40).map((o) => ({
      key: `o:${o.id ?? o.recorded_at ?? ""}`,
      tag: o.output_type || "output",
      head: fmtTime(o.recorded_at),
      body: o.result && (o.result.text || (o.result.action_name && `action: ${o.result.action_name}`)) || "—",
      foot: o.output_type || "",
    }));
  } else if (tab === "viewers") {
    items = (State.activity.viewers || []).map((v) => ({
      key: `v:${v.user_id || v.id}:${v.platform || ""}`,
      tag: "viewer",
      head: `${v.nickname || v.user_id || "?"}  ·  ${v.platform || ""}`,
      body: `消息 ${v.comment_count || 0}  ·  礼物 ${v.gift_count_total || 0}  ·  上次 ${fmtTime(v.last_seen)}`,
      foot: v.user_id || "",
    }));
  }

  // Skip render if nothing changed (avoids the every-2.5s DOM flush flicker).
  const hashKey = tab + "|" + items.map((it) => it.key + ":" + it.body).join("\n");
  if (hashKey === State._hash.feed) return;
  State._hash.feed = hashKey;

  if (!items.length) {
    feed.innerHTML = `<div class="feed-empty">无数据</div>`;
    return;
  }

  // Incremental update: reuse existing nodes by key, only animate genuinely new ones.
  const existing = new Map();
  Array.from(feed.children).forEach((c) => {
    if (c.classList && c.classList.contains("feed-empty")) {
      c.remove();
      return;
    }
    if (c.dataset.key) existing.set(c.dataset.key, c);
  });

  const desiredKeys = new Set(items.map((it) => it.key));
  // Remove orphans
  existing.forEach((node, key) => {
    if (!desiredKeys.has(key)) {
      node.remove();
      existing.delete(key);
    }
  });

  // Walk new items in order, insert/move as needed
  let cursor = feed.firstElementChild;
  for (const it of items) {
    let el = existing.get(it.key);
    if (!el) {
      el = document.createElement("div");
      el.className = "feed-item is-new";
      el.dataset.key = it.key;
      el.innerHTML = `
        <div class="fi-head">
          <span class="fi-tag ${escapeHtml(it.tag)}">${escapeHtml(it.tag)}</span>
          <span>${escapeHtml(it.head)}</span>
        </div>
        <div class="fi-body">${escapeHtml(it.body)}</div>
        ${it.foot ? `<div class="fi-foot">${escapeHtml(it.foot)}</div>` : ""}
      `;
      // Drop the entrance animation tag after it finishes
      setTimeout(() => el.classList.remove("is-new"), 500);
    }
    if (cursor !== el) {
      feed.insertBefore(el, cursor);
    } else {
      cursor = cursor ? cursor.nextElementSibling : null;
    }
    if (existing.has(it.key)) {
      cursor = el.nextElementSibling;
    }
  }
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c])
  );
}

// ─── Jukebox ──────────────────────────────────────────────────
function renderJukebox(j) {
  const np = j.current || j.now_playing;
  const paused = !!j.is_paused || j.playback_state === "paused";
  const start = $("#jukeStart");
  const pause = $("#jukePause");
  if (start) start.classList.toggle("active", !!np && !paused);
  if (pause) pause.classList.toggle("active", !!np && paused);
  if (np) {
    $(".np-title", $("#nowPlaying")).textContent = np.title || np.query || "播放中";
    const sub = [np.artist || "", np.requested_by || np.nickname || ""].filter(Boolean).join("  ·  ");
    $(".np-sub", $("#nowPlaying")).textContent = (paused ? "已暂停  ·  " : "") + (sub || "—");
  } else {
    $(".np-title", $("#nowPlaying")).textContent = "未播放";
    $(".np-sub", $("#nowPlaying")).textContent = "点歌台空闲";
  }

  const list = $("#queueList");
  const q = j.queue || [];
  const hash = q.map((it, i) => `${i}|${it.id || it.title || it.query}|${it.nickname || it.user_id || ""}`).join("\n");
  if (hash === State._hash.queue) return;
  State._hash.queue = hash;

  if (!q.length) {
    list.innerHTML = `<div class="feed-empty" style="padding:14px 0;">队列为空</div>`;
    return;
  }
  list.innerHTML = q.map((item, i) => `
    <div class="queue-item" data-index="${i}">
      <span class="q-idx">${i + 1}</span>
      <span class="q-title">${escapeHtml(item.title || item.query || "—")}</span>
      <span class="q-user">${escapeHtml(item.nickname || item.user_id || "")}</span>
      <button class="icon-btn q-delete" data-act="remove-song" data-index="${i}" title="删除">×</button>
    </div>
  `).join("");
}

// ─── Settings drawer ──────────────────────────────────────────
function paintSettings(s) {
  const aiApiKey = $("#aiApiKey");
  const ttsApiKey = $("#ttsApiKey");
  const clearAiApiKey = $("#clearAiApiKey");
  const clearTtsApiKey = $("#clearTtsApiKey");
  $("#aiProvider").value = s.ai_provider || "mock";
  $("#aiModel").value = s.ai_model || "";
  $("#aiBaseUrl").value = s.ai_base_url || "";
  if (aiApiKey) aiApiKey.value = "";
  if (clearAiApiKey) clearAiApiKey.checked = false;
  $("#aiEnabled").checked = !!s.ai_enabled;
  $("#aiTemperature").value = Math.round((s.ai_temperature ?? 0.3) * 100);
  $("#aiTempVal").textContent = (s.ai_temperature ?? 0.3).toFixed(2);
  $("#aiMaxTokens").value = s.ai_max_tokens ?? 256;
  $("#aiMaxTokensVal").textContent = s.ai_max_tokens ?? 256;
  $("#aiRpm").value = s.ai_rpm_limit ?? 30;
  $("#aiRaceDelay").value = Math.round((s.ai_race_delay_seconds ?? 3.0) * 10);
  $("#aiRaceVal").textContent = (s.ai_race_delay_seconds ?? 3.0).toFixed(1);
  $("#aiPersona").value = s.ai_persona || "";

  $("#ttsProvider").value = s.tts_provider || "windows_speech";
  $("#ttsRate").value = s.tts_rate ?? 0;
  $("#ttsRateVal").textContent = s.tts_rate ?? 0;
  $("#ttsVolume").value = s.tts_volume ?? 100;
  $("#ttsVolumeVal").textContent = s.tts_volume ?? 100;
  $("#ttsModel").value = s.tts_model || "";
  $("#ttsBaseUrl").value = s.tts_base_url || "";
  if (ttsApiKey) ttsApiKey.value = "";
  if (clearTtsApiKey) clearTtsApiKey.checked = false;

  $("#vtsWsUrl").value = s.vtube_ws_url || "";
  $("#dispatchMode").value = s.dispatch_mode || "parallel";

  $("#idleEnabled").checked = !!s.idle_enabled;
  $("#idleMotionEnabled").checked = s.idle_motion_enabled !== false;
  $("#idleInterval").value = s.idle_interval_seconds ?? 90;
  $("#idleQuiet").value = s.idle_min_quiet_seconds ?? 30;

  $("#neteaseUrl").value = s.netease_api_url || "";
  $("#musicDir").value = s.music_dir || "";

  paintVoices(State.voices, s.tts_voice);
}

function paintVoices(voices, current) {
  const sel = $("#ttsVoice");
  const cur = current ?? (State.settings && State.settings.tts_voice) ?? "";
  sel.innerHTML = (voices || []).map((v) => {
    const name = typeof v === "string" ? v : (v.name || v.id || v.short_name || JSON.stringify(v));
    return `<option value="${escapeHtml(name)}" ${name === cur ? "selected" : ""}>${escapeHtml(name)}</option>`;
  }).join("");
  if (!sel.querySelector("option")) {
    sel.innerHTML = `<option value="${escapeHtml(cur)}">${escapeHtml(cur || "(无)")}</option>`;
  }
}

async function saveSettings() {
  const body = {
    active_profile_id: (State.settings && State.settings.active_profile_id) || "",
    ai_provider: $("#aiProvider").value,
    ai_model: $("#aiModel").value,
    ai_base_url: $("#aiBaseUrl").value,
    ai_api_key: $("#aiApiKey").value,
    clear_ai_api_key: $("#clearAiApiKey").checked,
    ai_enabled: $("#aiEnabled").checked,
    ai_temperature: parseInt($("#aiTemperature").value, 10) / 100,
    ai_max_tokens: parseInt($("#aiMaxTokens").value, 10),
    ai_persona: $("#aiPersona").value,
    ai_rpm_limit: parseInt($("#aiRpm").value, 10),
    ai_race_delay_seconds: parseInt($("#aiRaceDelay").value, 10) / 10,
    tts_provider: $("#ttsProvider").value,
    tts_voice: $("#ttsVoice").value,
    tts_rate: parseInt($("#ttsRate").value, 10),
    tts_volume: parseInt($("#ttsVolume").value, 10),
    tts_base_url: $("#ttsBaseUrl").value,
    tts_api_key: $("#ttsApiKey").value,
    clear_tts_api_key: $("#clearTtsApiKey").checked,
    tts_model: $("#ttsModel").value,
    vtube_ws_url: $("#vtsWsUrl").value,
    idle_enabled: $("#idleEnabled").checked,
    idle_motion_enabled: $("#idleMotionEnabled").checked,
    idle_interval_seconds: parseInt($("#idleInterval").value, 10),
    idle_min_quiet_seconds: parseInt($("#idleQuiet").value, 10),
    dispatch_mode: $("#dispatchMode").value,
    netease_api_url: $("#neteaseUrl").value,
    music_dir: $("#musicDir").value,
  };
  const r = await jpost("/settings", body);
  if (r) {
    State.settings = r;
    toast("设置已保存", "ok");
  }
}

// ─── Profile / Preset ─────────────────────────────────────────
function renderProfiles(p) {
  const sel = $("#profileSelect");
  const active = p.active_profile_id || "";
  const items = p.profiles || [];
  const hash = active + "|" + items.map((pf) => (pf.profile_id || pf.id) + ":" + (pf.profile_name || pf.model_name)).join("\n");
  if (hash === State._hash.profile) return;
  State._hash.profile = hash;
  sel.innerHTML = `<option value="">（不选）</option>` + items.map((pf) =>
    `<option value="${escapeHtml(pf.profile_id || pf.id || "")}" ${(pf.profile_id || pf.id) === active ? "selected" : ""}>${escapeHtml(pf.profile_name || pf.model_name || pf.id)}</option>`
  ).join("");
}

function renderPresets(p) {
  const list = $("#presetList");
  const items = p.presets || p.items || p.names || [];
  const active = p.active || "";
  const hash = active + "|" + items.map((it) => typeof it === "string" ? it : (it.name || it.id)).join("\n");
  if (hash === State._hash.preset) return;
  State._hash.preset = hash;
  if (!items.length) {
    list.innerHTML = `<div class="feed-empty" style="padding:14px 0;">无预设</div>`;
    return;
  }
  list.innerHTML = items.map((it) => {
    const name = typeof it === "string" ? it : (it.name || it.id);
    return `
      <div class="preset-item ${name === active ? "active" : ""}" data-name="${escapeHtml(name)}">
        <span class="p-name">${escapeHtml(name)}</span>
        <span class="p-act">
          <button class="icon-btn" data-act="activate" title="激活">↑</button>
          <button class="icon-btn" data-act="delete" title="删除">✕</button>
        </span>
      </div>`;
  }).join("");
}

// ─── Bind events ──────────────────────────────────────────────
function bindEvents() {
  // Mode picker
  $$(".mode-card").forEach((c) => {
    c.addEventListener("click", async () => {
      const mode = c.dataset.mode;
      const r = await jpost("/control/mode", { mode });
      if (r) { toast(`模式 → ${mode}`, "ok"); refreshState(); }
    });
  });

  // Activity tabs
  $$(".tab").forEach((t) => {
    t.addEventListener("click", () => {
      $$(".tab").forEach((x) => x.classList.toggle("active", x === t));
      State.activityTab = t.dataset.tab;
      if (State.activityTab === "viewers") refreshViewers();
      renderFeed();
    });
  });

  // Clear runtime
  $("#clearActivity").addEventListener("click", async () => {
    if (!confirm("确定清空 runtime（events / decisions / outputs / viewers）？")) return;
    const r = await jdel("/storage/runtime");
    if (r) {
      toast("已清空 runtime", "ok");
      refreshActivity(); refreshViewers();
    }
  });

  // Dycast connect button
  $("#dycastBtn").addEventListener("click", () => {
    const phase = State.dycastPhase;
    if (phase === "connected" || phase === "connecting" || phase === "reconnecting") {
      stopDycast();
    } else {
      const room = $("#roomInput").value.trim();
      if (!room) { toast("请输入房间号", "warn"); return; }
      startDycast(room);
    }
  });
  $("#roomInput").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") $("#dycastBtn").click();
  });

  // Settings drawer open/close
  $("#openSettings").addEventListener("click", () => {
    $("#settingsDrawer").setAttribute("aria-hidden", "false");
  });
  $$("[data-close]").forEach((b) => {
    b.addEventListener("click", () => {
      $("#settingsDrawer").setAttribute("aria-hidden", "true");
    });
  });

  // Drawer tabs
  $$(".dtab").forEach((t) => {
    t.addEventListener("click", () => {
      $$(".dtab").forEach((x) => x.classList.toggle("active", x === t));
      $$(".dpanel").forEach((p) => p.classList.toggle("active", p.dataset.dpanel === t.dataset.dtab));
    });
  });

  // Settings: live preview for sliders
  $("#aiTemperature").addEventListener("input", (e) => {
    $("#aiTempVal").textContent = (parseInt(e.target.value, 10) / 100).toFixed(2);
  });
  $("#aiMaxTokens").addEventListener("input", (e) => {
    $("#aiMaxTokensVal").textContent = e.target.value;
  });
  $("#aiRaceDelay").addEventListener("input", (e) => {
    $("#aiRaceVal").textContent = (parseInt(e.target.value, 10) / 10).toFixed(1);
  });
  $("#ttsRate").addEventListener("input", (e) => {
    $("#ttsRateVal").textContent = e.target.value;
  });
  $("#ttsVolume").addEventListener("input", (e) => {
    $("#ttsVolumeVal").textContent = e.target.value;
  });

  $("#saveSettings").addEventListener("click", saveSettings);
  $("#ttsReloadVoices").addEventListener("click", refreshVoices);

  // Profile
  $("#profileSelect").addEventListener("change", async (e) => {
    const id = e.target.value;
    const r = await jpost("/control/profile", { profile_id: id });
    if (r) { toast("已切换 Profile", "ok"); refreshProfiles(); }
  });
  $("#profileReload").addEventListener("click", async () => {
    const r = await jpost("/control/reload-profiles", {});
    if (r) { toast("Profile 已重新加载", "ok"); refreshProfiles(); }
  });
  $("#buildProfile").addEventListener("click", async () => {
    toast("正在让 AI 生成草稿…");
    const r = await jpost("/control/build_profile", {});
    if (r && r.ok) toast(`草稿已生成 → ${r.draft_path}`, "ok");
    else if (r) toast("生成失败", "err");
  });

  // Presets
  $("#presetList").addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-act]");
    if (!btn) {
      const item = e.target.closest(".preset-item");
      if (item) {
        const name = item.dataset.name;
        const r = await jpost(`/presets/${encodeURIComponent(name)}/activate`, {});
        if (r) { toast(`已激活预设 ${name}`, "ok"); refreshPresets(); refreshSettings(); }
      }
      return;
    }
    const item = btn.closest(".preset-item");
    const name = item.dataset.name;
    if (btn.dataset.act === "activate") {
      const r = await jpost(`/presets/${encodeURIComponent(name)}/activate`, {});
      if (r) { toast(`已激活 ${name}`, "ok"); refreshPresets(); refreshSettings(); }
    } else if (btn.dataset.act === "delete") {
      if (!confirm(`删除预设 ${name}?`)) return;
      const r = await jdel(`/presets/${encodeURIComponent(name)}`);
      if (r) { toast("已删除", "ok"); refreshPresets(); }
    }
    e.stopPropagation();
  });
  $("#presetSave").addEventListener("click", async () => {
    const name = prompt("预设名称?");
    if (!name) return;
    if (!State.settings) await refreshSettings();
    const r = await jpost(`/presets/${encodeURIComponent(name)}`, State.settings || {});
    if (r) { toast(`已保存预设 ${name}`, "ok"); refreshPresets(); }
  });

  // Jukebox
  $("#jukeStart").addEventListener("click", async () => {
    const r = await jpost("/jukebox/start", {});
    if (r) refreshJukebox();
  });
  $("#jukePause").addEventListener("click", async () => {
    const r = await jpost("/jukebox/pause", {});
    if (r) refreshJukebox();
  });
  $("#jukeSkip").addEventListener("click", async () => {
    const r = await jpost("/jukebox/skip", {});
    if (r) refreshJukebox();
  });
  $("#jukeClear").addEventListener("click", async () => {
    if (!confirm("清空点歌队列?")) return;
    const r = await jpost("/jukebox/clear", {});
    if (r) { toast("队列已清空", "ok"); refreshJukebox(); }
  });
  $("#queueList").addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-act='remove-song']");
    if (!btn) return;
    const index = parseInt(btn.dataset.index, 10);
    const r = await jpost("/jukebox/remove", { index });
    if (r && r.ok) {
      toast("已删除歌曲", "ok");
      State._hash.queue = "";
      refreshJukebox();
    } else if (r) {
      toast(`删除失败: ${r.reason || "unknown"}`, "err");
    }
  });
  $("#songEnqueue").addEventListener("click", async () => {
    const q = $("#songInput").value.trim();
    if (!q) return;
    const r = await jpost("/jukebox/enqueue", { query: q, user_id: "manual", nickname: "主播" });
    if (r && r.ok) {
      $("#songInput").value = "";
      toast("已加入队列", "ok");
      State._hash.queue = "";
      refreshJukebox();
    } else if (r) {
      toast(`加歌失败: ${r.reason || "unknown"}`, "err");
    }
  });
  $("#songInput").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") $("#songEnqueue").click();
  });
}

// ─── Dycast control (drives a hidden iframe; listens for postMessage) ──
const DYCAST_BASE = "http://127.0.0.1:5173";
const RELAY_URL = "http://127.0.0.1:8787/ingest/dycast";

function dycastIframe() { return $("#dycastFrame"); }

function startDycast(room) {
  const url = `${DYCAST_BASE}/?room=${encodeURIComponent(room)}&relay=${encodeURIComponent(RELAY_URL)}`;
  State.dycastPhase = "connecting";
  State.dycastRoom = room;
  renderDycast(State.state || {});
  try {
    dycastIframe().src = url;
    toast(`正在连接房间 ${room}`, "ok");
  } catch (e) {
    State.dycastPhase = "error";
    renderDycast(State.state || {});
    toast(`启动失败: ${e}`, "err");
  }
}

function stopDycast() {
  try { dycastIframe().src = "about:blank"; } catch (_) {}
  State.dycastPhase = "closed";
  State.dycastRoom = "";
  renderDycast(State.state || {});
  toast("已断开弹幕采集");
}

window.addEventListener("message", (ev) => {
  const data = ev.data;
  if (!data || data.type !== "dycast-status" || !data.payload) return;
  const p = data.payload;
  State.dycastPhase = p.phase || State.dycastPhase;
  if (p.roomId) State.dycastRoom = p.roomId;
  renderDycast(State.state || {});
});

// ─── Boot ─────────────────────────────────────────────────────
async function boot() {
  bindEvents();

  // Initial fetches
  await refreshState();
  await Promise.all([
    refreshDrivers(),
    refreshActivity(),
    refreshJukebox(),
    refreshVts(),
    refreshSettings(),
    refreshProfiles(),
    refreshPresets(),
    refreshVoices(),
  ]);

  // URL query auto-connect (used by run_app.py for smoke tests)
  const params = new URLSearchParams(window.location.search);
  const autoRoom = params.get("room");
  if (autoRoom) {
    $("#roomInput").value = autoRoom;
    setTimeout(() => $("#dycastBtn").click(), 800);
  }

  // Polling loops at varying rates
  setInterval(refreshState, 2000);
  setInterval(refreshDrivers, 4000);
  setInterval(refreshActivity, 2500);
  setInterval(refreshViewers, 5000);
  setInterval(refreshJukebox, 3000);
  setInterval(refreshVts, 8000);
}

window.addEventListener("DOMContentLoaded", boot);
