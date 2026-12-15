"""User-facing messages. Missing translations fall back to English.

zh, ja and es are translated by hand below. Any other language is translated once by Claude (translate.py)
and cached in ~/.cache/ccvoice/lang/<code>.json; until then, English is used.

Standard library only: hook.py imports this module directly (it runs without the package on sys.path).
The language follows `language` in the settings; call set_language() once at startup.
"""
from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path

try:
    from . import configfile
except ImportError:  # imported by hook.py as a top-level module
    import configfile
CACHE_DIR = Path.home() / ".cache" / "ccvoice" / "lang"
_lang = "en"
_cached: dict[str, str] = {}  # Claude's translations for the current language

M: dict[str, dict[str, str]] = {
    # ---- config / startup errors ----
    "bad_mode": {
        "en": "hotkey.mode must be hold or toggle, got {v!r}",
        "zh": "hotkey.mode 只能是 hold 或 toggle，现在是 {v!r}",
        "ja": "hotkey.mode は hold か toggle にしてください（現在: {v!r}）",
        "es": "hotkey.mode debe ser hold o toggle; ahora es {v!r}",
    },
    "bad_engine": {
        "en": "stt.engine must be one of {opts}, got {v!r}",
        "zh": "stt.engine 只能是 {opts}，现在是 {v!r}",
        "ja": "stt.engine は {opts} のいずれかにしてください（現在: {v!r}）",
        "es": "stt.engine debe ser {opts}; ahora es {v!r}",
    },
    "bad_output": {
        "en": "output.mode must be paste or print, got {v!r}",
        "zh": "output.mode 只能是 paste 或 print，现在是 {v!r}",
        "ja": "output.mode は paste か print にしてください（現在: {v!r}）",
        "es": "output.mode debe ser paste o print; ahora es {v!r}",
    },
    "hotkey_empty": {
        "en": "hotkey.key can't be empty",
        "zh": "hotkey.key 不能为空",
        "ja": "hotkey.key が空です",
        "es": "hotkey.key no puede estar vacío",
    },
    "hotkey_unknown": {
        "en": "Unknown key {key!r}. Special keys: {keys}. Run --detect-key to see key names.",
        "zh": "不认识的按键 {key!r}。可用的特殊键：{keys}；也可以运行 --detect-key 查看按键名字",
        "ja": "不明なキー {key!r}。使える特殊キー: {keys}。--detect-key でキー名を確認できます。",
        "es": "Tecla desconocida {key!r}. Teclas especiales: {keys}. Ejecuta --detect-key para ver los nombres.",
    },
    "mlx_unavailable": {
        "en": "The mlx engine only runs on Apple Silicon Macs; on other machines set stt.engine to faster-whisper in config.toml",
        "zh": "转写引擎 mlx 只能在苹果芯片的 Mac 上用；其它机器请在 config.toml 里把 stt.engine 改成 faster-whisper",
        "ja": "mlx エンジンは Apple シリコンの Mac 専用です。他の機種では config.toml の stt.engine を faster-whisper にしてください",
        "es": "El motor mlx solo funciona en Macs con Apple Silicon; en otros equipos cambia stt.engine a faster-whisper en config.toml",
    },
    "fw_missing": {
        "en": "faster-whisper isn't installed yet. Run: uv sync --extra faster",
        "zh": "转写引擎 faster-whisper 还没安装，请先运行：uv sync --extra faster",
        "ja": "faster-whisper がまだインストールされていません。次を実行してください: uv sync --extra faster",
        "es": "faster-whisper aún no está instalado. Ejecuta: uv sync --extra faster",
    },
    "perm_hint": {
        "en": "⚠️  No permission to listen for keys. In System Settings → Privacy & Security, turn on the terminal app "
              "you're using under both Accessibility (Device Control and Data Access on newer macOS) and Input Monitoring "
              "(Input Monitoring alone isn't enough), then quit the terminal with Cmd+Q and reopen it.",
        "zh": "⚠️  没有收到监听按键的权限。请到 系统设置 → 隐私与安全性 → 辅助功能（新版 macOS 叫 Device Control and Data Access）"
              "**和** 输入监控（Input Monitoring），两个列表里都要打开你正在用的终端 App（只开输入监控不够，检查的是辅助功能），"
              "然后完全退出终端（Cmd+Q）再重新打开。",
        "ja": "⚠️  キー入力を監視する権限がありません。システム設定 → プライバシーとセキュリティ の「アクセシビリティ」"
              "（新しい macOS では Device Control and Data Access）と「入力監視」の両方で、使っているターミナルアプリを"
              "オンにしてください（入力監視だけでは不十分です）。その後ターミナルを Cmd+Q で終了して開き直してください。",
        "es": "⚠️  Sin permiso para escuchar el teclado. En Ajustes del Sistema → Privacidad y seguridad, activa la app de "
              "terminal que usas en Accesibilidad (Device Control and Data Access en macOS reciente) y en Monitorización de "
              "entrada (solo esta no basta). Después cierra la terminal con Cmd+Q y vuelve a abrirla.",
    },
    # ---- dictation ----
    "info": {
        "en": "{dur:.1f}s, level {vol:.3f}",
        "zh": "{dur:.1f}s 音量 {vol:.3f}",
        "ja": "{dur:.1f}秒 音量 {vol:.3f}",
        "es": "{dur:.1f}s, nivel {vol:.3f}",
    },
    "too_short": {
        "en": "  (too short, discarded: {info})",
        "zh": "  （太短，丢弃：{info}）",
        "ja": "  （短すぎるため破棄: {info}）",
        "es": "  (demasiado corto, descartado: {info})",
    },
    "silent": {
        "en": "  (silence, discarded: {info}, threshold {thr})",
        "zh": "  （静音，丢弃：{info}，门限 {thr}）",
        "ja": "  （無音のため破棄: {info}、しきい値 {thr}）",
        "es": "  (silencio, descartado: {info}, umbral {thr})",
    },
    "hallucination": {
        "en": "  (looks like a hallucination, discarded: {raw!r}, {info})",
        "zh": "  （疑似幻觉，丢弃：{raw!r}，{info}）",
        "ja": "  （誤認識とみなして破棄: {raw!r}、{info}）",
        "es": "  (parece una alucinación, descartado: {raw!r}, {info})",
    },
    "transcribed": {
        "en": "  [{info} · transcribed in {cost:.2f}s]",
        "zh": "  [{info} · 识别 {cost:.2f}s]",
        "ja": "  [{info} · 認識 {cost:.2f}秒]",
        "es": "  [{info} · transcrito en {cost:.2f}s]",
    },
    "pasted_to": {
        "en": "  → pasted into {app}",
        "zh": "  → 粘贴到 {app}",
        "ja": "  → {app} に貼り付けました",
        "es": "  → pegado en {app}",
    },
    "paste_failed": {
        "en": "  (paste failed: {e})",
        "zh": "  （粘贴失败：{e}）",
        "ja": "  （貼り付けに失敗: {e}）",
        "es": "  (no se pudo pegar: {e})",
    },
    "mic_failed": {
        "en": "  (couldn't open the microphone: {e})",
        "zh": "  （打开麦克风失败：{e}）",
        "ja": "  （マイクを開けませんでした: {e}）",
        "es": "  (no se pudo abrir el micrófono: {e})",
    },
    "recording": {
        "en": "● Recording…",
        "zh": "● 录音中……",
        "ja": "● 録音中…",
        "es": "● Grabando…",
    },
    "how_hold": {
        "en": "hold to talk, release to stop",
        "zh": "按住说话，松开结束",
        "ja": "押している間だけ録音",
        "es": "mantén pulsado para hablar, suelta para terminar",
    },
    "how_toggle": {
        "en": "press to start, press again to stop",
        "zh": "按一下开始，再按一下结束",
        "ja": "1回押して開始、もう1回で終了",
        "es": "pulsa para empezar, pulsa otra vez para terminar",
    },
    "out_paste": {
        "en": "paste into the focused window",
        "zh": "粘贴到当前焦点窗口",
        "ja": "アクティブなウィンドウに貼り付け",
        "es": "pegar en la ventana activa",
    },
    "out_paste_enter": {
        "en": "paste into the focused window and press Enter",
        "zh": "粘贴到当前焦点窗口并回车",
        "ja": "アクティブなウィンドウに貼り付けて Enter",
        "es": "pegar en la ventana activa y pulsar Intro",
    },
    "out_print": {
        "en": "print only",
        "zh": "只打印",
        "ja": "表示のみ",
        "es": "solo mostrar",
    },
    "startup": {
        "en": "Hotkey: {key} ({how}). Output: {where}. Ctrl+C to quit.",
        "zh": "快捷键：{key}（{how}）。输出：{where}。Ctrl+C 退出。",
        "ja": "ホットキー: {key}（{how}）。出力: {where}。Ctrl+C で終了。",
        "es": "Atajo: {key} ({how}). Salida: {where}. Ctrl+C para salir.",
    },
    "menubar_hint": {
        "en": "Hotkey {key}: {how}",
        "zh": "快捷键 {key}：{how}",
        "ja": "ホットキー {key}: {how}",
        "es": "Atajo {key}: {how}",
    },
    "bye": {"en": "Bye.", "zh": "再见。", "ja": "終了しました。", "es": "Adiós."},
    "loading": {
        "en": "Loading and warming up the model ({engine}: {model})…",
        "zh": "加载模型并预热（{engine}：{model}）……",
        "ja": "モデルを読み込み中（{engine}: {model}）…",
        "es": "Cargando y preparando el modelo ({engine}: {model})…",
    },
    "ready": {
        "en": "Ready ({secs:.1f}s)",
        "zh": "就绪（{secs:.1f}s）",
        "ja": "準備完了（{secs:.1f}秒）",
        "es": "Listo ({secs:.1f}s)",
    },
    "detect_prompt": {
        "en": "Press any key to see how to write it in the config (Ctrl+C to quit):",
        "zh": "按任意键查看它在配置里的写法（Ctrl+C 退出）：",
        "ja": "キーを押すと設定での書き方を表示します（Ctrl+C で終了）:",
        "es": "Pulsa cualquier tecla para ver cómo se escribe en la configuración (Ctrl+C para salir):",
    },
    "sound_missing": {
        "en": "  (sound {name!r} not found, skipping it)",
        "zh": "  （找不到提示音 {name!r}，不放了）",
        "ja": "  （効果音 {name!r} が見つからないため鳴らしません）",
        "es": "  (no se encontró el sonido {name!r}; no se reproducirá)",
    },
    # ---- menu bar ----
    "state_idle": {"en": "Idle", "zh": "空闲", "ja": "待機中", "es": "En espera"},
    "state_recording": {"en": "Recording", "zh": "录音中", "ja": "録音中", "es": "Grabando"},
    "state_transcribing": {"en": "Transcribing", "zh": "识别中", "ja": "認識中", "es": "Transcribiendo"},
    "menu_quit": {"en": "Quit ccvoice", "zh": "退出 ccvoice", "ja": "ccvoice を終了", "es": "Salir de ccvoice"},
    # ---- spoken replies ----
    "tts_disabled": {
        "en": "Spoken replies: off (tts.enabled = false in config.toml)",
        "zh": "朗读：已关闭（config.toml 里 tts.enabled = false）",
        "ja": "読み上げ: オフ（config.toml の tts.enabled = false）",
        "es": "Lectura en voz alta: desactivada (tts.enabled = false en config.toml)",
    },
    "tts_error": {"en": "Spoken replies: {e}", "zh": "朗读：{e}", "ja": "読み上げ: {e}", "es": "Lectura en voz alta: {e}"},
    "tts_ready": {
        "en": "Spoken replies: type /speak on in a Claude Code session to hear its replies; /speak-quit to stop",
        "zh": "朗读：在 Claude Code 会话里输入 /speak on 开启，该会话回复完会读出来；/speak-quit 退出",
        "ja": "読み上げ: Claude Code のセッションで /speak on と入力すると返答を読み上げます。/speak-quit で終了",
        "es": "Lectura en voz alta: escribe /speak on en una sesión de Claude Code para oír sus respuestas; /speak-quit para salir",
    },
    "tts_no_hooks": {
        "en": "Spoken replies: hooks not installed yet; run uv run python -m ccvoice --install-hooks",
        "zh": "朗读：还没装 hook，先运行 uv run python -m ccvoice --install-hooks",
        "ja": "読み上げ: hook が未インストールです。uv run python -m ccvoice --install-hooks を実行してください",
        "es": "Lectura en voz alta: faltan los hooks; ejecuta uv run python -m ccvoice --install-hooks",
    },
    "tts_sentence_failed": {
        "en": "  (couldn't read a sentence, skipped: {e})",
        "zh": "  （朗读失败，跳过一句：{e}）",
        "ja": "  （1文の読み上げに失敗したためスキップ: {e}）",
        "es": "  (no se pudo leer una frase, se omite: {e})",
    },
    "tts_stopped": {
        "en": "  (reading stopped: {key})",
        "zh": "  （已停止朗读：{key}）",
        "ja": "  （読み上げを停止: {key}）",
        "es": "  (lectura detenida: {key})",
    },
    "already_running": {
        "en": "another ccvoice is already running; spoken replies go to it",
        "zh": "已经有一个 ccvoice 在运行，朗读消息会发给它",
        "ja": "別の ccvoice が既に動いています。読み上げはそちらで行います",
        "es": "ya hay otro ccvoice en marcha; las respuestas se leerán allí",
    },
    "hook_msg_error": {
        "en": "  (error handling a hook message: {e})",
        "zh": "  （处理 hook 消息出错：{e}）",
        "ja": "  （hook メッセージの処理でエラー: {e}）",
        "es": "  (error al procesar un mensaje del hook: {e})",
    },
    # ---- install / uninstall ----
    "hooks_added": {
        "en": "Added the {events} hooks to {path} (backup saved as settings.json.bak).",
        "zh": "已在 {path} 加入 {events} hook（原文件备份为 settings.json.bak）。",
        "ja": "{path} に {events} の hook を追加しました（元のファイルは settings.json.bak に保存）。",
        "es": "Se añadieron los hooks {events} a {path} (copia guardada como settings.json.bak).",
    },
    "skills_added": {
        "en": "Added the /speak and /speak-quit commands: {path}",
        "zh": "已加入 /speak、/speak-quit 命令：{path}",
        "ja": "/speak と /speak-quit コマンドを追加しました: {path}",
        "es": "Se añadieron los comandos /speak y /speak-quit: {path}",
    },
    "install_usage": {
        "en": "Nothing runs until you need it: type /speak on in Claude Code to start ccvoice in the background and "
              "turn on spoken replies for that session.\n/speak off turns them off; /speak restart restarts the "
              "background process; /speak-quit stops it.\nRestart any Claude Code sessions that are already open.",
        "zh": "平时什么都不运行：在 Claude Code 里输入 /speak on 才在后台启动 ccvoice 并开启本会话朗读；\n"
              "/speak off 关闭本会话朗读；/speak restart 重启后台程序；/speak-quit 关掉后台程序。\n"
              "已经打开的 Claude Code 会话需要重启才会生效。",
        "ja": "普段は何も動きません。Claude Code で /speak on と入力すると ccvoice がバックグラウンドで起動し、"
              "そのセッションの読み上げがオンになります。\n/speak off でオフ、/speak restart でバックグラウンドを再起動、"
              "/speak-quit で終了します。\n既に開いている Claude Code のセッションは再起動してください。",
        "es": "No se ejecuta nada hasta que lo necesites: escribe /speak on en Claude Code para iniciar ccvoice en segundo "
              "plano y activar la lectura en esa sesión.\n/speak off la desactiva; /speak restart reinicia el proceso; "
              "/speak-quit lo detiene.\nReinicia las sesiones de Claude Code que ya estén abiertas.",
    },
    "hooks_removed": {
        "en": "Removed the ccvoice hooks from {path}; other hooks are unchanged.",
        "zh": "已从 {path} 移除 ccvoice 的 hook，其它 hook 保持不变。",
        "ja": "{path} から ccvoice の hook を削除しました。他の hook はそのままです。",
        "es": "Se quitaron los hooks de ccvoice de {path}; los demás hooks no cambian.",
    },
    "skill_removed": {
        "en": "Removed the /{name} command",
        "zh": "已删除 /{name} 命令",
        "ja": "/{name} コマンドを削除しました",
        "es": "Se eliminó el comando /{name}",
    },
    # ---- /speak and /speak-quit ----
    "d_already_running": {
        "en": "ccvoice is already running in the background.",
        "zh": "ccvoice 已在后台运行。",
        "ja": "ccvoice は既にバックグラウンドで動いています。",
        "es": "ccvoice ya está en marcha en segundo plano.",
    },
    "d_start_failed": {
        "en": "ccvoice failed to start. Log: {log}\n{tail}",
        "zh": "ccvoice 启动失败，日志：{log}\n{tail}",
        "ja": "ccvoice の起動に失敗しました。ログ: {log}\n{tail}",
        "es": "ccvoice no pudo iniciarse. Registro: {log}\n{tail}",
    },
    "d_started": {
        "en": "Started ccvoice in the background. Hold the hotkey to talk.",
        "zh": "已在后台启动 ccvoice，按住快捷键就能说话。",
        "ja": "ccvoice をバックグラウンドで起動しました。ホットキーを押しながら話せます。",
        "es": "ccvoice se inició en segundo plano. Mantén pulsado el atajo para hablar.",
    },
    "d_restarted": {
        "en": "Restarted ccvoice. Hold the hotkey to talk.",
        "zh": "已重启 ccvoice，按住快捷键就能说话。",
        "ja": "ccvoice を再起動しました。ホットキーを押しながら話せます。",
        "es": "ccvoice se reinició. Mantén pulsado el atajo para hablar.",
    },
    "d_updated": {
        "en": "Code or settings changed, so ccvoice was restarted. Hold the hotkey to talk.",
        "zh": "代码或配置有更新，已重启 ccvoice，按住快捷键就能说话。",
        "ja": "コードか設定が更新されたため ccvoice を再起動しました。ホットキーを押しながら話せます。",
        "es": "El código o la configuración cambiaron, así que ccvoice se reinició. Mantén pulsado el atajo para hablar.",
    },
    "d_no_permission": {
        "en": "But it has no permission to listen for keys: in System Settings → Privacy & Security, turn on the terminal "
              "app that runs Claude Code under Accessibility (Device Control and Data Access on newer macOS) and Input "
              "Monitoring, then quit the terminal with Cmd+Q, reopen it and try again.",
        "zh": "但它没有监听按键的权限：请在 系统设置 → 隐私与安全性 → 辅助功能（新版叫 Device Control and Data Access）"
              "和 输入监控 里打开运行 Claude Code 的终端 App，Cmd+Q 重开终端后再试。",
        "ja": "ただしキー入力を監視する権限がありません。システム設定 → プライバシーとセキュリティ の「アクセシビリティ」"
              "（新しい macOS では Device Control and Data Access）と「入力監視」で Claude Code を動かしているターミナルアプリを"
              "オンにし、Cmd+Q でターミナルを開き直してから再度お試しください。",
        "es": "Pero no tiene permiso para escuchar el teclado: en Ajustes del Sistema → Privacidad y seguridad, activa la "
              "app de terminal donde corre Claude Code en Accesibilidad (Device Control and Data Access en macOS reciente) "
              "y en Monitorización de entrada; luego ciérrala con Cmd+Q, vuelve a abrirla e inténtalo de nuevo.",
    },
    "d_still_starting": {
        "en": "ccvoice is still starting (the first run downloads the model). Try again shortly. Log: {log}",
        "zh": "ccvoice 还在启动（第一次运行要下载模型），稍后再试。日志：{log}",
        "ja": "ccvoice はまだ起動中です（初回はモデルをダウンロードします）。少し待ってから再度お試しください。ログ: {log}",
        "es": "ccvoice aún se está iniciando (la primera vez descarga el modelo). Inténtalo en un momento. Registro: {log}",
    },
    "no_session": {
        "en": "Couldn't get the current session ID, so spoken replies can't be toggled.",
        "zh": "拿不到当前会话的 ID，无法切换朗读。",
        "ja": "現在のセッション ID を取得できないため、読み上げを切り替えられません。",
        "es": "No se pudo obtener el ID de la sesión, así que no se puede cambiar la lectura.",
    },
    "speak_on": {
        "en": "Spoken replies are on for this session.",
        "zh": "本会话已开启朗读。",
        "ja": "このセッションの読み上げをオンにしました。",
        "es": "La lectura en voz alta está activada en esta sesión.",
    },
    "speak_off": {
        "en": "Spoken replies are off for this session (dictation still works; /speak-quit stops the background process).",
        "zh": "本会话已关闭朗读（快捷键说话仍可用，/speak-quit 可关掉后台程序）。",
        "ja": "このセッションの読み上げをオフにしました（音声入力は引き続き使えます。/speak-quit でバックグラウンドを終了）。",
        "es": "La lectura en voz alta está desactivada en esta sesión (el dictado sigue funcionando; /speak-quit detiene el proceso).",
    },
    "quit_done": {
        "en": "Stopped ccvoice. Each session's spoken-reply setting is kept and takes effect again after /speak on.",
        "zh": "已关掉后台 ccvoice。各会话的朗读开关都保留着，下次 /speak on 启动后照旧朗读。",
        "ja": "ccvoice を終了しました。各セッションの読み上げ設定は保持され、次に /speak on で起動すると元どおり読み上げます。",
        "es": "ccvoice se detuvo. La configuración de lectura de cada sesión se conserva y vuelve a aplicarse tras /speak on.",
    },
    "translating": {
        "en": "ccvoice is translating its messages into {name} in the background (one time only). "
              "Until that finishes, they're shown in English.",
    },
    "translated": {"en": "Translated ccvoice's messages into {name}."},
    "translate_failed": {"en": "Couldn't translate ccvoice's messages into {name} ({e}); using English for now."},
    "quit_not_running": {
        "en": "ccvoice isn't running in the background.",
        "zh": "ccvoice 没在后台运行。",
        "ja": "ccvoice はバックグラウンドで動いていません。",
        "es": "ccvoice no está en marcha en segundo plano.",
    },
}


def set_language(code: str):
    """Use this language from now on (also reloads Claude's cached translation, if there is one)."""
    global _lang, _cached
    _lang = code
    _cached = {} if is_builtin(code) else load_cache(code).get("messages", {})


def is_builtin(code: str) -> bool:
    return code in M["bye"]


def cache_path(code: str) -> Path:
    return CACHE_DIR / f"{code}.json"


def load_cache(code: str) -> dict:
    try:
        data = json.loads(cache_path(code).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def source_hash() -> str:
    """Changes whenever the English messages change, so cached translations are refreshed."""
    en = {k: v["en"] for k, v in M.items()}
    return hashlib.sha1(json.dumps(en, sort_keys=True).encode()).hexdigest()[:12]


def has_translation(code: str) -> bool:
    return is_builtin(code) or load_cache(code).get("source") == source_hash()


def language_from_config(path: Path | None = None) -> str:
    """Read only `language` from the settings (for code that doesn't load the full config)."""
    try:
        raw = configfile.read(path)
    except (OSError, tomllib.TOMLDecodeError):
        return "en"
    return str(raw.get("language") or raw.get("stt", {}).get("language") or "en")


def t(key: str, /, **kw) -> str:
    texts = M[key]
    text = texts.get(_lang) or _cached.get(key) or texts["en"]
    try:
        return text.format(**kw)
    except (KeyError, IndexError, ValueError):  # a broken translation must never break the program
        return texts["en"].format(**kw)
