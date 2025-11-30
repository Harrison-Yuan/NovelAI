import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { X, Edit3, BookOpen } from 'lucide-react';
import { useNovelStore } from '@/stores/novel.store';
export function EditorTabs() {
    const { currentNovel, setCurrentNovel } = useNovelStore();
    // 打开的标签页
    const tabs = [
        { id: 'home', title: '作家助手', type: 'home' },
        ...(currentNovel ? [{
                id: `work-${currentNovel.id}`,
                title: currentNovel.title || currentNovel.name || currentNovel.id,
                type: 'editor',
                workId: currentNovel.id,
            }] : []),
    ];
    const activeTabId = currentNovel ? `work-${currentNovel.id}` : 'home';
    const handleTabClick = (tab) => {
        if (tab.type === 'home') {
            // 返回首页
            setCurrentNovel(null);
        }
        // 如果是编辑器标签，已经是当前作品，不需要操作
    };
    const handleCloseTab = (tab, e) => {
        e.stopPropagation();
        if (tab.type === 'editor') {
            // 关闭编辑器，返回首页
            setCurrentNovel(null);
        }
    };
    return (_jsx("div", { className: "flex items-center h-10 bg-[#e5e5e5] border-b border-gray-300 px-2 gap-1", children: tabs.map((tab) => {
            const isActive = activeTabId === tab.id;
            return (_jsxs("div", { onClick: () => handleTabClick(tab), className: `
              flex items-center gap-2 px-3 h-7 rounded-md cursor-pointer
              transition-colors duration-150
              ${isActive
                    ? 'bg-white text-gray-900 shadow-sm'
                    : 'bg-transparent text-gray-600 hover:bg-gray-200'}
            `, children: [tab.type === 'home' ? (_jsx(Edit3, { className: "w-3.5 h-3.5 text-gray-500" })) : (_jsx(BookOpen, { className: "w-3.5 h-3.5 text-blue-500" })), _jsx("span", { className: "text-sm font-medium max-w-[150px] truncate", children: tab.title }), tab.type === 'editor' && (_jsx("button", { onClick: (e) => handleCloseTab(tab, e), className: "ml-1 p-0.5 hover:bg-gray-300 rounded transition-colors", children: _jsx(X, { className: "w-3 h-3" }) }))] }, tab.id));
        }) }));
}
