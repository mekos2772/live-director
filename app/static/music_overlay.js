const API = "http://127.0.0.1:8787";

const overlay = document.querySelector("#overlay");
const tickerText = document.querySelector("#tickerText");

let lastText = null;

async function getState() {
  try {
    const response = await fetch(`${API}/jukebox/state`, { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch {
    return null;
  }
}

function trackText(track) {
  if (!track) return "";
  const parts = [track.title || track.query || "未知歌曲"];
  if (track.artist) parts.push(track.artist);
  if (track.nickname) parts.push(`点歌: ${track.nickname}`);
  return parts.join(" · ");
}

function setTicker(text) {
  if (text === lastText) return;
  lastText = text;
  tickerText.textContent = text;
  const seconds = Math.max(12, Math.min(32, text.length * 0.46));
  tickerText.style.setProperty("--scroll-duration", `${seconds}s`);
  tickerText.style.animation = "none";
  requestAnimationFrame(() => {
    tickerText.style.animation = "";
  });
}

function render(state) {
  const current = state && (state.current || state.now_playing);
  const paused = !!(state && (state.is_paused || state.playback_state === "paused"));
  const text = trackText(current);

  overlay.classList.toggle("idle", !text);
  overlay.classList.toggle("paused", paused);
  setTicker(text);
}

async function refresh() {
  const state = await getState();
  if (!state) {
    overlay.classList.add("idle");
    setTicker("");
    return;
  }
  render(state);
}

refresh();
setInterval(refresh, 1200);
