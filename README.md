# Live Director

Live Director 是一个本地运行的 VTuber AI 互动助手。它把直播间弹幕、礼物和点赞接入本地事件流，由规则和 AI 生成回复建议、TTS 文案和 VTube Studio 动作，再交给主播面板、语音、模型动作和点歌台执行。

它不是自动刷公屏工具，也不是批量互动工具。默认设计是：AI 辅助判断和生成，主播保留最终表达权。

## 适合做什么

- 读取抖音直播间弹幕事件，交给本地后端统一处理。
- 根据弹幕、礼物、点歌等事件生成 AI 回复建议。
- 通过 TTS 朗读高优先级内容或 AI 输出。
- 触发 VTube Studio 表情、热键、动作和 idle motion。
- 管理直播间点歌队列，并提供透明滚动歌名窗口。
- 在本地面板里配置 AI、TTS、VTS、点歌和运行模式。

## 不做什么

- 不自动发送公屏弹幕。
- 不伪造登录态。
- 不做批量账号互动。
- 不做自动进场欢迎轰炸。

## 当前主线

当前新版主线是：

```text
pywebview desktop shell
  -> FastAPI local API
  -> dycast/Vite danmaku collector
  -> local dashboard
  -> transparent music overlay
```

旧 Qt 面板不是当前主线。当前面板在 `app/`，后端在 `live_director/`，弹幕采集侧在 `vendor/dycast/`。

## 启动

```powershell
cd C:\Users\14408\Desktop\123转存\new_version
python run_app.py
```

也可以双击：

```text
start.bat
```

启动后会拉起：

```text
FastAPI:       http://127.0.0.1:8787
dycast/Vite:   http://127.0.0.1:5173
主面板:        http://127.0.0.1:5173/app/index.html
音乐透明窗:    http://127.0.0.1:5173/app/music_overlay.html
```

`run_app.py` 会打开两个 pywebview 窗口：主控制面板和置顶透明音乐悬浮窗。

## 主要能力

### 弹幕接入

dycast 运行在 Vite 页面中，主面板通过隐藏 iframe 启动它：

```text
vendor/dycast
  -> POST /ingest/dycast
  -> LiveDirectorController
```

弹幕不会单独展示给观众，而是进入 AI、TTS、动作和日志流程。

### AI 回复建议

后端先走规则，再走 AI provider：

```text
RuleEngine
  -> OpenAI-compatible provider
  -> OutputDecision
```

支持：

- OpenAI-compatible endpoint
- 多模型 race
- RPM 限流
- persona
- viewer history
- `extra_action`
- `music_request`

### TTS

当前 provider：

```text
windows_speech
melo_local
supertonic_local
http_openai_compat
```

TTS provider 已改为懒加载，避免启动 API 时就加载重模型。

### VTube Studio

支持：

- hotkey 查询和触发
- expression
- motion
- lipsync
- idle breath / idle motion
- AI 输出 `extra_action` 后触发预设动作

### 点歌台

支持：

- 本地 `music/` 搜索
- 可选 NeteaseCloudMusicApi
- 队列管理
- 开始、暂停、继续、跳过、清空
- 单曲删除
- 手动加歌绕过观众 cooldown
- 透明音乐窗滚动显示当前歌曲

## 目录结构

```text
app/                         主面板和音乐透明窗前端
live_director/api/           FastAPI 路由
live_director/services/      规则、TTS、点歌、动作、profile 等服务
live_director/ai/providers/  AI provider
live_director/integrations/  VTube Studio / TTS / dycast 集成
storage/                     本地 settings 和运行数据
vendor/dycast/               抖音弹幕采集侧，本地改造自 dycast
music/                       本地音乐兜底目录
scripts/                     辅助脚本
```

## 常用 API

状态和配置：

```text
GET  /health
GET  /state
GET  /config/runtime
GET  /activity/recent
GET  /settings
POST /settings
```

事件：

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

VTube Studio：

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

## 验证

轻量检查：

```powershell
python -m compileall run_app.py run_smoke.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
```

dycast 类型检查：

```powershell
cd vendor\dycast
npm run type-check
```

smoke：

```powershell
python run_smoke.py
```

完整联调建议手动运行：

```powershell
python run_app.py
```

然后确认：

- 主面板能打开。
- dycast 能连接直播间。
- `/state` 中 `dycast_events_total` 增加。
- TTS 测试可用。
- VTube Studio API 可连接。
- 点歌台开始、暂停、删除可用。
- 音乐透明窗只显示透明滚动文字。

## 注意事项

- `storage/settings.json` 可能包含真实 API key，不要提交、截图或粘贴到公开位置。
- `storage/vts_token.json` 是 VTube Studio 授权 token，不要公开。
- 本机测试发现 `localhost:5173` 可能卡住，当前统一使用 `127.0.0.1:5173`。
- `vendor/dycast` 是第三方项目的本地改造版本，不要删除来源说明。

## 致谢 / Third-Party

抖音弹幕采集侧基于开源项目 [dycast](https://github.com/skmcj/dycast) 改造而来。dycast 提供抖音直播间连接、protobuf 弹幕消息解析和消息转发能力；Live Director 在 `vendor/dycast` 中保留并本地改造它，用于接入 `POST /ingest/dycast`。

本地修改包括：

- headless collector 页面，用于被主面板 iframe 静默承载；
- relay 适配，把 dycast 消息转发到 Live Director FastAPI；
- Vite 同源挂载，把 `app/**` 暴露到 `/app/**`；
- 新版/旧版隔离用的运行标记；
- 房间解析失败时的调试信息增强。

更多第三方说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
