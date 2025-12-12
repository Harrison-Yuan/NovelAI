/**
 * Agent 状态展示组件
 * 
 * 基于 Cursor 的 UI 设计哲学："过程透明，细节折叠"
 */

import React from 'react';
import { AgentState, ToolCall } from '@/types/agent';
import { ChevronDown, ChevronRight, Loader2, CheckCircle2, XCircle, Clock } from 'lucide-react';

interface AgentStatusProps {
    state: AgentState;
}

// ==================== 阶段显示映射 ====================

const PHASE_ICONS: Record<string, React.ReactNode> = {
    analyzing: <Loader2 className="w-4 h-4 animate-spin" />,
    planning: <Loader2 className="w-4 h-4 animate-spin" />,
    executing: <Loader2 className="w-4 h-4 animate-spin" />,
    reviewing: <Loader2 className="w-4 h-4 animate-spin" />,
    generating: <Loader2 className="w-4 h-4 animate-spin" />,
};

const PHASE_COLORS: Record<string, string> = {
    analyzing: 'text-blue-500',
    planning: 'text-purple-500',
    executing: 'text-orange-500',
    reviewing: 'text-yellow-500',
    generating: 'text-green-500',
};

// ==================== 主组件 ====================

export const AgentStatus: React.FC<AgentStatusProps> = ({ state }) => {
    const [thoughtExpanded, setThoughtExpanded] = React.useState(false);

    return (
        <div className="space-y-4">
            {/* 1. 状态栏 */}
            {state.phase && (
                <div className="flex items-center gap-2 p-3 bg-gray-50 dark:bg-gray-800 rounded-lg">
                    <span className={PHASE_COLORS[state.phase]}>
                        {PHASE_ICONS[state.phase]}
                    </span>
                    <span className="text-sm font-medium">
                        {state.phaseMessage}
                    </span>
                </div>
            )}

            {/* 2. 思考过程（折叠） */}
            {state.thought && (
                <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
                    <button
                        onClick={() => setThoughtExpanded(!thoughtExpanded)}
                        className="w-full flex items-center gap-2 p-3 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
                    >
                        {thoughtExpanded ? (
                            <ChevronDown className="w-4 h-4" />
                        ) : (
                            <ChevronRight className="w-4 h-4" />
                        )}
                        <span className="text-sm text-gray-600 dark:text-gray-400">
                            Thinking...
                        </span>
                    </button>

                    {thoughtExpanded && (
                        <div className="p-3 bg-gray-50 dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
                            <pre className="text-xs text-gray-600 dark:text-gray-400 whitespace-pre-wrap font-mono">
                                {state.thought}
                            </pre>
                        </div>
                    )}
                </div>
            )}

            {/* 🔥 3. 任务规划列表（新增） */}
            {state.plannedTasks && state.plannedTasks.length > 0 && (
                <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-3">
                    <h3 className="font-medium text-sm mb-3 flex items-center gap-2">
                        <span>📋</span>
                        <span>任务规划</span>
                    </h3>
                    <div className="space-y-2">
                        {state.plannedTasks.map((task, index) => (
                            <div key={task.id} className="flex items-start gap-2 text-sm">
                                <span className="text-gray-500 flex-shrink-0">{index + 1}.</span>
                                <div className="flex-1 min-w-0">
                                    <div className="font-medium truncate">{task.description}</div>
                                    <div className="text-xs text-gray-500 mt-0.5">
                                        工具: {task.tool_name}
                                    </div>
                                </div>
                                <TaskStatusIcon status={task.status} />
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* 4. 工具调用列表 */}
            {state.toolCalls.length > 0 && (
                <div className="space-y-2">
                    {state.toolCalls.map((tool) => (
                        <ToolCallCard key={tool.id} tool={tool} />
                    ))}
                </div>
            )}

            {/* 4. 正文输出 */}
            {state.content && (
                <div className="prose dark:prose-invert max-w-none">
                    <div className="whitespace-pre-wrap">{state.content}</div>
                </div>
            )}
        </div>
    );
};

// ==================== 工具卡片组件 ====================

interface ToolCallCardProps {
    tool: ToolCall;
}

const ToolCallCard: React.FC<ToolCallCardProps> = ({ tool }) => {
    const [argsExpanded, setArgsExpanded] = React.useState(false);

    // 状态图标
    const statusIcon = {
        pending: <Clock className="w-4 h-4 text-gray-400" />,
        running: <Loader2 className="w-4 h-4 animate-spin text-blue-500" />,
        success: <CheckCircle2 className="w-4 h-4 text-green-500" />,
        failed: <XCircle className="w-4 h-4 text-red-500" />,
    }[tool.status];

    // 状态颜色
    const statusColor = {
        pending: 'border-gray-200 dark:border-gray-700',
        running: 'border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950',
        success: 'border-green-200 dark:border-green-800',
        failed: 'border-red-200 dark:border-red-800 bg-red-50 dark:bg-red-950',
    }[tool.status];

    return (
        <div className={`border rounded-lg overflow-hidden ${statusColor}`}>
            <div className="p-3">
                <div className="flex items-center gap-2">
                    {statusIcon}
                    <span className="font-medium text-sm">{tool.display}</span>
                    {tool.duration_ms && (
                        <span className="text-xs text-gray-500 ml-auto">
                            {(tool.duration_ms / 1000).toFixed(1)}s
                        </span>
                    )}
                </div>

                {/* 结果摘要 */}
                {tool.result_summary && (
                    <div className="mt-2 text-sm text-gray-600 dark:text-gray-400">
                        {tool.result_summary}
                    </div>
                )}

                {/* 参数（可折叠） */}
                {Object.keys(tool.args).length > 0 && (
                    <div className="mt-2">
                        <button
                            onClick={() => setArgsExpanded(!argsExpanded)}
                            className="text-xs text-gray-500 hover:text-gray-700 dark:hover:text-gray-300 flex items-center gap-1"
                        >
                            {argsExpanded ? (
                                <ChevronDown className="w-3 h-3" />
                            ) : (
                                <ChevronRight className="w-3 h-3" />
                            )}
                            参数
                        </button>

                        {argsExpanded && (
                            <pre className="mt-1 text-xs text-gray-600 dark:text-gray-400 bg-gray-100 dark:bg-gray-900 p-2 rounded overflow-x-auto">
                                {JSON.stringify(tool.args, null, 2)}
                            </pre>
                        )}
                    </div>
                )}
            </div>
        </div>
    );
};

// ==================== 任务状态图标组件 ====================

interface TaskStatusIconProps {
    status: 'pending' | 'running' | 'success' | 'failed';
}

const TaskStatusIcon: React.FC<TaskStatusIconProps> = ({ status }) => {
    const icons = {
        pending: <Clock className="w-4 h-4 text-gray-400 flex-shrink-0" />,
        running: <Loader2 className="w-4 h-4 animate-spin text-blue-500 flex-shrink-0" />,
        success: <CheckCircle2 className="w-4 h-4 text-green-500 flex-shrink-0" />,
        failed: <XCircle className="w-4 h-4 text-red-500 flex-shrink-0" />,
    };

    return icons[status];
};

export default AgentStatus;
