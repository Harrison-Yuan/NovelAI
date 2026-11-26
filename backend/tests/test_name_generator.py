"""
快速取名端点（`app/api/endpoints/name_generator.py`）。

2026-11-26 这一族判据跟着取名对话框的修复一起来，钉的是换掉的那两类旧形状：
· 模型返回带序号/引号/重复的行时，作者点到的名字必须是干净的；
· 姓氏与灵感的入参校验在**拼 prompt 之前**，红话是那句人话本身
  （前端 QuickNameDialog 同规 —— 两处不一致就会出现"一边能过一边不能过"）。
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.endpoints.name_generator import _clean_name_line, _parse_names
from app.main import create_app


# ══════════════════════ 解析：模型不守规矩时 ══════════════════════


def test_the_parser_strips_the_numbering_the_model_was_told_not_to_use():
    """prompt 说了"不要序号"，模型偶尔照犯 —— 那时序号不许进名字。

    旧解析只滤 `#` 开头的行；`1. 梅博宇`、`- 龙渊剑`、`「林晚」` 都原样进列表，
    作者点一下就把"1. "填进了角色名 —— 而这是对外资产上的脏字。
    """
    content = (
        "1. 梅博宇\n"
        "2、丁志勇\n"
        "3）顾暮璃\n"
        "（4）常语晨\n"
        "- 高灵霄\n"
        "• 席若川\n"
        "「袁守诚」\n"
        "“安向彤”\n"
        "# 这是一句注释，不是名字\n"
        "\n"
        "葛汝贤"
    )
    names = _parse_names(content)
    assert names == [
        "梅博宇", "丁志勇", "顾暮璃", "常语晨", "高灵霄", "席若川", "袁守诚", "安向彤", "葛汝贤",
    ], f"解析没把壳剥干净：{names}"


def test_the_parser_dedupes_and_caps_at_the_count_the_prompt_asks_for():
    """重复行只留一份；封顶 30 —— 与 prompt 要的、前端示例给的都是同一个数。

    模型返回 60 行时旧代码原样交出去：右侧列表变成两屏，作者滚不到底，
    而"换一批"的意义（挑 30 个里最顺的）被稀释成挑 60 个。
    """
    content = "\n".join(["林晚"] * 3 + [f"名{i}" for i in range(100)])
    names = _parse_names(content)
    assert names[0] == "林晚"
    assert names.count("林晚") == 1, "重复的名字没去掉：作者看见的'30 个'里有一串是同一个"
    assert len(names) == 30, f"没封顶 30：{len(names)}"


def test_the_cleaner_keeps_a_name_that_legitimately_starts_with_digits():
    """剥壳只剥**壳**：`3D龙` 这种以数字开头但没有分隔符的名字不许被咬头。

    正则写成 `^\\d+` 的话，"3D龙"会变成"D龙" —— 判据不许红在修法的贪心上。
    """
    assert _clean_name_line("3D龙") == "3D龙"
    assert _clean_name_line("108将") == "108将"


# ══════════════════════ 入参：校验在拼 prompt 之前 ══════════════════════


@pytest.fixture()
def client():
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    with TestClient(app) as c:
        yield c


def base_payload(**over):
    payload = {"category": "character", "location": "中国", "surname": "", "requirement": ""}
    payload.update(over)
    return payload


def test_a_non_han_surname_is_refused_before_the_prompt_is_built(client):
    """姓氏只收汉字：词库（含西方/日本）全是汉字，混进字母就是必然对不上。"""
    resp = client.post("/api/name-generator/generate", json=base_payload(surname="Li4"))
    assert resp.status_code == 422, resp.text
    assert "汉字" in resp.text, f"红话没念出规矩本身：{resp.text}"


def test_a_three_character_chinese_surname_is_refused_for_china(client):
    """中国姓氏最长 2 字（复姓）——3 字必然不是姓，塞进 prompt 只会换来一批怪名。

    上限的产地与前端 `SURNAME_LIMIT` 是同一个形状（中国 2、其余 8）；
    这条钉后端那一半：**绕过前端的请求也得被同一句话拦住**。
    """
    resp = client.post("/api/name-generator/generate", json=base_payload(surname="欧阳陈"))
    assert resp.status_code == 422, resp.text
    assert "2" in resp.text, f"红话没念出上限是几个字：{resp.text}"


def test_the_western_surname_limit_is_looser_but_still_a_limit(client):
    """西方姓氏是音译汉字（威廉姆斯 4 字），上限放宽到 8，但不是不设。"""
    resp = client.post(
        "/api/name-generator/generate",
        json=base_payload(location="西方", surname="亚历山大都柏林城堡"),  # 9 个汉字
    )
    assert resp.status_code == 422, resp.text
    assert "8" in resp.text, resp.text


def test_an_overlong_requirement_is_refused_not_silently_truncated(client):
    """灵感超 150 字 ⇒ 红，而不是截断后照生成 —— 截了就和作者写的不是一回事。"""
    resp = client.post(
        "/api/name-generator/generate", json=base_payload(requirement="雪" * 151)
    )
    assert resp.status_code == 422, resp.text
    assert "150" in resp.text, resp.text
