import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 首页 - Dashboard
 * 包含小说作品和模版中心两个入口，以及作者信息
 */
import { useNovelStore } from '@/stores/novel.store';
import { useAuthStore } from '@/stores/auth.store';
import { BookOpen, Sparkles, User } from 'lucide-react';
export function Dashboard() {
    const { setCurrentView } = useNovelStore();
    const { name } = useAuthStore();
    // 导航卡片数据
    const navigationCards = [
        {
            id: 'works',
            title: '小说作品',
            description: '管理你的小说创作',
            icon: BookOpen,
            color: 'from-blue-500 to-blue-600',
            hoverColor: 'hover:from-blue-600 hover:to-blue-700',
            view: 'list',
        },
        {
            id: 'templates',
            title: '模版中心',
            description: '精选大纲模板库',
            icon: Sparkles,
            color: 'from-purple-500 to-purple-600',
            hoverColor: 'hover:from-purple-600 hover:to-purple-700',
            view: 'outline-templates',
        },
    ];
    return (_jsxs("div", { className: "h-full flex flex-col bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800", children: [_jsx("div", { className: "flex-none bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700", children: _jsx("div", { className: "max-w-6xl mx-auto px-8 py-6", children: _jsxs("div", { className: "flex items-center gap-4", children: [_jsx("div", { className: "w-16 h-16 rounded-full bg-gradient-to-br from-blue-400 to-purple-500 flex items-center justify-center text-white text-2xl font-bold shadow-lg", children: name ? name.charAt(0).toUpperCase() : _jsx(User, { className: "w-8 h-8" }) }), _jsxs("div", { className: "flex-1", children: [_jsxs("div", { className: "flex items-center gap-3", children: [_jsx("h1", { className: "text-2xl font-bold text-gray-900 dark:text-white", children: name || '作家' }), _jsx("span", { className: "px-3 py-1 bg-blue-100 dark:bg-blue-900 text-blue-700 dark:text-blue-300 text-sm rounded-full", children: "\u666E\u901A" })] }), _jsx("p", { className: "text-gray-500 dark:text-gray-400 mt-1", children: "\u6B22\u8FCE\u56DE\u6765\uFF0C\u7EE7\u7EED\u4F60\u7684\u521B\u4F5C\u4E4B\u65C5" })] }), _jsxs("div", { className: "flex gap-8", children: [_jsxs("div", { className: "text-center", children: [_jsx("div", { className: "text-2xl font-bold text-gray-900 dark:text-white", children: "0" }), _jsx("div", { className: "text-sm text-gray-500 dark:text-gray-400", children: "\u7801\u5B57\u597D\u53CB" })] }), _jsxs("div", { className: "text-center", children: [_jsx("div", { className: "text-2xl font-bold text-gray-900 dark:text-white", children: "0" }), _jsx("div", { className: "text-sm text-gray-500 dark:text-gray-400", children: "\u7D2F\u8BA1\u5B57\u6570" })] }), _jsxs("div", { className: "text-center", children: [_jsx("div", { className: "text-2xl font-bold text-gray-900 dark:text-white", children: "0" }), _jsx("div", { className: "text-sm text-gray-500 dark:text-gray-400", children: "\u4E3B\u9875\u7C89\u4E1D" })] })] })] }) }) }), _jsx("div", { className: "flex-1 overflow-auto", children: _jsxs("div", { className: "max-w-6xl mx-auto px-8 py-12", children: [_jsxs("div", { className: "mb-8", children: [_jsx("h2", { className: "text-3xl font-bold text-gray-900 dark:text-white mb-2", children: "\u5F00\u59CB\u521B\u4F5C" }), _jsx("p", { className: "text-gray-600 dark:text-gray-400", children: "\u9009\u62E9\u4E00\u4E2A\u529F\u80FD\u5F00\u59CB\u4F60\u7684\u521B\u4F5C\u4E4B\u65C5" })] }), _jsx("div", { className: "grid grid-cols-1 md:grid-cols-2 gap-6", children: navigationCards.map((card) => {
                                const Icon = card.icon;
                                return (_jsxs("button", { onClick: () => setCurrentView(card.view), className: `
                    group relative overflow-hidden
                    bg-white dark:bg-gray-800
                    rounded-2xl shadow-lg hover:shadow-2xl
                    transition-all duration-300
                    border-2 border-transparent hover:border-gray-200 dark:hover:border-gray-700
                    p-8
                    text-left
                  `, children: [_jsx("div", { className: `
                    absolute inset-0 bg-gradient-to-br ${card.color} opacity-0 group-hover:opacity-5
                    transition-opacity duration-300
                  ` }), _jsxs("div", { className: "relative z-10", children: [_jsx("div", { className: `
                      w-16 h-16 rounded-xl bg-gradient-to-br ${card.color}
                      flex items-center justify-center
                      mb-4 shadow-lg
                      group-hover:scale-110 transition-transform duration-300
                    `, children: _jsx(Icon, { className: "w-8 h-8 text-white" }) }), _jsx("h3", { className: "text-2xl font-bold text-gray-900 dark:text-white mb-2 group-hover:text-transparent group-hover:bg-clip-text group-hover:bg-gradient-to-r group-hover:from-blue-600 group-hover:to-purple-600 transition-all duration-300", children: card.title }), _jsx("p", { className: "text-gray-600 dark:text-gray-400", children: card.description }), _jsxs("div", { className: "mt-6 flex items-center text-gray-400 group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors duration-300", children: [_jsx("span", { className: "text-sm font-medium", children: "\u8FDB\u5165" }), _jsx("svg", { className: "w-5 h-5 ml-2 transform group-hover:translate-x-2 transition-transform duration-300", fill: "none", viewBox: "0 0 24 24", stroke: "currentColor", children: _jsx("path", { strokeLinecap: "round", strokeLinejoin: "round", strokeWidth: 2, d: "M13 7l5 5m0 0l-5 5m5-5H6" }) })] })] }), _jsx("div", { className: "absolute -right-8 -bottom-8 w-32 h-32 bg-gradient-to-br from-blue-400/10 to-purple-400/10 rounded-full blur-2xl group-hover:scale-150 transition-transform duration-500" })] }, card.id));
                            }) }), _jsxs("div", { className: "mt-12 p-6 bg-white dark:bg-gray-800 rounded-xl shadow-md border border-gray-200 dark:border-gray-700", children: [_jsx("h3", { className: "text-lg font-semibold text-gray-900 dark:text-white mb-3", children: "\uD83D\uDCA1 \u5FEB\u6377\u63D0\u793A" }), _jsxs("ul", { className: "space-y-2 text-gray-600 dark:text-gray-400", children: [_jsxs("li", { className: "flex items-start gap-2", children: [_jsx("span", { className: "text-blue-500 mt-1", children: "\u2022" }), _jsxs("span", { children: ["\u5728", _jsx("strong", { children: "\u5C0F\u8BF4\u4F5C\u54C1" }), "\u4E2D\u7BA1\u7406\u4F60\u7684\u6240\u6709\u521B\u4F5C\uFF0C\u652F\u6301\u591A\u90E8\u4F5C\u54C1\u540C\u65F6\u7F16\u8F91"] })] }), _jsxs("li", { className: "flex items-start gap-2", children: [_jsx("span", { className: "text-purple-500 mt-1", children: "\u2022" }), _jsxs("span", { children: ["\u5728", _jsx("strong", { children: "\u6A21\u7248\u4E2D\u5FC3" }), "\u6D4F\u89C8\u7CBE\u9009\u5927\u7EB2\u6A21\u677F\uFF0C\u5FEB\u901F\u6784\u5EFA\u6545\u4E8B\u6846\u67B6"] })] }), _jsxs("li", { className: "flex items-start gap-2", children: [_jsx("span", { className: "text-green-500 mt-1", children: "\u2022" }), _jsx("span", { children: "\u4F7F\u7528 AI \u52A9\u624B\u5E2E\u52A9\u4F60\u751F\u6210\u7AE0\u8282\u5185\u5BB9\u3001\u4F18\u5316\u6587\u5B57\u3001\u6784\u601D\u60C5\u8282" })] })] })] })] }) })] }));
}
