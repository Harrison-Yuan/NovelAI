import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 设定详情编辑面板
 */
import { useState, useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { ScrollArea } from '@/components/ui/scroll-area';
export function SettingEditPanel({ setting, onClose, onFieldChange }) {
    const [editedSetting, setEditedSetting] = useState(setting);
    const debounceTimers = useRef({});
    // 当传入的 setting 变化时更新本地状态
    useEffect(() => {
        setEditedSetting(setting);
    }, [setting]);
    // 处理字段变化（带防抖）
    const handleFieldChange = (field, value) => {
        // 更新本地状态
        setEditedSetting(prev => ({ ...prev, [field]: value }));
        // 清除之前的定时器
        if (debounceTimers.current[field]) {
            clearTimeout(debounceTimers.current[field]);
        }
        // 设置新的定时器（500ms 后自动保存）
        debounceTimers.current[field] = setTimeout(() => {
            onFieldChange(setting.id, field, value);
        }, 500);
    };
    // 组件卸载时清除所有定时器
    useEffect(() => {
        return () => {
            Object.values(debounceTimers.current).forEach(timer => clearTimeout(timer));
        };
    }, []);
    return (_jsxs("div", { className: "w-[400px] bg-white border-l border-gray-200 flex flex-col h-full", children: [_jsx("div", { className: "flex-none p-4 border-b border-gray-200", children: _jsxs("div", { className: "flex items-center justify-between", children: [_jsx("h2", { className: "text-lg font-semibold text-gray-900", children: "\u8BBE\u5B9A\u8BE6\u60C5" }), _jsx(Button, { size: "sm", variant: "ghost", className: "h-8 w-8 p-0", onClick: onClose, children: _jsx(X, { className: "w-4 h-4" }) })] }) }), _jsx(ScrollArea, { className: "flex-1", children: _jsxs("div", { className: "p-4 space-y-4", children: [_jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u8BBE\u5B9A\u540D\u79F0" }), _jsx(Input, { value: editedSetting.name, onChange: (e) => handleFieldChange('name', e.target.value), placeholder: "\u8F93\u5165\u8BBE\u5B9A\u540D\u79F0..." })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u8BBE\u5B9A\u5185\u5BB9" }), _jsx(Textarea, { value: editedSetting.content || '', onChange: (e) => handleFieldChange('content', e.target.value), placeholder: "\u8F93\u5165\u8BBE\u5B9A\u5185\u5BB9...", rows: 15, className: "font-mono text-sm" })] })] }) }), _jsx("div", { className: "flex-none p-4 border-t border-gray-200 bg-gray-50", children: _jsx("p", { className: "text-xs text-gray-500 text-center", children: "\uD83D\uDCA1 \u4FEE\u6539\u4F1A\u81EA\u52A8\u4FDD\u5B58" }) })] }));
}
