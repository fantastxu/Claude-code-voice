# ccvoice

在 Mac 上用中文和 Claude Code 语音交流。方案见 [claude-code-voice.md](claude-code-voice.md)。

当前进度：**里程碑 3**：
- **说**：按全局快捷键录音，在本地转写（苹果芯片用 mlx-whisper，其它机器可用 faster-whisper），把文字粘贴到当前焦点窗口（比如 Claude Code 所在的终端）。
- **听**：在 Claude Code 会话里用 `/speak on` 启动后台程序并开启朗读后，每次回复完通过 Stop hook 把回复清洗后用 edge-tts 流式读出来；按快捷键说话或发送新消息时停止朗读。

## 运行

```bash
uv run python -m ccvoice                # 开始使用（默认按住右 Option 说话）
uv run python -m ccvoice --detect-key   # 查看某个键在配置里怎么写
uv run python -m ccvoice --file a.wav   # 不用麦克风，转写一个音频文件
uv run python -m ccvoice --say "你好"    # 试听朗读的音色和语速
```

### 在 Claude Code 里用（推荐）

先装一次：

```bash
uv run python -m ccvoice --install-hooks    # 加入 Stop / UserPromptSubmit / SessionStart / SessionEnd hook 和 /speak、/speak-quit 命令
uv run python -m ccvoice --uninstall-hooks  # 全部移除，其它 hook 不受影响
```

平时什么都不运行。在任意一个 Claude Code 会话里：

- `/speak on`：后台没在运行就先启动 ccvoice（不占终端窗口，快捷键说话立即可用），并开启**本会话**的朗读。代码或 config.toml 改过的话，会自动重启后台程序让改动生效
- `/speak off`：关闭本会话的朗读，快捷键说话仍可用
- `/speak restart`：重启后台程序，并开启本会话的朗读
- `/speak`：切换本会话的朗读
- `/speak-quit`：关掉后台的 ccvoice。各会话的朗读开关保留，下次任何一个会话 `/speak on` 启动后，原来开着朗读的会话照旧朗读

后台程序的日志在 `~/.cache/ccvoice/ccvoice.log`。它从 Claude Code 里启动，沿用运行 Claude Code 的终端 App 的麦克风、输入监控、辅助功能权限。朗读开关按会话记录：`/clear` 之后会自动沿用；会话退出时开关自动删掉；异常退出留下的开关 7 天没用过会被清掉。

上面的 `uv run python -m ccvoice` 是前台运行方式，用于调试；不要和后台的同时运行，否则一次说话会粘贴两遍。

- 朗读由后台的 ccvoice 负责：hook 脚本（ccvoice/hook.py）只把消息转给它，然后立刻退出。ccvoice 没在运行、或本会话没开启朗读时，hook 什么都不做。
- 装完后，已经打开的 Claude Code 会话要重启才会生效。
- 只读自然语言部分：代码块、表格、链接不读，路径只读文件名；太长时只读前 `tts.max_chars` 个字。
- edge-tts 是微软的在线服务（非官方接口），回复文字会发到微软服务器合成语音。

## 设置

所有设置都在 [config.toml](config.toml) 里：

- `hotkey.key`：触发键，例如 `alt_r`、`f15`、`f16`、`ctrl+alt+space`。
- `hotkey.mode`：`hold` 是按住说话、松开结束；`toggle` 是按一下开始、再按一下结束。
- `output.mode`：`paste` 是粘贴到当前焦点窗口，`print` 是只打印。
- `output.auto_enter`：粘贴后是否自动按回车发送，默认关。
- `stt.engine`：转写引擎。`auto`（默认）在苹果芯片的 Mac 上用 mlx-whisper，其它机器用 faster-whisper；也可以直接写 `mlx` 或 `faster-whisper`。用 faster-whisper 前先运行一次 `uv sync --extra faster`。
- `stt.model`：转写模型，留空用引擎的默认模型。
- `audio.silence_rms`：静音门限。每次识别都会打印实测音量，按需调整。
- `corrections`：识别后的纠错表。
- `tts.enabled` / `voice` / `rate` / `pitch` / `max_chars`：朗读开关、音色、语速、音调、最长朗读字数。
- `feedback.start_sound` / `stop_sound` / `sound_volume`：开始、结束录音的提示音（系统提示音的名字，留空不放）和音量。
- `feedback.menubar`：菜单栏图标。空闲时是普通的话筒，录音中变红，识别中变橙；点开可以退出 ccvoice。

## macOS 权限

以下权限都授给运行它的终端 App，比如 Terminal、iTerm2 或 Ghostty：

1. **麦克风**：第一次录音时系统会弹窗询问。
2. **输入监控**：用来监听全局快捷键。去 系统设置 → 隐私与安全性 → 输入监控，打开你的终端 App。
3. **辅助功能**（新版 macOS 叫 Device Control and Data Access）：用来模拟按 Cmd+V 粘贴，监听快捷键时 pynput 也会检查它，所以只开输入监控不够。去 系统设置 → 隐私与安全性 → 辅助功能，打开同一个终端 App。没有这个权限时，按键会被系统静默丢掉，看起来就是什么都没粘贴进去。

使用时让 ccvoice 在一个单独的终端窗口里运行，把焦点放在 Claude Code 的窗口上再说话。

改完权限后，要用 Cmd+Q 完全退出终端，再重新打开。
