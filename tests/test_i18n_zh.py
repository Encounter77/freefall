"""Chinese brain text when the spoken language (stt_language) is Chinese.

English stays the default (and what the existing protocol tests assert);
with `stt_language = "zh"` the state labels, task notes, error messages and
instant-command reasons the brain sends the client (and the CLI prints) are
Chinese. Protocol values (task states, command syntax) stay English."""

import asyncio
from types import SimpleNamespace

from freefall import i18n
from freefall.brain.loop import RunResult
from freefall.server.session import Session, failure_message, failure_note


def test_is_zh():
    assert i18n.is_zh("zh") and i18n.is_zh("zh-CN") and i18n.is_zh("zh_CN")
    assert not i18n.is_zh("") and not i18n.is_zh(None) and not i18n.is_zh("en")
    assert not i18n.is_zh("not a code")


def test_labels():
    assert i18n.label("Listening", True) == "聆听中"
    assert i18n.label("Thinking", True) == "思考中"
    assert i18n.label("Working", True) == "执行中"
    assert i18n.label("Waiting for you", True) == "等你确认"
    assert i18n.label("Paused", True) == "已暂停"
    assert i18n.label("Listening", False) == "Listening"


def test_session_label_emits_chinese_but_keeps_english_status():
    s = object.__new__(Session)
    s.status = "Listening"
    s.held = set()
    s.cfg = SimpleNamespace(stt_language="zh")
    out = []

    async def emit(kind, **data):
        out.append((kind, data))

    s.emit = emit
    asyncio.run(s.label("Thinking"))
    assert out == [("computer.label.updated", {"label": "思考中"})]
    assert s.status == "Thinking"

    s.cfg = SimpleNamespace(stt_language="")
    asyncio.run(s.label("Working"))
    assert out[-1] == ("computer.label.updated", {"label": "Working"})


def test_failure_messages_in_chinese():
    assert failure_message(RunResult("max_turns", turns=6), zh=True) == "尝试 6 轮后仍未完成，已停止"
    assert failure_message(RunResult("max_turns", turns=1)) == "Stopped after 1 turn without finishing"
    assert failure_message(RunResult("timeout"), zh=True) == "任务超时"
    assert failure_message(RunResult("stuck"), zh=True) == "已停止：相同的操作反复执行且没有进展"
    assert failure_message(RunResult("stopped", summary="command failed or denied"), zh=True) == "任务已停止：command failed or denied"
    assert failure_message(RunResult("stopped"), zh=True) == "任务已停止"
    assert failure_message(RunResult("error", error="boom"), zh=True) == "任务失败：boom"
    assert failure_message(RunResult("error", error="boom", failed_model="deepseek:deepseek-flash"), zh=True) == (
        "模型调用失败（deepseek:deepseek-flash）：boom")
    assert failure_message(RunResult("unverified"), zh=True) == "任务结束但未通过验证"
    # English stays the default
    assert failure_message(RunResult("timeout")) == "Task exceeded its time limit"


def test_failure_note_and_done_note():
    r = RunResult("unverified", summary="已打开 设置")
    assert failure_note(r, "x", zh=True) == "未验证：已打开 设置"
    assert failure_note(r, "x") == "Not verified: 已打开 设置"
    assert i18n.done_note("verified complete by step_done (p=0.90) without another planner turn", True) == "已通过验证（step_done p=0.90）"
    assert i18n.done_note("done", True) == "完成"
    assert i18n.done_note("done", False) == "done"


def test_no_frames_and_instant_errors():
    assert i18n.no_frames("zh").startswith("没有获取到屏幕画面")
    assert i18n.no_frames("").startswith("no frames captured")
    assert i18n.instant_error("open_not_found", "no app", True) == "找不到这个名字的 App 或文件夹"
    assert i18n.instant_error("open_not_found", "no app", False) == "no app"

