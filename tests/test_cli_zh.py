"""Chinese terminal output for the CLI when stt_language is zh.

English stays the default (the other CLI tests assert it); with a Chinese
spoken language `freefall doctor`, `run`, `replay` and `notes` print Chinese.
Machine-read output (speech-model lines, --json, the `brain python:` line)
stays English."""

import json
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

from freefall import cli
from freefall.brain import timing_table
from freefall.clock import ActionTiming
from freefall.config import Config


ALL_OK = [
    ("Screen Recording", "ok", "capture"),
    ("Input Monitoring", "ok", "user-input interrupt, Esc x2"),
    ("Post events", "ok", "--live injection"),
    ("Accessibility", "ok", "AX inspect, --live injection"),
    ("Microphone", "ok", "--voice"),
]


def _doctor(monkeypatch, cfg, perms=ALL_OK):
    monkeypatch.setattr(cli, "_config_from_args", lambda args: cfg)
    monkeypatch.setattr(cli, "_perm_checks", lambda: perms)
    monkeypatch.setattr(cli, "_local_servers", AsyncMock(return_value=[]))
    monkeypatch.setattr(cli, "_port_open", lambda *args: True)
    monkeypatch.setattr(cli, "app_selection", lambda: (None, None))
    monkeypatch.setattr(cli, "chatgpt_plan_check", lambda cfg: ("未找到 Codex CLI", None))
    monkeypatch.setattr(cli, "agent_accounts_check", lambda: [])

    from freefall.capture import displays

    monkeypatch.setattr(displays, "list_displays", lambda: [])
    monkeypatch.setattr(displays, "cursor_position", lambda: (0, 0))


def test_doctor_prints_chinese(monkeypatch, capsys):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    cfg = Config(provider="deepseek:deepseek-flash", decider="local", stt_language="zh")
    _doctor(monkeypatch, cfg)

    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "权限（授予运行本终端的应用）：" in out
    assert "屏幕录制  正常  捕获屏幕" in out
    assert "显示器：" in out
    assert "模型厂商密钥（只显示环境变量名，绝不打印密钥内容）：" in out
    assert "已找到（$DEEPSEEK_API_KEY）" in out
    assert "本地 OpenAI 兼容服务：" in out
    assert "当前配置：provider=deepseek:deepseek-flash decider=local stt=deepseek:asr" in out
    assert "当前模型：deepseek:deepseek-flash。它的密钥 DEEPSEEK_API_KEY 可用" in out
    assert "本机大脑 127.0.0.1:8765：运行中" in out
    assert "指针通道：关闭" in out
    assert "语音（语音转文字）：deepseek:asr，音频将发送到 https://api.deepseek.com，语言 中文" in out
    assert "ChatGPT 套餐：未找到 Codex CLI" in out
    assert "一切正常" in out
    for english in ("Permissions (", "All good", "To fix", "Provider keys", "Pointer lane"):
        assert english not in out


def test_doctor_chinese_fixes(monkeypatch, capsys):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    cfg = Config(provider="deepseek:deepseek-flash", decider="local", stt_language="zh")
    perms = [("Screen Recording", "MISSING", "capture")] + [p for p in ALL_OK if p[0] != "Screen Recording"]
    _doctor(monkeypatch, cfg, perms)

    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "待修复（1）：" in out
    assert "屏幕录制 未开启，Freefall 看不到屏幕，模型拿不到画面。" in out
    assert "系统设置 > 隐私与安全性 > 录屏与系统录音" in out
    assert "All good" not in out


def test_doctor_fixes_in_chinese(monkeypatch):
    for name in (
        "DEEPSEEK_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "CLAUDE_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENROUTER_API_KEY",
        "TYPESAFE_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    perms = [("Screen Recording", "MISSING", ""), ("Accessibility", "ok", ""), ("Microphone", "DENIED", "")]
    fixes = cli.doctor_fixes(perms, set(), set(), Config(stt_language="zh"), host_app="终端")
    text = "\n".join(fixes)
    assert "屏幕录制 未开启" in text and "系统设置 > 隐私与安全性 > 录屏与系统录音" in text
    assert "终端 的麦克风权限被拒绝" in text
    assert "无法连接到任何模型" in text and "DEEPSEEK_API_KEY" in text and "fake:demo" in text

    # A key for another vendor: name the missing one and the ready alternative.
    fixes = cli.doctor_fixes(ALL_OK, {"openrouter"}, set(), Config(stt_language="zh"))
    text = "\n".join(fixes)
    assert "当前配置的模型 deepseek:deepseek-flash 需要 DEEPSEEK_API_KEY" in text
    assert "--provider openrouter:google/gemini-3.1-flash-lite" in text

    # A local server that is not serving: say where and how to start it.
    cfg = Config(provider="ollama:llama3", decider="local", stt_language="zh")
    fixes = cli.doctor_fixes(ALL_OK, {"deepseek"}, set(), cfg)
    text = "\n".join(fixes)
    assert "运行在 Ollama 上" in text and "ollama serve" in text

    # The app's own key is missing: every request in the app fails.
    cfg = Config(provider="deepseek:deepseek-flash", decider="local", stt_language="zh")
    fixes = cli.doctor_fixes(ALL_OK, {"deepseek"}, {"ollama"}, cfg, app=("DeepSeek", False))
    text = "\n".join(fixes)
    assert "Freefall.app 使用 DeepSeek，它需要 DEEPSEEK_API_KEY" in text


def test_doctor_notes_chinese(monkeypatch):
    for name in ("OPENAI_API_KEY",):
        monkeypatch.delenv(name, raising=False)
    notes = cli.doctor_notes(Config(stt_language="zh", decider="openai:gpt-6-luna"))
    assert notes and "安全检查器 openai:gpt-6-luna 没有密钥" in notes[0]
    assert "离线的 'local' 检查器" in notes[0]


def test_selected_key_report_chinese(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    cfg = Config(provider="openrouter:x/y", stt_language="zh")
    lines = cli.selected_key_report(cfg, "DeepSeek", True)
    text = "\n".join(lines)
    assert "当前模型：openrouter:x/y。失败：本终端没有设置它的密钥 OPENROUTER_API_KEY" in text
    assert "Freefall.app 使用 DeepSeek。它的密钥 DEEPSEEK_API_KEY 已保存在钥匙串中" in text

    lines = cli.selected_key_report(Config(provider="fake:demo", stt_language="zh"), "Demo", True)
    text = "\n".join(lines)
    assert "当前模型：fake:demo（不需要密钥）" in text
    assert "Freefall.app 使用 Demo，不需要密钥。" in text


def test_pointer_voice_and_plan_checks_chinese(monkeypatch):
    from freefall.point import PointerError

    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    cfg = Config(stt="deepseek:asr", stt_language="zh")
    assert cli.pointer_check(cfg)[0].startswith("关闭（可选：设置 FREEFALL_POINTER=dexter")
    pointed = Config(stt_language="zh", pointer="dexter", dexter_url="ws://127.0.0.1:8770/ws")

    async def refuse(url, key):
        raise PointerError("refused")

    line, fix = cli.pointer_check(pointed, probe=refuse)
    assert line.startswith("无法连接：refused") and "dexter-server" in fix

    line, fix = cli.voice_check(cfg)
    assert line == "deepseek:asr，音频将发送到 https://api.deepseek.com，语言 中文"
    assert fix is None

    line, fix = cli.chatgpt_plan_check(
        Config(provider="fake:demo", stt_language="zh"), find=lambda cfg: None, status=lambda codex: "chatgpt"
    )
    assert "未找到 Codex CLI" in line and fix is None
    line, fix = cli.chatgpt_plan_check(
        Config(provider="chatgpt:", stt_language="zh"),
        find=lambda cfg: "/opt/codex",
        status=lambda codex: "signed-out",
    )
    assert line.startswith("Codex CLI 位于 /opt/codex，未登录")
    assert "已选用 ChatGPT 套餐" in fix and "codex login" in fix


def test_cli_i18n_tables():
    from freefall import cli_i18n as t

    assert t.perm_row("Screen Recording", "MISSING", "capture") == ("屏幕录制", "未开启", "捕获屏幕")
    assert t.perm_row("Microphone", "DENIED", "--voice") == ("麦克风", "已拒绝", "--voice 语音输入")
    assert t.perm_panel("Accessibility")[0] == "辅助功能"
    assert t.local_status("reachable at http://localhost:11434/v1 (3 models)") == (
        "可连接 http://localhost:11434/v1（3 个模型）"
    )
    assert t.local_status("not running (http://localhost:1234/v1)") == "未运行（http://localhost:1234/v1）"
    assert t.local_status("misconfigured: bad") == "配置错误：bad"
    assert t.local_status("HTTP 500 (http://x/v1)") == "HTTP 500（http://x/v1）"
    assert t.accounts_line("Claude (claude): not signed in") == "Claude (claude)：未登录"
    assert t.accounts_line("ChatGPT (codex): signed in; use provider chatgpt: (no API key)") == (
        "ChatGPT (codex)：已登录；可用 provider 写 chatgpt:（无需 API 密钥）"
    )
    assert t.accounts_line(
        "Claude (claude): signed in with an API key; use an Anthropic API key (other apps may not use a Claude plan)"
    ) == ("Claude (claude)：已用 API 密钥登录；可用 Anthropic API 密钥（其他应用不能使用 Claude 套餐）")
    assert t.language_label("zh") == "中文" and t.language_label("zh-CN") == "中文"
    assert t.language_label("es") == "西班牙语" and t.language_label("xx") == "xx"
    assert t.result_status("done") == "完成" and t.result_status("unverified") == "未通过验证"
    assert t.zh_for(SimpleNamespace(stt_language="zh")) and not t.zh_for(SimpleNamespace(stt_language=""))


def test_timing_table_chinese_header():
    t = ActionTiming(1, 1, "click 1 2", frame_t=0.0, dispatched_t=0.4)
    zh_rows = timing_table([t], zh=True).splitlines()
    en_rows = timing_table([t]).splitlines()
    assert zh_rows[0].split()[1] == "命令"
    assert en_rows[0].split()[1] == "command"
    assert "click 1 2" in zh_rows[2]


def test_run_prints_chinese(monkeypatch, tmp_path, capsys):
    from freefall.providers.fake import FakeProvider
    from test_voice_local import _fake_capture

    _fake_capture(monkeypatch)
    planner = FakeProvider(script='click 10 10\ndone "ok"\n')
    monkeypatch.setattr("freefall.providers.get_provider", lambda *_: planner)
    cfg = Config(
        provider="fake:scripted",
        decider="fake",
        data_dir=str(tmp_path),
        runs_dir=str(tmp_path / "runs"),
        max_turns=3,
        stt_language="zh",
    )
    monkeypatch.setattr(cli, "load_config", lambda *_: cfg)
    assert cli.main(["run", "--text", "打开下载文件夹", "--no-tap"]) == 0
    out = capsys.readouterr().out
    assert "试运行（不注入任何输入）" in out
    assert "任务：打开下载文件夹" in out
    assert re.search(r"结果：完成（\d+ 轮，\d+ 条命令）", out)
    assert "各动作耗时（ms）：obs=观察 net=传输 inf=推理" in out
    assert "命令" in out and "click 10 10" in out
    assert "捕获：" in out
    assert "日志：" in out
    for english in ("dry-run (nothing is injected)", "task: ", "result: done", "Per-action clocks", "log: "):
        assert english not in out


def test_empty_run_request_in_chinese(monkeypatch, tmp_path, capsys):
    cfg = Config(provider="ollama:test", stt_language="zh", data_dir=str(tmp_path), runs_dir=str(tmp_path))
    monkeypatch.setattr(cli, "load_config", lambda *_: cfg)
    monkeypatch.setattr(cli, "_run_async", AsyncMock(return_value=0))
    assert cli.main(["run", "--provider", "ollama:test"]) == 2
    assert "没有任务：请传入 --text 或 --voice/--voice-file" in capsys.readouterr().out


def test_live_confirmation_in_chinese(monkeypatch, tmp_path, capsys):
    from freefall.safety import terminal

    cfg = Config(provider="ollama:test", decider="local", stt_language="zh")
    monkeypatch.setattr(cli, "load_config", lambda *_: cfg)
    monkeypatch.setattr(cli, "_run_async", AsyncMock(return_value=0))
    asked = []

    def answer(prompt):
        asked.append(prompt)
        return "live"

    monkeypatch.setattr(terminal, "ask_line", answer)
    assert cli.main(["run", "--live", "--text", "你好"]) == 0
    out = capsys.readouterr().out
    assert "LIVE 模式会移动你的鼠标并在这台电脑上输入文字。连按两次 Esc 可停止。" in out
    assert asked == ["输入 live 后回车继续："]

    def no_terminal(prompt):
        raise EOFError

    monkeypatch.setattr(terminal, "ask_line", no_terminal)
    assert cli.main(["run", "--live", "--text", "你好"]) == 2
    assert "已中止：没有可用于输入确认的终端；可用 --yes-live 跳过确认" in capsys.readouterr().out


def test_replay_prints_chinese(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("FREEFALL_STT_LANGUAGE", "zh")
    path = tmp_path / "run.jsonl"
    timing = ActionTiming(1, 1, 'say "hello"', frame_t=0.0, dispatched_t=0.4)
    events = [
        {"t": 0, "type": "session", "provider": "fake:offline", "decider": "local", "live": False},
        {"t": 0.1, "type": "turn", "turn": 1, "frame_seq": 1},
        {"t": 0.4, "type": "timing", **timing.to_dict()},
        {
            "t": 0.5,
            "type": "run_done",
            "status": "done",
            "summary": "verified complete by step_done (p=0.90) without another planner turn",
        },
    ]
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")

    assert cli.main(["replay", str(path)]) == 0
    out = capsys.readouterr().out
    assert f"回放 {path}" in out
    assert "会话：provider=fake:offline decider=local live=False" in out
    assert "第 1 轮，画面 #1" in out
    assert "完成：已通过验证（step_done p=0.90）" in out
    assert "命令" in out and 'say "hello"' in out

    empty = tmp_path / "empty"
    empty.mkdir()
    assert cli.main(["replay", str(empty)]) == 1
    assert f"{empty} 中没有运行记录" in capsys.readouterr().out


def test_notes_prints_chinese(monkeypatch, tmp_path, capsys):
    from freefall.app_notes import MAX_LINES

    cfg = Config(stt_language="zh", data_dir=str(tmp_path))
    monkeypatch.setattr(cli, "load_config", lambda *_: cfg)
    monkeypatch.setattr(cli, "_running_apps", lambda: [])

    assert cli.main(["notes", "add", "TestApp", "say hi"]) == 0
    assert f"TestApp：1/{MAX_LINES} 条备注" in capsys.readouterr().out

    assert cli.main(["notes", "list"]) == 0
    out = capsys.readouterr().out
    assert "TestApp:" in out and "  - say hi" in out and "保存在" in out

    assert cli.main(["notes", "remove", "TestApp"]) == 0
    assert "已删除 TestApp 的备注" in capsys.readouterr().out
    assert cli.main(["notes", "remove", "TestApp"]) == 1
    assert "TestApp 没有备注" in capsys.readouterr().out

    assert cli.main(["notes", "clear"]) == 0
    assert "已删除所有应用备注" in capsys.readouterr().out
    assert cli.main(["notes", "list"]) == 0
    assert "还没有应用备注" in capsys.readouterr().out
