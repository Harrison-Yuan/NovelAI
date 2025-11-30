import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 新建矛盾对话框（占位）
 */
import { Button } from '@/components/ui/button';
export function AddConflictDialog({ onClose }) {
    return (_jsx("div", { className: "fixed inset-0 bg-black/50 flex items-center justify-center z-50", children: _jsxs("div", { className: "bg-white rounded-lg p-6 max-w-md w-full", children: [_jsx("h3", { className: "text-lg font-semibold mb-4", children: "\u65B0\u5EFA\u77DB\u76FE" }), _jsx("p", { className: "text-sm text-gray-500 mb-4", children: "\u65B0\u5EFA\u77DB\u76FE\u529F\u80FD\u5F00\u53D1\u4E2D..." }), _jsx("div", { className: "flex justify-end", children: _jsx(Button, { onClick: onClose, children: "\u5173\u95ED" }) })] }) }));
}
