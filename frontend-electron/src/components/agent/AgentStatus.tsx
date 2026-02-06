/**
 * Agent 状态展示组件
 * 
 * 🔥 三阶段模式：PLANNING → EXECUTION → REVIEW
 */

import React from 'react';
import { AgentState, ToolCallLog } from '@/types/agent';
import { ChevronDown, ChevronRight, Loader2, CheckCircle2, XCircle, Clock, Wrench } from 'lucide-react';
import PlanApprovalCard from './PlanApprovalCard';
import SubagentLogViewer from './SubagentLogViewer';
import PhaseIndicator from './PhaseIndicator';
import ResultReviewCard from './ResultReviewCard';  // 🔥 新增

interface AgentStatusProps {
    state: AgentState;
    sessionId?: string;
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

export const AgentStatus: React.FC<AgentStatusProps> = ({ state, sessionId }) => {
    const [thoughtExpanded, setThoughtExpanded] = React.useState(false);

    return (
        <div className="space-y-4">
            {/* 🔥 1. 三阶段模式指示器 */}
            <PhaseIndicator
                workMode={state.workMode}
                phaseSummary={state.phaseSummary}
            />

            {/* 2. 旧版状态栏（兼容） */}
            {state.currentPhase && (
                <div className="flex items-center gap-2 p-3 bg-gray-50 dark:bg-gray-800 rounded-lg">
                    <span className={PHASE_COLORS[state.currentPhase] || 'text-gray-500'}>
                        {PHASE_ICONS[state.currentPhase] || <Loader2 className="w-4 h-4 animate-spin" />}
                    </span>
                    <span className="text-sm font-medium">
                        {state.currentPhaseMessage}
                    </span>
                </div>
            )}

            {/* 🔥 2. 计划确认卡片（三流架构 - Plan Stream） */}
            {state.generatedPlan && state.waitingForApproval && sessionId && (
                <PlanApprovalCard
                    plan={state.generatedPlan}
                    sessionId={sessionId}
                    onApprove={() => {
                        // Plan approved, waiting for execution
                    }}
                    onReject={() => {
                        // Plan rejected
                    }}
                />
            )}

            {/* 🔥 3. Subagent 执行日志 */}
            {state.subagentLogs && state.subagentLogs.length > 0 && (
                <SubagentLogViewer logs={state.subagentLogs} toolCalls={state.toolCalls} />
            )}

            {/* 🔥 4. 结果审核卡片 (REVIEW 阶段) */}
            {state.resultReviewRequest && state.waitingForResultReview && sessionId && (
                <ResultReviewCard
                    review={state.resultReviewRequest}
                    sessionId={sessionId}
                    onApprove={() => {
                        // Review approved
                    }}
                    onReject={() => {
                        // Review rejected
                    }}
                />
            )}

            {/* 4. 思考过程（旧版，兼容） - 已废弃，使用 internalThoughts 替代 */}
            {state.internalThoughts && state.internalThoughts.length > 0 && (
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
                            Thinking... ({state.internalThoughts.length} steps)
                        </span>
                    </button>

                    {thoughtExpanded && (
                        <div className="p-3 bg-gray-50 dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
                            <pre className="text-xs text-gray-600 dark:text-gray-400 whitespace-pre-wrap font-mono">
                                {state.internalThoughts.map(t => t.content).join('\n')}
                            </pre>
                        </div>
                    )}
                </div>
            )}

            {/* 5. 任务规划列表（旧版，兼容） - 使用 generatedPlan 替代 */}
            {state.generatedPlan && state.generatedPlan.length > 0 && !state.waitingForApproval && (
                <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-3">
                    <h3 className="font-medium text-sm mb-3 flex items-center gap-2">
                        <span>📋</span>
                        <span>任务规划</span>
                    </h3>
                    <div className="space-y-2">
                        {state.generatedPlan.map((task, index) => (
                            <div key={task.step_id} className="flex items-start gap-2 text-sm">
                                <span className="text-gray-500 flex-shrink-0">{index + 1}.</span>
                                <div className="flex-1 min-w-0">
                                    <div className="font-medium truncate">{task.description}</div>
                                    <div className="text-xs text-gray-500 mt-0.5">
                                        类型: {task.type}
                                    </div>
                                </div>
                                {state.executionSteps[index] && (
                                    <TaskStatusIcon status={state.executionSteps[index].status} />
                                )}
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* 6. 工具调用列表（旧版，兼容） */}
            {state.toolCalls.length > 0 && (
                <div className="space-y-2">
                    {state.toolCalls.map((tool) => (
                        <ToolCallCard key={tool.id} tool={tool} />
                    ))}
                </div>
            )}

            {/* 7. 正文输出（三流架构 - Content Stream） */}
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
    tool: ToolCallLog;
}

const ToolCallCard: React.FC<ToolCallCardProps> = ({ tool }) => {

    // 状态图标
    const statusIcon = {
        pending: <Clock className="w-4 h-4 text-gray-400" />,
        running: <Loader2 className="w-4 h-4 animate-spin text-blue-500" />,
        success: <CheckCircle2 className="w-4 h-4 text-green-500" />,
        failed: <XCircle className="w-4 h-4 text-red-500" />,
    }[tool.status] || <Clock className="w-4 h-4 text-gray-400" />;

    // 状态颜色
    const statusColor = {
        pending: 'border-gray-200 dark:border-gray-700',
        running: 'border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950',
        success: 'border-green-200 dark:border-green-800',
        failed: 'border-red-200 dark:border-red-800 bg-red-50 dark:bg-red-950',
    }[tool.status] || 'border-gray-200 dark:border-gray-700';

    return (
        <div className={`flex items-center gap-2 px-3 py-2 rounded-md border ${statusColor} max-h-10`}>
            {/* 状态图标 */}
            <div className="flex-shrink-0">
                {statusIcon}
            </div>

            {/* 工具图标 */}
            <Wrench className="w-4 h-4 text-gray-500 flex-shrink-0" />

            {/* 工具名称 */}
            <span className="text-sm font-medium text-gray-900 dark:text-gray-100 flex-shrink-0">
                {tool.tool_display_name}
            </span>

            {/* 持续时间 */}
            {tool.duration_ms && (
                <span className="text-xs text-gray-500 flex-shrink-0">
                    {(tool.duration_ms / 1000).toFixed(1)}s
                </span>
            )}

            {/* 结果摘要（仅成功时显示）*/}
            {tool.status === 'success' && tool.result_summary && (
                <div className="flex-1 min-w-0 text-sm text-gray-600 dark:text-gray-400 truncate">
                    {tool.result_summary}
                </div>
            )}

            {/* 错误信息（仅失败时显示）*/}
            {tool.status === 'failed' && (
                <div className="flex-1 min-w-0 text-sm text-red-600 dark:text-red-400 truncate">
                    执行失败
                </div>
            )}
        </div>
    );
};

// ==================== 任务状态图标组件 ====================

interface TaskStatusIconProps {
    status: 'pending' | 'running' | 'success' | 'failed' | 'completed';
}

const TaskStatusIcon: React.FC<TaskStatusIconProps> = ({ status }) => {
    const icons = {
        pending: <Clock className="w-4 h-4 text-gray-400 flex-shrink-0" />,
        running: <Loader2 className="w-4 h-4 animate-spin text-blue-500 flex-shrink-0" />,
        success: <CheckCircle2 className="w-4 h-4 text-green-500 flex-shrink-0" />,
        completed: <CheckCircle2 className="w-4 h-4 text-green-500 flex-shrink-0" />,  // 🔥 'completed' 等同于 'success'
        failed: <XCircle className="w-4 h-4 text-red-500 flex-shrink-0" />,
    };

    return icons[status];
};

export default AgentStatus;
