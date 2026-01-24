/**
 * Plan Card - 计划卡片组件
 * 
 * 三流架构 - Plan Stream 核心组件
 * 显示生成的执行计划
 */

import React from 'react';
import { PlanStep } from '@/types/agent';
import { Circle } from 'lucide-react';

interface PlanCardProps {
    plan: PlanStep[];
    waitingForApproval?: boolean;
}

// 步骤类型图标和名称
const STEP_TYPE_INFO: Record<string, { emoji: string; name: string }> = {
    architect: { emoji: '🏗️', name: '结构专家' },
    lore_keeper: { emoji: '📚', name: '知识管理' },
    ghostwriter: { emoji: '✍️', name: '剧情写作' },
    polisher: { emoji: '✨', name: '风格润色' },
};

export const PlanCard: React.FC<PlanCardProps> = ({
    plan,
    waitingForApproval = false
}) => {
    if (plan.length === 0) return null;

    return (
        <div className="border rounded-lg bg-blue-50 dark:bg-blue-950 overflow-hidden my-2">
            <div className="px-3 py-2 border-b border-blue-200 dark:border-blue-800">
                <h4 className="text-sm font-medium text-blue-900 dark:text-blue-100">
                    📋 执行计划（{plan.length} 步骤）
                </h4>
            </div>

            <div className="p-2 space-y-1 max-h-48 overflow-y-auto">
                {plan.map((step, index) => {
                    const info = STEP_TYPE_INFO[step.type] || {
                        emoji: '🤖',
                        name: step.type
                    };

                    return (
                        <div
                            key={step.step_id}
                            className="flex items-start gap-2 p-2 rounded hover:bg-blue-100 dark:hover:bg-blue-900"
                        >
                            <Circle className="w-3 h-3 text-blue-400 mt-0.5 flex-shrink-0" />
                            <div className="flex-1 min-w-0">
                                <div className="text-xs text-blue-700 dark:text-blue-300">
                                    {info.emoji} {info.name}
                                </div>
                                <div className="text-sm text-blue-900 dark:text-blue-100">
                                    {step.description}
                                </div>
                            </div>
                        </div>
                    );
                })}
            </div>

            {/* 对话式交互提示 */}
            {waitingForApproval && (
                <div className="px-3 py-3 border-t border-blue-200 dark:border-blue-800 bg-blue-100 dark:bg-blue-900">
                    <p className="text-sm text-blue-800 dark:text-blue-200 mb-2">
                        💡 请在下方输入您的意见：
                    </p>
                    <ul className="text-xs text-blue-700 dark:text-blue-300 space-y-1 list-disc list-inside">
                        <li><span className="font-medium">同意计划：</span>输入 "同意" / "开始执行" / "OK"</li>
                        <li><span className="font-medium">修改计划：</span>输入 "把第X步改成..." / "增加..." / "删除..."</li>
                        <li><span className="font-medium">拒绝计划：</span>输入 "不要" / "取消"</li>
                    </ul>
                </div>
            )}
        </div>
    );
};

export default PlanCard;
