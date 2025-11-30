import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 工具执行组件 - Cursor/Windsurf 风格
 * 简洁的工具摘要 + 可展开详情
 */
import { useState } from 'react';
export const ToolExecution = ({ tool, compact = false }) => {
    const [isExpanded, setIsExpanded] = useState(false);
    // 获取状态图标
    const getStatusIcon = () => {
        switch (tool.status) {
            case 'completed': return '✓';
            case 'failed': return '✗';
            case 'failed_then_corrected': return '⚠';
            default: return '○';
        }
    };
    // 获取状态颜色
    const getStatusColor = () => {
        switch (tool.status) {
            case 'completed': return 'text-green-600 dark:text-green-400';
            case 'failed': return 'text-red-600 dark:text-red-400';
            case 'failed_then_corrected': return 'text-yellow-600 dark:text-yellow-400';
            default: return 'text-gray-600 dark:text-gray-400';
        }
    };
    // 获取工具摘要
    const getSummary = () => {
        if (tool.summary) {
            return typeof tool.summary === 'string' ? tool.summary : JSON.stringify(tool.summary);
        }
        return tool.observation || '';
    };
    if (compact) {
        // 紧凑模式 - 一行显示
        return (_jsxs("div", { className: "text-xs text-gray-600 dark:text-gray-400 flex items-center gap-1.5", children: [_jsx("span", { className: getStatusColor(), children: getStatusIcon() }), _jsx("span", { children: tool.tool_display }), tool.summary && (_jsxs("span", { className: "text-gray-500 dark:text-gray-500 truncate max-w-xs", children: ["\u00B7 ", getSummary().substring(0, 50)] }))] }));
    }
    // 完整模式 - 可展开
    return (_jsxs("div", { className: "text-sm", children: [_jsxs("div", { className: "flex items-center gap-2 cursor-pointer hover:text-blue-600 dark:hover:text-blue-400 transition-colors", onClick: () => setIsExpanded(!isExpanded), children: [_jsx("span", { className: getStatusColor(), children: getStatusIcon() }), _jsx("span", { className: "font-medium", children: tool.tool_display }), tool.summary && !isExpanded && (_jsxs("span", { className: "text-xs text-gray-500 dark:text-gray-500 truncate flex-1", children: ["\u00B7 ", getSummary().substring(0, 60)] })), _jsx("span", { className: "text-xs text-gray-400", children: isExpanded ? '▼' : '▶' })] }), isExpanded && (_jsxs("div", { className: "mt-2 ml-5 pl-3 border-l border-gray-200 dark:border-gray-700 space-y-2", children: [tool.observation && (_jsxs("div", { children: [_jsx("div", { className: "text-xs font-medium text-gray-500 dark:text-gray-400 mb-1", children: "\u7ED3\u679C:" }), _jsx("div", { className: "text-xs text-gray-700 dark:text-gray-300 whitespace-pre-wrap", children: tool.observation })] })), tool.summary && (_jsxs("div", { children: [_jsx("div", { className: "text-xs font-medium text-gray-500 dark:text-gray-400 mb-1", children: "\u8BE6\u60C5:" }), _jsx("div", { className: "text-xs text-gray-700 dark:text-gray-300", children: typeof tool.summary === 'string' ? tool.summary : (_jsx("pre", { className: "bg-gray-50 dark:bg-gray-800 p-2 rounded overflow-x-auto", children: JSON.stringify(tool.summary, null, 2) })) })] })), tool.correction && (_jsxs("div", { className: "p-2 bg-yellow-50 dark:bg-yellow-900/10 rounded border border-yellow-200 dark:border-yellow-800", children: [_jsx("div", { className: "text-xs font-medium text-yellow-800 dark:text-yellow-300 mb-1", children: "\uD83D\uDD27 \u81EA\u52A8\u4FEE\u6B63" }), _jsx("div", { className: "text-xs text-yellow-700 dark:text-yellow-400", children: tool.correction.reasoning }), _jsx("div", { className: "text-xs text-yellow-600 dark:text-yellow-500 mt-1", children: tool.correction.retry_status === 'success' ? '✓ 修正成功' : '✗ 修正失败' })] }))] }))] }));
};
