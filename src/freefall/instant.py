"""Instant commands: a small English grammar matched before any model call.

    open <app or folder>       -> open "<name>"
    scroll up|down [N]         -> scroll X Y 0 DY   (N notches of 3 lines, default 3)
    scroll down a [full] page | page down | scroll up 2 pages | half a page
                               -> scroll X Y 0 DY   (a page is 85% of the frame height)
    next tab | previous tab    -> press control+tab | press control+shift+tab
    zoom in | zoom out         -> press cmd+= | press cmd+-   (ctrl on Windows and Linux)
    find | open the find bar | go back | go forward | reload | new tab | undo
    (and Spanish: buscar en esta página, atrás, adelante, recargar, nueva pestaña, deshacer)
                               -> press cmd+f | cmd+[ | cmd+] | cmd+r | cmd+t | cmd+z
                                  (ctrl+f, alt+left, alt+right, ctrl+r, ctrl+t, ctrl+z off macOS)
                                  all but undo only in a known browser (is_browser)
    press <key chord>          -> press <chord>
    click | double click | right click   -> at the pointer
    type <text>                -> type "<text>"
    again | a little more      -> within 15 s of a scroll: the same scroll
                                  (a little more: half of it)
    another page | one more page -> the same scroll again within 15 s, else one page down

A match becomes ordinary command lines. The session runs them through the
safety gate and its mode (dry-run, background, drive) exactly like lines a
model wrote. Anything else, including a phrase that only looks like one of
these ("open the settings and turn on dark mode", "type a reply to Anna"),
returns None and goes to the model as before. No model, network or key is
needed for a match.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

from .act.keys import parse_combo
from .platforms import resolve_platform
from .commands import MAX_TYPE_CHARS, quote
from .commands import MAX_OPEN_CHARS as MAX_LINK_CHARS
from .open_links import instant_link, link_error

REPEAT_WINDOW_S = 15.0
NOTCH_PX = 120  # one scroll notch: 3 lines of 40 px in screenshot space
DEFAULT_NOTCHES = 3
MAX_NOTCHES = 30
MAX_OPEN_CHARS = 60
PAGE_FRACTION = 0.85  # a page: this much of the frame height, so a little context stays
MAX_PAGES = 10

# Words that make a phrase a task for the model rather than an instant command.
_TASKY = re.compile(
    r"\b(and|then|in|into|on|onto|to|with|for|from|at|about|after|before|until|so|that|which|if)\b|[,;:!?]", re.I
)
_ARTICLE = re.compile(r"^(a|an|the|my|some|this|that|new)\b", re.I)
_OPEN_NAME = re.compile(r"^[\w .'&+~/-]+$")
_POLITE = re.compile(r"^(?:please\s+|hey\s+freefall[,\s]+|freefall[,\s]+|can you\s+|could you\s+)+", re.I)
# For trailing words (also app, folder and key below), match only the last
# separator and strip the rest. On a miss, \s+ retries at every space in a run.
_PLEASE_SUFFIX = re.compile(r"\splease[.!]*$", re.I)
_SCROLL = re.compile(
    r"^scroll\s+(up|down)(?:\s+(?:by\s+)?(\d{1,3})(?:\s+(?:times|notches|steps|lines))?|\s+(a\s+(?:little\s+)?bit|a\s+little|a\s+lot|more))?$",
    re.I,
)
_NUM = {"a": 1, "one": 1, "1": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_PAGE_SCROLL = re.compile(
    r"^(?:scroll|go|move)\s+(up|down)\s+(?:by\s+)?"
    r"(?:(half)\s+(?:a\s+|of\s+a\s+)?|(a|one|two|three|four|five|\d{1,2})\s+(?:full\s+|whole\s+|entire\s+)?)"
    r"(?:page|screen)s?$",
    re.I,
)
_PAGE_KEY = re.compile(r"^page\s+(up|down)$", re.I)
_ANOTHER_PAGE = re.compile(r"^(?:another|one\s+more|next)\s+(?:full\s+)?(?:page|screen)$|^another(?:\s+one)?$", re.I)
_TAB = re.compile(r"^(?:(?:go|switch)\s+to\s+)?(?:the\s+)?(next|previous|prev)\s+tab$", re.I)
_ZOOM = re.compile(r"^zoom\s+(in|out)$", re.I)
_CLICK = re.compile(r"^(?:(double|right)[\s-]+)?click(?:\s+(?:here|there|it|that))?$", re.I)
# Common app shortcuts, English and Spanish, by exact phrasing only: anything
# longer ("find Jev on this page", "go back to the inbox") goes to the model.
# Each is one key chord, so nothing is typed and no text field is involved.
_SHORTCUT_PHRASES = {
    "find": (
        r"find|find\s+(?:on|in)\s+(?:this\s+|the\s+)?page|(?:open|show)\s+(?:the\s+)?find(?:\s+bar)?"
        r"|search\s+(?:on\s+)?(?:this|the)\s+page"
        r"|abr[ea]\s+(?:la\s+)?barra\s+de\s+b[uú]squeda|buscar\s+en\s+(?:la|esta)\s+p[aá]gina"
    ),
    "back": r"(?:go\s+)?back|go\s+back\s+a\s+page|(?:ir\s+)?atr[aá]s|vuelve\s+atr[aá]s|volver(?:\s+atr[aá]s)?|regresar",
    "forward": r"go\s+forward|(?:ir\s+)?adelante|avanzar",  # a bare "forward" could mean an email
    "reload": (
        r"(?:reload|refresh)(?:\s+(?:the|this)\s+page)?"
        r"|(?:recarga|recargar|actualiza|actualizar)(?:\s+(?:la|esta)\s+p[aá]gina)?"
    ),
    "new_tab": r"(?:open\s+)?(?:a\s+)?new\s+tab|(?:abr[ea]\s+)?(?:una\s+)?nueva\s+pesta[nñ]a",
    "undo": r"undo(?:\s+(?:that|it|this))?|deshac(?:er|e)(?:\s+eso)?",
}
_SHORTCUT = re.compile("^(?:" + "|".join(f"(?P<{name}>{rx})" for name, rx in _SHORTCUT_PHRASES.items()) + ")$", re.I)
# These keys mean something else outside a browser: cmd+r is Run in Xcode and
# Reply in Mail, cmd+[ outdents in code editors, cmd+t opens the Fonts panel
# in Mail, cmd+f finds in the source, not on a page. They run locally only
# when the app input goes to is a known browser; anywhere else (or when the
# brain does not know the app) the phrase goes to the model. Undo is global.
BROWSER_ONLY = frozenset({"find", "back", "forward", "reload", "new_tab"})
# Browser app names as the clients report them (macOS localizedName, the
# Windows and Linux target's name), lowercased, without ".exe".
_BROWSER_NAMES = frozenset(
    {
        "chrome",
        "msedge",
        "edge",
        "arc",
        "orion",
        "zen",
        "zen browser",
        "duckduckgo",
        "librewolf",
        "waterfox",
        "floorp",
        "vivaldi",
        "sigmaos",
        "dia",
        "comet",
        "thorium",
        "yandex",
        "whale",
        "naver whale",
        "epiphany",
        "gnome web",
        "konqueror",
        # Chinese browsers: macOS shows the localized app name, Windows the exe name.
        "quark",
        "夸克",
        "qq浏览器",
        "qqbrowser",
        "360安全浏览器",
        "360极速浏览器",
        "360极速浏览器x",
        "uc浏览器",
        "搜狗浏览器",
        "搜狗高速浏览器",
        "百度浏览器",
        "2345加速浏览器",
    }
)
# Families with channels and editions: "Google Chrome Canary", "Firefox
# Developer Edition", "Safari Technology Preview", "Microsoft Edge Beta".
_BROWSER_FAMILY = re.compile(
    r"^(?:google\s+chrome|chromium|microsoft\s+edge|mozilla\s+firefox|firefox|safari|brave(?:\s+browser)?|opera)"
    r"(?:\s.*)?$"
)


def is_browser(app: str | None) -> bool:
    """True when `app` (a reported or target app name) is a known web browser."""
    if not isinstance(app, str):
        return False
    name = re.sub(r"\.exe$", "", app.strip().lower()).strip()
    return name in _BROWSER_NAMES or bool(_BROWSER_FAMILY.match(name))


def _shortcut_keys(name: str, platform: str | None) -> tuple[str, ...]:
    mac = resolve_platform(platform) == "macos"
    if name == "back":
        return ("cmd", "[") if mac else ("alt", "left")
    if name == "forward":
        return ("cmd", "]") if mac else ("alt", "right")
    key = {"find": "f", "reload": "r", "new_tab": "t", "undo": "z"}[name]
    return ("cmd" if mac else "control", key)


_REPEAT = re.compile(
    r"^(?:(again|once\s+more|one\s+more\s+time|keep\s+going|keep\s+scrolling|scroll\s+more|more)"
    r"|((?:a\s+)?(?:little|tiny|bit|wee)(?:\s+bit)?\s+more))$",
    re.I,
)


# ------------------------------------------------------------------ Chinese
# Whole-utterance Chinese phrases, mapped onto the same Intents as English.
# A phrase with a task in it ("向下滚动并点击确定") matches nothing and goes
# to the model; only the verb and its object are read here.
_ZH_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_ZH_POLITE = re.compile(r"^(?:请(?:你)?|麻烦(?:你)?|帮我|能不能|可以帮我|可以)\s*")
_ZH_DROP_TAIL = re.compile(r"(?:[。.，,！!？?~～；;：:…\s]+|吧|呗|好吗|行吗|谢谢)+$")
_ZH_TASKY = re.compile(
    r"并且?|然后|之后|接着|再把?|把|给|跟|告诉|搜索|搜一下|查一下|查找|看一下|看看|发给|回复|"
    r"[，,。.？?！!；;：:、]"
)
_ZH_DIRS = {"向上": -1, "往上": -1, "上": -1, "向下": 1, "往下": 1, "下": 1}
_ZH_DIGIT = r"[0-9零一二两三四五六七八九十]{1,3}"
_ZH_DIR_RE = r"(向上|往上|向下|往下|上|下)"
_ZH_NUMERALS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_ZH_SCROLL_BARE = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?$")
_ZH_SCROLL_FEW = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?\s*(?:一点点|一点|一些|一下)$")
_ZH_SCROLL_LOT = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?\s*(?:很多|好多|一大段|一大截|一大块|多点|多一些)$")
_ZH_SCROLL_N = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?\s*({_ZH_DIGIT})\s*(?:次|行|下|格)$")
_ZH_SCROLL_HALF = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?\s*半(?:页|屏)$")
_ZH_SCROLL_ONE = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?\s*(?:一整页|整页|一页|一整屏|整屏|一屏|全页)$")
_ZH_SCROLL_PAGES = re.compile(rf"^{_ZH_DIR_RE}滚(?:动)?\s*({_ZH_DIGIT})\s*(?:整|全)?页$")
_ZH_PAGE_DOWN = re.compile(r"^(?:下一页|下页|下一屏|翻页|翻一页|向下翻(?:一)?页|往下翻(?:一)?页|下翻(?:一)?页)$")
_ZH_PAGE_UP = re.compile(r"^(?:上一页|上页|上一屏|向上翻(?:一)?页|往上翻(?:一)?页|上翻(?:一)?页)$")
_ZH_TAB = re.compile(r"^(下一|上一)(?:个)?(?:标签|标签页|页签|选项卡)$")
_ZH_ZOOM_IN = re.compile(r"^放大(?:一下|一点|一些)?$")
_ZH_ZOOM_OUT = re.compile(r"^缩小(?:一下|一点|一些)?$")
_ZH_CLICK = re.compile(r"^(?:点击|单击|点一下|点这里|点这儿|点它|点这个)$")
_ZH_DOUBLE = re.compile(r"^(?:双击|双击一下)$")
_ZH_RIGHT = re.compile(r"^(?:右键点击|右击|点击右键|右键单击)$")
_ZH_REPEAT = re.compile(r"^(?:再来一次|再来一遍|再滚一次|再滚一遍|重复一次|重复|继续滚(?:动)?|接着滚(?:动)?)$")
_ZH_REPEAT_HALF = re.compile(
    r"^(?:再滚(?:动)?一?(?:点|些)|再多滚(?:动)?一?(?:点|些)|多滚(?:动)?一?(?:点|些)|"
    r"滚多一?(?:点|些)|再往下(?:滚)?一点|再往上(?:滚)?一点)$"
)
_ZH_TYPE_COLON = re.compile(r"^(?:输入|键入|打字)\s*[：:]\s*(.+)$")
_ZH_TYPE_BARE = re.compile(r"^(?:输入|键入|打字)\s*(.+)$")
_ZH_OPEN = re.compile(r"^打开\s*(.+)$")
_ZH_SHORTCUTS = (
    ("find", re.compile(r"^(?:页内)?查找(?:本页)?$|^页内搜索$|^搜索(?:本页|当前页)$|^查找(?:本页|当前页)$")),
    ("back", re.compile(r"^(?:返回|后退|后退一页|返回上一页|回到上一页)$")),
    ("forward", re.compile(r"^前进(?:一页)?$")),
    ("reload", re.compile(r"^(?:刷新|刷新页面|刷新本页|重新加载|重新加载页面)$")),
    ("new_tab", re.compile(r"^(?:(?:新建|打开新?)(?:一个)?新?标签页?|新标签页?)$")),
    ("undo", re.compile(r"^(?:撤销|撤消)$")),
)
_ZH_FOLDERS = {
    "下载": "Downloads", "下载文件夹": "Downloads",
    "桌面": "Desktop", "桌面文件夹": "Desktop",
    "文档": "Documents", "文稿": "Documents",
    "图片": "Pictures", "音乐": "Music", "影片": "Movies",
    "应用程序": "Applications", "应用程序文件夹": "Applications",
    "废纸篓": "Trash", "回收站": "Trash",
    "访达": "Finder",
}
_ZH_APP_ALIASES = {"设置": "系统设置", "系统偏好设置": "系统设置"}


def _zh_number(tok: str) -> int | None:
    if tok.isdigit():
        return int(tok)
    if not tok or any(c not in "零一二两三四五六七八九十" for c in tok):
        return None
    if "十" in tok:
        left, _, right = tok.partition("十")
        if len(left) > 1 or len(right) > 1:
            return None
        tens = _ZH_NUMERALS.get(left, 1) if left else 1
        ones = _ZH_NUMERALS.get(right, 0) if right else 0
        return tens * 10 + ones
    return _ZH_NUMERALS.get(tok) if len(tok) == 1 else None


def _zh_type(body: str) -> Intent | None:
    body = body.strip()
    if not body or len(body) > MAX_TYPE_CHARS or "\n" in body or "\r" in body or not body.isprintable():
        return None
    return Intent("type", text=body)


def _zh_open(rest: str) -> Intent | None:
    raw = rest.strip()
    q = _quoted(raw)
    if q is not None:
        name, limit = q.strip(), MAX_OPEN_CHARS
    else:
        if _ZH_TASKY.search(raw):
            return None
        name = re.sub(r"^(?:我的|这个|那个)\s*", "", raw).strip()
        limit = 20
    if name in _ZH_FOLDERS:
        name = _ZH_FOLDERS[name]
    elif q is None:
        name = re.sub(r"\s*(?:这个|那个)?(?:文件夹|应用|应用程序)$", "", name).strip()
        if name in _ZH_FOLDERS:
            name = _ZH_FOLDERS[name]
    name = _ZH_APP_ALIASES.get(name, name)
    if (
        not name
        or len(name) > limit
        or len(name.split()) > 4
        or not _OPEN_NAME.match(name)
        or name.lower() in {"tab", "window", "it", "this", "that", "up", "a new tab", "new tab"}
    ):
        return None
    return Intent("open", text=name)


def _match_zh(text: str, *, last_scroll=None, now=None, platform=None, app=None) -> Intent | None:
    s = text.strip()
    while (m := _ZH_POLITE.match(s)) and m.end() > 0:
        s = s[m.end():].lstrip()
    s = _ZH_DROP_TAIL.sub("", s).strip()
    if not s:
        return None

    def repeat(scale: float) -> Intent | None:
        if last_scroll is None or now is None:
            return None
        t, dx, dy = last_scroll
        if 0 <= now - t <= REPEAT_WINDOW_S and (dx or dy):
            return Intent("repeat", dx=dx, dy=dy, scale=scale)
        return None

    if _ZH_REPEAT.match(s):
        return repeat(1.0)
    if _ZH_REPEAT_HALF.match(s):
        return repeat(0.5)
    if m := _ZH_SCROLL_BARE.match(s):
        return Intent("scroll", dy=_ZH_DIRS[m.group(1)] * DEFAULT_NOTCHES * NOTCH_PX)
    if m := _ZH_SCROLL_FEW.match(s):
        return Intent("scroll", dy=_ZH_DIRS[m.group(1)] * NOTCH_PX)
    if m := _ZH_SCROLL_LOT.match(s):
        return Intent("scroll", dy=_ZH_DIRS[m.group(1)] * 8 * NOTCH_PX)
    if m := _ZH_SCROLL_N.match(s):
        n = _zh_number(m.group(2))
        return Intent("scroll", dy=_ZH_DIRS[m.group(1)] * n * NOTCH_PX) if n is not None and 1 <= n <= MAX_NOTCHES else None
    if m := _ZH_SCROLL_HALF.match(s):
        return Intent("scroll", pages=_ZH_DIRS[m.group(1)] * 0.5)
    if m := _ZH_SCROLL_ONE.match(s):
        return Intent("scroll", pages=float(_ZH_DIRS[m.group(1)]))
    if m := _ZH_SCROLL_PAGES.match(s):
        n = _zh_number(m.group(2))
        return Intent("scroll", pages=float(_ZH_DIRS[m.group(1)] * n)) if n is not None and 1 <= n <= MAX_PAGES else None
    if _ZH_PAGE_DOWN.match(s):
        return Intent("scroll", pages=1.0)
    if _ZH_PAGE_UP.match(s):
        return Intent("scroll", pages=-1.0)
    if m := _ZH_TAB.match(s):
        return Intent("press", keys=("control", "tab") if m.group(1) == "下一" else ("control", "shift", "tab"))
    if _ZH_ZOOM_IN.match(s):
        return Intent("press", keys=("cmd" if resolve_platform(platform) == "macos" else "control", "="))
    if _ZH_ZOOM_OUT.match(s):
        return Intent("press", keys=("cmd" if resolve_platform(platform) == "macos" else "control", "-"))
    if _ZH_CLICK.match(s):
        return Intent("click")
    if _ZH_DOUBLE.match(s):
        return Intent("click", count=2)
    if _ZH_RIGHT.match(s):
        return Intent("click", button="right")
    for name, rx in _ZH_SHORTCUTS:
        if rx.match(s):
            if name in BROWSER_ONLY and not is_browser(app):
                return None
            return Intent("press", keys=_shortcut_keys(name, platform))
    if m := _ZH_TYPE_COLON.match(s):
        return _zh_type(m.group(1))
    if m := _ZH_TYPE_BARE.match(s):
        q = _quoted(m.group(1).strip())
        return _zh_type(q) if q is not None else None
    if m := _ZH_OPEN.match(s):
        return _zh_open(m.group(1))
    return None



class InstantError(ValueError):
    """A matched command that cannot run here; the message is for the user."""


@dataclass(frozen=True)
class Intent:
    kind: str  # open | scroll | press | click | type | repeat
    text: str = ""  # open: the name; type: the text
    keys: tuple[str, ...] = ()
    dx: int = 0
    dy: int = 0
    button: str = "left"
    count: int = 1
    scale: float = 1.0  # repeat: 1 = again, 0.5 = a little more
    pages: float = 0.0  # scroll: signed pages (down > 0); plan() turns it into pixels of the frame


def _quoted(s: str) -> str | None:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'“":
        return s[1:-1]
    if len(s) >= 2 and s[0] == "“" and s[-1] == "”":
        return s[1:-1]
    return None


def match(
    text: str,
    *,
    last_scroll: tuple[float, int, int] | None = None,
    now: float | None = None,
    platform: str | None = None,
    app: str | None = None,
) -> Intent | None:
    """The instant command `text` asks for, or None (send it to the model).

    `last_scroll` is (time, dx, dy) of the last scroll that ran in this
    session; "again" and "a little more" match only within 15 s of it.
    `platform` (session.create; None: the brain's own OS): zoom uses ctrl off macOS.
    `app` is the app input goes to (the target app, else the frontmost app
    the client reports; None: unknown). Find, back, forward, reload and new
    tab match only when it is a known browser (BROWSER_ONLY).
    """
    if not isinstance(text, str) or "\n" in text.strip() or len(text) > MAX_TYPE_CHARS + 16:
        return None
    if _ZH_CJK.search(text):
        zh = _match_zh(text, last_scroll=last_scroll, now=now, platform=platform, app=app)
        if zh is not None:
            return zh
    # Do this before stripping sentence punctuation: a final dot or ! may
    # belong to the address. Keep multi-part requests on the planner path.
    request = _POLITE.sub("", text.strip())
    if please := _PLEASE_SUFFIX.search(request):
        request = request[: please.start()].rstrip().removesuffix(",")
    if match_open := re.fullmatch(r"open\s+(.+)", request, re.I):
        rest = match_open[1]
        quoted = _quoted(rest)
        if quoted is not None or not any(c.isspace() for c in rest):
            link = instant_link(quoted or rest)
            # A dictated sentence ends in a full stop: "Open Amazon.com."
            # Retry an unquoted bare name without one trailing period, and
            # keep the result only when it is an https link to a host with a
            # real TLD. Quoted addresses and anything with a path, query or
            # fragment keep the period, which may belong to the address.
            # App names win: "Notes." and "Safari.app." are no host, so they
            # stay app names below. The retry runs before accepting a
            # scheme-like reading ("example.org:8443." reads as a scheme).
            if (
                quoted is None
                and rest.endswith(".")
                and not any(c in rest for c in "/#?")
                and (link is None or not link.startswith("https://"))
            ):
                retry = instant_link(rest[:-1])
                if retry is not None and retry.startswith("https://"):
                    link = retry
            if link:
                return Intent("open", text=link)
    s = request.replace("’", "'").rstrip(" .!").strip()
    if not s:
        return None
    low = s.lower()
    # Split the verb on any whitespace run, not just a literal space: pasted
    # or dictated text may carry a tab or nonbreaking space after the verb
    # ("press\tcmd+t"), which must not send the command to the model (#422).
    verb_match = re.match(r"^(\S+)(?:\s+(.*))?$", s, re.S)
    if verb_match is None:
        return None
    verb = verb_match.group(1).lower()
    rest = (verb_match.group(2) or "").strip()

    # Quoted words are text to act on, never a shortcut ("search 'undo'").
    if not any(q in s for q in "\"'“”‘«»"):
        # Dictation and some keyboards send decomposed accents ("atra" plus a
        # combining acute), which the phrases below never match. Normalise
        # only this copy: the text that gets typed must stay as it was sent.
        m = _SHORTCUT.match(unicodedata.normalize("NFC", low).lstrip("¡¿").strip())
        if m and m.lastgroup:
            if m.lastgroup in BROWSER_ONLY and not is_browser(app):
                # Not here, and not as anything else either: "open the find
                # bar" must not become `open "find bar"`.
                return None
            return Intent("press", keys=_shortcut_keys(m.lastgroup, platform))

    if verb == "type" and rest:
        q = _quoted(rest)
        if q is not None:
            body = q
        else:
            # Unquoted: literal text only when it does not read like a task
            # ("type a reply to Anna" goes to the model; quote it to type it).
            body = rest
            if _ARTICLE.match(body) or _TASKY.search(body):
                return None
        if not body or len(body) > MAX_TYPE_CHARS or "\n" in body or not body.isprintable():
            return None
        return Intent("type", text=body)

    if verb == "open" and rest:
        name = re.sub(r"^(the|my)\s+", "", rest, flags=re.I).strip()
        name = re.sub(r"\s(app|application)$", "", name, flags=re.I).strip()
        name = re.sub(r"\sfolder$", "", name, flags=re.I).strip()
        if (
            not name
            or len(name) > MAX_OPEN_CHARS
            or len(name.split()) > 4
            or not _OPEN_NAME.match(name)
            or _ARTICLE.match(name)
            or _TASKY.search(name)
            or name.lower() in {"tab", "window", "it", "this", "that", "up", "a new tab", "new tab"}
        ):
            return None
        return Intent("open", text=name)

    m = _SCROLL.match(low)
    if m:
        sign = 1 if m.group(1) == "down" else -1
        notches = DEFAULT_NOTCHES
        if m.group(2):
            notches = int(m.group(2))
            if not 1 <= notches <= MAX_NOTCHES:
                return None
        elif m.group(3):
            word = m.group(3)
            notches = 8 if "lot" in word else DEFAULT_NOTCHES if word == "more" else 1
        return Intent("scroll", dy=sign * notches * NOTCH_PX)

    m = _PAGE_SCROLL.match(low)
    if m:
        sign = 1 if m.group(1) == "down" else -1
        if m.group(2):
            return Intent("scroll", pages=sign * 0.5)
        n = _NUM.get(m.group(3)) or int(m.group(3))
        if not 1 <= n <= MAX_PAGES:
            return None
        return Intent("scroll", pages=float(sign * n))

    m = _PAGE_KEY.match(low)
    if m:
        return Intent("scroll", pages=1.0 if m.group(1) == "down" else -1.0)

    if _ANOTHER_PAGE.match(low):
        if last_scroll is not None and now is not None:
            t, dx, dy = last_scroll
            if 0 <= now - t <= REPEAT_WINDOW_S and (dx or dy):
                return Intent("repeat", dx=dx, dy=dy)
        if low.startswith("another") and "page" not in low and "screen" not in low:
            return None  # a bare "another" means nothing without a scroll just before
        return Intent("scroll", pages=1.0)

    m = _TAB.match(low)
    if m:
        keys = ("control", "tab") if m.group(1) == "next" else ("control", "shift", "tab")
        return Intent("press", keys=keys)

    m = _ZOOM.match(low)
    if m:
        shortcut = "cmd" if resolve_platform(platform) == "macos" else "control"  # ctrl on Windows and Linux
        return Intent("press", keys=(shortcut, "=") if m.group(1) == "in" else (shortcut, "-"))

    if verb == "press" and rest:
        chord = re.sub(r"^(the\s+)", "", rest, flags=re.I)
        chord = re.sub(r"\s(key|keys)$", "", chord, flags=re.I).strip()
        words = chord.replace("+", " ").split()
        if not words or len(words) > 5:
            return None
        keys = parse_combo("+".join(words))
        if keys is None:
            return None
        return Intent("press", keys=tuple(keys))

    m = _CLICK.match(low)
    if m:
        modifier = m.group(1)
        if modifier == "double":
            return Intent("click", count=2)
        if modifier == "right":
            return Intent("click", button="right")
        return Intent("click")

    m = _REPEAT.match(low)
    if m and last_scroll is not None and now is not None:
        t, dx, dy = last_scroll
        if 0 <= now - t <= REPEAT_WINDOW_S and (dx or dy):
            return Intent("repeat", dx=dx, dy=dy, scale=0.5 if m.group(2) else 1.0)
    return None


def _scaled(v: int, k: float) -> int:
    """`v` times `k`, at least one 40 px line, same direction."""
    if not v:
        return 0
    return int(math.copysign(max(40, round(abs(v) * k)), v))


def plan(intent: Intent, width: int, height: int, pointer: tuple[int, int] | None = None) -> list[str]:
    """Command lines for `intent` on a frame of `width` x `height` pixels.

    `pointer` is the user's pointer in that frame's pixels, or None when it
    is unknown or outside the frame. Scrolls land at the pointer when known
    (the pointer then does not jump), else at the frame centre. A click
    needs the pointer.
    """
    if width <= 0 or height <= 0:
        raise InstantError("no screen frame yet")
    if pointer is not None and not (0 <= pointer[0] < width and 0 <= pointer[1] < height):
        pointer = None
    x, y = pointer if pointer is not None else (width // 2, height // 2)
    k = intent.kind
    if k == "scroll":
        dy = intent.dy
        if intent.pages:
            dy = int(math.copysign(max(NOTCH_PX, round(abs(intent.pages) * height * PAGE_FRACTION)), intent.pages))
        return [f"scroll {x} {y} {intent.dx} {dy}"]
    if k == "repeat":
        return [f"scroll {x} {y} {_scaled(intent.dx, intent.scale)} {_scaled(intent.dy, intent.scale)}"]
    if k == "press":
        return ["press " + "+".join(intent.keys)]
    if k == "type":
        return ["type " + quote(intent.text)]
    if k == "open":
        if error := link_error(intent.text):
            raise InstantError(error)
        if len(intent.text) > MAX_LINK_CHARS:
            raise InstantError(f"open address exceeds {MAX_LINK_CHARS} characters")
        return ["open " + quote(intent.text)]
    if k == "click":
        if pointer is None:
            raise InstantError(
                "Point at what to click, then hold the talk keys and say “click”: "
                "the pointer is not over the screen Freefall sees."
            )
        if intent.count == 2:
            return [f"double {x} {y}"]
        return [f"click {x} {y}" + (" right" if intent.button == "right" else "")]
    raise InstantError(f"unknown instant command {k!r}")


def pointer_in_frame(gx: float, gy: float, frame, displays: dict) -> tuple[int, int] | None:
    """Global Quartz point -> pixels of `frame`, or None when outside it.

    A cropped frame (target-app capture) carries `region` [x, y, w, h] in
    global points; a whole-display frame maps through its display's origin
    and size from `session.create`.
    """
    if not (isinstance(gx, (int, float)) and isinstance(gy, (int, float)) and math.isfinite(gx) and math.isfinite(gy)):
        return None
    region = frame.meta.get("region")
    if isinstance(region, list) and len(region) == 4 and all(isinstance(v, (int, float)) for v in region):
        ox, oy, w_pt, h_pt = region
    else:
        d = displays.get(frame.meta.get("display"))
        if not d:
            return None
        try:
            ox, oy = float(d["origin"][0]), float(d["origin"][1])
            w_pt, h_pt = float(d["width_pt"]), float(d["height_pt"])
        except (KeyError, IndexError, TypeError, ValueError):
            return None
    if not (w_pt > 0 and h_pt > 0):
        return None
    lx, ly = gx - ox, gy - oy
    if not (0 <= lx < w_pt and 0 <= ly < h_pt):
        return None
    return int(lx * frame.width / w_pt), int(ly * frame.height / h_pt)
