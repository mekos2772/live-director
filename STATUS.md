# STATUS

## 2026-05-27 New Version Audit Fixes

Scope: `new_version/` only.

Completed:
- `silent` runtime mode now suppresses jukebox side effects for AI/rule music requests. A comment like `点歌 xxx` no longer enqueues or resolves tracks while the runtime mode is `silent`.
- `melo_local` no longer imports MeloTTS at module import time. It imports the Melo engine only when `melo_local` is actually used.
- `TTSService` now lazy-loads all concrete TTS providers instead of constructing every provider during API import.
- Jukebox playback no longer starts during `LiveDirectorController` construction. Playback starts through `/jukebox/start`.
- Idle VTube motion no longer blocks API import; FastAPI startup schedules it in the background.
- `run_smoke.py` was rewritten as a lightweight API smoke test and no longer calls `/tts/voices` or comment AI paths by default.
- `requirements.txt` now includes `pygame>=2.6` for jukebox playback.

Verified:
```powershell
python -m compileall run_app.py run_smoke.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
python run_smoke.py
```

Targeted behavior check:
```text
runtime mode=silent + comment "点歌 不存在"
-> jukebox: {"ok": false, "reason": "mode=silent", "suppressed": true}
-> queue is not touched
```

Remaining known risks:
- MeloTTS itself is optional/heavy and is not fully represented by one small pip dependency in `requirements.txt`; install and model availability still need a clean-machine trial.

## 2026-05-27 Version Isolation Follow-up

Scope: `new_version/` only. `old_version/` is intentionally not touched.

Completed:
- Settings UI now has explicit `Clear saved API key` checkboxes for AI and TTS.
- Backend settings update now treats empty key fields as "keep current secret" and the clear flags as "delete saved secret".
- Clearing AI key also clears `config.ai_api_key` in memory, not only `storage/settings.json`.
- `/config/runtime` now returns `project_root` and `version_flavor`.
- dycast Vite now exposes `/__live_director_vite` with `projectRoot` and `versionFlavor`.
- `run_app.py` only reuses port `8787` / `5173` when the existing services identify as this exact `new_version` directory. Otherwise it raises a clear error and asks the user to stop the old process.

Verified:
```powershell
python -m compileall run_app.py run_smoke.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
npm run type-check
python run_smoke.py
```

Targeted behavior check:
```text
blank ai_api_key / tts_api_key without clear flags -> keeps old values
clear_ai_api_key / clear_tts_api_key -> saved values become empty strings
```

## 2026-05-27 Full Flow Test

Scope: `new_version/` only.

Result:
- Real FastAPI process starts and reaches `/health`.
- Real dycast Vite process starts and reaches `/__live_director_vite`.
- Version isolation markers match `new_version`.
- Main panel page returns 200: `/app/index.html`.
- Music overlay page returns 200: `/app/music_overlay.html`.
- Jukebox state/start/pause/remove endpoints respond.
- Runtime mode switch to `silent` works.
- Dycast gift ingest reaches normalized `gift` event path.
- Silent-mode music request over real HTTP returns `jukebox.reason=mode=silent` and `suppressed=true` when sent as UTF-8.
- `run_app.py` now fails fast if FastAPI or dycast Vite does not become ready, instead of opening empty windows.

Commands/checks also passed:
```powershell
python -m compileall run_app.py run_smoke.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
npm run type-check
python run_smoke.py
```

Not completed in this automated pass:
- pywebview GUI windows were not opened interactively.
- Browser console automation was attempted, but the browser automation transport was unavailable after process cleanup. HTTP page loading and JS syntax/type checks passed instead.

更新时间：2026-05-24

## 当前结论

项目主线已经收口到：

```text
pywebview 桌面壳
  -> FastAPI 本地 API
  -> dycast/Vite 弹幕源
  -> app/ 主控制面板
  -> 独立透明音乐透明窗
```

旧 `desktop-ui/` Qt 面板目前不是主入口，相关文件在 git 中已处于删除态。不要继续按旧 Qt 文档接手。

## 已完成

### 桌面入口

- `run_app.py` 启动 FastAPI 和 dycast Vite。
- 打开主控制面板窗口：`http://127.0.0.1:5173/app/index.html`。
- 打开独立音乐透明窗：`http://127.0.0.1:5173/app/music_overlay.html`。
- 音乐窗为 frameless、transparent、on_top，适合直播伴侣/OBS 抠图采集。
- `start.bat` 已改成带 Python/Node 检查、日志刷新、失败暂停的启动器。
- 已修复 pywebview 不接受 8 位 hex 的问题：透明窗 `background_color` 使用 `#000000`，透明由 `transparent=True` 负责。

### 弹幕接入

- dycast 由主面板隐藏 iframe 承载。
- 弹幕通过 `/ingest/dycast` 进入后端。
- 当前设计不把弹幕做观众侧展示，主要传给 AI、TTS、动作和日志。

### AI

- `live_director/ai/providers/openai_compatible.py` 已承担真实在线 provider。
- 支持多模型 race、主模型延迟后补发备用模型、RPM 限流、persona、viewer history、`extra_action`、`music_request`。
- `decision_service.py` 先走规则，再走 AI provider。

### TTS

已形成 provider 体系：

- `windows_speech`
- `melo_local`
- `supertonic_local`
- `http_openai_compat`

`http_openai_compat.py` 是真正的 HTTP `/audio/speech` provider；`supertonic_local.py` 是独立本地 provider。

### VTube Studio

已有能力：

- WebSocket 连接和鉴权
- hotkey 查询和触发
- lipsync
- expression
- motion
- idle
- action profile 草稿生成

相关文件：

```text
live_director/integrations/vtube/lipsync.py
live_director/integrations/vtube/expression.py
live_director/integrations/vtube/motion.py
live_director/integrations/vtube/idle.py
```

### 点歌台

`live_director/services/jukebox.py` 已支持：

- 本地 `music/` 搜索
- 可选 NeteaseCloudMusicApi 搜索和播放
- 队列、限额、冷却
- 跳过、清空
- 播放/暂停/继续
- 逐条删除队列歌曲
- `/jukebox/state` 返回 `is_playing`、`is_paused`、`playback_state`

新增 API：

```text
POST /jukebox/start
POST /jukebox/pause
POST /jukebox/resume
POST /jukebox/toggle
POST /jukebox/remove
```

### 主面板

`app/index.html` + `app/static/main.js` + `app/static/styles.css` 是当前主面板。

已包含：

- dycast iframe 接入
- 设置面板
- TTS 测试
- 动作/预设/状态
- 点歌台
- 点歌后台管理：开始、暂停、跳过、清空、逐条删除、手动加歌
- 后台手动加歌使用 `user_id=manual`，不受观众点歌 cooldown / 单用户配额限制；观众弹幕点歌仍保留限流。

### 音乐透明窗

新增文件：

```text
app/music_overlay.html
app/static/music_overlay.css
app/static/music_overlay.js
```

功能：

- 透明独立 UI
- 只用透明文字滚动显示当前歌曲
- 空闲时隐藏，暂停时保留文字但降低透明度
- 不提供播放控制按钮
- 每 1.2 秒轮询 `/jukebox/state`

## 当前已知风险

- 完整 FastAPI `TestClient(app)` 在当前真实 settings 下会触发 TTS/VTS/pygame 等初始化，可能卡住；轻量验证优先用 compile/js check。
- `requirements.txt` 可能还没有完全覆盖 Melo/pygame/Netease 真实运行所需依赖，需要在干净环境试装一次。
- `app/index.html` 的 TTS provider 下拉可能还有旧 provider 名称残留，需要和后端实际 provider 名完全对齐。
- 文档已经改到当前主线，但旧日志和旧 UI 说明可能仍散落在历史文件里。

## 本轮验证

已通过：

```powershell
python -m compileall run_app.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
```

`cmd /c start.bat` 已验证不再因 `ValueError: #00000000 is not a valid hex triplet color` 退出；短时验证进入长期运行后由工具超时截断。

本轮还验证了：

```powershell
python -c "from live_director.services.jukebox import JukeboxService; j=JukeboxService(music_dir='music'); print(j.state()['playback_state']); print(j.start_playback()['ok']); print(j.remove(index=0)['reason'])"
```

### 全流程检查（2026-05-24）

已检查通过：

```text
GET  /health
GET  /state
GET  /settings
GET  /jukebox/state
POST /jukebox/start
POST /jukebox/pause
POST /jukebox/remove
GET  /drivers/status
GET  /vtube/state
GET  http://127.0.0.1:5173/
GET  http://127.0.0.1:5173/app/index.html
GET  http://127.0.0.1:5173/app/music_overlay.html
```

检查中修复：

- `localhost:5173` 在本机检查时可能卡住，已统一为 `127.0.0.1:5173`。
- VTube Studio 未启动时 `/vtube/state` 原来会打 500 traceback，已改为 502，并返回清晰 detail。
- 音乐透明窗空闲时原来还显示“等待点歌”，已改为空闲清空文字并隐藏。
- 浏览器实测主面板无 console error，点歌管理按钮存在；透明窗无按钮、背景透明、无 console error。

截图证据：

```text
.tmp/full-flow-main.png
.tmp/full-flow-music-overlay.png
```

未做完整 `TestClient(app)`，原因是它会加载当前真实环境下的 TTS/VTS/pygame 初始化，之前出现过卡住。

## 建议验证命令

```powershell
python -m compileall run_app.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
```

真实运行验证：

```powershell
python run_app.py
```

然后检查：

- 主面板是否打开
- 音乐透明窗是否独立置顶透明
- `/health` 是否返回 ok
- 点歌后 `/jukebox/state` 是否显示 current
- 音乐窗按钮是否能暂停/继续
