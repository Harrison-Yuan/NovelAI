import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 矛盾详情组件（占位）
 */
import { ScrollArea } from '@/components/ui/scroll-area';
import { Button } from '@/components/ui/button';
import { Edit, Trash2, Zap } from 'lucide-react';
export function ConflictDetail({ conflict, onUpdate, onDelete }) {
    const getTypeLabel = (type) => {
        const labels = { main: '主线矛盾', sub: '支线矛盾', micro: '微观矛盾' };
        return labels[type] || type;
    };
    const getCategoryLabel = (category) => {
        const labels = {
            person_vs_person: '人与人',
            person_vs_self: '人与自我',
            person_vs_society: '人与社会',
            person_vs_nature: '人与自然',
            person_vs_fate: '人与命运'
        };
        return labels[category] || category;
    };
    const getStatusLabel = (status) => {
        const labels = {
            brewing: '酝酿中',
            active: '活跃',
            escalating: '升级中',
            resolving: '解决中',
            resolved: '已解决'
        };
        return labels[status] || status;
    };
    return (_jsx(ScrollArea, { className: "h-full", children: _jsxs("div", { className: "p-4 space-y-4", children: [_jsxs("div", { className: "flex items-start justify-between", children: [_jsxs("div", { className: "flex-1", children: [_jsx("h3", { className: "text-lg font-semibold mb-1", children: conflict.name }), _jsxs("div", { className: "flex items-center gap-2 text-sm text-gray-500", children: [_jsx("span", { children: getTypeLabel(conflict.type) }), _jsx("span", { children: "\u2022" }), _jsx("span", { children: getCategoryLabel(conflict.category) })] })] }), _jsxs("div", { className: "flex gap-1", children: [_jsx(Button, { size: "sm", variant: "ghost", onClick: onUpdate, children: _jsx(Edit, { className: "w-4 h-4" }) }), _jsx(Button, { size: "sm", variant: "ghost", onClick: onDelete, children: _jsx(Trash2, { className: "w-4 h-4" }) })] })] }), _jsxs("div", { className: "flex items-center gap-4 p-3 bg-gray-50 rounded-lg", children: [_jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-500 mb-1", children: "\u72B6\u6001" }), _jsx("div", { className: "font-medium", children: getStatusLabel(conflict.status) })] }), _jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-500 mb-1", children: "\u5F3A\u5EA6" }), _jsxs("div", { className: "flex items-center gap-1 font-medium", children: [_jsx(Zap, { className: "w-4 h-4 text-yellow-500" }), conflict.intensity, "/10"] })] })] }), conflict.description && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u77DB\u76FE\u63CF\u8FF0" }), _jsx("div", { className: "text-sm text-gray-600 whitespace-pre-wrap", children: conflict.description })] })), conflict.root_cause && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u6839\u672C\u539F\u56E0" }), _jsx("div", { className: "text-sm text-gray-600 whitespace-pre-wrap", children: conflict.root_cause })] })), conflict.stakes && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u5229\u5BB3\u5173\u7CFB" }), _jsx("div", { className: "text-sm text-gray-600 whitespace-pre-wrap", children: conflict.stakes })] })), conflict.character_names && conflict.character_names.length > 0 && (_jsxs("div", { children: [_jsx("div", { className: "text-sm font-medium text-gray-700 mb-2", children: "\u53C2\u4E0E\u89D2\u8272" }), _jsx("div", { className: "flex flex-wrap gap-2", children: conflict.character_names.map((name, index) => (_jsx("span", { className: "px-2 py-1 text-xs bg-blue-50 text-blue-700 rounded", children: name }, index))) })] })), _jsx("div", { className: "text-center py-8 text-sm text-gray-400", children: "\u66F4\u591A\u8BE6\u60C5\u529F\u80FD\u5F00\u53D1\u4E2D..." })] }) }));
}
