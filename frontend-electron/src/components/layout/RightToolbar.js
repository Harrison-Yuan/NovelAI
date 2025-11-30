import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { Search, BookText, Map, Users, Lightbulb, Sparkles, Settings, Zap, TrendingUp, GitBranch } from 'lucide-react';
import { cn } from '@/lib/utils';
export function RightToolbar({ onToolSelect, activeTool }) {
    const tools = [
        { id: 'proofread', label: '校对', icon: _jsx(Search, { className: "w-5 h-5" }) },
        { id: 'dictionary', label: '词库', icon: _jsx(BookText, { className: "w-5 h-5" }) },
        { id: 'outline', label: '大纲', icon: _jsx(Map, { className: "w-5 h-5" }) },
        { id: 'characters', label: '角色', icon: _jsx(Users, { className: "w-5 h-5" }) },
        { id: 'conflicts', label: '矛盾', icon: _jsx(Zap, { className: "w-5 h-5" }) },
        { id: 'plots', label: '情节', icon: _jsx(TrendingUp, { className: "w-5 h-5" }) },
        { id: 'foreshadowing', label: '伏笔', icon: _jsx(GitBranch, { className: "w-5 h-5" }) },
        { id: 'worldbuilding', label: '设定', icon: _jsx(Map, { className: "w-5 h-5" }) },
        { id: 'inspiration', label: '灵感', icon: _jsx(Lightbulb, { className: "w-5 h-5" }) },
        { id: 'ai-assistant', label: '妙笔', icon: _jsx(Sparkles, { className: "w-5 h-5" }) },
        { id: 'settings', label: '设置', icon: _jsx(Settings, { className: "w-5 h-5" }) },
    ];
    return (_jsx("div", { className: "w-16 bg-white border-l border-gray-200 flex flex-col items-center py-4 gap-2", children: tools.map((tool) => (_jsxs("button", { onClick: () => onToolSelect(tool.id), className: cn('flex flex-col items-center justify-center gap-1 p-2 rounded-lg transition-colors w-14 h-14', 'hover:bg-gray-100', activeTool === tool.id && 'bg-blue-50 text-blue-600'), title: tool.label, children: [tool.icon, _jsx("span", { className: "text-xs", children: tool.label })] }, tool.id))) }));
}
