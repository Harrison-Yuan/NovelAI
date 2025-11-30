import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useOperationHistoryStore } from '@/stores/operation-history.store';
import { Button } from '@/components/ui/button';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Undo2, Redo2, Trash2, Clock, CheckCircle, XCircle, AlertCircle } from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';
import { zhCN } from 'date-fns/locale';
export function OperationHistoryPanel() {
    const { operations, currentIndex, canUndo, canRedo, undo, redo, clearHistory } = useOperationHistoryStore();
    const handleUndo = async () => {
        const operation = undo();
        if (operation) {
            // TODO: 调用后端 API 执行撤销
            console.log('撤销操作:', operation);
        }
    };
    const handleRedo = async () => {
        const operation = redo();
        if (operation) {
            // TODO: 调用后端 API 执行重做
            console.log('重做操作:', operation);
        }
    };
    return (_jsxs("div", { className: "flex flex-col h-full bg-white dark:bg-gray-900 border-l", children: [_jsxs("div", { className: "flex items-center justify-between p-4 border-b", children: [_jsxs("h3", { className: "font-semibold flex items-center gap-2", children: [_jsx(Clock, { className: "w-4 h-4" }), "\u64CD\u4F5C\u5386\u53F2"] }), _jsxs("div", { className: "flex items-center gap-1", children: [_jsx(Button, { variant: "ghost", size: "sm", onClick: handleUndo, disabled: !canUndo(), title: "\u64A4\u9500 (Ctrl+Z)", children: _jsx(Undo2, { className: "w-4 h-4" }) }), _jsx(Button, { variant: "ghost", size: "sm", onClick: handleRedo, disabled: !canRedo(), title: "\u91CD\u505A (Ctrl+Shift+Z)", children: _jsx(Redo2, { className: "w-4 h-4" }) }), _jsx(Button, { variant: "ghost", size: "sm", onClick: clearHistory, disabled: operations.length === 0, title: "\u6E05\u7A7A\u5386\u53F2", children: _jsx(Trash2, { className: "w-4 h-4" }) })] })] }), _jsx(ScrollArea, { className: "flex-1", children: _jsx("div", { className: "p-2 space-y-1", children: operations.length === 0 ? (_jsxs("div", { className: "text-center text-gray-500 py-8", children: [_jsx(Clock, { className: "w-8 h-8 mx-auto mb-2 opacity-50" }), _jsx("p", { className: "text-sm", children: "\u6682\u65E0\u64CD\u4F5C\u5386\u53F2" })] })) : (operations.map((operation, index) => (_jsx(OperationItem, { operation: operation, isActive: index === currentIndex, isFuture: index > currentIndex }, operation.id)))) }) })] }));
}
function OperationItem({ operation, isActive, isFuture }) {
    const getStatusIcon = () => {
        switch (operation.status) {
            case 'applied':
                return _jsx(CheckCircle, { className: "w-4 h-4 text-green-600" });
            case 'rejected':
                return _jsx(XCircle, { className: "w-4 h-4 text-red-600" });
            case 'reverted':
                return _jsx(Undo2, { className: "w-4 h-4 text-gray-400" });
            case 'previewing':
                return _jsx(AlertCircle, { className: "w-4 h-4 text-yellow-600" });
            default:
                return _jsx(Clock, { className: "w-4 h-4 text-gray-400" });
        }
    };
    const getOperationLabel = () => {
        const labels = {
            create_volume: '创建卷',
            create_chapter: '创建章节',
            create_volumes_and_chapters: '批量创建',
            update_chapter_content: '更新内容',
            delete_volume: '删除卷',
            delete_chapter: '删除章节',
            rename_volume: '重命名卷',
            rename_chapter: '重命名章节'
        };
        return labels[operation.type] || operation.type;
    };
    return (_jsx("div", { className: `
        p-3 rounded-lg border transition-all
        ${isActive ? 'bg-blue-50 dark:bg-blue-950 border-blue-300' : 'hover:bg-gray-50 dark:hover:bg-gray-800'}
        ${isFuture ? 'opacity-50' : ''}
      `, children: _jsxs("div", { className: "flex items-start gap-2", children: [getStatusIcon(), _jsxs("div", { className: "flex-1 min-w-0", children: [_jsxs("div", { className: "flex items-center gap-2 mb-1", children: [_jsx("span", { className: "text-sm font-medium", children: getOperationLabel() }), isActive && (_jsx("span", { className: "text-xs bg-blue-600 text-white px-1.5 py-0.5 rounded", children: "\u5F53\u524D" }))] }), _jsx("p", { className: "text-xs text-gray-600 dark:text-gray-400 line-clamp-2", children: operation.description }), _jsx("div", { className: "text-xs text-gray-400 mt-1", children: formatDistanceToNow(operation.timestamp, {
                                addSuffix: true,
                                locale: zhCN
                            }) })] })] }) }));
}
