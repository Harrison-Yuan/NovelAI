import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 阶段卡片组件 - Cursor/Windsurf 风格
 * 简洁的状态消息 + 可折叠详情
 */
import React from 'react';
import { ToolExecution } from './ToolExecution';
import { FileReadIndicator } from './FileReadIndicator';
export const PhaseCard = ({ phase, isActive = false }) => {
    const [showDetails, setShowDetails] = React.useState(false);
    // 获取简洁的状态消息
    const getStatusMessage = () => {
        if (phase.status === 'running' && isActive) {
            switch (phase.name) {
                case 'analyzing': return '正在分析您的请求...';
                case 'executing': return '正在执行操作...';
                case 'summarizing': return '正在生成总结...';
                default: return null; // 其他阶段不显示
            }
        }
        if (phase.status === 'success') {
            switch (phase.name) {
                case 'analyzing': return '好的，我理解了您的需求';
                case 'executing': return null; // 不显示累积的操作数量，工具会单独展示
                case 'summarizing': return null; // 总结阶段不显示状态消息
                default: return null; // 其他阶段不显示
            }
        }
        if (phase.status === 'failed') {
            return `${phase.display}失败`;
        }
        return null;
    };
    // 判断是否应该显示这个阶段
    const shouldShow = () => {
        // 进行中的阶段始终显示
        if (phase.status === 'running' && isActive) {
            return true;
        }
        // 只显示关键阶段
        if (phase.status === 'success') {
            // analyzing 需要有状态消息
            if (phase.name === 'analyzing')
                return true;
            // executing 只在有工具时显示（不需要状态消息）
            if (phase.name === 'executing')
                return phase.tools.length > 0;
        }
        // 失败的阶段显示
        if (phase.status === 'failed') {
            return true;
        }
        return false;
    };
    const statusMessage = getStatusMessage();
    // 如果不应该显示，返回 null
    if (!shouldShow()) {
        return null;
    }
    // executing 阶段成功时，只显示工具列表，不显示状态消息
    if (phase.name === 'executing' && phase.status === 'success' && !statusMessage) {
        // 直接渲染工具列表
        return (_jsx("div", { className: "mb-2 space-y-1", children: phase.tools.map((tool, idx) => (_jsx(ToolExecution, { tool: tool, compact: true }, `${tool.tool_name}-${idx}`))) }));
    }
    const hasDetails = phase.tools.length > 0;
    const isRunning = phase.status === 'running' && isActive;
    // 提取文件阅读信息
    const getFileReadInfo = (tool) => {
        const observation = tool.observation || '';
        const summary = typeof tool.summary === 'string' ? tool.summary : '';
        const text = observation + summary;
        // 匹配文件名和行号
        const fileMatch = text.match(/(?:Read|读取|查看)\s+([^\s]+\.(?:py|ts|tsx|js|jsx|md))\s*(?:#L(\d+)(?:-(\d+))?)?/i);
        if (fileMatch) {
            return {
                fileName: fileMatch[1],
                lineStart: fileMatch[2] ? parseInt(fileMatch[2]) : undefined,
                lineEnd: fileMatch[3] ? parseInt(fileMatch[3]) : undefined
            };
        }
        return null;
    };
    return (_jsxs("div", { className: "mb-3", children: [_jsx("div", { className: "flex items-start gap-2", children: _jsxs("div", { className: "flex-1", children: [_jsxs("div", { className: "text-[15px] leading-relaxed text-gray-900 dark:text-gray-100", children: [statusMessage, phase.status === 'success' && statusMessage && (_jsx("span", { className: "ml-1 text-green-600 dark:text-green-400", children: "\u2713" })), phase.status === 'failed' && (_jsx("span", { className: "ml-1 text-red-600 dark:text-red-400", children: "\u2717" })), isRunning && (_jsx("span", { className: "ml-1 inline-block animate-spin", children: "\u23F3" }))] }), hasDetails && phase.status === 'success' && !showDetails && (_jsx("div", { className: "mt-1.5 flex flex-wrap gap-1.5", children: phase.tools.map((tool, idx) => {
                                const fileInfo = getFileReadInfo(tool);
                                if (fileInfo) {
                                    return (_jsx(FileReadIndicator, { fileName: fileInfo.fileName, lineStart: fileInfo.lineStart, lineEnd: fileInfo.lineEnd }, idx));
                                }
                                return null;
                            }) })), hasDetails && phase.status === 'success' && !showDetails && (_jsx("div", { className: "mt-1 text-xs text-gray-500 dark:text-gray-400", children: phase.tools.filter(t => !getFileReadInfo(t)).map(t => t.tool_display).join(', ') })), hasDetails && phase.status === 'success' && (_jsxs("button", { onClick: () => setShowDetails(!showDetails), className: "mt-1 text-xs text-blue-600 dark:text-blue-400 hover:underline inline-flex items-center gap-1", children: [_jsx("span", { children: showDetails ? '▼' : '▶' }), _jsx("span", { children: showDetails ? '隐藏详情' : '查看详情' })] }))] }) }), showDetails && hasDetails && (_jsx("div", { className: "mt-2 ml-4 pl-3 border-l-2 border-gray-200 dark:border-gray-700", children: _jsx("div", { className: "space-y-1.5", children: phase.tools.map((tool, index) => (_jsx(ToolExecution, { tool: tool, compact: true }, `${tool.tool_name}-${index}`))) }) })), isRunning && hasDetails && (_jsx("div", { className: "mt-2 ml-4 pl-3 border-l-2 border-blue-400 dark:border-blue-500", children: _jsx("div", { className: "space-y-1.5", children: phase.tools.map((tool, index) => (_jsx(ToolExecution, { tool: tool, compact: true }, `${tool.tool_name}-${index}`))) }) }))] }));
};
