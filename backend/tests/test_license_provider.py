"""离线许可 provider 的行为封条（上线次序第 3 步的三条验收 + 失败可见化的每一句）。

次序表原文："三条测试：验签失败 / 设备漂移 / 重装后同账号重新激活"。这里给全它们，
外加几条只有跑到底才会撞见的边界（坏文件、版本不认识、过期、公钥未配置的生产形状）。

为什么敢让测试**自己造密钥对**：`LICENSE_PUBLIC_KEY_B64` 今天留空（私钥必须由运营侧
本人生成，见 gen_license_keys.py），测试 monkeypatch 公钥常量与设备读数，走的是与生产
完全相同的那条验证函数——留空与已启用两个状态都要能被测，才说明机制真接上了。

签发一头刻意用 **importlib 真加载 `scripts/sign_license.py` 的 sign()**：
如果测试自己拿 cryptography 签，`canonical_payload_bytes` 的往返一致性就只测了验签半边
——签发与验签各自算字节、中间漂一个参数（sort_keys / ensure_ascii / separators），
是"这张证只在写它的那台机器上成立"的成因，S3 数定义次数拦形状，这条真往返拦行为。

夹具纪律：`USER_DATA_DIR` 一律 monkeypatch 到 tmp_path（conftest 已把全局挪进临时目录，
这里再挪一层是为了每个测试自己的许可证文件互不串味）；绝不写真实 `~/.novelai`。
"""

from __future__ import annotations

import base64
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi.testclient import TestClient

from app.core import license as license_mod
from app.core import entitlements
from app.schemas.payment import SubscriptionPlan

THIS_SERIAL = "SERIAL-OF-TEST-BOX"


@pytest.fixture
def keypair():
    """测试用 Ed25519 密钥对：私钥 PEM + 公钥 base64（生产那对由 gen_license_keys.py 人工生成）。"""
    private = ed25519.Ed25519PrivateKey.generate()
    pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_b64 = base64.standard_b64encode(
        private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
        )
    ).decode("ascii")
    return pem, pub_b64


@pytest.fixture
def box(tmp_path, monkeypatch):
    """一台"干净的设备"：许可证目录指向 tmp、设备序列号打桩、公钥默认未配置。"""
    monkeypatch.setattr(license_mod, "USER_DATA_DIR", tmp_path)
    monkeypatch.setattr(license_mod, "device_serial", lambda: THIS_SERIAL)
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", "")
    return tmp_path


def _signer():
    """真加载签发脚本的模块（S3 的行为另一半：签发端与验证端共用 canonical 产地）。"""
    spec = importlib.util.spec_from_file_location(
        "sign_license", Path(__file__).resolve().parents[1] / "scripts" / "sign_license.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _issue(box, pem: bytes, *, email="作者@example.com", serial=THIS_SERIAL,
           plan="pro", expires=None) -> Path:
    key_path = box / "operator_private_key.pem"
    key_path.write_bytes(pem)
    doc = _signer().sign(
        {
            "version": license_mod.LICENSE_VERSION,
            "email": email,
            "device_serial": serial,
            "plan": plan,
            "issued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "expires_at": expires,
        },
        key_path,
    )
    path = license_mod.license_path()
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


# ═══════════════════════════════════════════════════════════
# 三条验收（次序表第 3 步原文）
# ═══════════════════════════════════════════════════════════


def test_a_tampered_or_foreign_license_fails_the_signature(box, keypair, monkeypatch):
    """验收①"验签失败"：不是这把公钥签的、或签完之后改了任何一个字段 ⇒ FREE 并说出为什么。"""
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    path = _issue(box, pem)
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.PRO, reason

    # 改一个字节：plan 从 pro 改成 enterprise（白嫖升档最顺手的一刀）
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["payload"]["plan"] = "enterprise"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE
    assert "签名校验失败" in reason

    # 换一把公钥（伪造者没有私钥，但他可以塞自己的"公钥"进文件——不，公钥在程序常量里；
    # 这里模拟的是"这份许可证根本不是随包那把钥匙签的"）
    other = ed25519.Ed25519PrivateKey.generate()
    _issue(box, other.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ))
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)  # 仍用原公钥验新证
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE and "签名校验失败" in reason


def test_a_license_signed_for_another_device_does_not_unlock_this_one(box, keypair, monkeypatch):
    """验收②"设备漂移"：许可证绑的是别人机器的序列号 ⇒ 本机 FREE，原因说清是设备不对。"""
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    _issue(box, pem, serial="SOME-OTHERS-MAC")
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE
    assert "不是本机" in reason


def test_reinstalling_the_app_reactivates_the_same_license_on_the_same_box(box, keypair, monkeypatch):
    """验收③"重装后同账号重新激活"：重装系统不改硬件序列号 ⇒ 同一份文件放回原位就恢复。

    这条测的是"重装"的真实语义：文件没了 → 落回 FREE（不是报错）；文件回来 → 恢复 PRO，
    **无需任何联网或找运营**——离线许可的意义就在这一下。换机（序列号变）走的是
    验收②那条路：重签一份新证，而不是让旧证跟着人跑。
    """
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    path = _issue(box, pem, email="老作者@example.com")
    saved = path.read_text(encoding="utf-8")

    assert license_mod.plan_from_license()[0] == SubscriptionPlan.PRO

    path.unlink()  # 重装把 ~ 清空了
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE and "没有许可证文件" in reason

    path.write_text(saved, encoding="utf-8")  # 作者把备份的 license.json 放回去
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.PRO
    assert "老作者" in reason  # 持有人出现在"为什么有效"里（脱敏前是它，界面上是打码版）


# ═══════════════════════════════════════════════════════════
# 边界与生产形状
# ═══════════════════════════════════════════════════════════


def test_missing_public_key_is_free_with_an_explanation(box):
    """今天的生产形状：公钥没配 ⇒ 任何文件都判 FREE，且原因点名"公钥未配置"（不是"没许可证"）。

    这句分开说很重要——运营把公钥贴进代码、忘了通知已发过证的作者时，"没许可证文件"
    会误导作者去翻邮箱，"公钥未配置"才指向真正要修的地方。
    """
    signed_off = ('{"payload": {"version": 1, "plan": "pro", '
                  '"device_serial": "%s"}}' % THIS_SERIAL)
    (box / "license.json").write_text(signed_off, encoding="utf-8")
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE
    assert "公钥未配置" in reason


def test_garbled_license_falls_back_rather_than_500(box, keypair, monkeypatch):
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    license_mod.license_path().write_text("{ 半截的 JSON", encoding="utf-8")
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE and "读不出可用的形状" in reason


def test_unknown_format_version_is_not_silently_accepted(box, keypair, monkeypatch):
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    path = _issue(box, pem)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["payload"]["version"] = 99
    path.write_text(json.dumps(doc), encoding="utf-8")
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE and "格式版本" in reason


def test_expired_license_denies_but_future_one_does_not(box, keypair, monkeypatch):
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    _issue(box, pem, expires=past)
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE and "已过期" in reason

    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(timespec="seconds")
    _issue(box, pem, expires=future)
    assert license_mod.plan_from_license()[0] == SubscriptionPlan.PRO


def test_device_serial_unreadable_is_never_a_blanket_pass(box, keypair, monkeypatch):
    """设备指纹读不出 ⇒ FREE（收紧方向）——"读不出就全认"等于没绑定。"""
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    monkeypatch.setattr(license_mod, "device_serial", lambda: "")
    _issue(box, pem)
    plan, reason = license_mod.plan_from_license()
    assert plan == SubscriptionPlan.FREE and "序列号读不出" in reason


# ═══════════════════════════════════════════════════════════
# 判定点接线与对外那一句
# ═══════════════════════════════════════════════════════════


def test_current_plan_reads_the_license(box, keypair, monkeypatch):
    """`entitlements.current_plan()`（判定点的档位来源）真读许可：PRO 证在档 ⇒ pro。

    R4/S4 钉的是形状（零参数、必须调 plan_from_license），这条钉的是接线的**效果**——
    两边合起来才回答"没测试走过的链，就等于没有那条链"。
    """
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    assert entitlements.current_plan() == SubscriptionPlan.FREE  # 没证
    _issue(box, pem)
    assert entitlements.current_plan() == SubscriptionPlan.PRO


def test_the_endpoint_reports_plan_and_reason_in_plain_words(box, keypair, monkeypatch):
    """/api/license 把"为什么"递到作者够得着的地方（失败可见化：落回 FREE 要有一句话）。

    走真 HTTP 栈（TestClient + startup 建表），鉴权按既有覆盖法；邮箱必须脱敏——
    这个响应不含任何可被抄走的完整身份。
    """
    from app.api.deps import get_current_user
    from app.main import create_app
    from types import SimpleNamespace

    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    _issue(box, pem, email="writer@example.com", serial="OTHER-BOX")  # 设备漂移态：要说人话

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    with TestClient(app) as client:
        resp = client.get("/api/license")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["plan"] == "free"
    assert "不是本机" in data["reason"]
    assert "writer@example.com" not in json.dumps(data, ensure_ascii=False)  # 完整邮箱不外泄
    assert data["has_license_file"] is True


def test_http_denial_still_carries_the_feature_name_after_upgrade(box, keypair, monkeypatch):
    """许可生效后，被锁能力对外那句 403 仍然点名能力（_denied 那句话不许退化成"未授权"）。

    这条把第 3 步与第 2 步的链**缝上**：pro 许可证在手、某能力登记 pro ⇒ 放行；
    证撤了 ⇒ 同一端点 403 且 detail 里有能力名（经 handler 改名后在 message 里）。
    """
    pem, pub = keypair
    monkeypatch.setattr(license_mod, "LICENSE_PUBLIC_KEY_B64", pub)
    monkeypatch.setitem(entitlements.FEATURE_PLAN, "快速起名", SubscriptionPlan.PRO)

    from app.api.deps import get_current_user
    from app.main import create_app
    from types import SimpleNamespace

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    with TestClient(app) as client:
        # 设备不匹配 ⇒ 当前档位落回 FREE ⇒ 被登记成 PRO 的能力应 403
        _issue(box, pem, serial="OTHER-BOX")
        # 先确认档位确实落回 free（否则这条测的是判定点放行逻辑，不是许可失败传导）
        assert entitlements.current_plan() == SubscriptionPlan.FREE
        resp = client.post("/api/name-generator/random-surname", json={"surname_type": "single"})
    assert resp.status_code == 403, resp.text
    assert "快速起名" in json.dumps(resp.json(), ensure_ascii=False)
