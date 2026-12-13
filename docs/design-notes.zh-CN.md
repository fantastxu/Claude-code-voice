> **早期设计笔记**：这是动手前写的方案，部分内容已经过时（例如现在支持多种语言、可切换转写引擎）。当前用法以 README 为准。

# 和 Claude Code 语音交流：本地 STT + 流式 TTS 方案总结

> 来源：另一个项目在 Mac 上做语音原型时验证过的 STT/TTS 方案。本文只总结技术方案，供新建一个独立项目使用，和原项目无关。
> 日期：2026-12-11

## 1. 目标

在 Mac 上和 Claude Code 对话时：
- **说**：按快捷键说话，本地识别成文字，输入给 Claude Code。
- **听**：Claude Code 回复完，把回复（或它的摘要）用自然的中文语音读出来。

## 2. 已验证的技术栈

| 环节 | 选型 | 说明 |
|---|---|---|
| 录音 | `sounddevice`，16kHz 单声道 float32 | 按住或按一下快捷键开始/结束 |
| 语音识别 STT | `mlx-whisper` + `mlx-community/whisper-large-v3-turbo` | 完全本地、免费，Apple Silicon 上跑得很快；中英混说也能识别 |
| 语音合成 TTS | `edge-tts`，音色 `zh-CN-XiaoyiNeural`，`rate="+10%"`、`pitch="+20Hz"` | 免费、自然，需要联网，**非官方接口**（见第 6 节） |
| 解码 | `ffmpeg` 管道：MP3 → 24kHz float32 PCM | 一边下载一边解码，边合成边播放 |
| 播放 | `sounddevice.OutputStream`，24kHz | 合成和播放分在两个线程，按句子排队 |
| 快捷键 | `pynput`（需要“输入监控”权限）；也可以按一下开始、再按一下结束 | |
| 依赖管理 | `uv` + Python 3.11 | 系统里需要装 `ffmpeg`（`brew install ffmpeg`） |

### 实测性能（M 系列 Mac）

- STT：一句话约 **0.6 秒**（模型已预热）。
- TTS：从开始合成到听到第一个声音约 **0.6 秒**（流式）。
- 原项目从说完话到听到回复的第一个字平均约 **1.9 秒**，这里面包含了大模型首 token 约 0.7 秒。

## 3. 关键实现细节（踩过的坑）

### STT

```python
import mlx_whisper, numpy as np

PROMPT = "以下是普通话的技术对话，可能夹杂 English 单词，比如 commit、deploy、function。"

def transcribe(audio16k: np.ndarray) -> str:
    r = mlx_whisper.transcribe(
        audio16k.astype(np.float32),
        path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
        language="zh",                     # 固定中文，否则短句容易被判成别的语言
        initial_prompt=PROMPT,             # 提示中英混说，英文术语会保留成英文
        condition_on_previous_text=False,  # 防止上一段的错误或幻觉被延续
        fp16=True,
    )
    return r["text"].strip()
```

- **启动时先预热**：转写一段 1 秒的静音，第一次真正调用就不会卡。
- **专有名词容易被写成同音字**：可以在 `initial_prompt` 里列出常用的项目名、命令名；识别完再用正则做纠错（例如把常见错写替换成正确写法）。
- 录音太短（< 0.3 秒）或全是静音时直接丢弃，否则 Whisper 会编出“谢谢观看”之类的幻觉文字。

### TTS（流式，边合成边播放）

```python
import asyncio, subprocess, threading
import edge_tts, numpy as np

SR = 24000

def stream_tts(text, on_pcm, voice="zh-CN-XiaoyiNeural", rate="+10%", pitch="+20Hz"):
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-fflags", "nobuffer", "-probesize", "32",
         "-analyzeduration", "0", "-f", "mp3", "-i", "pipe:0",
         "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)

    def read():
        rest = b""
        while (b := ff.stdout.read(4096)):
            b = rest + b; n = len(b) // 4 * 4; rest = b[n:]
            if n: on_pcm(np.frombuffer(b[:n], dtype=np.float32))
    t = threading.Thread(target=read, daemon=True); t.start()

    async def feed():
        async for ch in edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).stream():
            if ch["type"] == "audio":
                ff.stdin.write(ch["data"])
    try:
        asyncio.run(feed())
    finally:
        ff.stdin.close(); t.join(); ff.wait()
```

- **按句子切分**：长文本按 `。！？；\n` 切成句子，排队交给 TTS 线程；播放线程从音频队列里取 PCM 播放。这样第一句很快就能出声，后面的句子在播放的同时合成。
- `ffmpeg` 的 `-fflags nobuffer -probesize 32 -analyzeduration 0` 是降低首个声音延迟的关键，否则 ffmpeg 会先缓冲一大段再输出。
- 单句合成失败（网络抖动）时跳过这一句，不要让整个程序崩掉。
- **打断**：用户开始说话时，清空文本队列和音频队列，并停止当前播放。

## 4. 怎么接到 Claude Code 上（新项目要做的部分）

> 动手前确认过的两件事（2026-12-11，Claude Code 2.1.346）：
> - Claude Code 自带语音听写（`/voice`），但它的[支持语言列表](https://code.claude.com/docs/en/voice-dictation)里**没有中文**，设置成不支持的语言会退回英文；而且音频要发到 Anthropic 的服务器上转写。所以中文输入仍然要自己做。
> - Stop hook 的输入里直接有 `last_assistant_message` 字段，见[官方 hooks 文档](https://code.claude.com/docs/en/hooks)。

### 方案 A（推荐先做）：语音输入法 + Stop hook 朗读

**输入**：做一个常驻的小程序（菜单栏或后台进程）：
1. 全局快捷键（例如按住右 Option）开始录音，松开结束。
2. 用 mlx-whisper 本地转写。
3. 把文字粘贴到当前焦点窗口（Claude Code 所在的终端）：写入剪贴板，模拟 Cmd+V，再恢复原来的剪贴板。实际实现用的是 pyobjc 加 pynput，没有用 `pbcopy` 和 `osascript`，这样只需要“辅助功能”权限，不用再授权控制“System Events”。是否自动按回车可以做成开关，建议默认不按，留给人看一眼再发。
4. 需要的权限：终端或这个程序的“麦克风”、“输入监控”（全局快捷键）、“辅助功能”（模拟按键）。

好处是不改 Claude Code、任何 App 都能用，相当于一个本地的中文语音输入法。

**输出**：用 Claude Code 的 **Stop hook**：
1. Claude 每次回复完会触发 Stop hook，hook 通过 stdin 收到 JSON。
2. 直接读其中的 `last_assistant_message` 字段，就是这一轮的最终回复。不要去解析 `transcript_path`：官方文档说明 Stop 触发时，transcript 文件里不一定已经有最后这条回复。
3. **清洗成适合朗读的文字**：去掉代码块、表格、Markdown 符号、文件路径和 URL。代码块可以替换成“（代码略）”。
4. **太长就只读摘要**：比如超过 200 字时，只读第一段，或者用便宜的模型生成一两句口语摘要再读。
5. **hook 必须立刻返回**：把朗读放到后台进程里跑（`nohup … &`，或者交给常驻的 TTS 服务），不要阻塞 Claude Code。
6. 新一轮开始说话或输入时，停止上一段朗读。

在 settings 里加一个开关（例如环境变量或一个标记文件），方便随时开启或关闭朗读。

### 方案 B（以后）：完整的语音对话外壳

用 `claude -p --output-format stream-json`（或 Claude Agent SDK）写一个外壳程序：说话 → 转写 → 发给 Claude Code → 一边收流式输出一边按句子朗读。延迟最低，体验最像原项目的语音原型；代价是离开了 Claude Code 的交互式界面，工具权限确认等交互要自己处理。

## 5. 朗读内容的建议

- Claude Code 的回复里经常有代码、路径、diff，**全部读出来体验很差**。默认只读自然语言部分；摘要阈值做成可调。
- `zh-CN-XiaoyiNeural` 读夹在中文里的英文单词效果还可以；全英文的长段落建议换英文音色，或者跳过不读。
- 语速 `+10%` 适合听简短回复；如果听长内容，可以再快一些，比如 `+20%`。

## 6. 注意事项

- **edge-tts 是非官方接口**：它借用的是微软 Edge 浏览器“大声朗读”的在线服务，免费但需要联网，可能哪天被限制或失效，也不能商用。个人自用可以；如果想稳定，可以换成：
  - Azure 官方语音服务（同一批音色，有免费额度，需要申请 key）；
  - macOS 自带的 `say -v Tingting`（离线、零延迟，但声音机械）；
  - 本地开源 TTS 模型（离线，需要自己评估中文效果和速度）。
- **STT 完全离线**：音频不出本机。模型首次运行会从 Hugging Face 下载约 1.6GB。
- **快捷键权限**：`pynput` 监听全局按键需要“输入监控”权限；不想开权限，就改成在程序自己的窗口里按键，或者用“按一下开始、再按一下结束”的模式。

## 7. 建议的里程碑

1. 命令行小工具：按键录音 → 转写 → 打印文字（验证识别效果和中英混说）。
2. 加上粘贴到当前窗口：变成可以给 Claude Code 用的语音输入法。
3. 写 Stop hook：清洗文字 → 后台流式朗读 → 下次说话时打断。
4. 加开关、摘要阈值、音色和语速配置。
5. （可选）方案 B 的完整语音外壳；把 edge-tts 换成官方或本地 TTS。
