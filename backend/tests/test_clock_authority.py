"""本机时钟的唯一产地：一个事实一个家，并且这个家自己说清它是谁。

这次改动的起因是一句很轻的话。作者问「几点啦」，agent 答：

  我不知道几点，因为拿不到真实时钟。上次试过联网搜索，返回两条互相矛盾的页面
  （一条写 10 月 10 日，一条写 11 月 1 日），都是缓存页……因此时间我不猜。

**"拿不到真实时钟"是假的** —— 后端就跑在作者这台机器上，`datetime.now()` 一行就有。
真正的原因查出来是这样（全部实测，不是推断）：

· `providers/builtin.py` 全文 **零处** `datetime` / `now()` / `strftime`
  ⇒ 那 10 段常驻上下文里没有一段是时间，模型这一轮拿到的每个字节都不含"现在"；
· 而它**能**看到的时刻全是裸的：`notices` 渲染 `- [2026-10-23 18:02] modified: …`
  （naive 本地、不标口径），`tracking/context.md` 落 `… UTC`（标了），
  `tracking/timeline.md` 落 `2026-10-23 09:51`（**UTC 却不标** —— 最坏的一个），
  `scan_market` 的报告写 `- 抓取时间：…`（naive 本地、不标，而这一行的用途恰恰是
  让作者判断"这榜是今天的还是缓存的"）；
· 更荒的是 `app/core/timezone.py`：一个自称"统一使用上海时区"、带 5 个函数的模块，
  **全仓零处 import**（连文档都没有一处提到它）。

⇒ 所以它那句"时间我不猜"是对的，而且是这仓反复奖励的那种对
  （§读不懂不许演成没有 / E5「一句回执必须写明兑现方在哪条通道上」）。
  错的是我们给了它五个口径不一的钟，一个都没说清自己是谁，
  然后要求它回答"现在几点"。这个文件钉的就是这件事不再发生。

九条判据，按"能被谁悄悄改坏"排序：

1. **前缀缓存**：时刻只能进动态上下文（user turn），漏进 system 就废掉整段缓存。
2. **唯一产地**：给模型/作者读成人话的那些出口不许自己在代码里取"现在"。
3. 不许在**代码里**替作者选他的钟在哪 —— 写死 IANA 名、`ZoneInfo(...)`、
   或把 `time.tzname` 那个三重歧义的缩写当标注。
4. 那个硬编码上海时区的孤儿模块不许回来（它自称"统一时区"却零处 import，
   等于给后来人一个"这事已经有人管了"的假象）。
5. 落的时刻必须**带偏移**——"早 8 小时"这种话不该由我们猜，更不该由模型猜。
6. 时间线页眉那句「最后更新」在追行时**必须跟着动**（旧版只在建文件时写一次，
   于是越活越假，而 `chapter-dialogue` 正文第 38 行明写让模型读它）。
7. 旧行**不改写**：它们是历史；但真有过旧行时必须说出来。
8. 说明只在**真有**旧行时出现（本仓最贵的一类失效是"看起来对但其实恒真/恒谎"，
   这条就是我这次亲手翻的车 —— 见 `test_no_legacy_note`）。
9. 星期的表不能错一位。
"""
import ast
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '.')

import pytest

from app.core import clock
from app.langgraph_agent.tracking_state import TrackingStateService, _has_offsetless_rows
from app.prompt_registry import BUILTIN_SECTIONS, get_prompt_registry
from app.prompt_registry.providers.builtin import current_time_section

APP_ROOT = Path(__file__).resolve().parent.parent / "app"
_OFFSET_RE = re.compile(r"[+\-]\d{2}:\d{2}")

# 只有分隔线、表头和两条**带偏移**新行的文件（即"一个旧行都没有"的那一份）
_CLEAN_TIMELINE = """# 时间线

> 最后更新：2026-10-23 18:32 +08:00

| 章节 | 位置 | 标题 | 字数 | 核心事件 | 写入时间 |
|------|------|------|------|---------|---------|
| chapter_00001 | 第1章 | 甲 | 100 | 建章 | 2026-10-23 18:30 +08:00 |
| chapter_00002 | 第2章 | 乙 | 200 | 建章 | 2026-10-23 18:32 +08:00 |
"""

# 同一份文件，第一条是改造前按 UTC 落的裸时刻
_LEGACY_TIMELINE = _CLEAN_TIMELINE.replace("18:30 +08:00", "09:51")


def _timeline(tmp_path: Path, seed: str | None = None) -> TrackingStateService:
    svc = TrackingStateService(tmp_path)
    if seed is not None:
        svc.timeline_file.write_text(seed, encoding="utf-8")
    return svc


def _rows(text: str) -> list[str]:
    out = []
    after_sep = False
    for line in text.splitlines():
        if line.strip().startswith("|---"):
            after_sep = True
            continue
        if after_sep and line.strip():
            out.append(line)
    return out


# ═════════════════ 1. 前缀缓存：时刻绝不进 system ═════════════════

def test_the_time_never_enters_the_static_system_prefix():
    """本轮时刻必须留在动态上下文，一个字的都不许进 system。

    这是这份文件里最贵的一条。DeepSeek 前缀缓存按整条请求前缀的字节匹配，
    system 在最前 ⇒ 一句"现在是 18:32"漏进去，作者之后每一轮都付未命中价
    （0.02 vs 1.0 元/M，差 50 倍）。而把它挪进 system 的诱惑是真实存在的：
    "这样每轮都在、更可靠" —— 所以这条必须被钉住，不能只靠注释。
    """
    registry = get_prompt_registry()
    for delegated in (False, True):
        text = registry.render("agent.system", {"core": {}},
                               extra_vars={"delegated": delegated}).content
        assert "本轮时刻" not in text
        assert "本机时钟" not in text
        assert not re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", text), \
            "system 里出现了具体时刻 = 前缀缓存整段作废"

    assert current_time_section({}), "反过来也得成立：这段确实存在，只是不在 system 里"


def test_time_is_mounted_by_the_resident_capability():
    """`current_time` 必须被 resident 能力认领并真的挂在清单上。

    P3 定的规矩：注册了没被任何能力认领 = 永远不会进上下文（`quality_debt` 那样静默
    了两代）。这条是那规矩在新增段上的即时适用 —— 写完提供者就注册、就认领，
    不许"先注册、以后再挂"。
    """
    registry = get_prompt_registry()
    ids = [sid for sid, _ in BUILTIN_SECTIONS]

    assert "current_time" in ids, "提供者写了但没注册进 BUILTIN_SECTIONS"
    assert ids[0] == "current_time", "它是读其余各段的公共坐标系，排在最前"
    assert "current_time" in registry.mounted_context_sections()


# ═════════════════ 2. 唯一产地 ═════════════════

# 这些层的产物会被模型或作者**读成人话**，所以时刻只能来自 clock 那一个出口。
# 不在此列的是纯内部计时（`time.time()` 算耗时、epoch 比新旧、ID 里的时间戳）——
# 那些不是"给人读的时刻"，把它们一起禁掉就是拿封条换一屏误报，下一例会红给无关的人。
_HUMAN_READING_LAYERS = [
    APP_ROOT / "prompt_registry" / "providers",
    APP_ROOT / "langgraph_agent" / "notices.py",
    APP_ROOT / "langgraph_agent" / "tracking_state.py",
    APP_ROOT / "tools" / "knowledge" / "scan_market_tool.py",
]


_NOW_CALLS = {("datetime", "now"), ("datetime", "utcnow"), ("datetime", "today"),
              ("date", "today"), ("time", "localtime")}


def _dotted(node) -> tuple[str, ...]:
    """`datetime.datetime.now(...)` → `("datetime", "datetime", "now")`；取不到就回空。"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return ()
    parts.append(node.id)
    return tuple(reversed(parts))


def _offenders(files) -> list[str]:
    """一把 AST 尺子：哪些文件在**代码里**自己取了"现在"。

    为什么不是字符串匹配（我第一版写的就是字符串，`"datetime.now(" in src`）：
    那样会把 `notices.py` 和 `scan_market_tool.py` 里我留的两句注释一起抓进来
    ——「原先这里是 `datetime.now().isoformat()`，naive 本地」。那两句是这个病灶
    存在的证词，也是下一次有人想改回裸 `datetime.now()` 时唯一的拦路石。
    为了封条变绿把它们删掉，是**拿证据换一个通过**。

    判据说的是"代码不许自己取现在"，那就按代码判。注释里提它不但允许，而且应该鼓励：
    每一处改接都该留下"这里以前是什么口径"。所以升尺子，不放宽判据。
    """
    out = []
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            out.append(f"{path.name}: 解析不了（第 {exc.lineno} 行），无法验证")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "datetime":
                taken = {a.name for a in node.names} & {"datetime", "date"}
                if taken:
                    out.append(f"{path.name}: from datetime import {sorted(taken)}")
            elif isinstance(node, ast.Call):
                tail = _dotted(node.func)
                if len(tail) >= 2 and tail[-2:] in _NOW_CALLS:
                    out.append(f"{path.name}: {'.'.join(tail)}()")
    return out


# 只有"代码里真的在构造一个时区"才算选了作者的钟。
# ⚠️ 这里原先是一条 IANA 名的**形状**正则（`[A-Z][a-z]{2,}/[A-Z][a-z]{2,}`），
# 实测它抓到的是 `状态：Active/Resolved`、`实体类型（Person/Item/Location/Organization）`
# 和一整段抽取用的 prompt 模板 —— 这仓的提示词里到处是斜杠分隔的枚举，
# 按形状判就是按误报判。误报的下一步一定是放宽判据，而那就等于没这条。
_ZONE_CONSTRUCTORS = {"ZoneInfo",   # stdlib zoneinfo
                      "gettz"}      # dateutil.tz.gettz


def _hardcoded_tz_writers(files) -> list[str]:
    """按 AST 找"在代码里替作者选了时区"的文件。"""
    out = []
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            out.append(f"{path.name}: 解析不了（第 {exc.lineno} 行），无法验证")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                tail = _dotted(node.func)
                if not tail:
                    continue
                if tail[-1] in _ZONE_CONSTRUCTORS:
                    out.append(f"{path.name}:{node.lineno} {tail[-1]}(...)")
                # `timezone(timedelta(hours=8))` 是把上海偏移写成数字的同一种动作；
                # `timezone.utc` 是属性不是调用，属于内部存储约定，不在这条里。
                elif tail[-1] == "timezone" and node.args:
                    out.append(f"{path.name}:{node.lineno} 写死偏移 timezone(...)")
            elif isinstance(node, ast.Attribute):
                # `time.tzname` 回 `'CST'` = 中国标准/美国中部/古巴三重歧义，
                # 拿它当标注等于亲手造一个新的歧义（`clock.py` 里实测过的那条）。
                chain = _dotted(node)
                if len(chain) >= 2 and chain[-2:] == ("time", "tzname"):
                    out.append(f"{path.name}:{node.lineno} time.tzname")
    return out


def _layer_files():
    out = []
    for target in _HUMAN_READING_LAYERS:
        out.extend([target] if target.is_file() else sorted(target.rglob("*.py")))
    return out


def test_human_facing_clocks_all_go_through_the_one_producer():
    """会读成人话的那几个出口，代码里不许自己取"现在"。

    判据按 AST 看两件事：从 `datetime` 导入了 `datetime`/`date` 这两个自带
    `now()`/`today()` 的类，或者直接写了 `*.now()` / `*.today()` / `time.localtime()`。
    要造一个给人读的时刻，正确动作是叫 `clock`，而不是各挑一种口径：
    改前这四处恰好就是四种挑法（naive 本地 / UTC 带标 / UTC 不标 / naive 本地再格式化），
    没有一处是"错的代码"，每一处单独看都合理。**这正是分家的形状。**
    """
    offenders = _offenders(_layer_files())

    assert not offenders, f"给人读的时刻出现了第二个产地：{offenders}"


# ═════════════════ 3–4. 不许替作者选他的钟在哪 ═════════════════

def test_nobody_chooses_the_authors_timezone_for_him():
    """不许在代码里替作者选他的钟在哪——那等于替他决定他的墙上写着几点。

    桌面单机形态（`settings.py:162` 默认 `ROLE=desktop`）下进程就在作者机器上，
    他说几点就是几点。`ZoneInfo("Asia/Shanghai")` 这种写法在他出差/系统设成别的时区时
    会报出一个与墙上那个钟不符的时间，而且**看不出来**。

    ⚠️ 这条判据返了两次工，两次都是同一族错（尺子量的不是它声称的东西）：
    ① 第一版按字符串扫 `"Asia/Shanghai" in src`，唯一命中是 `clock.py` 自己的
       docstring —— 那段记的恰恰是"为什么只报偏移不报 IANA 名"的三条实测。
       为了绿把它删掉，是拿证据换一个通过。
    ② 第二版改用 IANA 名的形状正则，抓回来的是 `状态：Active/Resolved`、
       `实体类型（Person/Item/Location/Organization）` 和一整段抽取 prompt。
       这仓的提示词里到处是斜杠枚举 ⇒ 按形状判 = 按误报判，而误报的下一步
       一定是放宽判据，那就等于没这条。
    ⇒ 现在只认**代码里真的在构造一个时区**：`ZoneInfo(...)` / `gettz(...)` /
       带参数的 `timezone(...)`（把 +08:00 写成数字是同一种动作），
       外加把 `time.tzname` 那个三重歧义缩写读出来当标注。
    """
    offenders = _hardcoded_tz_writers(sorted(APP_ROOT.rglob("*.py")))

    assert not offenders, f"代码里替作者选了时区：{offenders}"


def test_the_orphan_shanghai_module_stays_gone():
    """`app/core/timezone.py` 已删，别把它当"现成的工具"接回来。

    它不是坏在功能上，是坏在**两件事同时成立**：① 自称"统一使用上海时区"却把时区写死；
    ② 全仓零处 import（实测 grep 只有它自己那 5 处自引用），文档里一处没提。
    所以它给了后来人一个假象——"时钟这事已经有人管了"，而真在跑的四个出口各自挑口径。
    **一个没人读的产地不是产地，是一个更贵的注释。**
    """
    with pytest.raises(ModuleNotFoundError):
        __import__("app.core.timezone")

    assert not (APP_ROOT / "core" / "timezone.py").exists()


# ═════════════════ 5. 落的时刻带偏移 ═════════════════

def test_every_rendered_stamp_declares_its_offset():
    """五个出口里的每一个时刻都必须自带偏移。

    "早 8 小时"不该由模型猜，也不该由我们在文案里写死（那样换个时区就成了新的谎）。
    偏移跟在**数字**后面，谁读到都能自己换算回本地或 UTC。
    """
    assert _OFFSET_RE.search(clock.stamp())
    assert _OFFSET_RE.search(clock.file_stamp())

    assert _OFFSET_RE.search(current_time_section({})), "注入给模型的那一行必须自报口径"


def test_notices_stamps_and_header_both_say_local_clock():
    """notices 的写入带偏移，渲染出的区块标题也说明这是本机时钟。

    写入侧原先是 `datetime.now().isoformat()`（naive），落盘后"哪个钟读的"永久说不清。
    ⚠️ 旧记录**不改**：它们是 naive 本地，`[:16]` 一截之后和新行显示成同一个墙上时钟，
    所以混读不产生矛盾 —— 这是"只往前走"成立的前提，不是偷懒。
    """
    from app.langgraph_agent.notices import _now_iso, render_notices

    assert _OFFSET_RE.search(_now_iso())

    rendered = render_notices([{"ts": _now_iso(), "op": "modified", "path": "a.md"}])
    assert "本机时钟" in rendered, "标题得说明这些 [时刻] 是哪个钟，模型才能和「本轮时刻」对上号"

    naive = "2026-10-23T09:51:33.000"
    assert "[2026-10-23 09:51]" in render_notices([{"ts": naive, "op": "modified", "path": "a.md"}]), \
        "旧 naive 记录必须照样渲染得出来（事实源不改写）"


def test_scan_report_stamp_carries_the_offset(tmp_path):
    """扫榜报告里那句「抓取时间」必须带偏移。

    它是这份报告里唯一用来判断"这榜新不新"的数 —— 一行不标口径的时刻摆在一份
    专门比较新旧的文档里，正是作者那次拿到两条矛盾缓存页之后无从下手的形状。
    """
    from app.tools.knowledge.scan_market_tool import _build_scan_report

    text = _build_scan_report(
        books=[{"rank": 1, "title": "甲", "author": "乙", "genre": "玄幻", "status": "连载",
                "reads": "50万"}],
        genres=[], platform="qidian", genre_hint="玄幻",
    )
    line = next(ln for ln in text.splitlines() if "抓取时间" in ln)
    assert _OFFSET_RE.search(line), f"抓取时间没带口径：{line}"


# ═════════════════ 6–8. 时间线：页眉会动、旧行不动、说明不谎 ═════════════════

def test_timeline_header_moves_with_every_append(tmp_path):
    """每追加一条，页眉那句「最后更新」必须跟上最新一条。

    旧版只在文件不存在时渲染模板，之后一路 `existing += new_line` ——
    于是页眉永远停在第一条那一刻，一份长着长着的文件顶着一句越活越假的话。
    而 `chapter-dialogue` 正文第 38 行明写着让模型来读 `timeline.md`：
    它读到的是"这本书最后更新于三周前"，而下面一行写着刚才。
    """
    svc = _timeline(tmp_path)
    svc.append_timeline(1, "甲", 100, "建章")
    first_header = svc.timeline_file.read_text("utf-8").splitlines()[2]
    svc.append_timeline(2, "乙", 200, "建章")
    text = svc.timeline_file.read_text("utf-8")

    newest = _rows(text)[-1].split("|")[-2].strip()
    assert text.splitlines()[2].split("：")[1].strip() == newest, \
        f"页眉({first_header})没跟着最新行走"


def test_legacy_rows_are_kept_verbatim_but_announced(tmp_path):
    """改造前的裸 UTC 旧行：**字节不动，但要说出来**。

    两半各治一种错。悄悄改写旧行 = 静默重排作者已经看过的东西；
    留着不说 = 让模型在同一份文件里读到一个不标口径的 UTC 和一个标了的本机时刻，
    然后自己猜哪个是哪个（这正是本次的症状）。
    """
    svc = _timeline(tmp_path, seed=_LEGACY_TIMELINE)
    svc.append_timeline(3, "丙", 300, "建章")
    text = svc.timeline_file.read_text("utf-8")

    assert "| 2026-10-23 09:51 |" in text, "旧行被改写了 —— 那是历史，不是我们的字段"
    assert "不带偏移" in text and "UTC" in text, "有旧行却不说明，模型只能猜"
    assert len(_rows(text)) == 3, "重建页眉时把条目弄丢了"


def test_no_legacy_note(tmp_path):
    """一个旧行都没有时，那句"下面有不带偏移的旧行"必须不出现。

    这条是我这次**亲手翻的车**：判据最初写成 `(?![:+\\d])`，而新行长成
    `18:32 +08:00` —— `18:32` 后面先是一个空格才是 `+`，于是预查以为"没跟偏移"，
    一份全新、两条都带口径的文件顶着一句假警告。
    假说明比没说明坏：它教会模型去怀疑一份本来清清楚楚的文件。
    这条测试现在钉的是那个空格，不是那个 UTC。
    """
    assert not _has_offsetless_rows("2026-10-23 18:32 +08:00")
    assert not _has_offsetless_rows("2026-10-23 18:32 -05:00")
    assert _has_offsetless_rows("2026-10-23 09:51")
    assert _has_offsetless_rows("2026-10-23 09:51:33")  # 带秒没偏移，同样算旧口径

    svc = _timeline(tmp_path, seed=_CLEAN_TIMELINE)
    svc.append_timeline(3, "丙", 300, "建章")
    # 钉的是**这一句**（"不带偏移"），不是"文件里不许出现 ⚠️"。
    # 后者抓的是文案形状：本仓现在有两句 ⚠️ 说明（旧口径、已删除行），各自由别的事实触发，
    # 拿"没有任何 ⚠️"当"没有假警告"，会在第二句如实挂上时把这条踩红 —— 2026-11-02 实测就是这样。
    assert "不带偏移" not in svc.timeline_file.read_text("utf-8"), "一个旧行都没有，却挂着那句假警告"


# ═════════════════ 9. 星期与换算 ═════════════════

def test_weekday_table_is_aligned_with_datetime():
    """`WEEKDAYS_CN[i]` 必须真的对应 `weekday()==i`。

    表是手写的，`weekday()` 是 0=周一，错一位就整天不响、只把"周六"写成"周五"。
    时刻错成这样没人会去核对，所以这条只能由测试来当那个核对。
    """
    for i, name in enumerate(clock.WEEKDAYS_CN):
        assert name in clock.stamp(datetime(2026, 10, 19 + i)), f"weekday {i} 应是 {name}"

    assert "周五" in clock.stamp(datetime(2026, 10, 23, 18, 0).astimezone())


def test_naive_input_is_treated_as_local_not_utc():
    """naive 时刻按本机处理，**不许当成 UTC**。

    `offset_label` 收到 naive 输入时唯一的诚实假设是"它是本机读出来的"——
    因为仓里那些 naive 值（notices、事件流）确实都是 `datetime.now()` 的本地时间。
    当成 UTC 会差 8 小时，而那正是这次要消灭的那个错。
    """
    naive = datetime(2026, 10, 23, 18, 0)
    assert clock.offset_label(naive) == clock.offset_label()
    assert clock.stamp(naive).startswith("2026-10-23 18:00")


# ═════════════════ 反向确认：封条不是空转 ═════════════════

def test_the_producer_seal_actually_catches_a_second_clock(tmp_path):
    """上面那条"唯一产地"的封条真的会红，而且尺子确实在量东西——不是恒过的摆设。

    封条最怕的不是严，是静默失效：判据一旦写成谁都触发不了的形式，
    它就会在没人注意的时候永远绿着。所以三方向一起断：
    """
    decoy = tmp_path / "leaked.py"
    decoy.write_text(
        "from datetime import datetime\n\n\ndef leaked():\n    return datetime.now().isoformat()\n",
        encoding="utf-8",
    )
    # 只在注释里提旧代码的文件 —— 这正是升 AST 尺子买到的那条分辨力
    witness = tmp_path / "witness.py"
    witness.write_text(
        '"""这里原先是 `datetime.now().isoformat()`，naive 本地；`time.tzname` 会回 CST。"""\n'
        "from app.core.clock import now\n\n\n"
        "def uses_clock():\n"
        "    # 原先这里是 datetime.now().isoformat()，naive 本地\n"
        "    return now().isoformat()\n",
        encoding="utf-8",
    )
    tz_decoy = tmp_path / "chose_a_zone.py"
    tz_decoy.write_text(
        "from zoneinfo import ZoneInfo\n\n\n"
        "def zone():\n    return ZoneInfo('Asia/Shanghai')\n",
        encoding="utf-8",
    )
    scanned = {p.name for p in _layer_files()}

    assert _offenders([decoy]), "① 判据连一个明晃晃的第二产地都抓不住，那它现在是恒假"
    assert not _offenders([witness]), "② 注释里的证词被当成代码抓走 —— 尺子太粗，下次没人写注释了"
    assert _hardcoded_tz_writers([tz_decoy]), "③ 选时区那条判据同样是恒假？"
    assert not _hardcoded_tz_writers([witness]), "④ docstring 里提 `time.tzname` 不该算用它"
    assert {"builtin.py", "notices.py", "tracking_state.py", "scan_market_tool.py"} <= scanned, \
        f"⑤ 四个消费者没全在扫描范围内，那份「干净」是量了个空集：{sorted(scanned)}"
    assert not _offenders(_layer_files()), "⑥ 反例能抓住而真树也红 = 上面那条已经红了"
