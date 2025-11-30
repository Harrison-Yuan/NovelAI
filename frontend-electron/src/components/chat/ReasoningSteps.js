import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { StatusIcons } from '@/types/chat.types';
export const ReasoningSteps = ({ steps }) => {
    if (steps.length === 0)
        return null;
    return (_jsxs("div", { className: "space-y-2", children: [_jsx("div", { className: "text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2", children: "\uD83D\uDCAD \u63A8\u7406\u8FC7\u7A0B:" }), steps.map((step, index) => (_jsx("div", { className: "pl-4 border-l-2 border-gray-300 dark:border-gray-600", children: _jsxs("div", { className: "flex items-start gap-2 mb-1", children: [_jsxs("span", { className: "text-xs font-semibold text-gray-500 dark:text-gray-400 mt-0.5", children: [step.step, "."] }), _jsxs("div", { className: "flex-1", children: [_jsx("div", { className: "text-sm text-gray-700 dark:text-gray-300", children: step.thought }), step.action && (_jsxs("div", { className: "mt-1 text-xs text-gray-600 dark:text-gray-400", children: ["\u2192 \u52A8\u4F5C: ", _jsx("span", { className: "font-mono", children: step.action_display || step.action })] })), step.observation && (_jsxs("div", { className: "mt-1 flex items-start gap-1", children: [_jsx("span", { className: "text-xs", children: step.status === 'success' ? StatusIcons.success :
                                                step.status === 'failed' ? StatusIcons.failed :
                                                    StatusIcons.pending }), _jsx("span", { className: "text-xs text-gray-600 dark:text-gray-400", children: step.observation })] }))] })] }) }, step.step)))] }));
};
