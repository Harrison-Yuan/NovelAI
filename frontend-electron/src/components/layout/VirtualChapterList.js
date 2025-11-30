import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 虚拟滚动章节列表组件
 *
 * 性能优化：
 * - 只渲染可见区域的章节
 * - 支持动态高度
 * - 支持滚动到指定章节
 * - 支持10,000+章节流畅渲染
 */
import React from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { useRef, useEffect } from 'react';
import { FileText, Clock } from 'lucide-react';
import { cn } from '@/lib/utils';
export function VirtualChapterList({ chapters, onChapterClick, currentChapterId, volumeId }) {
    const parentRef = useRef(null);
    // 虚拟滚动配置
    const virtualizer = useVirtualizer({
        count: chapters.length,
        getScrollElement: () => parentRef.current,
        estimateSize: (index) => {
            // 动态估算高度
            const chapter = chapters[index];
            return chapter?.pending ? 48 : 40; // 待同步的章节稍高
        },
        overscan: 10, // 预渲染10个额外项，提升滚动体验
    });
    // 自动滚动到当前章节
    useEffect(() => {
        if (currentChapterId) {
            const index = chapters.findIndex(ch => ch.id === currentChapterId);
            if (index !== -1) {
                // 延迟滚动，确保DOM已渲染
                setTimeout(() => {
                    virtualizer.scrollToIndex(index, {
                        align: 'center',
                        behavior: 'smooth'
                    });
                }, 100);
            }
        }
    }, [currentChapterId, chapters, virtualizer]);
    const virtualItems = virtualizer.getVirtualItems();
    return (_jsxs("div", { ref: parentRef, className: "overflow-y-auto", style: {
            height: '100%',
            maxHeight: '400px', // 限制最大高度
        }, children: [_jsx("div", { style: {
                    height: `${virtualizer.getTotalSize()}px`,
                    width: '100%',
                    position: 'relative',
                }, children: virtualItems.map((virtualItem) => {
                    const chapter = chapters[virtualItem.index];
                    if (!chapter)
                        return null;
                    const isActive = currentChapterId === chapter.id;
                    return (_jsx("div", { "data-index": virtualItem.index, ref: virtualizer.measureElement, style: {
                            position: 'absolute',
                            top: 0,
                            left: 0,
                            width: '100%',
                            transform: `translateY(${virtualItem.start}px)`,
                        }, children: _jsxs("button", { onClick: () => onChapterClick(chapter), className: cn("w-full text-left px-4 py-2 hover:bg-accent rounded-md transition-colors", "flex items-center gap-2 group", isActive && "bg-accent font-medium"), title: chapter.title, children: [_jsx(FileText, { className: "h-4 w-4 flex-shrink-0 text-muted-foreground" }), _jsx("span", { className: "flex-1 truncate text-sm", children: chapter.title }), chapter.pending && (_jsx(Clock, { className: "h-3 w-3 flex-shrink-0 text-muted-foreground animate-spin" })), chapter.wordCount > 0 && (_jsxs("span", { className: "text-xs text-muted-foreground flex-shrink-0", children: [chapter.wordCount, "\u5B57"] }))] }) }, virtualItem.key));
                }) }), chapters.length === 0 && (_jsx("div", { className: "text-center py-8 text-sm text-muted-foreground", children: "\u6682\u65E0\u7AE0\u8282" }))] }));
}
/**
 * 性能优化的章节项组件
 */
export const ChapterItem = React.memo(({ chapter, isActive, onClick }) => {
    return (_jsxs("button", { onClick: onClick, className: cn("w-full text-left px-4 py-2 hover:bg-accent rounded-md transition-colors", "flex items-center gap-2 group", isActive && "bg-accent font-medium"), title: chapter.title, children: [_jsx(FileText, { className: "h-4 w-4 flex-shrink-0 text-muted-foreground" }), _jsx("span", { className: "flex-1 truncate text-sm", children: chapter.title }), chapter.pending && (_jsx(Clock, { className: "h-3 w-3 flex-shrink-0 text-muted-foreground animate-spin" })), chapter.wordCount > 0 && (_jsxs("span", { className: "text-xs text-muted-foreground flex-shrink-0", children: [chapter.wordCount, "\u5B57"] }))] }));
});
ChapterItem.displayName = 'ChapterItem';
