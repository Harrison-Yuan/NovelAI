import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 测试组件 - 验证重构后的聊天功能
 */
import { useState } from 'react';
import { useChatStream } from '@/hooks/useChatStream';
import { MessageCard } from './MessageCard';
import { TaskList } from './TaskList';
export function ChatTest() {
    const [messages, setMessages] = useState([]);
    const [input, setInput] = useState('');
    const { currentMessage, tasks, streamingChapter, isStreaming, send, toggleThinkingCollapsed, togglePlanningCollapsed } = useChatStream({
        onMessageComplete: (message) => {
            console.log('✅ Message completed:', message);
            setMessages(prev => [...prev, message]);
        },
        onError: (error) => {
            console.error('❌ Chat error:', error);
        }
    });
    const handleSend = async () => {
        if (!input.trim() || isStreaming)
            return;
        // 添加用户消息
        const userMessage = {
            id: `user_${Date.now()}`,
            role: 'user',
            content: input.trim(),
            timestamp: new Date().toISOString()
        };
        setMessages(prev => [...prev, userMessage]);
        // 发送到 Agent
        await send(input.trim());
        setInput('');
    };
    return (_jsxs("div", { className: "flex flex-col h-screen max-w-4xl mx-auto border border-gray-200 dark:border-gray-700", children: [_jsxs("div", { className: "p-4 border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800", children: [_jsx("h2", { className: "text-lg font-semibold", children: "Chat \u91CD\u6784\u6D4B\u8BD5" }), _jsx("p", { className: "text-sm text-gray-600 dark:text-gray-400", children: "\u6D4B\u8BD5\u65B0\u7684\u6D88\u606F\u67B6\u6784\uFF1A\u53EF\u6298\u53E0\u63A8\u7406\u8FC7\u7A0B + \u6309\u987A\u5E8F\u5C55\u793A\u5DE5\u5177\u6267\u884C" })] }), _jsxs("div", { className: "flex-1 overflow-y-auto p-4 space-y-4", children: [messages.map((message) => (_jsx("div", { children: message.role === 'user' ? (_jsx("div", { className: "flex justify-end", children: _jsxs("div", { className: "max-w-[80%] bg-blue-500 text-white rounded-lg px-4 py-2", children: [_jsx("div", { className: "whitespace-pre-wrap break-words", children: message.content }), _jsx("div", { className: "text-xs text-blue-100 mt-1", children: new Date(message.timestamp).toLocaleTimeString() })] }) })) : (_jsx(MessageCard, { message: message, onToggleThinking: () => {
                                // 这里应该更新消息的折叠状态，但为了简化测试，暂时不实现
                                console.log('Toggle thinking for message:', message.id);
                            }, onTogglePlanning: () => {
                                console.log('Toggle planning for message:', message.id);
                            } })) }, message.id))), currentMessage && (_jsx(MessageCard, { message: currentMessage, onToggleThinking: toggleThinkingCollapsed, onTogglePlanning: togglePlanningCollapsed })), streamingChapter && (_jsx("div", { className: "p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800", children: _jsxs("div", { className: "flex items-center gap-2 text-sm text-blue-700 dark:text-blue-300", children: [_jsx("div", { className: "w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" }), _jsxs("span", { children: ["\u6B63\u5728\u751F\u6210\u300A", streamingChapter.title, "\u300B\u5185\u5BB9..."] }), _jsxs("span", { className: "text-xs text-blue-600 dark:text-blue-400", children: [streamingChapter.content.length, " \u5B57"] })] }) }))] }), _jsx(TaskList, { tasks: tasks }), _jsx("div", { className: "p-4 border-t border-gray-200 dark:border-gray-700", children: _jsxs("div", { className: "flex gap-2", children: [_jsx("input", { type: "text", value: input, onChange: (e) => setInput(e.target.value), onKeyDown: (e) => e.key === 'Enter' && handleSend(), placeholder: "\u8F93\u5165\u6D88\u606F\u6D4B\u8BD5...", className: "flex-1 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500", disabled: isStreaming }), _jsx("button", { onClick: handleSend, disabled: !input.trim() || isStreaming, className: "px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed", children: isStreaming ? '发送中...' : '发送' })] }) }), _jsxs("div", { className: "p-2 bg-gray-100 dark:bg-gray-800 text-xs", children: [_jsxs("div", { children: ["\u6D88\u606F\u6570\u91CF: ", messages.length] }), _jsxs("div", { children: ["\u5F53\u524D\u6D88\u606F: ", currentMessage ? '有' : '无'] }), _jsxs("div", { children: ["\u4EFB\u52A1\u6570\u91CF: ", tasks.length] }), _jsxs("div", { children: ["\u6D41\u5F0F\u72B6\u6001: ", isStreaming ? '进行中' : '空闲'] })] })] }));
}
