# ccvoice

在 Mac 上用中文和 Claude Code 语音交流。方案见 [claude-code-voice.md](claude-code-voice.md)。

当前进度：**里程碑 1**：按全局快捷键录音，用 mlx-whisper 在本地转写，把文字打印到终端。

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
- `audio.silence_rms`：静音门限。每次识别都会打印实测音量，按需调整。
- `corrections`：识别后的纠错表。

## macOS 权限

以下权限都授给运行它的终端 App，比如 Terminal、iTerm2 或 Ghostty：

1. **麦克风**：第一次录音时系统会弹窗询问。
2. **输入监控**：用来监听全局快捷键。去 系统设置 → 隐私与安全性 → 输入监控，打开你的终端 App。
3. 如果启动时仍提示没有权限，再把同一个终端 App 加进 **辅助功能**。

改完权限后，要用 Cmd+Q 完全退出终端，再重新打开。
