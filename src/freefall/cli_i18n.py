"""Chinese text for the `freefall` terminal commands (doctor, run, replay, notes).

English stays the default, as the CLI tests assert; with a spoken language
(`stt_language`) that names Chinese these commands print Chinese instead.
Machine-read output (the `speech-model` status/install lines, `notes --json`,
`models --json`, the `brain python:` line the app greps) and the serve log
stay English."""

from __future__ import annotations

import re

from .i18n import is_zh


def zh_for(cfg: object) -> bool:
    """True when the config's spoken language is Chinese."""
    return is_zh(getattr(cfg, "stt_language", ""))


_PERM_NAMES = {
    "Screen Recording": "屏幕录制",
    "Input Monitoring": "输入监控",
    "Post events": "发送输入事件",
    "Accessibility": "辅助功能",
    "Microphone": "麦克风",
    "Screen capture": "屏幕捕获",
    "Input injection": "输入注入",
}

_PERM_STATUSES = {
    "ok": "正常",
    "MISSING": "未开启",
    "DENIED": "已拒绝",
    "not asked yet": "尚未询问",
    "restricted": "受限",
    "limited": "受限",
    "not checked": "未检查",
}

_PERM_WHYS = {
    "capture": "捕获屏幕",
    "user-input interrupt, Esc x2": "用户输入中断、连按两次 Esc",
    "--live injection": "--live 输入注入",
    "AX inspect, --live injection": "AX 检查、--live 输入注入",
    "--voice": "--voice 语音输入",
    "capture (no permission prompt on Windows)": "捕获屏幕（Windows 无权限弹窗）",
    "--live (elevated targets need running as administrator)": "--live（高权限目标需以管理员身份运行）",
    "--voice (optional extra installed)": "--voice（已安装可选组件）",
    "--voice needs pip install 'freefall[voice]'": "--voice 需执行 pip install 'freefall[voice]'",
    "": "",
}

_PERM_PANELS = {
    "Screen Recording": ("录屏与系统录音", "Freefall 看不到屏幕，模型拿不到画面。"),
    "Accessibility": ("辅助功能", "Freefall 在 live 模式下无法点击按钮或输入文字。"),
    "Input Monitoring": ("输入监控", "连按两次 Esc（停止键）和“触碰即停止”都不会生效。"),
    "Post events": ("辅助功能", "live 模式无法发送点击和按键。"),
}


def perm_row(name: str, status: str, why: str) -> tuple[str, str, str]:
    """A permission row from `_perm_checks` in Chinese: (name, status, why)."""
    name_zh = _PERM_NAMES.get(name, name)
    if status in _PERM_STATUSES:
        status_zh = _PERM_STATUSES[status]
    elif status.startswith("ERROR "):
        status_zh = "错误 " + status[len("ERROR ") :]
    elif status.startswith("unknown ("):
        status_zh = "未知 " + status[len("unknown ") :]
    else:
        status_zh = status
    return name_zh, status_zh, _PERM_WHYS.get(why, why)


def perm_panel(name: str) -> tuple[str, str]:
    """(System Settings pane label, what breaks) for a permission that is off."""
    return _PERM_PANELS.get(name, ("", ""))


def local_status(status: str) -> str:
    """The doctor line of a local OpenAI-compatible server, in Chinese."""
    m = re.match(r"^reachable at (\S+) \((\d+) models\)$", status)
    if m:
        return f"可连接 {m.group(1)}（{m.group(2)} 个模型）"
    m = re.match(r"^not running \((.*)\)$", status)
    if m:
        return f"未运行（{m.group(1)}）"
    if status.startswith("misconfigured: "):
        return "配置错误：" + status[len("misconfigured: ") :]
    m = re.match(r"^HTTP (\d+) \((.*)\)$", status)
    if m:
        return f"HTTP {m.group(1)}（{m.group(2)}）"
    m = re.match(r"^unexpected response \((.*)\)$", status)
    if m:
        return f"响应异常（{m.group(1)}）"
    return status


_LANGUAGES = {
    "en": "英语",
    "es": "西班牙语",
    "fr": "法语",
    "de": "德语",
    "pt": "葡萄牙语",
    "ar": "阿拉伯语",
    "hi": "印地语",
    "zh": "中文",
    "ja": "日语",
    "ko": "韩语",
    "ru": "俄语",
    "it": "意大利语",
    "nl": "荷兰语",
    "pl": "波兰语",
    "tr": "土耳其语",
    "uk": "乌克兰语",
}


def language_label(code: str | None) -> str:
    """A spoken language code in Chinese (zh -> 中文)."""
    from .audio.stt import normalize_language

    base = normalize_language(code)
    return _LANGUAGES.get(base, base)


def local_probe(status: str) -> str:
    """The status of `audio.stt.probe_local` in Chinese."""
    m = re.match(r"^answers at (\S+)(?: \(HTTP (\d+) on GET; transcription not checked\))?$", status)
    if m:
        if m.group(2):
            return f"有响应（{m.group(1)}；GET 返回 HTTP {m.group(2)}，未检查转写）"
        return f"有响应（{m.group(1)}）"
    m = re.match(r"^not running \((.*)\)$", status)
    if m:
        return f"未运行（{m.group(1)}）"
    if status.startswith("REFUSED: "):
        return "已拒绝：" + status[len("REFUSED: ") :]
    return status


CODEX_SIGN_IN_HINT = "请在终端运行 `codex login` 并选择 Sign in with ChatGPT。"
CODEX_INSTALL_HINT = (
    "Freefall 找不到受信任的 Codex CLI。请自行安装（见 developers.openai.com/codex），运行 `codex login`，"
    "或把 codex_bin / FREEFALL_CODEX_BIN 设为它的绝对路径。"
)

_ACCOUNT_STATES = {
    "signed in": "已登录",
    "signed in with an API key": "已用 API 密钥登录",
    "not signed in": "未登录",
    "sign-in state unknown": "登录状态未知",
    "not found": "未找到",
    "no answer within 5 s": "5 秒内无响应",
}

_ACCOUNT_ROUTES = {
    "provider chatgpt: (no API key)": "provider 写 chatgpt:（无需 API 密钥）",
    "an Anthropic API key (other apps may not use a Claude plan)": "Anthropic API 密钥（其他应用不能使用 Claude 套餐）",
    "a Gemini API key (no Antigravity route yet)": "Gemini API 密钥（暂不支持 Antigravity 路线）",
}


def accounts_line(line: str) -> str:
    """One `accounts.summary` line ("Claude (claude): not signed in") in Chinese."""
    head, sep, route = line.rpartition("; use ")
    if not sep:
        head, route = line, ""
    who, colon, state = head.partition(": ")
    state_zh = _ACCOUNT_STATES.get(state)
    if not colon or state_zh is None:
        return line
    out = f"{who}：{state_zh}"
    if route:
        out += f"；可用 {_ACCOUNT_ROUTES.get(route, route)}"
    return out


_RESULT_STATUSES = {
    "done": "完成",
    "asked": "等待回答",
    "max_turns": "达到轮数上限",
    "stopped": "已停止",
    "error": "出错",
    "unverified": "未通过验证",
    "timeout": "超时",
    "stuck": "卡住",
}


def result_status(status: str) -> str:
    """A task status value for the Chinese terminal (protocol values stay English)."""
    return _RESULT_STATUSES.get(status, status)
