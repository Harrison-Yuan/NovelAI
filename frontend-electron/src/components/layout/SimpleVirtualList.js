import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 简化版虚拟滚动列表
 *
 * 无需外部依赖，纯React实现
 * 适用于固定高度的列表项
 *
 * 性能特点：
 * - 只渲染可见区域 + 缓冲区的项
 * - 支持10,000+项流畅滚动
 * - 内存占用恒定
 */
import { useState, useEffect, useRef, useCallback } from 'react';
import { FileText, Clock } from 'lucide-react';
import { cn } from '@/lib/utils';
export function SimpleVirtualList({ chapters, onChapterClick, currentChapterId, itemHeight = 40, overscan = 5 }) {
    const containerRef = useRef(null);
    const [scrollTop, setScrollTop] = useState(0);
    const [containerHeight, setContainerHeight] = useState(0);
    // 计算可见范围
    const startIndex = Math.max(0, Math.floor(scrollTop / itemHeight) - overscan);
    const endIndex = Math.min(chapters.length - 1, Math.ceil((scrollTop + containerHeight) / itemHeight) + overscan);
    // 可见项
    const visibleItems = chapters.slice(startIndex, endIndex + 1);
    // 总高度
    const totalHeight = chapters.length * itemHeight;
    // 偏移量
    const offsetY = startIndex * itemHeight;
    // 滚动事件处理
    const handleScroll = useCallback((e) => {
        setScrollTop(e.currentTarget.scrollTop);
    }, []);
    // 监听容器高度变化
    useEffect(() => {
        if (!containerRef.current)
            return;
        const resizeObserver = new ResizeObserver((entries) => {
            for (const entry of entries) {
                setContainerHeight(entry.contentRect.height);
            }
        });
        resizeObserver.observe(containerRef.current);
        return () => resizeObserver.disconnect();
    }, []);
    // 滚动到当前章节
    useEffect(() => {
        if (!currentChapterId || !containerRef.current)
            return;
        const index = chapters.findIndex(ch => ch.id === currentChapterId);
        if (index === -1)
            return;
        const targetScrollTop = index * itemHeight - containerHeight / 2 + itemHeight / 2;
        containerRef.current.scrollTo({
            top: Math.max(0, targetScrollTop),
            behavior: 'smooth'
        });
    }, [currentChapterId, chapters, itemHeight, containerHeight]);
    return (_jsxs("div", { ref: containerRef, className: "overflow-y-auto", style: { height: '100%', maxHeight: '400px' }, onScroll: handleScroll, children: [_jsx("div", { style: { height: totalHeight, position: 'relative' }, children: _jsx("div", { style: { transform: `translateY(${offsetY}px)` }, children: visibleItems.map((chapter, idx) => {
                        const actualIndex = startIndex + idx;
                        const isActive = currentChapterId === chapter.id;
                        return (_jsx("div", { style: { height: itemHeight }, "data-index": actualIndex, children: _jsxs("button", { onClick: () => onChapterClick(chapter), className: cn("w-full h-full text-left px-4 py-2 hover:bg-accent rounded-md transition-colors", "flex items-center gap-2 group", isActive && "bg-accent font-medium"), title: chapter.title, children: [_jsx(FileText, { className: "h-4 w-4 flex-shrink-0 text-muted-foreground" }), _jsx("span", { className: "flex-1 truncate text-sm", children: chapter.title }), chapter.pending && (_jsx(Clock, { className: "h-3 w-3 flex-shrink-0 text-muted-foreground animate-spin" })), chapter.wordCount > 0 && (_jsxs("span", { className: "text-xs text-muted-foreground flex-shrink-0", children: [chapter.wordCount, "\u5B57"] }))] }) }, chapter.id));
                    }) }) }), chapters.length === 0 && (_jsx("div", { className: "text-center py-8 text-sm text-muted-foreground", children: "\u6682\u65E0\u7AE0\u8282" }))] }));
}
