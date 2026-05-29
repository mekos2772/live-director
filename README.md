# Live Director

本项目是一个本地直播场控工具：读取抖音弹幕源，交给 AI 判断和生成回复/动作/TTS，再驱动 VTube Studio、点歌台和本地控制面板。当前主入口已经从旧 Qt 面板切到 `pywebview + FastAPI + dycast Vite`。

## 当前入口

```powershell
python run_app.py
```

或双击：

```text
start.bat
```

启动后会拉起：

- FastAPI: `http://127.0.0.1:8787`
- dycast/Vite: `http://127.0.0.1:5173`
- 主控制面板: `http://127.0.0.1:5173/app/index.html`
- 独立音乐透明窗: `http://127.0.0.1:5173/app/music_overlay.html`

`run_app.py` 会打开两个 pywebview 窗口：一个主面板，一个置顶透明音乐悬浮窗。主面板里通过隐藏 iframe 接入 dycast，弹幕不需要单独展示给观众，只进入 AI/场控流程。

## 核心结构

```text
vendor/dycast
  -> app hidden iframe
  -> POST /ingest/dycast
  -> LiveDirectorController
  -> RuleEngine / AI provider / TTS / VTube Studio / Jukebox
  -> pywebview main UI + transparent music overlay
```

主要目录：

```text
app/                         主面板和音乐透明窗前端
live_director/api/           FastAPI 路由
live_director/services/      规则、点歌、动作仲裁、profile 等服务
live_director/ai/providers/  AI provider
live_director/integrations/  TTS / VTube Studio 集成
storage/                     settings 和运行数据
vendor/dycast/               弹幕源侧
music/                       本地音乐兜底目录
```

## 已接入能力

- dycast 弹幕接入：`/ingest/dycast`
- AI 在线 provider：OpenAI-compatible endpoint，支持多模型 race、RPM 限流、persona 和 viewer history
- TTS provider：`windows_speech`、`melo_local`、`supertonic_local`、`http_openai_compat`
- VTube Studio：hotkey、表情、lipsync、motion、idle
- 点歌台：本地 `music/` 搜索和可选 NeteaseCloudMusicApi
- 音乐透明窗：仅滚动显示当前歌曲透明文字，不放控制按钮
- 主面板点歌管理：开始、暂停、跳过、清空、逐条删除、手动加歌

## 常用 API

健康和状态：

```text
GET  /health
GET  /state
GET  /activity/recent
GET  /settings
POST /settings
```

弹幕/事件：

```text
POST /events
POST /ingest/dycast
WS   /ws/dycast
```

TTS 和输出：

```text
GET  /tts/voices
POST /tts/speak
POST /output
```

VTube Studio 和动作：

```text
GET  /vtube/state
GET  /vtube/hotkeys
POST /actions/trigger
GET  /drivers/status
```

点歌台：

```text
GET  /jukebox/state
POST /jukebox/enqueue
POST /jukebox/skip
POST /jukebox/start
POST /jukebox/pause
POST /jukebox/resume
POST /jukebox/toggle
POST /jukebox/remove
POST /jukebox/clear
```

## 音乐透明窗

文件：

```text
app/music_overlay.html
app/static/music_overlay.css
app/static/music_overlay.js
```

用途：

- 独立 UI，不依赖主面板是否展开
- 背景透明，适合 OBS/直播伴侣窗口采集后抠图
- 自动轮询 `/jukebox/state`
- 当前曲目以纯透明文字滚动显示
- 不包含任何播放控制；控制统一在后台主面板点歌台完成

## 轻量验证

```powershell
python -m compileall run_app.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
```

注意：完整 `TestClient(app)` 会触发真实 settings、TTS/VTS/pygame 等初始化，在当前机器上可能比较重。优先使用上面的轻量验证，再手动运行 `python run_app.py` 做真实联调。

## 注意事项

- `storage/settings.json` 可能包含真实 API key，不要贴到文档、日志或聊天里。
- 旧 `desktop-ui/` Qt 面板已不是当前主线，git 中处于删除态；当前面板是 `app/` + pywebview。
- `vendor/dycast/vite.config.ts` 负责把项目根目录下的 `app/**` 暴露到 `/app/**`，这是为了让 dycast iframe 和主面板同源。
- 本机检查发现 `localhost:5173` 可能卡住；当前代码和文档统一使用 `127.0.0.1:5173`。

## 致谢 / Third-Party

本项目的抖音弹幕采集侧基于开源项目
[dycast](https://github.com/skmcj/dycast) 改造而来。dycast 提供了抖音直播间连接、
protobuf 弹幕消息解析和转发能力；本项目在 `vendor/dycast` 中保留并本地修改它，
用于接入 Live Director 的 `POST /ingest/dycast` 事件入口。

当前本地修改主要包括：

- headless collector 页面，用于被主面板 iframe 静默承载；
- relay 适配，把 dycast 消息转发到 Live Director FastAPI；
- Vite 同源挂载，把 `app/**` 暴露到 `/app/**`；
- 新版/旧版隔离用的运行标记；
- 房间解析失败时的调试信息增强。

发布或同步到 `mekos2772/live-director` 时，请保留 `vendor/dycast` 的来源说明和
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
