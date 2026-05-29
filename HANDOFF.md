# HANDOFF

更详细的接手说明见：`DETAILED_HANDOFF.md`。
第三方来源和致谢见：`THIRD_PARTY_NOTICES.md`。

## 2026-05-27 Update

Work was done in `new_version/` only.

Mainline remains:
```text
start.bat
  -> run_app.py
  -> run_api.py
  -> live_director/api/app.py
  -> live_director/control.py
  -> app/index.html
  -> app/music_overlay.html
  -> vendor/dycast
```

Important fixes from the latest audit:
- Do not start pygame/jukebox during controller construction. The player starts via `/jukebox/start`.
- Do not import MeloTTS during app/controller import. `melo_local` imports Melo only when the provider is actually used.
- Do not construct every TTS provider inside `TTSService.__init__`; providers are lazy properties now.
- Do not let `silent` runtime mode enqueue/resolve music requests. `_apply_jukebox_decision()` returns `mode=silent` with `suppressed=true`.
- Do not block app import on VTube Studio idle motion. Startup now schedules idle motion in the background.
- `run_smoke.py` is now the quick smoke entry for the new version.

Last verified commands:
```powershell
cd C:\Users\14408\Desktop\123转存\new_version
python -m compileall run_app.py run_smoke.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
python run_smoke.py
```

Still worth fixing next:
- Clean-environment dependency test is still needed for MeloTTS/Supertonic/pygame.

## 2026-05-27 Version Isolation Follow-up

`new_version/` and `old_version/` should now be treated as separate products. Latest changes were applied only to `new_version/`.

New behavior:
- Settings drawer has explicit clear checkboxes for saved AI/TTS API keys.
- Empty API key inputs mean "keep existing key"; checked clear boxes mean "delete saved key".
- `run_app.py` validates existing services before reuse:
  - FastAPI must answer `/config/runtime` with `version_flavor=new_version` and this exact `project_root`.
  - Vite must answer `/__live_director_vite` with `versionFlavor=new_version` and this exact `projectRoot`.
  - Otherwise startup fails loudly instead of silently mixing old/new processes.
- `run_app.py` also fails fast if either FastAPI or dycast Vite never becomes ready.

Latest full-flow test:
- Real FastAPI + real dycast Vite were started in one test script.
- `/health`, `/config/runtime`, `/__live_director_vite`, `/app/index.html`, `/app/music_overlay.html`, `/jukebox/*`, `/control/mode`, `/events`, and `/ingest/dycast` were exercised.
- UTF-8 HTTP music request in `silent` mode returned `jukebox.reason=mode=silent`.
- pywebview itself was not opened in the automated pass.

更新时间：2026-05-24

这是给下一位 AI 或开发者的接手说明。

## 一句话目标

做一个本地 AI 直播场控：dycast 获取抖音弹幕，FastAPI 处理事件，AI 生成建议/TTS/动作，VTube Studio 执行动作，点歌台播放音乐，pywebview 提供轻量桌面面板和透明音乐窗。

## 当前真实主线

不要从旧 Qt 面板开始。当前入口是：

```powershell
python run_app.py
```

它会启动：

```text
127.0.0.1:8787              FastAPI
127.0.0.1:5173              dycast Vite
127.0.0.1:5173/app/index.html          主面板
127.0.0.1:5173/app/music_overlay.html  音乐透明窗
```

## 最近完成的改动

本轮完成了“当前音乐滚动透明 UI + 播放暂停”：

- `live_director/services/jukebox.py`
  - 新增暂停状态 `_paused`
  - 新增 `pause()`、`resume()`、`toggle_pause()`
  - 新增 `start_playback()` 和 `remove()`
  - `user_id="manual"` 的后台手动加歌绕过 cooldown / 单用户配额，避免删除后再加歌显示 `加歌失败: cooldown`
  - `state()` 返回 `is_paused`、`playback_state`
  - 播放循环在 pause 时不会误判歌曲结束
- `live_director/api/app.py`
  - 新增 `/jukebox/start`
  - 新增 `/jukebox/pause`
  - 新增 `/jukebox/resume`
  - 新增 `/jukebox/toggle`
  - 新增 `/jukebox/remove`
- `app/index.html`
  - 点歌台标题区改为后台管理按钮：开始、暂停、跳过、清空
- `app/static/main.js`
  - 主面板点歌台显示暂停状态
  - 开始按钮调用 `/jukebox/start`
  - 暂停按钮调用 `/jukebox/pause`
  - 队列单项删除调用 `/jukebox/remove`
- `app/music_overlay.html`
  - 独立音乐悬浮窗页面现在只保留文字
- `app/static/music_overlay.css`
  - 纯透明文字滚动样式，无底板、无按钮
- `app/static/music_overlay.js`
  - 轮询 `/jukebox/state`
  - 滚动显示当前歌曲
  - 无播放控制逻辑，控制统一在主面板
- `run_app.py`
  - 新增第二个 pywebview 窗口 `Live Director Music`
- `start.bat`
  - 改成带 Python/Node 检查、日志刷新、缺依赖提示、失败暂停的启动器
  - 优先使用 `py -3.11`，找不到再退回 `python`

## 本轮额外修复

`run_app.py` 原先给透明窗传了 `background_color="#00000000"`，当前 pywebview 只接受 `#RRGGBB`，会直接抛：

```text
ValueError: #00000000 is not a valid hex triplet color
```

已改为 `background_color="#000000"`，透明效果仍由 `transparent=True` 提供。

全流程检查时又修了三处：

- `run_app.py` 和 `app/static/main.js` 的 dycast/Vite 基址统一改成 `http://127.0.0.1:5173`，避免 `localhost` 在本机解析时卡住。
- `live_director/integrations/vtube/client.py` 的 `connect()` 现在把连接失败包装为 `VTubeStudioError`，所以 VTS 未开时 `/vtube/state` 返回 502，不再抛 500 traceback。
- `app/static/music_overlay.js` 的 `lastText` 初始值改为 `null`，空闲状态能真正清空透明窗文字。

全流程检查结果：

```text
API: /health /state /settings /jukebox/state /jukebox/start /jukebox/pause /jukebox/remove /drivers/status passed
VTS closed case: /vtube/state returns 502 with detail, no traceback
Vite pages: /, /app/index.html, /app/music_overlay.html returned 200
Browser: main panel loaded with no console error; overlay has transparent background, no button, idle text cleared
```

截图：

```text
.tmp/full-flow-main.png
.tmp/full-flow-music-overlay.png
```

## 交接时先跑

本轮已经跑过并通过：

```powershell
python -m compileall run_app.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
```

然后再跑：

```powershell
python run_app.py
```

## 不要踩的坑

- 不要把 `storage/settings.json` 的真实 API key 写进文档或回复。
- 不要继续围绕 `desktop-ui/` Qt 写功能，它现在是删除态，不是当前主线。
- 不要用完整 `TestClient(app)` 作为第一验证，它可能触发真实 TTS/VTS/pygame 初始化而卡住。
- PowerShell 默认显示可能把中文显示成乱码，先用 `Get-Content -Encoding UTF8` 或直接看文件实际编码。

## 推荐下一步

先做 UI/provider 对齐和真实试运行：

1. 检查 `app/index.html` 的 TTS provider 下拉是否和后端 provider 名一致。
2. 运行 `python run_app.py`。
3. 手动点歌，观察主面板和透明窗。
4. 点透明窗按钮，确认 pause/resume。
5. 如果 pygame 或 TTS 缺依赖，再补 `requirements.txt`。
