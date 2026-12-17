"""Chinese text the brain sends the user when the spoken language is Chinese.

The app's own UI is localized separately (zh-Hans Localizable.strings in
app/). This module covers what the brain sends the client — state labels,
task notes, error messages — and the task errors a terminal run prints:
English by default, Chinese when the configured spoken language
(`stt_language`) is zh. Protocol values (task states, command lines, the
label codes compared in code) stay English and are translated only when
emitted.
"""

from __future__ import annotations

import re

from .audio.stt import normalize_language

_LABELS = {
    "Listening": "聆听中",
    "Thinking": "思考中",
    "Working": "执行中",
    "Waiting for you": "等你确认",
    "Paused": "已暂停",
    "Done": "完成",
    "Error": "出错",
}

_INSTANT_ERRORS = {
    "open_scheme_refused": "只支持 HTTP、HTTPS 链接和 mailto 草稿",
    "open_invalid_url": "请检查链接或邮箱地址",
    "open_not_found": "找不到这个名字的 App 或文件夹",
    "off_target_app": "当前会话只操作共享的目标 App",
    "stale_target": "屏幕内容已变化，请再试一次",
    "mode_unavailable": "该模式当前不可用",
    "guide_mode": "引导模式不会执行操作，请切换到后台或 Drive 模式",
}

NO_FRAMES = (
    "no frames captured (Screen Recording permission? The Mac app also holds frames while "
    "Accessibility is off or a focused password field cannot be hidden)"
)
NO_FRAMES_ZH = "没有获取到屏幕画面（屏幕录制权限？应用在辅助功能未开启、或无法隐藏当前密码框时也会暂停发送画面）"

_VERIFIED = re.compile(r"^verified complete by step_done \(p=([0-9.]+)\) without another planner turn$")

_DONE = {"done": "完成", "asked": "等待你的回答"}


def is_zh(lang: str | None) -> bool:
    """True when a spoken-language setting names Chinese (zh, zh-CN, ...)."""
    try:
        return normalize_language(lang) == "zh"
    except ValueError:
        return False


def label(value: str, zh: bool) -> str:
    """A state label for the client: canonical English, or Chinese for zh."""
    return _LABELS.get(value, value) if zh else value


def instant_error(code: str, default: str, zh: bool) -> str:
    """A plain reason an instant command did not run, in Chinese for zh."""
    return _INSTANT_ERRORS.get(code, default) if zh else default


def no_frames(lang: str | None) -> str:
    """The error of a run that never got a screen frame."""
    return NO_FRAMES_ZH if is_zh(lang) else NO_FRAMES


def done_note(summary: str, zh: bool) -> str:
    """The History note of a finished task, translated for zh."""
    if not zh:
        return summary
    m = _VERIFIED.match(summary)
    if m:
        return f"已通过验证（step_done p={m.group(1)}）"
    return _DONE.get(summary, summary)
