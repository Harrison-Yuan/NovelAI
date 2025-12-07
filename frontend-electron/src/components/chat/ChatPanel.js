import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useRef, useState } from 'react';
import { useChatStore } from '@/stores/chat.store';
import { useChatStream } from '@/hooks/useChatStream';
import { useNovelStore } from '@/stores/novel.store';
import { Button } from '@/components/ui/button';
import { TaskList } from './TaskList';
import { MessageCard } from './MessageCard';
import { Send, X, Plus, Loader2, Sparkles, } from 'lucide-react';
import { cn } from '@/lib/utils';
import './chat-panel.css';
export function ChatPanel() {
    const { currentInput, setCurrentInput, toggleChatPanel, createSession, currentSessionId, selectedModel, setSelectedModel, } = useChatStore();
    const { currentNovel, currentChapter, loadVolumesAndChapters, updateChapterContent } = useNovelStore();
    const [messages, setMessages] = useState([]);
    // 为历史消息添加折叠状态控制
    const handleToggleThinking = (messageId) => {
        setMessages(prev => prev.map(msg => msg.id === messageId
            ? { ...msg, isThinkingCollapsed: !msg.isThinkingCollapsed }
            : msg));
    };
    const handleTogglePlanning = (messageId) => {
        setMessages(prev => prev.map(msg => msg.id === messageId
            ? { ...msg, isPlanningCollapsed: !msg.isPlanningCollapsed }
            : msg));
    };
    const { currentMessage, tasks, streamingChapter, isStreaming, send, toggleThinkingCollapsed, togglePlanningCollapsed } = useChatStream({
        onMessageComplete: (message) => {
            setMessages(prev => [...prev, message]);
        },
        onError: (error) => {
            console.error('Chat error:', error);
        },
        onChapterUpdate: () => {
            // Agent 操作了章节，刷新章节树
            console.log('📚 onChapterUpdate triggered, currentNovel:', currentNovel?.id);
            if (currentNovel?.id) {
                console.log('🔄 Loading volumes and chapters for novel:', currentNovel.id);
                loadVolumesAndChapters(currentNovel.id);
            }
            else {
                console.warn('⚠️ No current novel, cannot refresh chapter tree');
            }
        },
        onContentStream: (chapterId, content, isComplete) => {
            // 实时更新章节内容
            console.log(`📝 Content stream: chapter=${chapterId}, length=${content.length}, complete=${isComplete}`);
            // 更新章节内容到 store（会自动同步到编辑器）
            updateChapterContent(chapterId, content);
            if (isComplete) {
                console.log('✅ 章节内容生成完成');
                // 刷新章节树（更新字数等信息）
                if (currentNovel?.id) {
                    loadVolumesAndChapters(currentNovel.id);
                }
            }
        }
    });
    const messagesEndRef = useRef(null);
    const textareaRef = useRef(null);
    // 自动滚动到底部
    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages, isStreaming]);
    // 初始化会话
    useEffect(() => {
        if (!currentSessionId) {
            createSession();
        }
    }, [currentSessionId, createSession]);
    // 自动调整 textarea 高度
    useEffect(() => {
        if (textareaRef.current) {
            textareaRef.current.style.height = 'auto';
            textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px';
        }
    }, [currentInput]);
    const handleSend = async () => {
        if (!currentInput.trim() || isStreaming)
            return;
        const userMessage = currentInput;
        setCurrentInput('');
        // 添加用户消息
        setMessages(prev => [...prev, {
            id: `user_${Date.now()}`,
            role: 'user',
            content: userMessage,
            timestamp: new Date().toISOString()
        }]);
        // 发送到 Agent，包含模型选择
        await send(userMessage, {
            work_id: currentNovel?.id,
            current_chapter: currentChapter?.id,
            model: selectedModel
        });
    };
    const handleKeyDown = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    };
    return (_jsxs("div", {
        className: "w-80 bg-white border-l border-gray-200 flex flex-col h-full", children: [_jsxs("div", { className: "flex items-center justify-between px-4 py-3 border-b bg-muted/30", children: [_jsxs("div", { className: "flex items-center gap-2", children: [_jsx("div", { className: "flex items-center justify-center w-6 h-6 rounded bg-gradient-to-br from-blue-500 to-purple-600", children: _jsx(Sparkles, { className: "h-4 w-4 text-white" }) }), _jsx("span", { className: "text-sm font-semibold", children: "妙笔生花" })] }), _jsxs("div", { className: "flex items-center gap-1", children: [_jsx(Button, { variant: "ghost", size: "icon", className: "h-7 w-7", title: "\u65B0\u5BF9\u8BDD", onClick: () => createSession(), children: _jsx(Plus, { className: "h-4 w-4" }) }), _jsx(Button, { variant: "ghost", size: "icon", className: "h-7 w-7", onClick: toggleChatPanel, title: "\u5173\u95ED\u52A9\u624B", children: _jsx(X, { className: "h-4 w-4" }) })] })] }), _jsx("div", {
            className: "flex-1 overflow-y-auto chat-scrollbar", children: messages.length === 0 && !isStreaming ? (_jsxs("div", { className: "flex flex-col items-center justify-center h-full text-center px-6 space-y-6", children: [_jsx("div", { className: "w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center", children: _jsx(Sparkles, { className: "h-8 w-8 text-white" }) }), _jsxs("div", { children: [_jsx("h3", { className: "text-lg font-semibold mb-2", children: "AI \u5C0F\u8BF4\u52A9\u624B" }), _jsx("p", { className: "text-sm text-muted-foreground max-w-xs", children: "\u6211\u53EF\u4EE5\u5E2E\u4F60\u751F\u6210\u5185\u5BB9\u3001\u4F18\u5316\u6587\u672C\u3001\u8BBE\u8BA1\u4EBA\u7269\u3001\u6DA6\u8272\u8BED\u8A00..." })] }), _jsxs("div", { className: "grid grid-cols-1 gap-2 w-full max-w-sm text-xs", children: [_jsx("button", { className: "px-3 py-2 rounded-lg border bg-muted/50 hover:bg-muted text-left suggestion-button", children: "\uD83D\uDCA1 \u5E2E\u6211\u4F18\u5316\u9009\u4E2D\u7684\u6587\u672C" }), _jsx("button", { className: "px-3 py-2 rounded-lg border bg-muted/50 hover:bg-muted text-left suggestion-button", children: "\u2728 \u751F\u6210\u4E00\u6BB5\u573A\u666F\u63CF\u5199" }), _jsx("button", { className: "px-3 py-2 rounded-lg border bg-muted/50 hover:bg-muted text-left suggestion-button", children: "\uD83C\uDFAD \u8BBE\u8BA1\u4E00\u4E2A\u89D2\u8272" })] })] })) : (_jsxs("div", {
                className: "py-4 space-y-4", children: [messages.map((message) => (_jsx("div", {
                    className: cn(message.role === 'user' ? 'flex justify-end px-4' : ''), children: message.role === 'user' ? (
                        /* 用户消息 - Cursor 风格 */
                        _jsx("div", { className: "max-w-[85%] bg-blue-600 text-white rounded-2xl px-4 py-2.5 shadow-sm message-animate-user", children: _jsx("div", { className: "text-[13px] leading-relaxed whitespace-pre-wrap break-words", children: message.content }) })) : (
                        /* AI 消息 - 使用统一的 MessageCard 组件 */
                        _jsx(MessageCard, { message: message, onToggleThinking: () => handleToggleThinking(message.id), onTogglePlanning: () => handleTogglePlanning(message.id) }))
                }, message.id))), currentMessage && currentMessage.isStreaming && (_jsx(MessageCard, { message: currentMessage, onToggleThinking: toggleThinkingCollapsed, onTogglePlanning: togglePlanningCollapsed })), streamingChapter && (_jsx("div", { className: "px-4 py-3", children: _jsx("div", { className: "p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800", children: _jsxs("div", { className: "flex items-center gap-2 text-sm text-blue-700 dark:text-blue-300", children: [_jsx(Loader2, { className: "w-4 h-4 animate-spin" }), _jsxs("span", { children: ["\u6B63\u5728\u751F\u6210\u300A", streamingChapter.title, "\u300B\u5185\u5BB9..."] }), _jsxs("span", { className: "text-xs text-blue-600 dark:text-blue-400", children: [streamingChapter.content.length, " \u5B57"] })] }) }) })), _jsx("div", { ref: messagesEndRef })]
            }))
        }), _jsx(TaskList, { tasks: tasks }), _jsxs("div", {
            className: "border-t bg-background p-3", children: [_jsxs("div", {
                className: "relative", children: [_jsx("textarea", { ref: textareaRef, value: currentInput, onChange: (e) => setCurrentInput(e.target.value), onKeyDown: handleKeyDown, placeholder: "Ask AI anything... (\u23CE to send)", className: "w-full min-h-[44px] max-h-[200px] resize-none rounded-xl border bg-muted/30 px-4 py-3 pr-12 text-[13px] placeholder:text-muted-foreground/50 focus:outline-none focus:ring-2 focus:ring-blue-500/50 focus:border-transparent transition-all chat-textarea", disabled: isStreaming, rows: 1 }), _jsx(Button, {
                    onClick: handleSend, disabled: !currentInput.trim() || isStreaming, size: "icon", className: cn('absolute right-2 bottom-2 h-8 w-8 rounded-lg transition-all chat-button', currentInput.trim() && !isStreaming
                        ? 'bg-blue-600 hover:bg-blue-700 text-white shadow-sm'
                        : 'bg-muted hover:bg-muted'), children: isStreaming ? (_jsx(Loader2, { className: "h-4 w-4 loading-spin" })) : (_jsx(Send, { className: "h-4 w-4" }))
                })]
            }), _jsxs("div", { className: "mt-2 flex items-center justify-between text-[10px] text-muted-foreground/60", children: [_jsx("span", { children: "\u21E7\u23CE for new line" }), _jsxs("div", { className: "flex items-center gap-2", children: [_jsx("span", { className: "text-[10px]", children: "Model:" }), _jsxs("select", { value: selectedModel, onChange: (e) => setSelectedModel(e.target.value), className: "text-[10px] bg-muted/50 border border-muted-foreground/20 rounded px-2 py-0.5 cursor-pointer hover:bg-muted transition-colors", disabled: isStreaming, children: [_jsx("option", { value: "deepseek", children: "DeepSeek" }), _jsx("option", { value: "gpt-4o", children: "GPT-4o" })] })] })] })]
        })]
    }));
}
