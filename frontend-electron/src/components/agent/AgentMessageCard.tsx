/**
 * Agent 消息卡片 - 时间线式展示
 * 
 * 按时间顺序穿插显示 Agent 执行过程和内容
 */

import React, { useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { TokenStats } from '../chat/TokenStats';
import { ResultCardList } from '../chat/ResultCard';
import type { ChatMessage } from '@/types/chat.types';
import { Loader2, FileText, Brain, Sparkles } from 'lucide-react';

interface AgentMessageCardProps {
  message: ChatMessage;
}

// 时间线事件类型
type TimelineEvent = {
  type: 'status' | 'thought' | 'content';
  timestamp: string;
  agent?: string;
  content: string;
  thoughtType?: string;
};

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
    subagent_logs = [],
    internal_thoughts = [],
    stream_records = [],
  } = message;

  // 🔥 合并所有事件并按时间排序，连续 content 事件合并为一条
  const timeline = useMemo(() => {
    const rawEvents: TimelineEvent[] = [];

    // 添加 subagent 日志
    subagent_logs.forEach(log => {
      rawEvents.push({
        type: 'status',
        timestamp: log.timestamp,
        agent: log.subagent_display || log.subagent_type,
        content: log.summary || ''
      });
    });

    // 添加内部思考
    internal_thoughts.forEach(thought => {
      rawEvents.push({
        type: 'thought',
        timestamp: thought.timestamp,
        agent: thought.subagent,
        content: thought.content,
        thoughtType: thought.thought_type
      });
    });

    // 🔥 添加流式内容记录（按时间穿插）
    stream_records.forEach(record => {
      rawEvents.push({
        type: 'content',
        timestamp: record.timestamp,
        agent: record.agent,
        content: record.content
      });
    });

    // 按时间排序
    rawEvents.sort((a, b) =>
      new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
    );

    // 🔥 合并连续的 content 事件为一条，避免逐 token 换行
    const merged: TimelineEvent[] = [];
    for (const event of rawEvents) {
      const last = merged[merged.length - 1];
      if (event.type === 'content' && last?.type === 'content') {
        // 合并到上一条
        last.content += event.content;
      } else {
        merged.push({ ...event });
      }
    }

    return merged;
  }, [subagent_logs, internal_thoughts, stream_records]);

  // 如果没有任何内容，不显示
  if (timeline.length === 0 && !isStreaming) {
    return null;
  }

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-2 message-animate-assistant">
        {/* 流式状态指示器 */}
        {isStreaming && timeline.length === 0 && (
          <div className="flex items-center gap-2 text-sm text-blue-600 bg-blue-50 dark:bg-blue-950 border border-blue-200 dark:border-blue-800 rounded-lg px-3 py-2">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>AI 正在思考...</span>
          </div>
        )}

        {/* 🔥 时间线式展示 */}
        {timeline.map((event, index) => {
          if (event.type === 'status') {
            return (
              <div
                key={index}
                className="flex items-start gap-2 text-xs border-l-2 border-blue-400 pl-2 py-1 bg-blue-50/50 dark:bg-blue-950/30 rounded-r"
              >
                <FileText className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
                <span className="font-medium text-blue-600 dark:text-blue-400 shrink-0">
                  {event.agent}:
                </span>
                <span className="text-gray-700 dark:text-gray-300">
                  {event.content}
                </span>
              </div>
            );
          }

          if (event.type === 'thought') {
            return (
              <div
                key={index}
                className="flex items-start gap-2 text-xs border-l-2 border-purple-400 pl-2 py-1 bg-purple-50/50 dark:bg-purple-950/30 rounded-r"
              >
                <Brain className="h-3.5 w-3.5 text-purple-600 dark:text-purple-400 shrink-0 mt-0.5" />
                <span className="font-medium text-purple-600 dark:text-purple-400 shrink-0">
                  {event.agent}:
                </span>
                <span className="text-gray-700 dark:text-gray-300">
                  {event.content}
                </span>
              </div>
            );
          }

          if (event.type === 'content') {
            return (
              <div key={index} className="pl-2">
                <div className="text-sm leading-relaxed text-gray-900 dark:text-gray-100 prose prose-sm max-w-none dark:prose-invert break-words">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {event.content}
                  </ReactMarkdown>
                  {isStreaming && index === timeline.length - 1 && (
                    <span className="inline-block w-1.5 h-4 ml-1 bg-blue-500 rounded-sm animate-pulse" />
                  )}
                </div>
              </div>
            );
          }

          return null;
        })}

        {/* 📄 结果文件链接卡片 */}
        {message.inline_results && message.inline_results.length > 0 && (
          <ResultCardList results={message.inline_results} />
        )}

        {/* 时间戳和 Token 统计 */}
        {!isStreaming && timeline.length > 0 && (
          <div className="flex items-center gap-3 text-[10px] text-muted-foreground/60 flex-wrap pt-2">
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
        )}
      </div>
    </div>
  );
};

export default AgentMessageCard;

