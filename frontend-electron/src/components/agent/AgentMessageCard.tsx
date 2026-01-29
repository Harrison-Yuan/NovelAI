/**
 * Agent 消息卡片 - 统一渲染实时和历史消息
 * 
 * 核心设计：
 * 1. 实时流式消息和历史消息使用相同的组件渲染
 * 2. 保证数据展示顺序、样式、内容完全一致
 * 3. 易于维护和扩展
 */

import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { PlanCard } from './PlanCard';
import { TaskReviewCard } from './TaskReviewCard';
import { SubagentLogViewer } from './SubagentLogViewer';
import { ExecutionStepsViewer } from './ExecutionStepsViewer';
import { TokenStats } from '../chat/TokenStats';
import type { ChatMessage } from '@/types/chat.types';
import type { TaskReviewRequestEvent } from '@/types/agent';

interface AgentMessageCardProps {
  message: ChatMessage;
}

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const {
    content,
    isStreaming = false,
    timestamp,
    tokens_used = 0,
    prompt_tokens = 0,
    completion_tokens = 0,
    cache_hit_tokens = 0,
    cache_hit_rate = 0,
    tokens_saved = 0,
    // 🔥 结构化数据
    plan,
    executionSteps,
    totalSteps,
    subagent_logs,
    tool_calls,
    internal_thoughts,
    // 🔥 任务审核数据
    taskReviewRequest,
    currentTaskProgress
  } = message;

  // 🔥 转换数据格式以适配现有组件
  const subagentLogs = React.useMemo(() => {
    if (!subagent_logs || subagent_logs.length === 0) return [];
    
    // 将 start/end 事件配对成完整的日志
    const logs: Array<{
      step_id: string;
      subagent_type: string;
      subagent_display: string;
      objective: string;
      status: 'running' | 'success' | 'failed';
      summary?: string;
      startTime: string;
      endTime?: string;
    }> = [];

    const startEvents = subagent_logs.filter(log => log.type === 'start');
    const endEvents = subagent_logs.filter(log => log.type === 'end');

    startEvents.forEach(start => {
      const end = endEvents.find(e => e.subagent_type === start.subagent_type);
      logs.push({
        step_id: start.step_id || '',
        subagent_type: start.subagent_type || '',
        subagent_display: start.subagent_display || '',
        objective: start.objective || '',
        status: end ? (end.success ? 'success' : 'failed') : 'running',
        summary: end?.summary,
        startTime: start.timestamp,
        endTime: end?.timestamp
      });
    });

    return logs;
  }, [subagent_logs]);

  const toolCallLogs = React.useMemo(() => {
    if (!tool_calls || tool_calls.length === 0) return [];
    
    // 将 start/result 事件配对成完整的工具调用
    const calls: Array<{
      id: string;
      tool_name: string;
      tool_display_name: string;
      args?: Record<string, any>;
      status: 'running' | 'success' | 'failed';
      result_summary?: string;
      duration_ms?: number;
      startTime: string;
      endTime?: string;
    }> = [];

    const startEvents = tool_calls.filter(call => call.type === 'start');
    const resultEvents = tool_calls.filter(call => call.type === 'result');

    startEvents.forEach((start, index) => {
      const result = resultEvents.find(r => r.tool_name === start.tool_name);
      calls.push({
        id: `${start.tool_name}_${index}`,
        tool_name: start.tool_name,
        tool_display_name: start.tool_display_name || start.tool_name,
        args: start.args,
        status: result ? (result.success ? 'success' : 'failed') : 'running',
        result_summary: result?.result_summary,
        duration_ms: result?.duration_ms,
        startTime: start.timestamp,
        endTime: result?.timestamp
      });
    });

    return calls;
  }, [tool_calls]);

  // 🔥 计算是否有任何内容需要显示
  const hasContent = content || 
    (plan && plan.length > 0) ||
    (executionSteps && executionSteps.length > 0) ||
    (subagentLogs.length > 0) ||
    (toolCallLogs.length > 0) ||
    taskReviewRequest ||
    currentTaskProgress;

  if (!hasContent) {
    return null;
  }

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-3 message-animate-assistant">
        {/* 🔥 1. 计划卡片（最先显示） */}
        {plan && plan.length > 0 && (
          <PlanCard
            plan={plan.map(step => ({
              step_id: step.step_id,
              description: step.description,
              type: step.type as any,
              objective: step.objective
            }))}
            waitingForApproval={!isStreaming && !content}  // 只有在非流式且无内容时才等待审批
          />
        )}

        {/* 🔥 1.5 任务进度指示器 */}
        {currentTaskProgress && (
          <div className="bg-blue-50 dark:bg-blue-950 border border-blue-200 dark:border-blue-800 rounded-lg p-3">
            <div className="flex items-center gap-3">
              <div className="flex-1">
                <div className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-400 mb-2">
                  <span>正在执行：{currentTaskProgress.description}</span>
                  <span className="font-medium">{currentTaskProgress.percentage}%</span>
                </div>
                <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                  <div 
                    className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${currentTaskProgress.percentage}%` }}
                  />
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 🔥 1.6 任务审核卡片 */}
        {taskReviewRequest && (
          <TaskReviewCard reviewRequest={taskReviewRequest as TaskReviewRequestEvent} />
        )}

        {/* 🔥 1.7 执行步骤可视化（战略层） */}
        {executionSteps && executionSteps.length > 0 && (
          <ExecutionStepsViewer 
            steps={executionSteps}
            totalSteps={totalSteps || executionSteps.length}
          />
        )}

        {/* 🔥 2. 子代理执行日志 + 工具调用 */}
        {subagentLogs.length > 0 && (
          <>
            <SubagentLogViewer 
              logs={subagentLogs}
              toolCalls={toolCallLogs}
            />
            
            {/* 进度指示器 */}
            {plan && plan.length > 0 && (
              <div className="bg-blue-50 dark:bg-blue-950 border border-blue-200 dark:border-blue-800 rounded-lg p-3">
                <div className="flex items-center gap-3">
                  <div className="flex-1">
                    <div className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-400 mb-2">
                      <span>执行进度</span>
                      <span className="font-medium">
                        {subagentLogs.filter(log => log.status !== 'running').length} / {plan.length}
                      </span>
                    </div>
                    <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                      <div 
                        className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                        style={{ 
                          width: `${(subagentLogs.filter(log => log.status !== 'running').length / plan.length) * 100}%` 
                        }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            )}
          </>
        )}

        {/* 🔥 3. 最终内容输出 */}
        {content && (
          <div className="pt-3 border-t border-gray-100 dark:border-gray-800">
            {isStreaming ? (
              /* 流式输出：纯文本渲染 */
              <div className="text-sm leading-relaxed text-gray-900 dark:text-gray-100 whitespace-pre-wrap break-words">
                {content}
                <span className="inline-block w-1.5 h-4 ml-1 bg-blue-500 rounded-sm animate-pulse" />
              </div>
            ) : (
              /* 流式结束：Markdown 渲染 */
              <div className="prose prose-sm dark:prose-invert max-w-none prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0 prose-headings:font-semibold prose-h1:text-lg prose-h2:text-base prose-h3:text-sm prose-h1:my-2 prose-h2:my-1.5 prose-h3:my-1">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {content}
                </ReactMarkdown>
              </div>
            )}
          </div>
        )}

        {/* 🔥 4. 时间戳和Token统计（最后显示） */}
        <div className="flex items-center gap-3 text-[10px] text-muted-foreground/60 flex-wrap">
          <span>{new Date(timestamp).toLocaleTimeString()}</span>
          <TokenStats
            tokens_used={tokens_used}
            prompt_tokens={prompt_tokens}
            completion_tokens={completion_tokens}
            cache_hit_tokens={cache_hit_tokens}
            cache_hit_rate={cache_hit_rate}
            tokens_saved={tokens_saved}
            showCost={true}
          />
        </div>
      </div>
    </div>
  );
};

export default AgentMessageCard;

