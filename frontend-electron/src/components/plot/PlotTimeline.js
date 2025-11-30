import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
export function PlotTimeline({ plot }) {
    return (_jsx("div", { className: "flex-1 flex items-center justify-center p-8", children: _jsxs("div", { className: "text-center space-y-4", children: [_jsx("div", { className: "text-6xl", children: "\uD83D\uDCC8" }), _jsx("h3", { className: "text-lg font-semibold", children: "\u60C5\u8282\u65F6\u95F4\u7EBF" }), _jsx("p", { className: "text-sm text-gray-500", children: plot
                        ? '时间线可视化功能开发中...'
                        : '请选择一个情节查看时间线' })] }) }));
}
