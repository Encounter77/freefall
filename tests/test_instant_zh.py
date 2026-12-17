"""Chinese instant commands: the same Intents as the English grammar, matched
whole-utterance so a real task ("向下滚动并点击确定") still goes to the model."""

from freefall.instant import DEFAULT_NOTCHES, NOTCH_PX, Intent, match, plan


def zh(text, **kw):
    kw.setdefault("platform", "macos")
    return match(text, **kw)


def test_scroll_notches():
    assert zh("向下滚动") == Intent("scroll", dy=DEFAULT_NOTCHES * NOTCH_PX)
    assert zh("向上滚") == Intent("scroll", dy=-DEFAULT_NOTCHES * NOTCH_PX)
    assert zh("往下滚 5 次") == Intent("scroll", dy=5 * NOTCH_PX)
    assert zh("向下滚五下") == Intent("scroll", dy=5 * NOTCH_PX)
    assert zh("往下滚一点") == Intent("scroll", dy=NOTCH_PX)
    assert zh("向下滚很多") == Intent("scroll", dy=8 * NOTCH_PX)


def test_scroll_pages():
    assert zh("向下滚两页") == Intent("scroll", pages=2.0)
    assert zh("向下滚半页") == Intent("scroll", pages=0.5)
    assert zh("向上滚一页") == Intent("scroll", pages=-1.0)
    assert zh("下一页") == Intent("scroll", pages=1.0)
    assert zh("上一页") == Intent("scroll", pages=-1.0)
    assert zh("向下翻页") == Intent("scroll", pages=1.0)


def test_plan_scroll_lines():
    lines = plan(zh("向下滚两页"), 1280, 720, (100, 100))
    assert lines == ["scroll 100 100 0 1224"]


def test_repeat_within_window():
    now = 100.0
    last = (95.0, 0, 360)
    assert zh("再来一次", last_scroll=last, now=now) == Intent("repeat", dx=0, dy=360, scale=1.0)
    assert zh("再滚一点", last_scroll=last, now=now) == Intent("repeat", dx=0, dy=360, scale=0.5)
    assert zh("再来一次", last_scroll=(80.0, 0, 360), now=now) is None
    assert zh("再来一次", now=now) is None


def test_click_family():
    assert zh("点击") == Intent("click")
    assert zh("双击") == Intent("click", count=2)
    assert zh("右击") == Intent("click", button="right")


def test_zoom_and_tabs():
    assert zh("放大") == Intent("press", keys=("cmd", "="))
    assert zh("缩小一点") == Intent("press", keys=("cmd", "-"))
    assert zh("下一个标签") == Intent("press", keys=("control", "tab"))
    assert zh("上一个标签页") == Intent("press", keys=("control", "shift", "tab"))


def test_browser_shortcuts_need_a_browser():
    chrome = "Google Chrome"
    assert zh("刷新", app=chrome) == Intent("press", keys=("cmd", "r"))
    assert zh("刷新", app=None) is None
    assert zh("返回", app=chrome) == Intent("press", keys=("cmd", "["))
    assert zh("撤销", app=None) == Intent("press", keys=("cmd", "z"))


def test_type_needs_quotes_or_colon():
    assert zh("输入：你好，世界") == Intent("type", text="你好，世界")
    assert zh("输入“下午三点开会”") == Intent("type", text="下午三点开会")
    assert zh('键入 "hello world"') == Intent("type", text="hello world")
    assert zh("输入你好") is None  # no quotes: could be a task ("输入密码")


def test_open_names_and_folders():
    assert zh("打开微信") == Intent("open", text="微信")
    assert zh("帮我打开 Safari 吧") == Intent("open", text="Safari")
    assert zh("打开下载文件夹") == Intent("open", text="Downloads")
    assert zh("打开“备忘录”") == Intent("open", text="备忘录")
    assert zh("打开设置") == Intent("open", text="系统设置")


def test_task_sentences_go_to_the_model():
    assert zh("向下滚动并点击确定") is None
    assert zh("打开微信给张三发消息") is None
    assert zh("放大照片") is None
    assert zh("输入密码并发送") is None
    assert zh("帮我搜一下今天天气") is None


def test_politeness_and_trailing_punctuation():
    assert zh("请向下滚动。") == Intent("scroll", dy=DEFAULT_NOTCHES * NOTCH_PX)
    assert zh("帮我点击吧") == Intent("click")
    assert zh("麻烦你缩小一下") == Intent("press", keys=("cmd", "-"))


def test_english_still_matches():
    assert zh("scroll down") == Intent("scroll", dy=DEFAULT_NOTCHES * NOTCH_PX)
    assert zh("click") == Intent("click")


def test_chinese_browsers_are_browsers():
    from freefall.instant import is_browser

    for name in ("夸克", "QQ浏览器", "360安全浏览器", "UC浏览器", "搜狗浏览器"):
        assert is_browser(name), name
    assert not is_browser("备忘录")
