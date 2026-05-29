"""手动试播台 — 模拟弹幕输入，跑完整 live_director 链路。

用法：
  1. 先启动 API：python run_api.py
  2. 启动试播台：python run_test_ui.py
"""
from __future__ import annotations

import json
import queue
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
from tkinter import ttk
from typing import Any


DEFAULT_API = "http://127.0.0.1:8787"

CHAT_PRESETS = [
    "这个多少钱",
    "主播好漂亮",
    "讲讲使用心得",
    "我已经下单了",
    "可以包邮吗",
    "新粉关注一下",
]

GIFT_PRESETS = ["小心心", "玫瑰", "棒棒糖", "嘉年华"]


class TestUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Live Director 试播台 · 全链路模拟")
        self.root.geometry("780x640")

        self.log_queue: queue.Queue[tuple[str, str]] = queue.Queue()

        self._build_ui()
        self.root.after(80, self._drain_log)

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}

        top = ttk.Frame(self.root)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="API 地址").pack(side="left")
        self.api_var = tk.StringVar(value=DEFAULT_API)
        ttk.Entry(top, textvariable=self.api_var, width=36).pack(side="left", padx=(6, 12))
        ttk.Button(top, text="检测连通", command=self._check_health).pack(side="left")
        self.state_lbl = ttk.Label(top, text="状态：未检测", foreground="#888")
        self.state_lbl.pack(side="left", padx=(12, 0))

        body = ttk.LabelFrame(self.root, text="模拟一条弹幕事件")
        body.pack(fill="x", **pad)

        ttk.Label(body, text="类型").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.kind_var = tk.StringVar(value="chat")
        kinds = [
            ("聊天 (WebcastChatMessage)", "chat"),
            ("礼物 (WebcastGiftMessage)", "gift"),
            ("关注 (WebcastSocialMessage)", "follow"),
            ("点赞 (WebcastLikeMessage)", "like"),
            ("进入 (WebcastMemberMessage)", "member"),
        ]
        kind_box = ttk.Frame(body)
        kind_box.grid(row=0, column=1, columnspan=3, sticky="w")
        for i, (label, value) in enumerate(kinds):
            ttk.Radiobutton(
                kind_box,
                text=label,
                value=value,
                variable=self.kind_var,
                command=self._refresh_fields,
            ).grid(row=i // 3, column=i % 3, sticky="w", padx=4)

        ttk.Label(body, text="昵称").grid(row=1, column=0, sticky="w", padx=8, pady=6)
        self.nick_var = tk.StringVar(value="测试观众")
        ttk.Entry(body, textvariable=self.nick_var, width=24).grid(row=1, column=1, sticky="w")

        ttk.Label(body, text="文本").grid(row=2, column=0, sticky="w", padx=8, pady=6)
        self.text_var = tk.StringVar(value="这个多少钱")
        self.text_entry = ttk.Entry(body, textvariable=self.text_var, width=56)
        self.text_entry.grid(row=2, column=1, columnspan=3, sticky="we", pady=4)
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(2, weight=1)

        ttk.Label(body, text="礼物名").grid(row=3, column=0, sticky="w", padx=8, pady=6)
        self.gift_var = tk.StringVar(value="小心心")
        self.gift_entry = ttk.Entry(body, textvariable=self.gift_var, width=18)
        self.gift_entry.grid(row=3, column=1, sticky="w")
        ttk.Label(body, text="数量").grid(row=3, column=2, sticky="e", padx=(12, 4))
        self.count_var = tk.IntVar(value=1)
        self.count_spin = ttk.Spinbox(body, from_=1, to=999, textvariable=self.count_var, width=6)
        self.count_spin.grid(row=3, column=3, sticky="w")

        preset_box = ttk.LabelFrame(self.root, text="快捷预设")
        preset_box.pack(fill="x", **pad)
        chat_row = ttk.Frame(preset_box)
        chat_row.pack(fill="x", pady=2)
        ttk.Label(chat_row, text="聊天：", width=8).pack(side="left")
        for p in CHAT_PRESETS:
            ttk.Button(chat_row, text=p, width=12, command=lambda t=p: self._apply_chat(t)).pack(side="left", padx=2)
        gift_row = ttk.Frame(preset_box)
        gift_row.pack(fill="x", pady=2)
        ttk.Label(gift_row, text="礼物：", width=8).pack(side="left")
        for g in GIFT_PRESETS:
            ttk.Button(gift_row, text=g, width=12, command=lambda v=g: self._apply_gift(v)).pack(side="left", padx=2)

        send_row = ttk.Frame(self.root)
        send_row.pack(fill="x", **pad)
        send_btn = ttk.Button(send_row, text="▶ 发送（跑完整链路）", command=self._send)
        send_btn.pack(side="left", padx=4)
        ttk.Button(send_row, text="重置文本", command=lambda: self.text_var.set("")).pack(side="left", padx=4)
        ttk.Button(send_row, text="拉一次 /state", command=self._get_state).pack(side="left", padx=4)
        ttk.Button(send_row, text="清空日志", command=self._clear_log).pack(side="right", padx=4)

        log_box = ttk.LabelFrame(self.root, text="日志")
        log_box.pack(fill="both", expand=True, **pad)
        self.log_text = tk.Text(log_box, wrap="word", height=18, font=("Consolas", 10))
        self.log_text.pack(fill="both", expand=True, side="left")
        sb = ttk.Scrollbar(log_box, command=self.log_text.yview)
        sb.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=sb.set)
        self.log_text.tag_configure("ok", foreground="#0a7a3a")
        self.log_text.tag_configure("err", foreground="#c0392b")
        self.log_text.tag_configure("info", foreground="#555")

        self._refresh_fields()

    def _apply_chat(self, text: str) -> None:
        self.kind_var.set("chat")
        self.text_var.set(text)
        self._refresh_fields()

    def _apply_gift(self, gift: str) -> None:
        self.kind_var.set("gift")
        self.gift_var.set(gift)
        self._refresh_fields()

    def _refresh_fields(self) -> None:
        kind = self.kind_var.get()
        text_state = "normal" if kind == "chat" else "disabled"
        gift_state = "normal" if kind == "gift" else "disabled"
        count_state = "normal" if kind in ("gift", "like") else "disabled"
        self.text_entry.configure(state=text_state)
        self.gift_entry.configure(state=gift_state)
        self.count_spin.configure(state=count_state)

    def _send(self) -> None:
        kind = self.kind_var.get()
        nickname = self.nick_var.get().strip() or "测试观众"
        if kind == "chat":
            text = self.text_var.get().strip()
            if not text:
                self._log("聊天内容不能为空", "err")
                return
            self._post_async("/control/test/comment", {"nickname": nickname, "content": text}, f"聊天「{text}」")
        elif kind == "gift":
            gift = self.gift_var.get().strip() or "小心心"
            count = max(1, self.count_var.get())
            self._post_async(
                "/control/test/gift",
                {"nickname": nickname, "gift_name": gift, "gift_count": count},
                f"礼物 {gift} × {count}",
            )
        elif kind == "follow":
            payload = {"method": "WebcastSocialMessage", "id": _msg_id(), "user": {"id": _uid(), "name": nickname}}
            self._post_async("/ingest/dycast", {"payload": payload, "auto_execute": True}, f"{nickname} 关注")
        elif kind == "like":
            count = max(1, self.count_var.get())
            payload = {
                "method": "WebcastLikeMessage",
                "id": _msg_id(),
                "user": {"id": _uid(), "name": nickname},
                "content": f"点赞 x{count}",
            }
            self._post_async("/ingest/dycast", {"payload": payload, "auto_execute": True}, f"{nickname} 点赞 x{count}")
        elif kind == "member":
            payload = {"method": "WebcastMemberMessage", "id": _msg_id(), "user": {"id": _uid(), "name": nickname}}
            self._post_async("/ingest/dycast", {"payload": payload, "auto_execute": True}, f"{nickname} 进入")

    def _post_async(self, path: str, body: dict[str, Any], label: str) -> None:
        url = self.api_var.get().rstrip("/") + path
        self._log(f"→ POST {path}  {label}", "info")
        threading.Thread(target=self._post_worker, args=(url, body), daemon=True).start()

    def _post_worker(self, url: str, body: dict[str, Any]) -> None:
        try:
            data = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={"Content-Type": "application/json"},
            )
            t0 = time.perf_counter()
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            elapsed = time.perf_counter() - t0
            self._enqueue(f"← {resp.status} ({elapsed:.2f}s)  {_clip(raw, 600)}", "ok")
        except urllib.error.HTTPError as exc:
            body_text = exc.read().decode("utf-8", errors="replace") if hasattr(exc, "read") else ""
            self._enqueue(f"× HTTP {exc.code}  {body_text or exc.reason}", "err")
        except Exception as exc:
            self._enqueue(f"× {type(exc).__name__}: {exc}", "err")

    def _check_health(self) -> None:
        url = self.api_var.get().rstrip("/") + "/health"
        self._log(f"→ GET /health", "info")
        threading.Thread(target=self._health_worker, args=(url,), daemon=True).start()

    def _health_worker(self, url: str) -> None:
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            self._enqueue(f"← {resp.status}  {_clip(raw, 200)}", "ok")
            self.root.after(0, lambda: self.state_lbl.configure(text="状态：在线", foreground="#0a7a3a"))
        except Exception as exc:
            self._enqueue(f"× 连接失败: {exc}", "err")
            self.root.after(0, lambda: self.state_lbl.configure(text="状态：离线", foreground="#c0392b"))

    def _get_state(self) -> None:
        url = self.api_var.get().rstrip("/") + "/state"
        self._log(f"→ GET /state", "info")

        def worker() -> None:
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                self._enqueue(f"← {resp.status}\n{_pretty(raw)}", "ok")
            except Exception as exc:
                self._enqueue(f"× {exc}", "err")

        threading.Thread(target=worker, daemon=True).start()

    def _enqueue(self, msg: str, tag: str) -> None:
        self.log_queue.put((msg, tag))

    def _log(self, msg: str, tag: str = "info") -> None:
        ts = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{ts}] {msg}\n", tag)
        self.log_text.see("end")

    def _drain_log(self) -> None:
        try:
            while True:
                msg, tag = self.log_queue.get_nowait()
                self._log(msg, tag)
        except queue.Empty:
            pass
        self.root.after(80, self._drain_log)

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", "end")


def _clip(text: str, n: int) -> str:
    text = text.strip()
    return text if len(text) <= n else text[:n] + "…"


def _pretty(text: str) -> str:
    try:
        return json.dumps(json.loads(text), ensure_ascii=False, indent=2)
    except Exception:
        return text


_seq = 0


def _msg_id() -> str:
    global _seq
    _seq += 1
    return f"test-{int(time.time())}-{_seq}"


def _uid() -> str:
    return f"u-test-{int(time.time() * 1000) % 10**8}"


def main() -> None:
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.1)
    except Exception:
        pass
    TestUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
