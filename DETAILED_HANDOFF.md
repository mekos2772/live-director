# Live Director 新版详细交接文档

更新时间：2026-05-27

本文只描述 `new_version/`。`old_version/` 是历史 Qt/worker 版本，除非用户明确要求维护旧版，否则不要改。

## 1. 当前版本划分

仓库已经被隔离成两个目录：

```text
C:\Users\14408\Desktop\123转存
  new_version\   当前新版主线
  old_version\   历史旧版残留
```

新版主线：

```text
new_version/start.bat
new_version/run_app.py
new_version/run_api.py
new_version/live_director/
new_version/app/
new_version/vendor/dycast/
```

旧版主线：

```text
old_version/desktop-ui/
old_version/collector/
old_version/workers/
old_version/director/
```

重要：后续不要把根目录、`new_version/`、`old_version/` 混着改。用户已经明确“这是两个不同的版本”。

## 2. 新版启动链路

新版入口是：

```powershell
cd C:\Users\14408\Desktop\123转存\new_version
python run_app.py
```

`run_app.py` 会启动：

```text
127.0.0.1:8787  FastAPI
127.0.0.1:5173  dycast Vite
```

然后打开两个 pywebview 窗口：

```text
http://127.0.0.1:5173/app/index.html
http://127.0.0.1:5173/app/music_overlay.html
```

主面板：

```text
new_version/app/index.html
new_version/app/static/main.js
new_version/app/static/styles.css
```

音乐透明窗：

```text
new_version/app/music_overlay.html
new_version/app/static/music_overlay.js
new_version/app/static/music_overlay.css
```

后端：

```text
new_version/live_director/api/app.py
new_version/live_director/control.py
```

dycast 弹幕采集：

```text
new_version/vendor/dycast/index.html
new_version/vendor/dycast/src/headless.ts
new_version/vendor/dycast/src/core/dycast.ts
new_version/vendor/dycast/src/core/request.ts
new_version/vendor/dycast/src/core/util.ts
```

dycast 来源：

```text
upstream: https://github.com/skmcj/dycast
local:    new_version/vendor/dycast
notice:   new_version/THIRD_PARTY_NOTICES.md
```

如果把项目发布到 `https://github.com/mekos2772/live-director`，必须保留 dycast
引用和致谢。

## 3. 当前已完成能力

### 3.1 后端 API

FastAPI 入口：

```text
new_version/live_director/api/app.py
```

主要接口：

```text
GET  /health
GET  /state
GET  /config/runtime
GET  /settings
POST /settings
GET  /activity/recent

POST /events
POST /ingest/dycast
WS   /ws/dycast

GET  /vtube/state
GET  /vtube/hotkeys
POST /actions/trigger

GET  /jukebox/state
POST /jukebox/enqueue
POST /jukebox/start
POST /jukebox/pause
POST /jukebox/resume
POST /jukebox/toggle
POST /jukebox/remove
POST /jukebox/clear

GET  /tts/voices
POST /tts/speak
POST /output
POST /control/mode
```

### 3.2 AI / 决策

核心：

```text
new_version/live_director/services/decision_service.py
new_version/live_director/services/rule_engine.py
new_version/live_director/ai/providers/openai_compatible.py
```

流程：

```text
LiveEvent
  -> RuleEngine.try_decide()
  -> AI provider generate_decision()
  -> action_policy refine_action()
  -> OutputDecision
  -> dispatch_output()
```

礼物走规则感谢，普通评论会走 AI provider。点歌由规则识别 `music_request`。

### 3.3 TTS

TTS service：

```text
new_version/live_director/services/tts_service.py
```

Provider：

```text
windows_speech
melo_local
supertonic_local
http_openai_compat
```

这轮已改：

- `TTSService` 已改为懒加载 provider。
- `melo_local` 不再 import 阶段加载 MeloTTS。
- `melo_local` 只有真正调用 `melo_provider` 时才导入 `melo.api.TTS`。
- FastAPI startup 里的 Melo 预热已经移除，因为它会卡住 uvicorn startup。

相关文件：

```text
new_version/live_director/services/tts_service.py
new_version/live_director/integrations/tts/melo_local.py
new_version/live_director/api/app.py
```

### 3.4 VTube Studio

VTS 相关：

```text
new_version/live_director/integrations/vtube/client.py
new_version/live_director/integrations/vtube/lipsync.py
new_version/live_director/integrations/vtube/expression.py
new_version/live_director/integrations/vtube/motion.py
new_version/live_director/integrations/vtube/idle.py
```

能力：

```text
hotkey 查询
hotkey 触发
expression
motion
lipsync
idle breath
extra_action
```

注意：idle motion 不再阻塞 API import。FastAPI startup 只把 `_ensure_idle_breath` 放到后台线程尝试。

### 3.5 点歌台

文件：

```text
new_version/live_director/services/jukebox.py
```

能力：

```text
本地 music/ 搜索
可选 NeteaseCloudMusicApi
队列
冷却
单用户配额
手动加歌绕过 cooldown
开始
暂停
继续
跳过
删除队列项
清空
音乐透明窗显示当前歌曲
```

重要修复：

- `user_id="manual"` 的后台手动加歌不受观众 cooldown 限制。
- 播放器不再随 `LiveDirectorController.__init__()` 自动启动。
- 必须调用 `/jukebox/start` 或面板“开始”才启动播放器。

### 3.6 silent 模式

重要修复：

`silent` 运行模式现在会阻止点歌副作用。

验证过：

```text
POST /control/mode {"mode":"silent"}
POST /events {"event_type":"comment","content":"点歌 不存在","auto_execute":false}

结果：
jukebox.reason = mode=silent
jukebox.suppressed = true
decision.tags contains jukebox:suppressed:silent
```

相关文件：

```text
new_version/live_director/control.py
```

### 3.7 API key 清空语义

设置页现在有明确的 clear checkbox：

```text
clear_ai_api_key
clear_tts_api_key
```

语义：

```text
API key 输入框留空 + 不勾 clear -> 保留旧 key
勾选 clear -> 清空已保存 key
```

相关文件：

```text
new_version/app/index.html
new_version/app/static/main.js
new_version/app/static/styles.css
new_version/live_director/api/settings.py
new_version/live_director/control.py
```

## 4. 启动器隔离

`run_app.py` 已经防止新旧版本混跑。

FastAPI 识别接口：

```text
GET /config/runtime
```

返回：

```json
{
  "version_flavor": "new_version",
  "project_root": "C:\\Users\\14408\\Desktop\\123转存\\new_version"
}
```

Vite 识别接口：

```text
GET /__live_director_vite
```

返回：

```json
{
  "versionFlavor": "new_version",
  "projectRoot": "C:\\Users\\14408\\Desktop\\123转存\\new_version"
}
```

`run_app.py` 行为：

```text
8787 已占用:
  如果是当前 new_version FastAPI -> 复用
  否则报错，提示停止旧进程

5173 已占用:
  如果是当前 new_version dycast Vite -> 复用
  否则报错，提示停止旧进程
```

同时它现在会 fail fast：

```text
FastAPI 没 ready -> 清理进程并报错
Vite 没 ready -> 清理进程并报错
```

相关文件：

```text
new_version/run_app.py
new_version/live_director/control.py
new_version/vendor/dycast/vite.config.ts
```

## 5. 已跑过的验证

基础验证：

```powershell
cd C:\Users\14408\Desktop\123转存\new_version
python -m compileall run_app.py run_smoke.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
npm run type-check
python run_smoke.py
git diff --check -- new_version
```

真实 API/Vite HTTP 联测：

```text
FastAPI 启动 -> /health OK
dycast Vite 启动 -> /__live_director_vite OK
/app/index.html -> 200
/app/music_overlay.html -> 200
/jukebox/state -> OK
/jukebox/start -> OK
/jukebox/pause -> nothing_playing
/jukebox/remove -> queue_empty
/control/mode silent -> OK
/ingest/dycast gift -> normalized gift
/events 点歌 + silent -> mode=silent suppressed=true
```

没有完成的验证：

```text
pywebview GUI 真实弹窗交互未自动化验证
浏览器 console 自动化不稳定，Playwright/Edge headless 在当前环境里多次断开或无输出
```

## 6. 当前最大问题：弹幕获取

用户给的房间号：

```text
678115442764
```

目标 dycast URL：

```text
http://127.0.0.1:5173/?room=678115442764&relay=http%3A%2F%2F127.0.0.1%3A8787%2Fingest%2Fdycast
```

后端入口：

```text
POST http://127.0.0.1:8787/ingest/dycast
```

测试结论：

```text
FastAPI 可以启动
Vite 可以启动
提升联网权限后，Vite /dylive/678115442764 可以访问抖音页面，HTTP 200
但页面里解析不到有效 roomId / uniqueId
后端 dycast_events_total = 0
后端 events_total = 0
没有 live_comment / gift / like 进入 /ingest/dycast
```

直接访问：

```text
https://live.douyin.com/678115442764
```

页面可返回 HTTP 200，但关键字段异常：

```text
roomStore.roomInfo = {}
roomId = $undefined 或提取不到数字
nickname = $undefined
```

这意味着 dycast 当前没有拿到真实直播房间连接信息。

可能原因：

```text
1. 678115442764 不是抖音直播 URL 后面的 web_rid
2. 房间当前没有开播
3. 页面需要登录态/cookie 才返回 roomInfo
4. 抖音新版页面结构变化，旧解析规则不够
5. 当前环境下浏览器 headless/自动化不能完整执行抖音前端脚本
```

这不是后端 `/ingest/dycast` 的问题。手动模拟 dycast gift 消息时，后端能正常标准化并记录。

## 7. 针对弹幕获取已做的小修复

文件：

```text
new_version/vendor/dycast/src/core/util.ts
new_version/vendor/dycast/src/core/request.ts
new_version/vendor/dycast/src/headless.ts
```

修复点：

1. `parseLiveHtml()` 现在如果没有 `roomId` 或 `uniqueId`，返回 `null`，不再把空字段当成功。

```ts
if (!roomId || !uniqueId) return null;
```

2. `getLiveInfo()` 失败时会带上更明确的错误：

```text
Get Live Info Error: room <id> did not expose roomId/uniqueId
```

3. headless 收到 dycast error 时会把错误写进 `status.message`，方便主面板显示。

## 8. 下一步建议：优先修弹幕源

建议按这个顺序做，不要一上来改 AI/TTS：

### 8.1 先拿一个确认开播的直播间链接

让用户提供完整链接，例如：

```text
https://live.douyin.com/xxxxxx
```

不要只给疑似 roomId。dycast 的 `DyCast(roomNum)` 参数更像直播间 URL 后面的 `web_rid`，不是一定等于内部 room_id。

### 8.2 在真实浏览器登录态里测试

当前自动化 headless 不稳定。更现实的测试方式：

```powershell
cd C:\Users\14408\Desktop\123转存\new_version
python run_app.py
```

然后在主面板输入直播间号，点“连接”。

观察：

```text
主面板 dycast 状态
dycast msgs 数
FastAPI /state counters.dycast_events_total
FastAPI /activity/recent
```

### 8.3 如果仍然解析不到 roomId

重点改：

```text
new_version/vendor/dycast/src/core/util.ts
new_version/vendor/dycast/src/core/request.ts
```

需要补强 `parseLiveHtml()`，从新版抖音 HTML 中更多位置提取：

```text
roomId
uniqueId / user_unique_id
room status
anchor nickname
title
```

当前旧逻辑主要依赖：

```text
self.__pace_f
state.roomStore.roomInfo.roomId
state.userStore.odin.user_unique_id
```

但测试页面里 `roomStore.roomInfo` 为空，所以要找其他脚本数据源。

可搜索字段：

```text
roomId
room_id
web_rid
roomStore
user_unique_id
odin
live_room
```

### 8.4 如果页面必须登录态

需要让 dycast Vite 代理/浏览器拿到抖音 cookie。当前本地 Vite 代理是：

```text
new_version/vendor/dycast/vite.config.ts
```

代理路径：

```text
/dylive -> https://live.douyin.com
/socket -> wss://webcast100-ws-web-lq.douyin.com
```

如果需要 cookie，可能要用真实浏览器打开 Vite 页面，让 cookie 由浏览器环境持有，而不是纯 `Invoke-WebRequest`。

## 9. 常用排查命令

启动 API：

```powershell
cd C:\Users\14408\Desktop\123转存\new_version
python run_api.py
```

启动 Vite：

```powershell
cd C:\Users\14408\Desktop\123转存\new_version\vendor\dycast
npm run dev
```

检查服务：

```powershell
Invoke-WebRequest http://127.0.0.1:8787/health -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:8787/config/runtime -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:5173/__live_director_vite -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:5173/app/index.html -UseBasicParsing
```

检查 dycast 页面：

```text
http://127.0.0.1:5173/?room=678115442764&relay=http%3A%2F%2F127.0.0.1%3A8787%2Fingest%2Fdycast
```

检查后端状态：

```powershell
Invoke-RestMethod http://127.0.0.1:8787/state
Invoke-RestMethod "http://127.0.0.1:8787/activity/recent?limit=10"
```

手动模拟 dycast 礼物：

```powershell
Invoke-RestMethod -Method Post `
  http://127.0.0.1:8787/ingest/dycast `
  -ContentType "application/json" `
  -Body '{"payload":{"method":"WebcastGiftMessage","id":"test-gift-1","user":{"id":"u1","name":"smoke"},"gift":{"name":"heart","count":1}}}'
```

手动模拟弹幕：

```powershell
Invoke-RestMethod -Method Post `
  http://127.0.0.1:8787/ingest/dycast `
  -ContentType "application/json" `
  -Body '{"payload":{"method":"WebcastChatMessage","id":"test-chat-1","user":{"id":"u1","name":"smoke"},"content":"你好"}}'
```

## 10. 重要注意事项

1. 不要把真实 API key 写进回复、日志、文档。

```text
new_version/storage/settings.json
```

可能包含真实 key。

2. 不要直接删用户改动。

当前仓库是脏工作区，很多文件是之前 AI 和用户逐步改出来的。

3. 不要再围绕旧 Qt 主线开发新版功能。

旧 Qt 在：

```text
old_version/desktop-ui/
```

新版前端是：

```text
new_version/app/
```

4. 弹幕源问题优先级高于 AI/TTS 微调。

现在后端、AI、TTS、VTS、点歌都已经有骨架。真正影响闭环的是 dycast 从抖音拿不到 roomId/uniqueId。

## 11. 当前剩余风险

```text
1. dycast 对抖音新版页面结构不稳，房间解析失败
2. 当前自动化浏览器环境不稳定，Playwright/Edge headless 多次断开或无输出
3. MeloTTS 仍然是重依赖，首次使用可能下载/初始化很慢
4. Supertonic/Melo 的干净环境安装还没完整验证
5. pywebview 窗口没有做自动化 GUI 测试
```

## 12. 推荐下一位 AI 的第一步

不要先大改架构。第一步只做这个：

```text
拿一个确认正在直播的完整抖音直播链接
  -> 用 new_version/vendor/dycast 解析页面
  -> 确认能拿到 roomId + uniqueId
  -> 再连 websocket
  -> 再看 /ingest/dycast 是否有消息
```

如果拿不到 `roomId + uniqueId`，就继续补 `parseLiveHtml()`。

如果能拿到但 websocket 没消息，再查：

```text
getImInfo()
getSignature()
/socket proxy
cookie / msToken / a_bogus
```
