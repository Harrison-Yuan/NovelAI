"""本机时钟的**唯一产地**。

为什么要有这个模块，以及为什么它不叫 `timezone.py`：

1. **旧的那个 `app/core/timezone.py` 是一个零读者的孤儿模块**（2026-10-23 实测：
   全仓 grep `from app.core.timezone` 零命中，文档里也没有一处引用它），而它把时区
   硬编码成 `Asia/Shanghai`。桌面单机形态下作者是坐在自己机器前的人，
   **替他决定他的钟在哪**是一件我们不该做的事——他出差、他的系统设成别的时区时，
   这个模块会报出一个与他墙上那个钟不符的时间。所以这里改用**本机时区**，
   并把"这是本机时钟"这件事**说出来**（见 `stamp()` 末尾那一段）。
2. **改名而不是就地改**：`timezone` 与 `datetime.timezone` 同名，而
   `tracking_state.py:19` 恰好两个都要用；同名模块在一个文件里同时出现时，
   读代码的人会先花十分钟搞不清 `timezone.utc` 是谁。
3. **这里收的不只是格式，是三处口径不一致的钟**（改前的实测读数）：
   · `event_log.append` 落的是 `datetime.now().isoformat()` —— naive 本地、无偏移；
   · `notices._now_iso` 同样 naive 本地，渲染进给模型看的那行 `- [2026-10-23 18:02] …`
     时**不带任何标注**；
   · `tracking_state` 两个模板落的是 **UTC**，其中 `context.md` 写了 " UTC"、
     `timeline.md` **没写** ⇒ 后者与 notices 那行放进同一份上下文时差 8 小时，
     而标记只有一份。
   这最后一处是本次的起点：作者问「几点啦」，agent 答"我不知道几点，因为拿不到真实
   时钟"。**"拿不到"是假的**（进程就在这台机器上），但它那句"时间我不猜"是对的——
   它确实没有一处可信的、标了口径的现在。病灶不在模型，在我们给了它三个互相矛盾的钟。
   ⇒ 与 §6.11「债 = 现在重算还会发现的同一件事」、E5「一句回执必须写明兑现方在哪条通道上」
   同一条纪律：**一个事实一个产地，并且产地自己说清它是谁**。

⚠️ **网关角色下"本机"是服务器**：`AINOVEL_ROLE=gateway` 时这里的 `now()` 是服务器时区
（多半 UTC），与作者的钟不一致。今天默认 `ROLE=desktop`（`settings.py:162`），且上线形态就是
桌面直连；但**不许**把它当成已经解决——真上网关时必须换成"作者档案里的时区"那一份配置，
而不是在这里继续猜。这一条在 `stamp()` 的文案里也是如实说出来的（写「本机」而不是「你的本地」）。
"""

import threading
from datetime import datetime, timedelta
from typing import Optional

WEEKDAYS_CN = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

#: `unique_stamp` 的进程内状态（见它的 docstring：这台机器的钟可能只有 ~15.6 ms 的粒度）。
#: 一个进程一份、带锁——桌面端会有多个进程各自发号，那是**另一件事**：
#: 跨进程的唯一性由 `session_{owner}_…` 里的 owner 与调用方自己的目录冲突处理，这里不假装解决它。
_STAMP_LOCK = threading.Lock()
_ONE_MICROSECOND = timedelta(microseconds=1)
_LAST_STAMP: Optional[datetime] = None


def unique_stamp(pattern: str) -> str:
    """把墙上时钟折成一个**进程内不会撞车的**时间戳串（仍然按字典序=时间序排）。

    产地是第七次真跑（Windows runner）的两条红，它们量的是同一件事：

        assert 200 == 2000                              # new_session_id 发 2000 个号只有 200 个不同
        AssertionError: ['characters_20261116_092028_…  # 基线名撞车后长出第二种形状，名额计数对不上

    `%f` 那 6 位**不是分辨率，是格式**。Windows 上 `datetime.now()` 读的是系统时钟快照，
    实际刷新粒度是系统定时器 tick（默认 ≈15.6 ms），所以紧密循环里连续十次拿到同一个串是常态；
    mac 上那个钟是 ns 级 ⇒ 同一段代码在本机**永远不会**撞车，这条承诺在本机也无法被证伪。
    ⚠️ 所以这不是测试的债：
    · 会话号撞车 = 两个窗口把两条对话写进同一个 `{session_id}.jsonl`（`event_log` 的存储形状），
      两条过程交错成一谈，而作者看不见任何异常；
    · 基线名撞车 = 落盘长出 `_001/_002` 这种带序号的第二种名字，而下游
      （`_cleanup_old_versions`、`baseline_diff`）排的是**文件名的字典序** ⇒
      "保留最近 10 份"与"读最近那一版的 diff"在同一 tick 里都可能取错，
      而第七次真跑里先红的是名额计数：数出 1 份而不是 10 份。

    做法是进程内单调：墙上钟往前走就用墙上钟，`<=` 上一个就 **+1µs** 顶上。
    两个调用点的格式都是定宽（`%Y%m%d%H%M%S%f` / `%Y%m%d_%H%M%S_%f`），
    所以"字典序=时间序"这个下游依赖原样保留（换成 uuid 会把它弄坏，见 `decisions.py` 的
    `sorted(glob("*.jsonl"))`）。代价也说清楚：同一 tick 内连发上万次时，串里的 µs 会
    **略微超前**这台机器的墙上钟（顺序仍然真，绝对值仍然可读）——
    用一点点的钟面偏差换"两个窗口不再共用一份过程记录"，这笔在本仓是划得来的。
    """
    global _LAST_STAMP
    with _STAMP_LOCK:
        wall = datetime.now()
        base = wall if (_LAST_STAMP is None or wall > _LAST_STAMP) \
            else _LAST_STAMP + _ONE_MICROSECOND
        _LAST_STAMP = base
        return base.strftime(pattern)


def now() -> datetime:
    """**带偏移的本机现在**。

    返回 aware datetime 而不是 naive：naive 的时间串一落盘就再没人知道它是哪个钟读出来的，
    而上面那三处口径分家正是这样长出来的。
    """
    return datetime.now().astimezone()


def parse_stamp(raw: object) -> Optional[datetime]:
    """把盘上那一条时刻串读成一个**带偏移的** datetime；读不懂 → None（不猜）。

    两种真实存在的写法，都在这里一次收掉：
    · `Z` 结尾（章节文件 `updated_at` 那一族的出口）⇒ 换成 `+00:00` 再解析；
    · **裸时刻**（事件流的 `ts`、改造前的 notices）⇒ 按**本机**解释，不猜它是 UTC。
      这与 `offset_label` 是同一条口径，而它不是推论：模块头第 3 条实测过那些 naive 值
      全是 `datetime.now()` 读出来的本地时间，当成 UTC 会差 8 小时——正是这次要消灭的错。

    为什么要收成一个函数而不是让每个读侧自己 `fromisoformat`：换算规则一旦散出去，
    「这条改动算不算在最近七天里」就会在两个界面各算出一个答案（律一：一个口径一个家）。
    """
    text = str(raw or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.astimezone()


def is_at_or_after(raw: object, cutoff: datetime) -> bool:
    """这条时刻晚不晚于窗口起点？读不懂 → False。

    「读不懂就当没动过」不是偷懒，是这本账的取向：宁可不显示一条记录，
    也不要在总览里摆一条谁都对不上号的条目（一次误报教会作者无视整栏，代价比漏报大）。
    """
    stamp = parse_stamp(raw)
    return stamp is not None and stamp >= cutoff


def offset_label(dt: Optional[datetime] = None) -> str:
    """`UTC+08:00` 这样的偏移串。naive 输入按本机处理（不猜它是 UTC）。"""
    dt = dt or now()
    if dt.tzinfo is None:
        dt = dt.astimezone()
    raw = dt.strftime("%z")
    return f"UTC{raw[:3]}:{raw[3:]}"


def stamp(dt: Optional[datetime] = None) -> str:
    """给**模型和作者**读的那一句完整时刻。

    `2026-10-23 18:15 周五（UTC+08:00，本机时钟）`

    括号里那一段不是装饰：它是"这个钟从哪来"的申报。少了它，模型只能猜，
    而它上一次猜的结果是"我拿不到时钟，所以我不说"——那已经是这份上下文里
    最诚实的反应了。

    ⚠️ 为什么报偏移而不是 `Asia/Shanghai` 这个名字（实测后定的，不是偷懒）：
    ① `datetime.now().astimezone()` 在 macOS 上拿到的 `tzinfo` **没有 `.key`**
      （实测 `repr` 只有 `CST`）；② `time.tzname` 回的是 `'CST'`，
      而 CST 同时是中国标准时间、美国中部标准时间、古巴标准时间——
      用它当标注等于**亲手造一个新的歧义**，正是这次要修的那类东西；
    ③ IANA 名字只能靠解析 `/etc/localtime` 软链拿到（本机实测
      `-> /var/db/timezone/zoneinfo/Asia/Shanghai`），而这是 POSIX-only，
      且那个链接不存在或不是软链时就断了。
    ⇒ 偏移是跨平台、无歧义、且足够回答「几点啦」的那一个。作者的名字留不下了，
      这是有意不做的一条，不是漏做。
    """
    dt = dt or now()
    return (
        f"{dt.strftime('%Y-%m-%d %H:%M')} {WEEKDAYS_CN[dt.weekday()]}"
        f"（{offset_label(dt)}，本机时钟）"
    )


def file_stamp(dt: Optional[datetime] = None) -> str:
    """落进**作者资产文件**里的紧凑时刻，带偏移。

    `2026-10-23 18:05 +08:00`

    偏移必须跟在**每一行**上而不是只写在页眉：`timeline.md` 是一行一行长出来的，
    页眉那句"最后更新"说的是页眉，某一行的时间属于哪个钟根本没人回头核对过——
    旧版正是这样落了一个不带标注的 UTC，它和 notices 那行 naive 本地时间
    摆进同一份上下文时就成了一道 8 小时的谜题。
    """
    dt = dt or now()
    return f"{dt.strftime('%Y-%m-%d %H:%M')} {offset_label(dt)[3:]}"  # 去掉 `UTC` 前缀，行内要短
