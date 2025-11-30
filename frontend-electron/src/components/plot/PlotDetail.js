import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 情节详情组件（占位）
 */
import { ScrollArea } from '@/components/ui/scroll-area';
import { Button } from '@/components/ui/button';
import { Edit, Trash2 } from 'lucide-react';
export function PlotDetail({ plot, onUpdate, onDelete }) {
    const getTypeLabel = (type) => {
        const labels = { main: '主线情节', sub: '支线情节', background: '背景情节' };
        return labels[type] || type;
    };
    const getStatusLabel = (status) => {
        const labels = {
            planning: '规划中',
            ongoing: '进行中',
            completed: '已完成'
        };
        return labels[status] || status;
    };
    return (_jsx(ScrollArea, { className: "h-full", children: _jsxs("div", { className: "p-4 space-y-4", children: [_jsxs("div", { className: "flex items-start justify-between", children: [_jsxs("div", { className: "flex-1", children: [_jsx("h3", { className: "text-lg font-semibold mb-1", children: plot.name }), _jsx("div", { className: "flex items-center gap-2 text-sm text-gray-500", children: _jsx("span", { children: getTypeLabel(plot.type) }) })] }), _jsxs("div", { className: "flex gap-1", children: [_jsx(Button, { size: "sm", variant: "ghost", onClick: onUpdate, children: _jsx(Edit, { className: "w-4 h-4" }) }), _jsx(Button, { size: "sm", variant: "ghost", onClick: onDelete, children: _jsx(Trash2, { className: "w-4 h-4" }) })] })] }), _jsx("div", { className: "flex items-center gap-4 p-3 bg-gray-50 rounded-lg", children: _jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-500 mb-1", children: "\u72B6\u6001" }), _jsx("div", { className: "font-medium", children: getStatusLabel(plot.status) })] }) }), plot.description && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u60C5\u8282\u63CF\u8FF0" }), _jsx("div", { className: "text-sm text-gray-600 whitespace-pre-wrap", children: plot.description })] })), plot.character_names && plot.character_names.length > 0 && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u6D89\u53CA\u89D2\u8272" }), _jsx("div", { className: "flex flex-wrap gap-2", children: plot.character_names.map((name, index) => (_jsx("span", { className: "px-2 py-1 text-xs bg-blue-50 text-blue-700 rounded", children: name }, index))) })] })), plot.conflict_names && plot.conflict_names.length > 0 && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u5173\u8054\u77DB\u76FE" }), _jsx("div", { className: "flex flex-wrap gap-2", children: plot.conflict_names.map((name, index) => (_jsx("span", { className: "px-2 py-1 text-xs bg-red-50 text-red-700 rounded", children: name }, index))) })] })), _jsx("div", { className: "text-center py-8 text-sm text-gray-400", children: "\u66F4\u591A\u8BE6\u60C5\u529F\u80FD\u5F00\u53D1\u4E2D..." })] }) }));
}
