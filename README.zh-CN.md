# ccvoice

```
     .---.
    |:::::|      ___    ___  __   __   ___   (_)   ___    ___
    |:::::|     / __|  / __| \ \ / /  / _ \  | |  / __|  / _ \
  | |:::::| |  | (__  | (__   \ V /  | (_) | | | | (__  |  __/
  |  '---'  |   \___|  \___|   \_/    \___/  |_|  \___|  \___|
   '-._ _.-'
       |         talk to Claude Code, and hear it talk back
     __|__
```

[English](README.md) | 简体中文

**用语音和 Claude Code 对话：按住快捷键说话，本地转写；Claude 回复完自动朗读。支持中文、日文、西班牙文和英文，都能夹着英文术语说。**

![ccvoice 演示：输入 /speak on，按住右 Option 说出问题，转写的文字粘贴进 Claude Code，回复被读出来](docs/demo.gif)

## 它能做什么

ccvoice 是一个运行在 macOS 上的语音小工具，给 [Claude Code](https://claude.com/claude-code) 加上“说”和“听”：

- **说（语音输入）**：在任何地方按住快捷键（默认右 Option）说话，松开后在本机用 Whisper 模型转写成文字，自动粘贴到当前焦点窗口。它不只给 Claude Code 用：终端、浏览器、聊天软件里都能用，相当于一个本地的语音输入法。
- **听（朗读回复）**：在 Claude Code 会话里输入 `/speak on`，之后 Claude 每次回复完，ccvoice 会把回复整理成适合听的文字，用所选语言的自然语音读出来。你一开口说话或者发出新消息，朗读马上停止。

适合想少打字、边看代码边听 Claude 回复，或者说话比打字更快的人。

## 特色

- **母语夹英文，照常说**：Whisper 支持的语言都能用（`zh`、`en`、`ja`、`es`、`fr`、`de`、`ko`……）。识别固定成所选语言，再加一段提示词，告诉模型会夹英文术语（commit、deploy、function……），跟开发者平时说话的方式一样。中文、日文、西班牙文是专门调过的；其他语言第一次用时，ccvoice 会请你的 Claude Code 把程序提示翻译一次，并自动挑一个母语音色，之后一直用缓存。中文测得最充分，其他语言目前只用合成语音测过。
- **识别结果会整理干净**：按纠错表改掉常见错写，过滤 Whisper 在静音和噪声上常编出来的话（比如“请不吝点赞”“谢谢观看”），中文和日文旁边的标点改成全角，句尾自动补句号。
- **混读自然**：朗读用微软 edge-tts 的神经网络音色，中文音色读夹在中文里的英文单词也很清楚。我们拿它和本地的 Kokoro 模型做过对比，中英混读上 edge-tts 明显更好。
- **转写完全在本地**：苹果芯片上用 mlx-whisper，一句话大约 0.6 秒。录音不会离开你的电脑，也不需要任何 API key。
- **朗读前先整理内容**：不读代码块、表格、链接和 Markdown 符号，路径只读文件名（`ccvoice/stt.py:20` 只读“stt.py”），太长就只读开头，然后提示“后面的内容请看屏幕”。
- **边合成边播放，随时打断**：按句子切开，第一句合成好就开始播，后面的边播边合成。按快捷键说话、按 Esc 或者发出新消息，朗读立刻停。
- **按会话开关**：`/speak on` 和 `/speak off` 只影响当前会话。开了多个 Claude Code 窗口也只有一个后台程序，不会几个窗口同时念。`/clear` 之后自动沿用原来的开关。
- **随时知道它在干什么**：开始和结束录音各有一声提示音。菜单栏的话筒图标在录音时变红、识别时变橙、空闲时恢复原色。
- **免费**：不需要注册，也不需要 API key，没有调用费用。

## 运行要求

- **macOS**，转写推荐用苹果芯片（M 系列）的 Mac。
  - Intel Mac：可以把转写引擎换成 faster-whisper（见[设置](#设置)），速度会慢一些。
  - 暂不支持 Windows 和 Linux：粘贴、后台通信等功能目前只有 macOS 的实现。
- [uv](https://docs.astral.sh/uv/)：用来管理 Python 环境，会自动安装 Python 3.11，不用自己装。
- [ffmpeg](https://ffmpeg.org/)：朗读时用来解码音频。
- [Claude Code](https://claude.com/claude-code)：只用语音输入的话可以不装。
- 网络：朗读需要联网。转写离线也能用，但第一次运行要从 Hugging Face 下载约 1.6 GB 的模型。

## 安装

有三种安装方式。不管用哪种，装完都要自己手动[授予 macOS 权限](#授予-macos-权限)：macOS 不允许任何脚本或 AI 替你打开这些开关。

### 方式一：让 Claude Code 帮你装

把下面这段话贴进 Claude Code：

```
把 https://github.com/fantastxu/Claude-code-voice 克隆到我指定的目录，然后运行里面的 install.sh。再在项目目录新建 config.local.toml，写上 language = "zh"。装完告诉我还要手动授予哪些 macOS 权限。
```

### 方式二：安装脚本

需要先装好 [Homebrew](https://brew.sh)。

```bash
git clone https://github.com/fantastxu/Claude-code-voice.git
cd Claude-code-voice
./install.sh
```

脚本会：缺 uv 或 ffmpeg 就用 Homebrew 装上；安装 Python 依赖（Intel Mac 会自动加装 faster-whisper）；把 hook 装进 Claude Code；最后列出还要手动完成的几步。

### 方式三：逐步手动安装

```bash
# 1. 安装依赖工具（已经装过可以跳过）
brew install uv ffmpeg

# 2. 下载项目，放在哪个目录都可以
git clone https://github.com/fantastxu/Claude-code-voice.git
cd Claude-code-voice

# 3. 安装 Python 依赖
uv sync

# 4. 把朗读用的 hook 和 /speak 命令装进 Claude Code
uv run python -m ccvoice --install-hooks
```

第 4 步会修改 `~/.claude/settings.json`，改之前会把原文件备份成 `settings.json.bak`，你原有的其它 hook 不受影响。它还会在 `~/.claude/skills/` 下添加 `/speak` 和 `/speak-quit` 两个命令。

> 装好的 hook 记录的是项目当前所在的路径。以后如果移动了项目文件夹，在新位置重新运行一次第 4 步就行。

## 授予 macOS 权限

下面三项权限都要授给**运行 Claude Code 的终端 App**（比如 Terminal、iTerm2、Ghostty）：

1. **麦克风**：第一次录音时系统会弹窗询问，点“允许”就行。
2. **输入监控**：用来监听全局快捷键。打开 系统设置 → 隐私与安全性 → 输入监控，打开你的终端 App。
3. **辅助功能**（新版 macOS 里叫 Device Control and Data Access）：用来模拟按 Cmd+V 粘贴。监听快捷键时也会检查这项权限，所以只开输入监控不够。打开 系统设置 → 隐私与安全性 → 辅助功能，打开同一个终端 App。

改完权限后，要用 **Cmd+Q 完全退出终端**再重新打开，权限才会生效。没有辅助功能权限时，按键会被系统悄悄丢掉，看起来就是“什么都没粘贴进去”。

## 快速开始

1. 选择语言。默认是英文；要用中文，在项目目录里新建 `config.local.toml`，写上：
   ```toml
   language = "zh"   # Whisper 支持的语言代码都可以：zh、en、ja、es、fr、de、ko……
   ```
2. 重新打开 Claude Code，在会话里输入：
   ```
   /speak on
   ```
   第一次会在后台启动 ccvoice，并下载和预热模型，可能要等一会儿。
3. 把焦点放在 Claude Code 的输入框，**按住右 Option 说话，说完松开**。识别出的文字会粘贴进输入框。确认无误后按回车发送。
4. Claude 回复完，你会听到朗读。想打断的话，按 Esc，或者按住快捷键直接开始说下一句就行。

## Claude Code 里的命令

| 命令 | 作用 |
|---|---|
| `/speak on` | 开启本会话的朗读。后台程序没在运行就先启动；代码或设置改过的话，会自动重启后台程序让改动生效 |
| `/speak off` | 关闭本会话的朗读，快捷键语音输入照常可用 |
| `/speak` | 切换本会话的朗读开关 |
| `/speak restart` | 重启后台程序，并开启本会话的朗读 |
| `/speak-quit` | 关掉后台程序。各会话的朗读开关会保留，下次启动后照旧朗读 |

朗读开关是按会话分开记的：会话正常退出时自动删掉；`/clear` 之后自动沿用；异常退出留下的开关，7 天没用过会自动清掉。

## 设置

默认设置在项目根目录的 [`config.toml`](config.toml) 里，每一项都有注释。你自己的修改请写在同一目录的 `config.local.toml` 里，格式一样：这个文件不进 git，用 `git pull` 更新时不会和你的设置冲突，而且只有你写进去的项才会覆盖默认值。改完后在 Claude Code 里执行一次 `/speak on`，后台程序会自动重启，让新设置生效。

```toml
# config.local.toml
language = "zh"

[hotkey]
key = "f15"
```

| 设置 | 说明 |
|---|---|
| `language` | 主语言：Whisper 支持的任何语言代码，比如 `zh`（中文）、`en`（英文）、`ja`（日文）、`es`（西班牙文）、`fr`（法文）、`de`（德文）、`ko`（韩文）。除 `en` 外都按“母语夹英文术语”来处理。每种语言自带默认的提示词、音色和过滤词（见 `ccvoice/languages.py`），下面跟语言有关的设置留空时就用这些默认值。程序提示（终端输出、菜单栏、`/speak` 的回复）也跟着用这种语言。`zh`、`ja`、`es` 是专门调过的；其他语言第一次 `/speak on` 时，会在后台请你的 Claude Code 把提示翻译一次（只翻一次，约 15 秒，用掉一点 Claude 用量），并自动挑一个 edge-tts 的母语音色。翻译完成前，或者 Claude 不可用时，提示用英文 |
| `hotkey.key` | 触发键，例如 `alt_r`（右 Option）、`f15`、`ctrl+alt+space`。不知道某个键怎么写，可以运行 `uv run python -m ccvoice --detect-key`，按一下就会显示 |
| `hotkey.mode` | `hold`：按住说话，松开结束；`toggle`：按一下开始，再按一下结束 |
| `output.mode` | `paste`：粘贴到当前焦点窗口；`print`：只打印在终端里 |
| `output.auto_enter` | 粘贴后是否自动按回车发送，默认关，方便你先检查一遍 |
| `output.restore_clipboard` | 粘贴完把剪贴板恢复成原来的内容 |
| `feedback.start_sound` / `stop_sound` / `sound_volume` | 开始、结束录音的提示音（填 `/System/Library/Sounds` 里的名字，留空就不放）和音量 |
| `feedback.menubar` | 是否显示菜单栏图标 |
| `stt.engine` | 转写引擎：`auto`（默认，苹果芯片用 mlx，其它机器用 faster-whisper）、`mlx`、`faster-whisper`。用 faster-whisper 前要先运行一次 `uv sync --extra faster` |
| `stt.model` | 转写模型，留空就用引擎的默认模型 |
| `stt.initial_prompt` | 给模型的提示词。留空就用所选语言的默认提示词。填了会替换默认提示词，所以记得在里面保留“会夹英文单词”的说明；把你常说的项目名、命令名写进去，能提高识别准确率 |
| `audio.silence_rms` | 静音门限。每次识别都会打印实测音量，可以据此调整 |
| `filter.hallucination_phrases` | 识别结果里出现这些词就整条丢弃。每种语言已经自带一份，这里写的是额外再加的 |
| `corrections` | 纠错表，格式是 `"错写" = "正写"` |
| `tts.voice` / `rate` / `pitch` | 朗读的音色、语速、音调。留空就用所选语言的默认值。列出某种语言的音色：`uv run edge-tts --list-voices \| grep zh-CN`（日文 `ja-JP`，西班牙文 `es-`，英文 `en-US`） |
| `tts.max_chars` | 最多读多少字，超出的部分提示“请看屏幕”。填 0 表示不限。默认值随语言不同：中文 200，日文 250，西班牙文和英文 500 |

## 其它用法

```bash
uv run python -m ccvoice                  # 在前台运行（调试用，日志直接打印在终端里）
uv run python -m ccvoice --file a.wav     # 不用麦克风，直接转写一个音频文件
uv run python -m ccvoice --say "你好"      # 试听朗读的音色和语速
uv run python -m ccvoice --uninstall-hooks  # 从 Claude Code 里移除 hook 和 /speak 命令
```

前台运行时，不要同时开着后台程序，否则说一次话会粘贴两遍。后台程序的日志在 `~/.cache/ccvoice/ccvoice.log`。

## 工作原理

```
按住快捷键 → 录音（sounddevice）→ 本地转写（mlx-whisper / faster-whisper）→ 清理文字 → 粘贴到当前窗口

Claude 回复完 → Stop hook → 后台程序（本地 Unix socket）→ 整理成适合朗读的文字
            → edge-tts 按句流式合成 → ffmpeg 解码 → 播放
```

- hook 脚本（`ccvoice/hook.py`）只用 Python 标准库，把消息转给后台程序后立刻退出，不会拖慢 Claude Code。
- 后台程序是 `/speak on` 时自动启动的，不占终端窗口。它沿用终端 App 的麦克风和键盘权限。

## 隐私

- **语音输入完全在本地**：录音和转写都在你的电脑上完成，音频不会上传。
- **朗读需要用微软的在线服务**：Claude 回复的文字（已去掉代码等内容）会发到微软的服务器合成语音。如果介意，可以不开朗读，只用语音输入。
- **其它语言的一次性翻译**：用 `zh`、`ja`、`es`、`en` 以外的语言时，ccvoice 自己的程序提示文字（不包括你说的话和 Claude 的回复）会通过你的 Claude Code 发给 Claude 翻译一次，之后缓存在本地。

## 已知限制

- **只支持 macOS**，转写最好用苹果芯片的 Mac。
- **edge-tts 是非官方接口**：它借用的是微软 Edge 浏览器“大声朗读”的服务，免费，但可能被限制或失效，也不适合商用。没有网络时不会朗读。
- **长回复不做摘要**：只读开头一段，后面的内容需要看屏幕。
- **菜单栏图标可能看不到**：带刘海的 MacBook 上，菜单栏图标太多时会被刘海挡住。接了外接显示器的话，可以在外接显示器的菜单栏上找。
- **日文会把英文术语写成片假名**：语言设成 `ja` 时，Whisper 通常把 commit 写成 コミット。想要英文拼写，可以在 `corrections` 里加上 `"コミット" = "commit"` 这样的条目。
- **背景噪声大时可能误识别**：误按快捷键、只录到噪声时，偶尔会识别出乱码。可以调高 `audio.silence_rms`。

## 常见问题

- **按了快捷键没反应**：检查输入监控和辅助功能两项权限，然后用 Cmd+Q 完全退出终端再打开。可以看看日志 `~/.cache/ccvoice/ccvoice.log` 里有没有权限提示。
- **识别出来了但没粘贴进去**：通常是辅助功能权限没开。
- **没有朗读**：确认在这个会话里执行过 `/speak on`，而且电脑联网了。刚装完 hook 时，已经打开的 Claude Code 会话要重启才会生效。

## 许可证

[MIT](LICENSE)
