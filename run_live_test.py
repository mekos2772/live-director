"""真实测试台 — 套用"硅基免费 (Melo 中文)"预设，连 dycast 真实弹幕，只读观察。

启动顺序：
  1. python run_api.py              # 后端
  2. cd vendor/dycast && npm run dev # dycast 桥接（浏览器中连接房间）
  3. python run_live_test.py        # 本脚本，观察主播反应
"""
from __future__ import annotations

import json
import queue
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from tkinter import ttk

API = "http://127.0.0.1:8787"
REFRESH_MS = 1500
PRESET_NAME = "硅基免费 (Melo 中文)"


def http_get(path: str, timeout: float = 4.0) -> dict | list | None:
    url = API + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def http_post(path: str, body: dict, timeout: float = 30.0) -> dict | None:
    url = API + path
    try:
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return {"_error": f"{e.code} {e.reason}"}
    except Exception as e:
        return {"_error": str(e)}


def http_delete(path: str, timeout: float = 10.0) -> dict | None:
    url = API + path
    try:
        req = urllib.request.Request(url, method="DELETE")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"_error": str(e)}


def short(s: str, n: int = 80) -> str:
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Live Director 真实测试台")
        self.root.geometry("980x680")
        self._log_q: queue.Queue[str] = queue.Queue()
        self._seen_event_ids: set[int] = set()
        self._preset_applied = False
        self._build()
        self._tick()

    # ---- UI ----
    def _build(self) -> None:
        pad = {"padx": 10, "pady": 6}

        top = ttk.Frame(self.root)
        top.pack(fill="x", **pad)
        ttk.Label(top, text=f"预设：{PRESET_NAME}", font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.api_pill = ttk.Label(top, text="● API 未知", foreground="#888")
        self.api_pill.pack(side="left", padx=14)
        self.preset_pill = ttk.Label(top, text="○ 预设未套用", foreground="#888")
        self.preset_pill.pack(side="left")
        self.dycast_pill = ttk.Label(top, text="○ 弹幕 0/60s", foreground="#888")
        self.dycast_pill.pack(side="left", padx=14)
        ttk.Button(top, text="再次套用预设", command=lambda: threading.Thread(target=self._apply_preset, daemon=True).start()).pack(side="right")
        ttk.Button(top, text="清空旧数据", command=self._on_clear_clicked).pack(side="right", padx=6)

        # Mid: left 弹幕流 / right 主播状态
        mid = ttk.Frame(self.root)
        mid.pack(fill="both", expand=True, **pad)

        left = ttk.LabelFrame(mid, text="💬 实时弹幕 / 事件")
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.events_text = tk.Text(left, wrap="word", font=("Consolas", 10), state="disabled", background="#0e1118", foreground="#dde", insertbackground="#dde")
        self.events_text.pack(fill="both", expand=True, padx=6, pady=6)

        right = ttk.Frame(mid)
        right.pack(side="left", fill="both", expand=False)

        speak_box = ttk.LabelFrame(right, text="🗣 主播当前说")
        speak_box.pack(fill="x", pady=(0, 6))
        self.speak_lbl = tk.Label(speak_box, text="（等待事件）", font=("Microsoft YaHei UI", 14), wraplength=320, justify="left", anchor="w", padx=10, pady=14, background="#111720", foreground="#fff")
        self.speak_lbl.pack(fill="x")

        action_box = ttk.LabelFrame(right, text="🎬 当前动作 / 表情")
        action_box.pack(fill="x", pady=(0, 6))
        self.action_lbl = tk.Label(action_box, text="—", font=("Consolas", 11), padx=10, pady=10, background="#111720", foreground="#9bc1ff")
        self.action_lbl.pack(fill="x")

        viewers_box = ttk.LabelFrame(right, text="👥 Top 5 观众")
        viewers_box.pack(fill="both", expand=True)
        self.viewers_text = tk.Text(viewers_box, wrap="word", font=("Consolas", 9), state="disabled", background="#0e1118", foreground="#cde", height=10, width=42)
        self.viewers_text.pack(fill="both", expand=True, padx=6, pady=6)

        # Bottom: log
        log_box = ttk.LabelFrame(self.root, text="日志")
        log_box.pack(fill="both", expand=False, **pad)
        self.log = tk.Text(log_box, wrap="word", font=("Consolas", 9), height=6, state="disabled", background="#0e1118", foreground="#aab")
        self.log.pack(fill="both", expand=True, padx=6, pady=6)

    def _log(self, msg: str) -> None:
        self._log_q.put(f"[{time.strftime('%H:%M:%S')}] {msg}")

    def _drain_log(self) -> None:
        self.log.configure(state="normal")
        try:
            while True:
                line = self._log_q.get_nowait()
                self.log.insert("end", line + "\n")
        except queue.Empty:
            pass
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_pill(self, lbl: tk.Label, ok: bool, text: str) -> None:
        lbl.configure(text=text, foreground="#4caf50" if ok else "#e57373")

    # ---- background actions ----
    def _apply_preset(self) -> None:
        self._log(f"套用预设：{PRESET_NAME}")
        r = http_post(f"/presets/{urllib.parse.quote(PRESET_NAME)}/activate", {})
        if r and not r.get("_error"):
            self._log("✓ 预设已套用")
            self.root.after(0, lambda: self._set_pill(self.preset_pill, True, "● 预设已套用"))
        else:
            err = r.get("_error") if r else "API 无响应"
            self._log(f"× 套用失败: {err}")
            self.root.after(0, lambda: self._set_pill(self.preset_pill, False, "× 预设套用失败"))

    def _on_clear_clicked(self) -> None:
        from tkinter import messagebox
        if not messagebox.askyesno("清空旧数据", "将清空 events/decisions/outputs/viewers 表（保留 sessions / 设置 / 预设）。继续？"):
            return
        def worker() -> None:
            r = http_delete("/storage/runtime")
            if r and not r.get("_error"):
                self._log(f"✓ 已清空 旧数据: {r.get('deleted')}")
                self._seen_event_ids.clear()
                def reset_ui() -> None:
                    self.events_text.configure(state="normal")
                    self.events_text.delete("1.0", "end")
                    self.events_text.configure(state="disabled")
                    self.viewers_text.configure(state="normal")
                    self.viewers_text.delete("1.0", "end")
                    self.viewers_text.insert("end", "(已清空)")
                    self.viewers_text.configure(state="disabled")
                    self.speak_lbl.configure(text="（等待事件）")
                    self.action_lbl.configure(text="—")
                self.root.after(0, reset_ui)
            else:
                err = r.get("_error") if r else "API 无响应"
                self._log(f"× 清空失败: {err}")
        threading.Thread(target=worker, daemon=True).start()

    # ---- refresh tick ----
    def _tick(self) -> None:
        threading.Thread(target=self._refresh_once, daemon=True).start()
        self._drain_log()
        self.root.after(REFRESH_MS, self._tick)

    def _refresh_once(self) -> None:
        # health
        h = http_get("/health", timeout=2.0)
        self.root.after(0, lambda: self._set_pill(self.api_pill, bool(h), "● API 在线" if h else "× API 离线"))
        if not h:
            return
        # API ready 后自动套一次预设（只套一次）
        if not self._preset_applied:
            self._preset_applied = True
            threading.Thread(target=self._apply_preset, daemon=True).start()

        # state → 当前主播
        st = http_get("/state", timeout=2.0)
        if st:
            rc = st.get("rolling_counters") or {}
            dy = int(rc.get("dycast_events_60s") or 0)
            ev = int(rc.get("events_60s") or 0)
            dy_text = f"● 弹幕 {dy}/60s" if dy > 0 else (f"○ 弹幕 0/60s (events {ev})" if ev else "○ 弹幕 0/60s")
            self.root.after(0, lambda: self._set_pill(self.dycast_pill, dy > 0, dy_text))
            last_tts = st.get("last_tts") or {}
            text = last_tts.get("text") or ""
            voice = last_tts.get("voice") or ""
            ld = st.get("last_decision") or {}
            action = ld.get("action_name") or "—"
            emotion = ld.get("emotion") or "—"
            extra = ld.get("extra_action") or ""
            intensity = ld.get("intensity")

            speak_display = text if text else "（暂无）"
            action_lines = [f"action  : {action}",
                            f"emotion : {emotion}",
                            f"intensity: {intensity}"]
            if extra:
                action_lines.append(f"extra   : {extra}")
            if voice:
                action_lines.append(f"voice   : {voice}")

            self.root.after(0, lambda: self.speak_lbl.configure(text=speak_display))
            self.root.after(0, lambda: self.action_lbl.configure(text="\n".join(action_lines)))

        # activity → 新事件追加
        act = http_get("/activity/recent?limit=12", timeout=3.0)
        if act:
            events = act.get("events", [])
            decisions_by_evt: dict[int, dict] = {}
            for d in act.get("decisions", []):
                eid = d.get("event_id")
                if eid is not None:
                    decisions_by_evt[eid] = d
            new_lines = []
            for e in reversed(events):  # oldest first
                eid = e.get("id")
                if eid is None or eid in self._seen_event_ids:
                    continue
                self._seen_event_ids.add(eid)
                t = (e.get("recorded_at") or "")[11:19]
                kind = e.get("event_type") or "?"
                nick = e.get("nickname") or "(匿名)"
                content = e.get("content") or ""
                gift = e.get("gift_name") or ""
                count = e.get("gift_count") or 0
                if kind == "gift":
                    line = f"[{t}] 🎁 {nick} 送出 {gift} ×{count}"
                elif kind == "comment":
                    line = f"[{t}] 💬 {nick}: {short(content, 60)}"
                else:
                    line = f"[{t}] [{kind}] {nick}  {short(content, 40)}"
                d = decisions_by_evt.get(eid)
                if d:
                    reply = d.get("tts_text") or ""
                    a = d.get("action_name") or "-"
                    line += f"\n       └─ 反应: {a} / {short(reply, 60)}"
                new_lines.append(line)
            if new_lines:
                def _append() -> None:
                    self.events_text.configure(state="normal")
                    for ln in new_lines:
                        self.events_text.insert("end", ln + "\n")
                    self.events_text.see("end")
                    self.events_text.configure(state="disabled")
                self.root.after(0, _append)

        # viewers top
        vt = http_get("/viewers/top?limit=5", timeout=3.0)
        if vt:
            rows = vt.get("viewers", [])
            lines = []
            for i, v in enumerate(rows, 1):
                lines.append(f"#{i} {v.get('nickname','(匿名)')}")
                lines.append(f"   互动 {v.get('interaction_count')} · 评论 {v.get('comment_count')} · 礼物 {v.get('gift_count_total')}")
            txt = "\n".join(lines) if lines else "(暂无观众)"
            def _set_viewers() -> None:
                self.viewers_text.configure(state="normal")
                self.viewers_text.delete("1.0", "end")
                self.viewers_text.insert("end", txt)
                self.viewers_text.configure(state="disabled")
            self.root.after(0, _set_viewers)


def main() -> None:
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.1)
    except Exception:
        pass
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
