import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
export function ConflictRelationshipGraph({ conflicts }) {
    return (_jsx("div", { className: "flex-1 flex items-center justify-center p-8", children: _jsxs("div", { className: "text-center space-y-4", children: [_jsx("div", { className: "text-6xl", children: "\uD83D\uDD78\uFE0F" }), _jsx("h3", { className: "text-lg font-semibold", children: "\u77DB\u76FE\u5173\u7CFB\u7F51" }), _jsx("p", { className: "text-sm text-gray-500", children: conflicts.length > 0
                        ? '关系网可视化功能开发中...'
                        : '还没有创建矛盾' })] }) }));
}
