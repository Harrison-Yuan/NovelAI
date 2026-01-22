/**
 * Plan Approval Card - 计划确认卡片
 * 
 * 三流架构 - Plan Stream 核心组件
 * 用户可以查看、修改、批准或拒绝 AI 生成的执行计划
 */

import React, { useState } from 'react';
import { PlanStep } from '@/types/agent';
import { CheckCircle2, Edit2, Trash2, ChevronUp, ChevronDown } from 'lucide-react';

interface PlanApprovalCardProps {
    plan: PlanStep[];
    sessionId: string;
    onApprove?: () => void;
    onReject?: () => void;
}

// Subagent 类型图标映射
const SUBAGENT_EMOJI: Record<string, string> = {
    architect: '🏗️',
    lore_keeper: '📚',
    ghostwriter: '✍️',
    polisher: '✨',
};

const SUBAGENT_NAMES: Record<string, string> = {
    architect: '结构专家',
    lore_keeper: '知识管理',
    ghostwriter: '剧情写作',
    polisher: '风格润色',
};

export const PlanApprovalCard: React.FC<PlanApprovalCardProps> = ({
    plan,
    sessionId,
    onApprove,
    onReject,
}) => {
    const [editedPlan, setEditedPlan] = useState<PlanStep[]>(plan);
    const [loading, setLoading] = useState(false);
    const [expanded, setExpanded] = useState(true);

    const handleApprove = async () => {
        setLoading(true);
        try {
            const response = await fetch('/api/agent/plan/approve', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    session_id: sessionId,
                    approved: true,
                    modified_plan: editedPlan,
                }),
            });

            if (response.ok) {
                onApprove?.();
            } else {
                console.error('Failed to approve plan:', await response.text());
            }
        } catch (error) {
            console.error('Error approving plan:', error);
        } finally {
            setLoading(false);
        }
    };

    const handleReject = () => {
        onReject?.();
    };

    const handleDeleteStep = (index: number) => {
        setEditedPlan(editedPlan.filter((_, i) => i !== index));
    };

    const handleReorder = (index: number, direction: 'up' | 'down') => {
        const newPlan = [...editedPlan];
        const targetIndex = direction === 'up' ? index - 1 : index + 1;
        [newPlan[index], newPlan[targetIndex]] = [newPlan[targetIndex], newPlan[index]];
        setEditedPlan(newPlan);
    };

    return (
        <div className="border border-blue-300 dark:border-blue-700 rounded-lg bg-blue-50 dark:bg-blue-950 overflow-hidden">
            {/* Header */}
            <div
                className="flex items-center justify-between p-4 bg-blue-100 dark:bg-blue-900 cursor-pointer"
                onClick={() => setExpanded(!expanded)}
            >
                <div className="flex items-center gap-2">
                    <span className="text-xl">📋</span>
                    <h3 className="font-semibold text-blue-900 dark:text-blue-100">
                        执行计划（待确认）
                    </h3>
                    <span className="text-sm text-blue-600 dark:text-blue-400">
                        {editedPlan.length} 个步骤
                    </span>
                </div>
                {expanded ? (
                    <ChevronUp className="w-5 h-5 text-blue-600" />
                ) : (
                    <ChevronDown className="w-5 h-5 text-blue-600" />
                )}
            </div>

            {/* Plan Steps */}
            {expanded && (
                <div className="p-4 space-y-3">
                    {editedPlan.map((step, index) => (
                        <div
                            key={step.step_id}
                            className="flex items-start gap-3 p-3 bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700"
                        >
                            {/* Step Number */}
                            <span className="flex-shrink-0 w-6 h-6 flex items-center justify-center bg-blue-100 dark:bg-blue-900 text-blue-700 dark:text-blue-300 rounded-full text-sm font-medium">
                                {index + 1}
                            </span>

                            {/* Step Icon & Info */}
                            <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-2 mb-1">
                                    <span className="text-lg">{SUBAGENT_EMOJI[step.type]}</span>
                                    <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                                        {SUBAGENT_NAMES[step.type]}
                                    </span>
                                </div>
                                <div className="text-sm text-gray-700 dark:text-gray-300 font-medium">
                                    {step.description}
                                </div>
                                <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                    目标: {step.objective}
                                </div>
                            </div>

                            {/* Actions */}
                            <div className="flex flex-col gap-1">
                                {index > 0 && (
                                    <button
                                        onClick={() => handleReorder(index, 'up')}
                                        className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded"
                                        title="上移"
                                    >
                                        <ChevronUp className="w-4 h-4 text-gray-500" />
                                    </button>
                                )}
                                {index < editedPlan.length - 1 && (
                                    <button
                                        onClick={() => handleReorder(index, 'down')}
                                        className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded"
                                        title="下移"
                                    >
                                        <ChevronDown className="w-4 h-4 text-gray-500" />
                                    </button>
                                )}
                                <button
                                    onClick={() => handleDeleteStep(index)}
                                    className="p-1 hover:bg-red-100 dark:hover:bg-red-900 rounded"
                                    title="删除"
                                >
                                    <Trash2 className="w-4 h-4 text-red-500" />
                                </button>
                            </div>
                        </div>
                    ))}

                    {/* Action Buttons */}
                    <div className="flex gap-3 pt-2">
                        <button
                            onClick={handleApprove}
                            disabled={loading || editedPlan.length === 0}
                            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-green-600 hover:bg-green-700 disabled:bg-gray-400 text-white rounded-lg font-medium transition-colors"
                        >
                            <CheckCircle2 className="w-4 h-4" />
                            {loading ? '处理中...' : '确认执行'}
                        </button>
                        <button
                            onClick={handleReject}
                            disabled={loading}
                            className="px-4 py-2 bg-gray-200 hover:bg-gray-300 dark:bg-gray-700 dark:hover:bg-gray-600 text-gray-900 dark:text-gray-100 rounded-lg font-medium transition-colors"
                        >
                            取消
                        </button>
                    </div>

                    {editedPlan.length !== plan.length && (
                        <div className="text-xs text-amber-600 dark:text-amber-400 text-center">
                            ⚠️ 你已修改计划（原 {plan.length} 步 → 现 {editedPlan.length} 步）
                        </div>
                    )}
                </div>
            )}
        </div>
    );
};

export default PlanApprovalCard;
