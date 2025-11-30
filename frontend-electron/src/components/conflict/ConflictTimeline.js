import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
export function ConflictTimeline({ conflict }) {
    return (_jsx("div", { className: "flex-1 flex items-center justify-center p-8", children: _jsxs("div", { className: "text-center space-y-4", children: [_jsx("div", { className: "text-6xl", children: "\u23F1\uFE0F" }), _jsx("h3", { className: "text-lg font-semibold", children: "\u77DB\u76FE\u65F6\u95F4\u7EBF" }), _jsx("p", { className: "text-sm text-gray-500", children: conflict
                        ? '时间线可视化功能开发中...'
                        : '请选择一个矛盾查看时间线' })] }) }));
}
