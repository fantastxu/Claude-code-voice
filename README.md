# ccvoice

在 Mac 上用中文和 Claude Code 语音交流。方案见 [claude-code-voice.md](claude-code-voice.md)。

当前进度：**里程碑 2**：按全局快捷键录音，用 mlx-whisper 在本地转写，把文字粘贴到当前焦点窗口（比如 Claude Code 所在的终端）。

## 运行

```bash
uv run python -m ccvoice                # 开始使用（默认按住右 Option 说话）
uv run python -m ccvoice --detect-key   # 查看某个键在配置里怎么写
uv run python -m ccvoice --file a.wav   # 不用麦克风，转写一个音频文件
```

## 设置

所有设置都在 [config.toml](config.toml) 里：

- `hotkey.key`：触发键，例如 `alt_r`、`f15`、`f16`、`ctrl+alt+space`。
- `hotkey.mode`：`hold` 是按住说话、松开结束；`toggle` 是按一下开始、再按一下结束。
- `output.mode`：`paste` 是粘贴到当前焦点窗口，`print` 是只打印。
- `output.auto_enter`：粘贴后是否自动按回车发送，默认关。
- `audio.silence_rms`：静音门限。每次识别都会打印实测音量，按需调整。
- `corrections`：识别后的纠错表。

## macOS 权限

以下权限都授给运行它的终端 App，比如 Terminal、iTerm2 或 Ghostty：

1. **麦克风**：第一次录音时系统会弹窗询问。
2. **输入监控**：用来监听全局快捷键。去 系统设置 → 隐私与安全性 → 输入监控，打开你的终端 App。
3. **辅助功能**（新版 macOS 叫 Device Control and Data Access）：用来模拟按 Cmd+V 粘贴，监听快捷键时 pynput 也会检查它，所以只开输入监控不够。去 系统设置 → 隐私与安全性 → 辅助功能，打开同一个终端 App。没有这个权限时，按键会被系统静默丢掉，看起来就是什么都没粘贴进去。

使用时让 ccvoice 在一个单独的终端窗口里运行，把焦点放在 Claude Code 的窗口上再说话。

改完权限后，要用 Cmd+Q 完全退出终端，再重新打开。
