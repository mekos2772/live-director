# NEXT_STEPS

## 2026-05-27 Next

P0:
- Run one real `python run_app.py` pass with VTube Studio open and one pass with VTube Studio closed.

P1:
- Do a clean virtualenv install test and document exact optional dependencies for `melo_local`, `supertonic_local`, and `pygame`.
- Add a small regression test for `silent` mode + music request suppression.
- Add a small import-time smoke test so `import live_director.api.app` stays lightweight.

更新时间：2026-05-24

## P0：马上该做

1. 运行轻量验证：

```powershell
python -m compileall run_app.py live_director
node --check app\static\main.js
node --check app\static\music_overlay.js
```

2. 真实试运行：

```powershell
python run_app.py
```

重点看：

- FastAPI 是否启动到 `127.0.0.1:8787`
- dycast Vite 是否启动到 `127.0.0.1:5173`
- 主面板是否能打开
- 音乐透明窗是否独立打开、透明、置顶
- 手动点歌后滚动标题是否更新
- 音乐窗是否只有透明滚动文字、没有控制按钮
- 主面板点歌台开始/暂停/删除/增加是否生效

## P1：功能补齐

### 1. TTS provider UI 对齐

检查 `app/index.html` 里的 provider 下拉项，确保和后端一致：

```text
windows_speech
melo_local
supertonic_local
http_openai_compat
```

不要再使用旧名或模糊名。

### 2. 依赖补全

在干净环境试跑一次，补齐 `requirements.txt`：

- pygame：点歌台播放
- MeloTTS 相关依赖
- Supertonic 相关依赖
- NeteaseCloudMusicApi 只作为外部服务，不一定放进 Python requirements

### 3. 点歌台状态增强

可以继续加：

- 当前歌曲播放进度
- 当前歌曲时长
- 队列下一首预览
- 点歌失败原因在 UI 显示
- 透明窗尺寸和位置记忆
- 删除当前正在播放歌曲的单独按钮；现在“跳过”承担这个用途

### 4. API 输出闭环

继续验证 `/output`：

```text
AI decision
  -> tts_text
  -> action_name
  -> VTS motion/expression
  -> TTS provider
  -> runtime_state
```

重点确认 TTS 和动作在 `dispatch_mode` 下的顺序是否符合预期。

## P2：工程化

### 1. 启动器整理

现在有多个历史入口：

```text
run_api.py
run_app.py
run_stack.py
run_test_ui.py
run_live_test.py
run_collector.py
run_dycast_dev.py
```

建议最后收口为：

```text
start.bat
run_app.py
run_api.py
```

其他测试入口放到 `scripts/` 或文档中注明用途。

### 2. 路由级轻量测试

避免直接 `TestClient(app)` 触发真实重初始化。可以拆 controller 或设置测试 settings，再覆盖以下最小路由：

```text
GET  /health
GET  /jukebox/state
POST /jukebox/start
POST /jukebox/pause
POST /jukebox/remove
POST /tts/voices
```

### 3. 设置脱敏

`storage/settings.json` 可能包含真实 key。后续如果做导出、日志、debug 面板，必须脱敏：

```text
api_key -> sk-***last4
```

### 4. 文档继续清旧

如果还有旧 Qt 说明，只保留历史备注，不要作为当前运行方式。

## 可延后

- OBS 专用页面：目前直播伴侣本身已有画面能力，且音乐透明窗已经可被窗口采集。
- 自动刷公屏：不要做。
- 批量互动、伪登录态、自动欢迎轰炸：不要做。
- 复杂前端框架重构：当前 pywebview + 静态 app 足够轻。
