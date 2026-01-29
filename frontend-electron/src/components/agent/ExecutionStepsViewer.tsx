/**
 * Execution Steps Viewer - 执行步骤可视化
 * 
 * 显示 Main Agent 的战略层执行步骤
 * 对应后端的 main:step_start 和 main:step_complete 事件
 */

import React from 'react';
import { Loader2, CheckCircle2, Clock } from 'lucide-react';

export interface ExecutionStep {
    step_index: number;
    step_name: string;
    status: 'pending' | 'running' | 'completed' | 'failed';
    result_summary?: string;
    duration_ms?: number;
    startTime?: string;
    endTime?: string;
}

interface ExecutionStepsViewerProps {
    steps: ExecutionStep[];
    totalSteps: number;
}

export const ExecutionStepsViewer: React.FC<ExecutionStepsViewerProps> = ({ 
    steps, 
    totalSteps 
}) => {
    if (steps.length === 0) return null;

    const completedCount = steps.filter(s => s.status === 'completed').length;
    const progress = totalSteps > 0 ? (completedCount / totalSteps) * 100 : 0;

    return (
        <div className="space-y-3">
            {/* 进度条 */}
            <div className="bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg p-3">
                <div className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-400 mb-2">
                    <span className="font-medium">执行进度</span>
                    <span className="font-medium">
                        {completedCount} / {totalSteps} 步骤
                    </span>
                </div>
                <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                    <div 
                        className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                        style={{ width: `${progress}%` }}
                    />
                </div>
            </div>

            {/* 步骤列表 */}
            <div className="space-y-2">
                {steps.map((step) => {
                    const statusConfig = {
                        pending: {
                            icon: <div className="w-4 h-4 rounded-full border-2 border-gray-300" />,
                            bgColor: 'bg-gray-50 dark:bg-gray-900',
                            borderColor: 'border-gray-200 dark:border-gray-700',
                            textColor: 'text-gray-500 dark:text-gray-400'
                        },
                        running: {
                            icon: <Loader2 className="w-4 h-4 animate-spin text-blue-500" />,
                            bgColor: 'bg-blue-50 dark:bg-blue-950',
                            borderColor: 'border-blue-200 dark:border-blue-800',
                            textColor: 'text-blue-700 dark:text-blue-300'
                        },
                        completed: {
                            icon: <CheckCircle2 className="w-4 h-4 text-green-500" />,
                            bgColor: 'bg-green-50 dark:bg-green-950',
                            borderColor: 'border-green-200 dark:border-green-800',
                            textColor: 'text-green-700 dark:text-green-300'
                        },
                        failed: {
                            icon: <div className="w-4 h-4 rounded-full bg-red-500" />,
                            bgColor: 'bg-red-50 dark:bg-red-950',
                            borderColor: 'border-red-200 dark:border-red-800',
                            textColor: 'text-red-700 dark:text-red-300'
                        }
                    }[step.status];

                    return (
                        <div
                            key={step.step_index}
                            className={`border rounded-lg p-3 ${statusConfig.bgColor} ${statusConfig.borderColor} transition-all`}
                        >
                            <div className="flex items-start gap-3">
                                {/* 状态图标 */}
                                {statusConfig.icon}

                                {/* 步骤信息 */}
                                <div className="flex-1 min-w-0">
                                    <div className="flex items-center gap-2 mb-1">
                                        <span className="text-xs font-medium text-gray-500 dark:text-gray-400">
                                            步骤 {step.step_index + 1}
                                        </span>
                                        <span className={`text-sm font-medium ${statusConfig.textColor}`}>
                                            {step.step_name}
                                        </span>
                                    </div>

                                    {/* 结果摘要 */}
                                    {step.result_summary && step.status === 'completed' && (
                                        <div className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                                            → {step.result_summary}
                                        </div>
                                    )}

                                    {/* 执行时间 */}
                                    {step.duration_ms && step.status === 'completed' && (
                                        <div className="flex items-center gap-1 text-xs text-gray-500 mt-1">
                                            <Clock className="w-3 h-3" />
                                            <span>{formatDuration(step.duration_ms)}</span>
                                        </div>
                                    )}
                                </div>
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
};

// 格式化持续时间
function formatDuration(ms: number): string {
    if (ms < 1000) {
        return `${ms}ms`;
    } else if (ms < 60000) {
        return `${(ms / 1000).toFixed(1)}s`;
    } else {
        return `${Math.floor(ms / 60000)}m ${Math.floor((ms % 60000) / 1000)}s`;
    }
}

export default ExecutionStepsViewer;

