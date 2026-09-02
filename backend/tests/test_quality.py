"""质量闭环测试"""
import sys
sys.path.insert(0, '.')
import asyncio

import pytest

from app.services.quality import (
    audit_text,
    decide_repair,
    record_debt,
    get_quality_debt_summary,
    reset_quality_ledger,
    IssueSeverity,
    QualityDimension,
    QualityIssue,
)


@pytest.mark.asyncio
async def test_quality_checks(tmp_path):
    # 1. 干净文本
    clean = "# 第一章\n\n天气很好。他走在街上，心情愉快。\"你好！\"他挥手说。"
    result = await audit_text(clean, skip_logical=True)
    assert result.passed, f"干净文本应通过：{result.summary}"
    print(f"✅ 干净文本: passed={result.passed}, 问题={len(result.issues)}")

    # 2. 有问题的文本
    problematic = "# 第一章\n\n阳光明媚。他走在繁华的街道上，感受着这座城市独特的魅力与活力。不知不觉间，他发现自己已经深深地爱上了这个地方。首先，这座城市有着悠久的历史文化底蕴。其次，这里的经济发展迅速。最后，这里的人们热情友好。他终于明白，这就是他一直在寻找的地方。从此以后，他决定在这里定居。"
    result2 = await audit_text(problematic, skip_logical=True)
    print(f"✅ 问题文本: passed={result2.passed}, 问题={len(result2.issues)}")
    print(f"  摘要: {result2.summary}")
    print(f"  评分: {result2.score:.2f}")
    for issue in result2.issues:
        print(f"  [{issue.severity.value}] [{issue.dimension.value}] {issue.summary}")

    # 3. 修复策略决策
    repair = decide_repair(result2, chapter_no=1)
    print(f"✅ 修复决策: {repair.strategy.value}, 预测轮次={repair.expected_rounds}")

    # 4. 质量债务
    record_debt(tmp_path, 1, QualityIssue(
        dimension=QualityDimension.STRUCTURAL,
        severity=IssueSeverity.MEDIUM,
        summary="章尾总结体",
        signature="structural:summary_ending",
    ))
    record_debt(tmp_path, 1, QualityIssue(
        dimension=QualityDimension.RHYTHM,
        severity=IssueSeverity.LOW,
        summary="连续长句",
        signature="rhythm:long_sentence_chain",
    ))
    summary = get_quality_debt_summary(tmp_path)
    assert "质量待回收" in summary, f"应有质量债务摘要：{summary}"
    print(f"✅ 质量债务: \n{summary}")

    # 清理
    reset_quality_ledger()
    print(f"\n🎉 质量闭环测试全部通过！")


@pytest.mark.asyncio
async def test_debt_ledger_is_per_work(tmp_path):
    """账本按作品分：一个进程同时开两部书时，A 书的债不能出现在 B 书的 prompt 里。"""
    issue = QualityIssue(
        dimension=QualityDimension.STRUCTURAL,
        severity=IssueSeverity.HIGH,
        summary="章尾总结体",
        signature="structural:summary_ending",
    )
    work_a, work_b = tmp_path / "a", tmp_path / "b"
    record_debt(work_a, 3, issue)

    assert "质量待回收" in get_quality_debt_summary(work_a)
    assert get_quality_debt_summary(work_b) == "", "另一部作品不该看到这条债务"


@pytest.mark.asyncio
async def test_debt_keyed_by_identity_not_position(tmp_path):
    """债务条目里给的是章节标识，不是"第几章"——它会被注入 prompt 当行动依据。"""
    issue = QualityIssue(
        dimension=QualityDimension.STRUCTURAL,
        severity=IssueSeverity.HIGH,
        summary="视角漂移",
        signature="structural:pov",
    )
    record_debt(tmp_path, 42, issue)

    summary = get_quality_debt_summary(tmp_path)
    assert "chapter_00042" in summary
    assert "第42章" not in summary


if __name__ == "__main__":
    asyncio.run(test_quality_checks())
