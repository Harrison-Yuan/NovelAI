import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 查找替换对话框
 */
import { useState } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Search } from 'lucide-react';
export function FindReplaceDialog({ open, onOpenChange, onFind, onReplace, }) {
    const [searchText, setSearchText] = useState('');
    const [replaceText, setReplaceText] = useState('');
    const handleFind = () => {
        if (searchText.trim()) {
            onFind(searchText);
        }
    };
    const handleReplace = () => {
        if (searchText.trim()) {
            onReplace(searchText, replaceText, false);
        }
    };
    const handleReplaceAll = () => {
        if (searchText.trim()) {
            onReplace(searchText, replaceText, true);
        }
    };
    return (_jsx(Dialog, { open: open, onOpenChange: onOpenChange, children: _jsxs(DialogContent, { className: "sm:max-w-[500px]", children: [_jsx(DialogHeader, { children: _jsx(DialogTitle, { children: "\u67E5\u627E\u66FF\u6362" }) }), _jsxs("div", { className: "space-y-4 py-4", children: [_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u67E5\u627E" }), _jsxs("div", { className: "relative", children: [_jsx("input", { type: "text", placeholder: "\u8F93\u5165\u8981\u67E5\u627E\u7684\u5185\u5BB9", value: searchText, onChange: (e) => setSearchText(e.target.value), onKeyDown: (e) => {
                                                if (e.key === 'Enter') {
                                                    handleFind();
                                                }
                                            }, className: "w-full px-3 py-2 pr-10 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary" }), _jsx(Button, { variant: "ghost", size: "sm", onClick: handleFind, className: "absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 p-0", children: _jsx(Search, { className: "h-4 w-4" }) })] }), _jsxs("p", { className: "text-xs text-muted-foreground", children: ["\u641C\u7D22\u5168\u90E8 ", _jsx("span", { className: "text-blue-600 cursor-pointer hover:underline", children: "\u641C\u7D22\u5168\u90E8" })] })] }), _jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u66FF\u6362" }), _jsx("input", { type: "text", placeholder: "\u8F93\u5165\u66FF\u6362\u8BCD", value: replaceText, onChange: (e) => setReplaceText(e.target.value), onKeyDown: (e) => {
                                        if (e.key === 'Enter') {
                                            handleReplace();
                                        }
                                    }, className: "w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary" })] }), _jsxs("div", { className: "flex items-center justify-end gap-2 pt-2", children: [_jsx(Button, { variant: "outline", onClick: handleReplace, disabled: !searchText.trim(), className: "gap-2", children: "\u66FF\u6362" }), _jsx(Button, { variant: "outline", onClick: handleReplaceAll, disabled: !searchText.trim(), className: "gap-2", children: "\u672C\u7AE0\u66FF\u6362" }), _jsx(Button, { onClick: handleReplaceAll, disabled: !searchText.trim(), className: "gap-2", children: "\u5168\u4E66\u66FF\u6362" })] })] })] }) }));
}
