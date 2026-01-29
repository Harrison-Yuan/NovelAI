/**
 * Task Review Card - 任务审核卡片组件
 * 
 * 三流架构 - Task Review Stream 核心组件
 * 显示任务执行结果并等待用户审核
 */

import React from 'react';
import { TaskReviewRequestEvent } from '@/types/agent';
import { CheckCircle, XCircle, AlertCircle } from 'lucide-react';

interface TaskReviewCardProps {
    reviewRequest: TaskReviewRequestEvent;
}

// 步骤类型图标和名称
const STEP_TYPE_INFO: Record<string, { emoji: string; name: string }> = {
    architect: { emoji: '🏗️', name: '结构专家' },
    lore_keeper: { emoji: '📚', name: '知识管理' },
    ghostwriter: { emoji: '✍️', name: '剧情写作' },
    polisher: { emoji: '✨', name: '风格润色' },
    query: { emoji: '🔍', name: '查询' },
    generation: { emoji: '✍️', name: '生成' },
    editing: { emoji: '✏️', name: '编辑' },
    consistency: { emoji: '🔄', name: '一致性检查' },
};

export const TaskReviewCard: React.FC<TaskReviewCardProps> = ({
    reviewRequest
}) => {
    const { step, result, progress, review_reason, options } = reviewRequest;
    const info = STEP_TYPE_INFO[step.type] || {
        emoji: '🤖',
        name: step.type
    };

    return (
        <div className="border rounded-lg bg-amber-50 dark:bg-amber-950 overflow-hidden my-2">
            {/* 标题栏 */}
            <div className="px-3 py-2 border-b border-amber-200 dark:border-amber-800">
                <div className="flex items-center justify-between">
                    <h4 className="text-sm font-medium text-amber-900 dark:text-amber-100">
                        ⏸️ 任务审核 - 步骤 {progress.completed}/{progress.total}
                    </h4>
                    <div className="text-xs text-amber-700 dark:text-amber-300">
                        {progress.percentage}% 完成
                    </div>
                </div>
            </div>

            {/* 任务信息 */}
            <div className="p-3 space-y-2">
                {/* 步骤描述 */}
                <div className="flex items-start gap-2">
                    <div className="text-lg">{info.emoji}</div>
                    <div className="flex-1">
                        <div className="text-xs text-amber-700 dark:text-amber-300">
                            {info.name}
                        </div>
                        <div className="text-sm font-medium text-amber-900 dark:text-amber-100">
                            {step.description}
                        </div>
                    </div>
                </div>

                {/* 执行结果 */}
                <div className="bg-white dark:bg-gray-900 rounded p-2 border border-amber-200 dark:border-amber-800">
                    <div className="flex items-center gap-2 mb-1">
                        {result.success ? (
                            <CheckCircle className="w-4 h-4 text-green-500" />
                        ) : (
                            <XCircle className="w-4 h-4 text-red-500" />
                        )}
                        <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
                            {result.success ? '执行成功' : '执行失败'}
                        </span>
                    </div>
                    <div className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap">
                        {result.summary}
                    </div>
                    {result.error && (
                        <div className="mt-1 text-xs text-red-600 dark:text-red-400">
                            错误：{result.error}
                        </div>
                    )}
                </div>

                {/* 审核原因 */}
                {review_reason && (
                    <div className="flex items-start gap-2 text-xs text-amber-700 dark:text-amber-300">
                        <AlertCircle className="w-3 h-3 mt-0.5 flex-shrink-0" />
                        <span>{review_reason}</span>
                    </div>
                )}
            </div>

            {/* 对话式交互提示 */}
            <div className="px-3 py-3 border-t border-amber-200 dark:border-amber-800 bg-amber-100 dark:bg-amber-900">
                <p className="text-sm text-amber-800 dark:text-amber-200 mb-2">
                    💡 请在下方输入您的决定：
                </p>
                <ul className="text-xs text-amber-700 dark:text-amber-300 space-y-1 list-disc list-inside">
                    <li><span className="font-medium">继续执行：</span>输入 "继续" / "OK" / "好的"</li>
                    <li><span className="font-medium">跳过此步骤：</span>输入 "跳过" / "略过"</li>
                    <li><span className="font-medium">调整计划：</span>输入 "调整" / "修改"</li>
                    <li><span className="font-medium">终止执行：</span>输入 "终止" / "停止" / "取消"</li>
                </ul>
            </div>
        </div>
    );
};

export default TaskReviewCard;

