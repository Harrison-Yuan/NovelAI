/**
 * Agent 消息卡片 - 简化版本
 * 
 * 基于新的 SSE 架构，只显示核心内容
 */

import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { TokenStats } from '../chat/TokenStats';
import type { ChatMessage } from '@/types/chat.types';
import { Loader2 } from 'lucide-react';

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
  } = message;

  // 如果没有内容，不显示
  if (!content && !isStreaming) {
    return null;
  }

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-3 message-animate-assistant">
        {/* 流式状态指示器 */}
        {isStreaming && !content && (
          <div className="flex items-center gap-2 text-sm text-blue-600 bg-blue-50 dark:bg-blue-950 border border-blue-200 dark:border-blue-800 rounded-lg px-3 py-2">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>AI 正在思考...</span>
          </div>
        )}

        {/* 内容输出 */}
        {content && (
          <div>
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

        {/* 时间戳和 Token 统计 */}
        {!isStreaming && (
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
        )}
      </div>
    </div>
  );
};

export default AgentMessageCard;

