/**
 * 三阶段模式指示器组件
 * 
 * 显示当前工作模式：PLANNING → EXECUTION → REVIEW
 */

import React from 'react';
import { WorkMode } from '@/types/agent';
import { Brain, Play, CheckCircle, Clock } from 'lucide-react';

interface PhaseIndicatorProps {
    workMode: WorkMode;
    phaseSummary?: string;
    className?: string;
}

// 模式配置
const MODE_CONFIG: Record<WorkMode, {
    icon: React.ReactNode;
    label: string;
    color: string;
    bgColor: string;
    borderColor: string;
    description: string;
}> = {
    idle: {
        icon: <Clock className="w-4 h-4" />,
        label: '空闲',
        color: 'text-gray-500',
        bgColor: 'bg-gray-50 dark:bg-gray-800',
        borderColor: 'border-gray-200 dark:border-gray-700',
        description: '等待您的输入...',
    },
    planning: {
        icon: <Brain className="w-4 h-4 animate-pulse" />,
        label: '构思中',
        color: 'text-purple-500',
        bgColor: 'bg-purple-50 dark:bg-purple-900/20',
        borderColor: 'border-purple-200 dark:border-purple-800',
        description: '正在分析需求并制定创作计划',
    },
    execution: {
        icon: <Play className="w-4 h-4 animate-pulse" />,
        label: '创作中',
        color: 'text-blue-500',
        bgColor: 'bg-blue-50 dark:bg-blue-900/20',
        borderColor: 'border-blue-200 dark:border-blue-800',
        description: '正在自动执行创作任务',
    },
    review: {
        icon: <CheckCircle className="w-4 h-4" />,
        label: '待审核',
        color: 'text-green-500',
        bgColor: 'bg-green-50 dark:bg-green-900/20',
        borderColor: 'border-green-200 dark:border-green-800',
        description: '创作完成，请审核结果',
    },
};

// 阶段进度条
const PhaseProgress: React.FC<{ workMode: WorkMode }> = ({ workMode }) => {
    const phases: WorkMode[] = ['planning', 'execution', 'review'];
    const currentIndex = phases.indexOf(workMode);

    if (workMode === 'idle') return null;

    return (
        <div className="flex items-center gap-1 mt-2">
            {phases.map((phase, index) => {
                const isActive = index === currentIndex;
                const isCompleted = index < currentIndex;
                const config = MODE_CONFIG[phase];

                return (
                    <React.Fragment key={phase}>
                        {/* 阶段点 */}
                        <div
                            className={`
                                flex items-center justify-center w-6 h-6 rounded-full text-xs font-medium
                                ${isCompleted ? 'bg-green-500 text-white' : ''}
                                ${isActive ? `${config.bgColor} ${config.color} ring-2 ring-offset-1 ring-${phase === 'planning' ? 'purple' : phase === 'execution' ? 'blue' : 'green'}-400` : ''}
                                ${!isActive && !isCompleted ? 'bg-gray-200 dark:bg-gray-700 text-gray-400' : ''}
                            `}
                        >
                            {isCompleted ? '✓' : index + 1}
                        </div>

                        {/* 连接线 */}
                        {index < phases.length - 1 && (
                            <div
                                className={`
                                    flex-1 h-0.5 min-w-8
                                    ${isCompleted ? 'bg-green-500' : 'bg-gray-200 dark:bg-gray-700'}
                                `}
                            />
                        )}
                    </React.Fragment>
                );
            })}
        </div>
    );
};

export const PhaseIndicator: React.FC<PhaseIndicatorProps> = ({
    workMode,
    phaseSummary,
    className = '',
}) => {
    const config = MODE_CONFIG[workMode];

    // 空闲状态不显示
    if (workMode === 'idle') return null;

    return (
        <div className={`${config.bgColor} ${config.borderColor} border rounded-lg p-3 ${className}`}>
            {/* 模式标题 */}
            <div className="flex items-center gap-2">
                <span className={config.color}>{config.icon}</span>
                <span className={`text-sm font-semibold ${config.color}`}>
                    {config.label}
                </span>
                <span className="text-xs text-gray-500 dark:text-gray-400">
                    {config.description}
                </span>
            </div>

            {/* 阶段摘要 */}
            {phaseSummary && (
                <p className="text-sm text-gray-600 dark:text-gray-300 mt-1">
                    {phaseSummary}
                </p>
            )}

            {/* 进度条 */}
            <PhaseProgress workMode={workMode} />
        </div>
    );
};

export default PhaseIndicator;
