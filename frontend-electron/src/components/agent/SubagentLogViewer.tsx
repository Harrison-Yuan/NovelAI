/**
 * Subagent Log Viewer - Subagent 执行日志
 * 
 * 三流架构 - Thought Stream 核心组件
 * 显示 Subagent 的启动、运行和完成状态，以及工具调用详情
 */

import React from 'react';
import { SubagentLog, ToolCallLog } from '@/types/agent';
import { Loader2, CheckCircle2, XCircle, Clock, Wrench } from 'lucide-react';

interface SubagentLogViewerProps {
    logs: SubagentLog[];
    toolCalls: ToolCallLog[];
}

// Subagent 类型显示信息
const SUBAGENT_INFO: Record<string, { emoji: string; name: string; color: string }> = {
    architect: { emoji: '🏗️', name: '结构专家', color: 'blue' },
    lore_keeper: { emoji: '📚', name: '知识管理', color: 'purple' },
    ghostwriter: { emoji: '✍️', name: '剧情写作', color: 'green' },
    polisher: { emoji: '✨', name: '风格润色', color: 'pink' },
};

// 状态图标组件
const StatusIcon: React.FC<{ status: SubagentLog['status'] | ToolCallLog['status'] }> = ({ status }) => {
    switch (status) {
        case 'running':
            return <Loader2 className="w-4 h-4 animate-spin text-blue-500" />;
        case 'success':
            return <CheckCircle2 className="w-4 h-4 text-green-500" />;
        case 'failed':
            return <XCircle className="w-4 h-4 text-red-500" />;
    }
};

export const SubagentLogViewer: React.FC<SubagentLogViewerProps> = ({ logs, toolCalls }) => {
    if (logs.length === 0) return null;

    return (
        <div className="space-y-2">
            <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 flex items-center gap-2">
                <span>🧠</span>
                <span>思考过程</span>
            </h4>

            {logs.map((log, index) => {
                const info = SUBAGENT_INFO[log.subagent_type] || {
                    emoji: '🤖',
                    name: log.subagent_type,
                    color: 'gray'
                };

                const statusColor = {
                    running: 'border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-950',
                    success: 'border-green-200 bg-green-50 dark:border-green-800 dark:bg-green-950',
                    failed: 'border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950',
                }[log.status];

                return (
                    <div
                        key={log.step_id || index}
                        className={`border rounded-lg ${statusColor} transition-all`}
                    >
                        {/* Subagent Header */}
                        <div className="flex items-start gap-3 p-3">
                            {/* Status Icon */}
                            <StatusIcon status={log.status} />

                            {/* Subagent Info */}
                            <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-2 mb-1">
                                    <span className="text-base">{info.emoji}</span>
                                    <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                                        {log.subagent_display}
                                    </span>
                                </div>

                                <div className="text-sm text-gray-700 dark:text-gray-300">
                                    {log.objective}
                                </div>

                                {/* Summary (completed only) */}
                                {log.summary && log.status !== 'running' && (
                                    <div className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                                        → {log.summary}
                                    </div>
                                )}

                                {/* Duration (completed only) */}
                                {log.endTime && (
                                    <div className="flex items-center gap-1 text-xs text-gray-500 mt-1">
                                        <Clock className="w-3 h-3" />
                                        <span>
                                            {calculateDuration(log.startTime, log.endTime)}
                                        </span>
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* Tool Calls (if any) */}
                        {toolCalls.length > 0 && log.status === 'running' && (
                            <div className="px-3 pb-3 space-y-2">
                                {toolCalls.map((toolCall) => (
                                    <div
                                        key={toolCall.id}
                                        className="flex items-start gap-2 p-2 bg-white dark:bg-gray-900 rounded border border-gray-200 dark:border-gray-700"
                                    >
                                        <Wrench className="w-3 h-3 mt-0.5 text-gray-500" />
                                        <div className="flex-1 min-w-0">
                                            <div className="flex items-center gap-2">
                                                <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
                                                    {toolCall.tool_display_name}
                                                </span>
                                                <StatusIcon status={toolCall.status} />
                                            </div>
                                            {toolCall.result_summary && (
                                                <div className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                                                    {toolCall.result_summary}
                                                </div>
                                            )}
                                            {toolCall.duration_ms && (
                                                <div className="text-xs text-gray-500 mt-1">
                                                    {toolCall.duration_ms}ms
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>
                );
            })}
        </div>
    );
};

// 计算持续时间
function calculateDuration(start: string, end: string): string {
    try {
        const startTime = new Date(start).getTime();
        const endTime = new Date(end).getTime();
        const durationMs = endTime - startTime;

        if (durationMs < 1000) {
            return `${durationMs}ms`;
        } else if (durationMs < 60000) {
            return `${(durationMs / 1000).toFixed(1)}s`;
        } else {
            return `${Math.floor(durationMs / 60000)}m ${Math.floor((durationMs % 60000) / 1000)}s`;
        }
    } catch {
        return '未知';
    }
}

export default SubagentLogViewer;
