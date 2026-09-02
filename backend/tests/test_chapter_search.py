"""章节正文关键词检索的行为契约。

这个模块以前叫 SemanticSearchService：走向量索引，向量不可用时降级成关键词匹配。
向量那半边的写入方全仓零调用，所以它 100% 的时间在跑关键词匹配，却对外报称
"语义搜索"，还给每条结果填一个固定的 score=0.5 冒充相关度。
这些测试锁的就是"说的和做的一致"。
"""

import asyncio

from app.novel_services.query.chapter_search import ChapterSearchService
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore


def seed(project, bodies):
    """铺若干章，返回 chapter_no 列表。bodies 里是不含 H1 的正文。"""
    store = ChapterStore(project)
    nos = []
    for i, body in enumerate(bodies, start=1):
        no = store.create(f"第{i}章", body).chapter_no
        nos.append(no)
    return nos


def search(project, query, limit=5):
    return asyncio.run(ChapterSearchService(project).search_chapters(query, limit))


def test_hit_carries_identity_from_index(tmp_path):
    """结果里的身份字段必须来自章节索引，不是从文件名反推的"""
    nos = seed(tmp_path, ["他捡起那枚血色戒指。", "另一段无关的剧情。"])

    outcome = search(tmp_path, "血色戒指")

    assert outcome["total"] == 1
    hit = outcome["results"][0]
    assert hit["chapter_no"] == nos[0]
    assert hit["chapter_id"] == format_id(nos[0])
    assert hit["order"] == 1
    assert hit["title"] == "第1章"


def test_no_invented_relevance_score(tmp_path):
    """子串匹配没有排序能力，就不要摆出一个像排过序的分数"""
    seed(tmp_path, ["血色戒指出现在这里。"])

    hit = search(tmp_path, "血色戒指")["results"][0]

    assert "score" not in hit


def test_snippet_shows_the_match_not_the_opening(tmp_path):
    """片段必须含命中处。旧实现固定回正文前 100 字，
    关键词在章节中段时给的根本不是命中的那句话，模型据此判断相关性是错觉。"""
    filler = "山雨欲来，风把檐角的铜铃吹得乱响。" * 20
    seed(tmp_path, [f"{filler}\n\n他终于拿出了血色戒指，指尖发凉。\n\n{filler}"])

    hit = search(tmp_path, "血色戒指")["results"][0]

    assert "血色戒指" in hit["snippet"]


def test_search_covers_deep_chapters(tmp_path):
    """关键词在第 12 章也必须搜到：limit 是返回上限，不是"只扫前 limit 章"。
    旧实现先 [:limit] 截章节列表再匹配，等于后面所有章节永远搜不到。"""
    bodies = ["平平无奇的开场。" for _ in range(11)] + ["墓室尽头刻着血色戒指四字。"]
    nos = seed(tmp_path, bodies)

    outcome = search(tmp_path, "血色戒指", limit=3)

    assert outcome["total"] == 1
    assert outcome["results"][0]["chapter_no"] == nos[-1]


def test_limit_caps_results(tmp_path):
    seed(tmp_path, ["每章都有戒指。" for _ in range(6)])

    assert search(tmp_path, "戒指", limit=2)["total"] == 2


def test_case_insensitive_for_latin(tmp_path):
    seed(tmp_path, ["The Ring of Blood 出现了。"])

    assert search(tmp_path, "the ring")["total"] == 1


def test_no_hit_is_not_an_error(tmp_path):
    seed(tmp_path, ["什么都没有发生。"])

    outcome = search(tmp_path, "根本不存在的词")

    assert outcome == {"results": [], "total": 0}
