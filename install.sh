#!/usr/bin/env bash
# ccvoice installer: installs uv and ffmpeg, Python dependencies, and the Claude Code hooks.
# Run it from the project folder:  ./install.sh
set -euo pipefail

cd "$(dirname "$0")"

say()  { printf '\033[1m==> %s\033[0m\n' "$*"; }
fail() { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Darwin" ] || fail "ccvoice only supports macOS for now. / ccvoice 目前只支持 macOS。"

# 1. uv and ffmpeg
missing=()
command -v uv >/dev/null 2>&1 || missing+=(uv)
command -v ffmpeg >/dev/null 2>&1 || missing+=(ffmpeg)
if [ ${#missing[@]} -gt 0 ]; then
  command -v brew >/dev/null 2>&1 || fail "Homebrew is required to install ${missing[*]}. Install it from https://brew.sh and run this script again.
需要先安装 Homebrew（https://brew.sh），再重新运行本脚本。"
  say "Installing ${missing[*]} with Homebrew"
  brew install "${missing[@]}"
else
  say "uv and ffmpeg are already installed"
fi

# 2. Python dependencies (Intel Macs also get faster-whisper, since mlx needs Apple Silicon)
if [ "$(uname -m)" = "arm64" ]; then
  say "Installing Python dependencies"
  uv sync
else
  say "Intel Mac: installing Python dependencies with faster-whisper"
  uv sync --extra faster
fi

# 3. Claude Code hooks and the /speak commands
say "Adding hooks and /speak commands to Claude Code"
uv run python -m ccvoice --install-hooks

cat <<'EOF'

Done. A few steps are left that macOS only lets you do by hand:

  1. System Settings → Privacy & Security → Input Monitoring: turn on the terminal app you run Claude Code in.
  2. System Settings → Privacy & Security → Accessibility: turn on the same terminal app.
  3. Quit that terminal with Cmd+Q and reopen it (the microphone permission is asked the first time you record).
  4. Start Claude Code and type /speak on. The first start downloads a ~1.6 GB model.
  5. Hold right Option to talk, release to paste the text.
  To use another language, create config.local.toml in this folder with: language = "zh"  (or ja, es, fr, de, ...)

安装完成。下面几步 macOS 只允许你手动完成：

  1. 系统设置 → 隐私与安全性 → 输入监控：打开你运行 Claude Code 的终端 App。
  2. 系统设置 → 隐私与安全性 → 辅助功能：打开同一个终端 App。
  3. 用 Cmd+Q 完全退出这个终端，再重新打开（麦克风权限会在第一次录音时弹窗询问）。
  4. 启动 Claude Code，输入 /speak on。第一次启动会下载约 1.6 GB 的模型。
  5. 按住右 Option 说话，松开后文字会粘贴进去。
  要用中文，在本目录新建 config.local.toml，写上：language = "zh"（其它语言填对应代码，如 ja、fr）
EOF
