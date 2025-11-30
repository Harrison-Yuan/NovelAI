import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { cn } from '@/lib/utils';
export const TaskList = ({ tasks, className }) => {
    if (tasks.length === 0) {
        return null;
    }
    const getStatusIcon = (status) => {
        switch (status) {
            case 'completed': return '✓';
            case 'running': return '⏳';
            case 'failed': return '✗';
            default: return '○';
        }
    };
    const getStatusColor = (status) => {
        switch (status) {
            case 'completed': return 'text-green-600 dark:text-green-400';
            case 'running': return 'text-blue-600 dark:text-blue-400';
            case 'failed': return 'text-red-600 dark:text-red-400';
            default: return 'text-gray-400 dark:text-gray-500';
        }
    };
    return (_jsx("div", { className: cn('border-t border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-900/50 px-4 py-3', className), children: _jsxs("div", { className: "max-w-4xl mx-auto", children: [_jsx("div", { className: "text-xs font-medium text-gray-600 dark:text-gray-400 mb-2", children: "\u4EFB\u52A1\u89C4\u5212" }), _jsx("div", { className: "space-y-1.5", children: tasks.map((task, index) => (_jsxs("div", { className: cn('flex items-start gap-2 text-sm transition-all', task.status === 'running' && 'font-medium'), children: [_jsx("span", { className: cn('flex-shrink-0 mt-0.5', getStatusColor(task.status)), children: getStatusIcon(task.status) }), _jsxs("span", { className: "flex-1 text-gray-700 dark:text-gray-300", children: [index + 1, ". ", task.description] })] }, task.id))) })] }) }));
};
