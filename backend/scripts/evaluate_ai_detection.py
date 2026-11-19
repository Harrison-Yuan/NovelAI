"""AI 检测评估基准 — 人类写作 vs AI 续写 精确率/召回率/F1

量化 deslop 规则层（_scan_ai_patterns）的检测质量，对齐业界评估基准实践。

用法:
    python scripts/evaluate_ai_detection.py [--threshold N]

样例数据（真实数据，禁止 mock）:
    scripts/ai_detection_samples/ai/      AI 生成的正文（每份一个 .txt/.md 文件）
    scripts/ai_detection_samples/human/   人类写作的正文（每份一个 .txt/.md 文件）
    样例要求：200 字以上的正文片段；AI 样本取自实际生成章节，人类样本取自人工写作。

判定规则: 单份文本 total_issues > 阈值 → 判为 AI。
默认打印阈值 0/1/2/3/5 的指标，用于选取最佳判定阈值。

输出: 混淆矩阵 + 精确率(precision) / 召回率(recall) / F1 / 准确率(accuracy)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.tools.knowledge.deslop_tool import _scan_ai_patterns

SAMPLES_DIR = Path(__file__).resolve().parent / "ai_detection_samples"


def _load_samples(subdir: str) -> list[tuple[str, str]]:
    """加载样例: [(文件名, 文本), ...]"""
    d = SAMPLES_DIR / subdir
    if not d.exists() or not any(d.iterdir()):
        print(f"⚠️ 缺少样例目录 {d} —— 请放入真实数据后重跑（禁止 mock）")
        return []
    samples = []
    for f in sorted(d.iterdir()):
        if f.suffix.lower() in (".txt", ".md") and f.is_file():
            samples.append((f.name, f.read_text(encoding="utf-8")))
    return samples


def _predict(text: str, threshold: int) -> bool:
    """判定是否为 AI 写作（total_issues > threshold）"""
    try:
        scan = _scan_ai_patterns(text)
        return scan.get("total_issues", 0) > threshold
    except Exception:
        return False


def evaluate(threshold: int) -> None:
    ai_samples = _load_samples("ai")
    human_samples = _load_samples("human")
    if not ai_samples or not human_samples:
        return

    tp = fp = fn = tn = 0
    for name, text in ai_samples:
        if _predict(text, threshold):
            tp += 1
        else:
            fn += 1
            print(f"  ⚠️ [漏检] AI 样本被放行: {name}")
    for name, text in human_samples:
        if _predict(text, threshold):
            fp += 1
            print(f"  ⚠️ [误报] 人类样本被判定 AI: {name}")
        else:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    accuracy = (tp + tn) / (tp + fp + fn + tn) if (tp + fp + fn + tn) else 0.0

    print(f"\n── 阈值={threshold} ──")
    print(f"  混淆矩阵: TP={tp} FP={fp} FN={fn} TN={tn}  (AI={len(ai_samples)}, 人类={len(human_samples)})")
    print(f"  精确率 P = {precision:.2%}  召回率 R = {recall:.2%}  F1 = {f1:.2%}  准确率 = {accuracy:.2%}")


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 检测评估基准")
    parser.add_argument("--threshold", type=int, default=None, help="固定阈值（默认打印 0/1/2/3/5）")
    args = parser.parse_args()

    print(f"📊 AI 检测评估基准\n样例目录: {SAMPLES_DIR}")
    thresholds = [args.threshold] if args.threshold is not None else [0, 1, 2, 3, 5]
    for t in thresholds:
        evaluate(t)
    print("\n结论: 选择 F1 最高的阈值作为规则层判定标准；若召回率不足，需补充规则或接入 LLM 层。")


if __name__ == "__main__":
    main()
