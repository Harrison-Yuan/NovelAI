import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useState } from 'react';
import { useNovelStore } from '@/stores/novel.store';
import { FindReplaceDialog } from '@/components/dialogs/FindReplaceDialog';
import { QuickNameDialog } from '@/components/dialogs/QuickNameDialog';
import { Search, Sparkles } from 'lucide-react';
import { useEditorStore } from '@/stores/editor.store';
export function EditorToolbar() {
    const { currentNovel, currentChapter, updateChapterContent } = useNovelStore();
    const { editor } = useEditorStore();
    const [findReplaceOpen, setFindReplaceOpen] = useState(false);
    const [quickNameOpen, setQuickNameOpen] = useState(false);
    // 查找文本
    const handleFind = (searchText) => {
        if (!editor)
            return;
        // TODO: 实现查找功能
        console.log('查找:', searchText);
    };
    // 替换文本
    const handleReplace = (searchText, replaceText, replaceAll) => {
        if (!editor)
            return;
        const content = editor.getHTML();
        let newContent = content;
        if (replaceAll) {
            // 全部替换 - 使用全局正则
            const regex = new RegExp(searchText.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g');
            newContent = content.replace(regex, replaceText);
        }
        else {
            // 替换第一个
            newContent = content.replace(searchText, replaceText);
        }
        editor.commands.setContent(newContent);
        if (currentChapter) {
            updateChapterContent(currentChapter.id, newContent);
        }
    };
    // 选择名字
    const handleSelectName = (name) => {
        if (!editor)
            return;
        editor.chain().focus().insertContent(name).run();
        setQuickNameOpen(false);
    };
    return (_jsxs(_Fragment, { children: [_jsx("div", { className: "h-11 bg-white border-b border-gray-200 flex items-center justify-end px-4 flex-shrink-0", children: _jsx("div", { className: "flex items-center gap-2", children: currentNovel && (_jsxs(_Fragment, { children: [_jsxs("button", { onClick: () => setFindReplaceOpen(true), className: "px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100 rounded flex items-center gap-1.5 transition-colors", children: [_jsx(Search, { className: "w-4 h-4" }), "\u67E5\u627E\u66FF\u6362"] }), _jsxs("button", { onClick: () => setQuickNameOpen(true), className: "px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100 rounded flex items-center gap-1.5 transition-colors", children: [_jsx(Sparkles, { className: "w-4 h-4" }), "\u53D6\u540D"] })] })) }) }), _jsx(FindReplaceDialog, { open: findReplaceOpen, onOpenChange: setFindReplaceOpen, onFind: handleFind, onReplace: handleReplace }), _jsx(QuickNameDialog, { open: quickNameOpen, onOpenChange: setQuickNameOpen, onSelectName: handleSelectName })] }));
}
