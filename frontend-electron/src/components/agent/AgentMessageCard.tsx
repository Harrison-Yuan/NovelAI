/**
 * Agent 消息卡片 - 时间线式展示
 * 
 * 按时间顺序穿插显示 Agent 执行过程和内容
 *
 * 🔥 性能优化：
 * 1. React.memo — 避免配着输入框 onChange 等父重渲染时不必要的伊子重渲染
 * 2. 流巪ustream_records 合并为单一内容块 — node 只调用一次 ReactMarkdown
 */

import React, { useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { TokenStats } from '../chat/TokenStats';
import { ResultCardList } from '../chat/ResultCard';
import type { ChatMessage } from '@/types/chat.types';
import { Loader2, FileText, Brain } from 'lucide-react';

interface AgentMessageCardProps {
  message: ChatMessage;
}

// 时间线事件类型
type TimelineEvent = {
  type: 'status' | 'thought' | 'content';
  timestamp: string;
  agent?: string;
  content: string;
  content_type?: string;   // 'text' | 'json' — 来自后端 StatusMetadata
  thoughtType?: string;
};

// ==================== 工具结果内容渲染器 ====================

/** 从原始字符串提取单个字段值（支持 Python dict 和 JSON 格式） */
function extractField(raw: string, key: string): string {
  // 匹配 'key': 'value' 或 "key": "value" 或 "key": 123
  const re = new RegExp(`['"]${key}['"]\\s*:\\s*['"]?([^'"{}\\[\\],]+)['"]?`, 'i');
  const m = raw.match(re);
  return m ? m[1].trim().replace(/^None$/, '') : '';
}

/** 检测内容是否是结构数据（JSON/Python dict/list） */
function isStructuredContent(raw: string): boolean {
  const t = raw.trim();
  return (
    (t.startsWith('{') && t.endsWith('}') && t.length > 80) ||
    (t.startsWith('[') && t.endsWith(']') && t.includes("':"))
  );
}

/** 从原始字符串生成人可读摘要 */
function buildSummary(raw: string): string {
  const parts: string[] = [];
  const title = extractField(raw, 'work_title') || extractField(raw, 'title') ||
    extractField(raw, 'work_name') || extractField(raw, 'name') ||
    extractField(raw, 'chapter_title') || extractField(raw, 'chapter_id');
  if (title) parts.push(title);

  const totalCh = extractField(raw, 'total_chapters');
  if (totalCh) parts.push(`共 ${totalCh} 章`);

  const totalCnt = extractField(raw, 'total_count');
  if (totalCnt) parts.push(`共 ${totalCnt} 条`);

  const wordCnt = extractField(raw, 'word_count');
  if (wordCnt) parts.push(`${wordCnt} 字`);

  if (parts.length === 0) {
    // 展示前几个 key
    const keys = [...raw.matchAll(/['"]([a-z_]+)['"]\s*:/gi)]
      .map(m => m[1]).slice(0, 3);
    if (keys.length) parts.push(keys.join(', ') + ' …');
  }

  return parts.join(' · ') || '查询结果';
}

// 为避免 Tailwind 动态类名扫描不到，使用显式映射对象
const COLOR_CLASSES = {
  blue: {
    text: 'text-blue-700 dark:text-blue-300',
    title: 'text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-200',
    pre: 'bg-blue-50/30 border-blue-200/60 dark:bg-blue-950/20 dark:border-blue-800/40',
  },
  purple: {
    text: 'text-purple-700 dark:text-purple-300',
    title: 'text-purple-600 dark:text-purple-400 hover:text-purple-800 dark:hover:text-purple-200',
    pre: 'bg-purple-50/30 border-purple-200/60 dark:bg-purple-950/20 dark:border-purple-800/40',
  },
};

const StatusContent: React.FC<{ content: string; color: 'blue' | 'purple'; contentType?: string }> = ({ content, color, contentType }) => {
  const cls = COLOR_CLASSES[color];

  // 使用后端标记为首要判断，凋退到启发式检测为备用
  const isJson = contentType === 'json' || isStructuredContent(content);

  if (!isJson) {
    return <span className={cls.text}>{content}</span>;
  }

  const summary = buildSummary(content);

  // 尝试格式化 JSON（备用：失败时显示原始内容）
  let formatted = content;
  try {
    const jsonLike = content
      .replace(/'/g, '"')
      .replace(/\bNone\b/g, 'null')
      .replace(/\bTrue\b/g, 'true')
      .replace(/\bFalse\b/g, 'false');
    formatted = JSON.stringify(JSON.parse(jsonLike), null, 2);
  } catch {
    // Parse failed, show raw
  }

  return (
    <details className="w-full cursor-pointer group">
      <summary className={`list-none flex items-center gap-1.5 cursor-pointer select-none transition-colors ${cls.title}`}>
        <span className="opacity-50 group-open:rotate-90 transition-transform duration-150 inline-block text-[9px]">&#9658;</span>
        <span className="font-medium">{summary}</span>
        <span className="opacity-40 text-[10px]">(JSON)</span>
      </summary>
      <pre className={`mt-1.5 text-[10px] leading-relaxed border rounded p-2 overflow-x-auto whitespace-pre-wrap break-all text-gray-600 dark:text-gray-300 max-h-52 overflow-y-auto ${cls.pre}`}>
        {formatted}
      </pre>
    </details>
  );
};


const AgentMessageCardInner: React.FC<AgentMessageCardProps> = ({ message }) => {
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
        content: log.summary || '',
        content_type: log.content_type || 'text',   // 来自后端 content_type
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
    // 如果消息已有 content（历史消息加载时），直接用 content，不再逐条加 stream_records
    // 这避免历史消息的数百条 stream_records 各自调用一次 ReactMarkdown
    if (content && stream_records.length > 0 && content === stream_records.map(r => r.content).join('')) {
      // 内容完全由 stream_records 合并而来，直接展示 content
      rawEvents.push({
        type: 'content',
        timestamp: stream_records[0]?.timestamp || timestamp,
        agent: stream_records[0]?.agent,
        content: content,
      });
    } else if (content && stream_records.length === 0) {
      // 历史消息：content 已合并，stream_records 为空，直接利用 content
      rawEvents.push({
        type: 'content',
        timestamp: timestamp,
        content: content,
      });
    } else {
      // 流式输出期间：逐条添加 stream_records
      stream_records.forEach(record => {
        rawEvents.push({
          type: 'content',
          timestamp: record.timestamp,
          agent: record.agent,
          content: record.content
        });
      });
    }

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
  }, [subagent_logs, internal_thoughts, stream_records, content, timestamp]);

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
                <span className="flex-1 min-w-0">
                  <StatusContent content={event.content} color="blue" contentType={event.content_type} />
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
                <span className="flex-1 min-w-0">
                  <StatusContent content={event.content} color="purple" contentType={event.content_type} />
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

export const AgentMessageCard = React.memo(AgentMessageCardInner);

export default AgentMessageCard;
