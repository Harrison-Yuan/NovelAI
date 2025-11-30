import { jsxs as _jsxs, jsx as _jsx, Fragment as _Fragment } from "react/jsx-runtime";
import { useNovelStore } from '@/stores/novel.store';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { useState, useRef, useEffect } from 'react';
import { FileText, ChevronRight, ChevronDown, BookOpen, Menu, Folder, Search, Clock, Pencil, Trash2, AlertCircle, } from 'lucide-react';
// 格式化相对时间
function formatRelativeTime(dateString) {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);
    if (diffMins < 1)
        return '刚刚';
    if (diffMins < 60)
        return `${diffMins}分钟前`;
    if (diffHours < 24)
        return `${diffHours}小时前`;
    if (diffDays < 7)
        return `${diffDays}天前`;
    if (diffDays < 30)
        return `${Math.floor(diffDays / 7)}周前`;
    if (diffDays < 365)
        return `${Math.floor(diffDays / 30)}个月前`;
    return `${Math.floor(diffDays / 365)}年前`;
}
function ContextMenu({ x, y, items, onClose }) {
    const menuRef = useRef(null);
    useEffect(() => {
        const handleClickOutside = (e) => {
            if (menuRef.current && !menuRef.current.contains(e.target)) {
                onClose();
            }
        };
        const handleEscape = (e) => {
            if (e.key === 'Escape') {
                onClose();
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        document.addEventListener('keydown', handleEscape);
        return () => {
            document.removeEventListener('mousedown', handleClickOutside);
            document.removeEventListener('keydown', handleEscape);
        };
    }, [onClose]);
    return (_jsx("div", { ref: menuRef, className: "fixed z-50 min-w-[160px] bg-popover border rounded-md shadow-md py-1", style: { left: x, top: y }, children: items.map((item, index) => (_jsxs("button", { onClick: () => {
                item.onClick();
                onClose();
            }, className: cn("w-full px-3 py-2 text-sm text-left hover:bg-accent flex items-center gap-2", item.danger && "text-red-600 hover:bg-red-50"), children: [item.icon, item.label] }, index))) }));
}
function LoadMoreTrigger({ isLoading, onLoadMore }) {
    const triggerRef = useRef(null);
    useEffect(() => {
        const element = triggerRef.current;
        if (!element)
            return;
        const observer = new IntersectionObserver(async (entries) => {
            const entry = entries[0];
            if (entry.isIntersecting && !isLoading) {
                await onLoadMore();
            }
        }, { threshold: 0.1 });
        observer.observe(element);
        return () => {
            observer.disconnect();
        };
    }, [isLoading, onLoadMore]);
    return (_jsx("div", { ref: triggerRef, className: "w-full px-2 py-2 text-xs text-center text-muted-foreground", children: isLoading ? (_jsxs("span", { className: "flex items-center justify-center gap-1", children: [_jsx(Clock, { className: "h-3 w-3 animate-spin" }), "\u52A0\u8F7D\u4E2D..."] })) : (_jsx("span", { className: "text-muted-foreground/60", children: "\u6EDA\u52A8\u52A0\u8F7D\u66F4\u591A..." })) }));
}
export function Sidebar() {
    const { currentNovel, currentChapter, refreshChapter, sidebarOpen, toggleSidebar, isLoadingChapters, addVolume, addChapterToVolume, renameVolume, deleteVolume, deleteChapter, renameChapter, loadVolumeChapters, } = useNovelStore();
    const volumes = currentNovel?.volumes?.slice().sort((a, b) => a.order - b.order) || [];
    const chapters = currentNovel?.chapters || [];
    // 卷折叠状态（持久化到 localStorage）
    const [openVolumeIds, setOpenVolumeIds] = useState(() => {
        if (!currentNovel?.id)
            return {};
        try {
            const saved = localStorage.getItem(`volume_state_${currentNovel.id}`);
            return saved ? JSON.parse(saved) : {};
        }
        catch {
            return {};
        }
    });
    const [loadedVolumeIds, setLoadedVolumeIds] = useState({}); // 记录已加载章节的卷
    const [volumeHasMore, setVolumeHasMore] = useState({}); // 记录卷是否还有更多章节
    const [loadingMoreVolumeIds, setLoadingMoreVolumeIds] = useState({}); // 记录正在加载更多的卷
    const [activeVolumeId, setActiveVolumeId] = useState(null);
    const [isInitialized, setIsInitialized] = useState(false); // 标记是否已初始化
    const [query, setQuery] = useState('');
    const [editingVolumeId, setEditingVolumeId] = useState(null);
    const [editingChapterId, setEditingChapterId] = useState(null);
    const [editingTitle, setEditingTitle] = useState('');
    const [contextMenu, setContextMenu] = useState(null);
    // 切换作品时重置初始化状态
    useEffect(() => {
        setIsInitialized(false);
        setLoadedVolumeIds({});
        setVolumeHasMore({});
    }, [currentNovel?.id]);
    // 初始化时自动加载已展开卷的章节
    useEffect(() => {
        if (!currentNovel?.id || isInitialized)
            return;
        const loadOpenVolumes = async () => {
            const openVolumes = Object.entries(openVolumeIds)
                .filter(([_, isOpen]) => isOpen)
                .map(([volumeId]) => volumeId);
            if (openVolumes.length === 0) {
                setIsInitialized(true);
                return;
            }
            // 并行加载所有已展开的卷
            await Promise.all(openVolumes.map(async (volumeId) => {
                if (!loadedVolumeIds[volumeId]) {
                    console.log(`📖 初始化加载卷 ${volumeId} 的章节...`);
                    try {
                        const result = await loadVolumeChapters(volumeId, 1);
                        setLoadedVolumeIds((s) => ({ ...s, [volumeId]: true }));
                        setVolumeHasMore((s) => ({ ...s, [volumeId]: result.hasMore }));
                    }
                    catch (error) {
                        console.error(`加载卷 ${volumeId} 失败:`, error);
                    }
                }
            }));
            setIsInitialized(true);
        };
        loadOpenVolumes();
    }, [currentNovel?.id, openVolumeIds, loadedVolumeIds, isInitialized, loadVolumeChapters]);
    // 获取卷下的所有章节（不受搜索过滤影响，用于验证卷是否为空）
    const getChaptersByVolume = (volumeId) => chapters.filter((ch) => ch.volumeId === volumeId);
    // 获取卷下的过滤后章节（受搜索过滤影响，用于显示）
    const filteredChaptersByVolume = (volumeId) => chapters
        .filter((ch) => ch.volumeId === volumeId)
        .filter((ch) => (query ? ch.title.toLowerCase().includes(query.toLowerCase()) : true))
        .sort((a, b) => a.order - b.order);
    const unGroupedChapters = chapters
        .filter((ch) => !ch.volumeId)
        .filter((ch) => (query ? ch.title.toLowerCase().includes(query.toLowerCase()) : true))
        .sort((a, b) => a.order - b.order);
    if (!sidebarOpen) {
        return (_jsx("div", { className: "w-12 border-r bg-background flex flex-col items-center py-2", children: _jsx(Button, { variant: "ghost", size: "icon", onClick: toggleSidebar, title: "\u5C55\u5F00\u4FA7\u8FB9\u680F", children: _jsx(Menu, { className: "h-5 w-5" }) }) }));
    }
    return (_jsxs("div", { className: "w-64 border-r bg-background flex flex-col", children: [_jsxs("div", { className: "flex items-center justify-between p-4 border-b flex-shrink-0", children: [_jsxs("div", { className: "flex items-center gap-2", children: [_jsx(BookOpen, { className: "h-5 w-5" }), _jsx("span", { className: "font-semibold truncate", children: currentNovel?.work_name || '未选择作品' })] }), _jsx(Button, { variant: "ghost", size: "icon", onClick: toggleSidebar, title: "\u6536\u8D77\u4FA7\u8FB9\u680F", children: _jsx(ChevronRight, { className: "h-4 w-4" }) })] }), _jsxs("div", { className: "p-3 border-b flex-shrink-0", children: [_jsx("div", { className: "flex items-center gap-2 mb-3", children: _jsxs("div", { className: "relative flex-1", children: [_jsx(Search, { className: "h-4 w-4 absolute left-2 top-2.5 text-muted-foreground" }), _jsx("input", { value: query, onChange: (e) => setQuery(e.target.value), placeholder: "\u5168\u4E66", className: "w-full h-9 pl-8 pr-2 rounded-md border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-ring" })] }) }), _jsxs("div", { className: "flex items-center gap-2 mb-3", children: [_jsx(Button, { onClick: async () => {
                                    if (!currentNovel) {
                                        console.warn('未选择作品');
                                        return;
                                    }
                                    const targetVolumeId = activeVolumeId ?? (volumes[0]?.id ?? null);
                                    if (!targetVolumeId) {
                                        const created = await addVolume(`第${volumes.length + 1}卷`);
                                        if (created) {
                                            addChapterToVolume(created.id, '新章节');
                                            setActiveVolumeId(created.id);
                                            setOpenVolumeIds((s) => ({ ...s, [created.id]: true }));
                                        }
                                    }
                                    else {
                                        addChapterToVolume(targetVolumeId, '新章节');
                                    }
                                }, className: "flex-1", disabled: !currentNovel, children: "\u65B0\u5EFA\u7AE0" }), _jsx(Button, { onClick: async () => {
                                    if (!currentNovel) {
                                        console.warn('未选择作品');
                                        return;
                                    }
                                    const created = await addVolume(`第${volumes.length + 1}卷`);
                                    if (created) {
                                        setActiveVolumeId(created.id);
                                        setOpenVolumeIds((s) => ({ ...s, [created.id]: true }));
                                    }
                                }, className: "flex-1", variant: "secondary", disabled: !currentNovel, children: "\u65B0\u5EFA\u5377" })] })] }), _jsxs("div", { className: "flex-1 overflow-y-auto p-3", children: [isLoadingChapters && (_jsxs("div", { className: "flex items-center justify-center py-4 text-sm text-muted-foreground", children: [_jsx(Clock, { className: "h-4 w-4 mr-2 animate-spin" }), "\u6B63\u5728\u5237\u65B0\u7AE0\u8282\u6811..."] })), !isLoadingChapters && volumes.length === 0 && unGroupedChapters.length === 0 ? (_jsx("div", { className: "text-center py-8 text-sm text-muted-foreground", children: "\u6682\u65E0\u5185\u5BB9" })) : !isLoadingChapters ? (_jsxs("div", { className: "space-y-1", children: [volumes.map((v) => {
                                const open = openVolumeIds[v.id] ?? false; // 默认收起
                                const list = filteredChaptersByVolume(v.id);
                                return (_jsxs("div", { children: [_jsx("div", { className: "group w-full flex items-center gap-2 p-2 rounded-md hover:bg-accent", onContextMenu: (e) => {
                                                e.preventDefault();
                                                setContextMenu({
                                                    x: e.clientX,
                                                    y: e.clientY,
                                                    type: 'volume',
                                                    id: v.id,
                                                    title: v.title
                                                });
                                            }, children: _jsxs("button", { onClick: async () => {
                                                    const willOpen = !open;
                                                    const newState = { ...openVolumeIds, [v.id]: willOpen };
                                                    setOpenVolumeIds(newState);
                                                    setActiveVolumeId(v.id);
                                                    // 持久化折叠状态
                                                    if (currentNovel?.id) {
                                                        localStorage.setItem(`volume_state_${currentNovel.id}`, JSON.stringify(newState));
                                                    }
                                                    // 懒加载：展开卷时才加载第一页章节
                                                    if (willOpen && !loadedVolumeIds[v.id]) {
                                                        console.log(`📖 懒加载卷 ${v.id} 的章节...`);
                                                        const result = await loadVolumeChapters(v.id, 1);
                                                        setLoadedVolumeIds((s) => ({ ...s, [v.id]: true }));
                                                        setVolumeHasMore((s) => ({ ...s, [v.id]: result.hasMore }));
                                                    }
                                                }, className: "flex items-center gap-2 flex-1 min-w-0", title: v.title, children: [open ? (_jsx(ChevronDown, { className: "h-4 w-4 flex-shrink-0" })) : (_jsx(ChevronRight, { className: "h-4 w-4 flex-shrink-0" })), _jsx(Folder, { className: "h-4 w-4 flex-shrink-0" }), editingVolumeId === v.id ? (_jsx("input", { type: "text", value: editingTitle, onChange: (e) => setEditingTitle(e.target.value), onBlur: () => {
                                                            if (editingTitle.trim()) {
                                                                renameVolume(v.id, editingTitle.trim());
                                                            }
                                                            setEditingVolumeId(null);
                                                        }, onKeyDown: (e) => {
                                                            if (e.key === 'Enter') {
                                                                if (editingTitle.trim()) {
                                                                    renameVolume(v.id, editingTitle.trim());
                                                                }
                                                                setEditingVolumeId(null);
                                                            }
                                                            else if (e.key === 'Escape') {
                                                                setEditingVolumeId(null);
                                                            }
                                                        }, onClick: (e) => e.stopPropagation(), autoFocus: true, className: "flex-1 px-1 text-sm border rounded" })) : (_jsx("span", { className: "truncate text-sm", children: v.title })), v.pending && (_jsx("div", { title: "\u540C\u6B65\u4E2D...", children: _jsx(Clock, { className: "h-3 w-3 text-yellow-500 animate-spin" }) })), _jsx("span", { className: "ml-auto text-xs text-muted-foreground", children: list.length })] }) }), open && (_jsx("div", { className: "pl-6 space-y-1", children: list.length === 0 ? (_jsx("div", { className: "text-xs text-muted-foreground px-2 py-1", children: "\u8BE5\u5377\u6682\u65E0\u7AE0\u8282" })) : (_jsxs(_Fragment, { children: [list.map((chapter) => (_jsx("div", { className: cn('group w-full flex items-start gap-2 p-2 rounded-md transition-colors', 'hover:bg-accent', currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'), onContextMenu: (e) => {
                                                            e.preventDefault();
                                                            setContextMenu({
                                                                x: e.clientX,
                                                                y: e.clientY,
                                                                type: 'chapter',
                                                                id: chapter.id,
                                                                title: chapter.title
                                                            });
                                                        }, children: _jsxs("button", { onClick: () => refreshChapter(chapter.id), className: "flex items-start gap-2 flex-1 min-w-0 text-left", children: [_jsx(FileText, { className: "h-4 w-4 mt-0.5 flex-shrink-0" }), _jsxs("div", { className: "flex-1 min-w-0", children: [_jsxs("div", { className: "flex items-center gap-1", children: [editingChapterId === chapter.id ? (_jsx("input", { type: "text", value: editingTitle, onChange: (e) => setEditingTitle(e.target.value), onBlur: () => {
                                                                                        if (editingTitle.trim()) {
                                                                                            renameChapter(chapter.id, editingTitle.trim());
                                                                                        }
                                                                                        setEditingChapterId(null);
                                                                                    }, onKeyDown: (e) => {
                                                                                        if (e.key === 'Enter') {
                                                                                            if (editingTitle.trim()) {
                                                                                                renameChapter(chapter.id, editingTitle.trim());
                                                                                            }
                                                                                            setEditingChapterId(null);
                                                                                        }
                                                                                        else if (e.key === 'Escape') {
                                                                                            setEditingChapterId(null);
                                                                                        }
                                                                                    }, onClick: (e) => e.stopPropagation(), autoFocus: true, className: "flex-1 px-1 text-sm border rounded" })) : (_jsx("span", { className: "truncate text-sm", children: chapter.title })), chapter.pending && (_jsx(Clock, { className: "h-3 w-3 text-yellow-500 animate-spin flex-shrink-0" }))] }), _jsxs("div", { className: "flex items-center gap-2 text-xs text-muted-foreground", children: [chapter.wordCount > 0 ? (_jsxs("span", { children: [chapter.wordCount.toLocaleString(), " \u5B57"] })) : (_jsxs("span", { className: "flex items-center gap-1 text-orange-500", children: [_jsx(AlertCircle, { className: "h-3 w-3" }), "\u7A7A"] })), chapter.updatedAt && (_jsx("span", { title: new Date(chapter.updatedAt).toLocaleString(), children: formatRelativeTime(chapter.updatedAt) }))] })] })] }) }, chapter.id))), volumeHasMore[v.id] && (_jsx(LoadMoreTrigger, { isLoading: loadingMoreVolumeIds[v.id], onLoadMore: async () => {
                                                            setLoadingMoreVolumeIds((s) => ({ ...s, [v.id]: true }));
                                                            const currentPage = useNovelStore.getState().volumeChapterPages[v.id] || 1;
                                                            const result = await loadVolumeChapters(v.id, currentPage + 1);
                                                            setVolumeHasMore((s) => ({ ...s, [v.id]: result.hasMore }));
                                                            setLoadingMoreVolumeIds((s) => ({ ...s, [v.id]: false }));
                                                        } }))] })) }))] }, v.id));
                            }), unGroupedChapters.length > 0 && (_jsxs("div", { children: [_jsxs("div", { className: "w-full flex items-center gap-2 p-2 rounded-md", children: [_jsx(Folder, { className: "h-4 w-4" }), _jsx("span", { className: "text-sm", children: "\u672A\u5206\u5377" }), _jsxs("span", { className: "ml-auto text-xs text-muted-foreground", children: [unGroupedChapters.length, " \u7AE0\u8282"] })] }), _jsx("div", { className: "pl-6 space-y-1", children: unGroupedChapters.map((chapter) => (_jsxs("div", { className: cn('group w-full flex items-start gap-2 p-2 rounded-md transition-colors', 'hover:bg-accent', currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'), children: [_jsxs("button", { onClick: () => refreshChapter(chapter.id), className: "flex items-start gap-2 flex-1 min-w-0 text-left", children: [_jsx(FileText, { className: "h-4 w-4 mt-0.5 flex-shrink-0" }), _jsxs("div", { className: "flex-1 min-w-0", children: [_jsxs("div", { className: "flex items-center gap-1", children: [editingChapterId === chapter.id ? (_jsx("input", { type: "text", value: editingTitle, onChange: (e) => setEditingTitle(e.target.value), onBlur: () => {
                                                                                if (editingTitle.trim()) {
                                                                                    renameChapter(chapter.id, editingTitle.trim());
                                                                                }
                                                                                setEditingChapterId(null);
                                                                            }, onKeyDown: (e) => {
                                                                                if (e.key === 'Enter') {
                                                                                    if (editingTitle.trim()) {
                                                                                        renameChapter(chapter.id, editingTitle.trim());
                                                                                    }
                                                                                    setEditingChapterId(null);
                                                                                }
                                                                                else if (e.key === 'Escape') {
                                                                                    setEditingChapterId(null);
                                                                                }
                                                                            }, onClick: (e) => e.stopPropagation(), autoFocus: true, className: "flex-1 px-1 text-sm border rounded" })) : (_jsx("span", { className: "truncate text-sm", children: chapter.title })), chapter.pending && (_jsx(Clock, { className: "h-3 w-3 text-yellow-500 animate-spin flex-shrink-0" }))] }), _jsxs("div", { className: "text-xs text-muted-foreground", children: [(chapter.wordCount || 0).toLocaleString(), " \u5B57"] })] })] }), _jsxs("div", { className: "flex items-center gap-1 opacity-0 group-hover:opacity-100 mt-0.5", children: [_jsx("button", { onClick: (e) => {
                                                                e.stopPropagation();
                                                                setEditingChapterId(chapter.id);
                                                                setEditingTitle(chapter.title);
                                                            }, className: "p-1 hover:bg-gray-200 rounded", title: "\u7F16\u8F91\u7AE0\u8282\u540D", children: _jsx(Pencil, { className: "h-3 w-3" }) }), _jsx("button", { onClick: async (e) => {
                                                                e.stopPropagation();
                                                                if (confirm(`确定要删除章节《${chapter.title}》吗？`)) {
                                                                    await deleteChapter(chapter.id);
                                                                }
                                                            }, className: "p-1 hover:bg-red-200 rounded", title: "\u5220\u9664\u7AE0\u8282", children: _jsx(Trash2, { className: "h-3 w-3 text-red-600" }) })] })] }, chapter.id))) })] }))] })) : null] }), contextMenu && (_jsx(ContextMenu, { x: contextMenu.x, y: contextMenu.y, items: contextMenu.type === 'volume'
                    ? [
                        {
                            label: '重命名',
                            icon: _jsx(Pencil, { className: "h-4 w-4" }),
                            onClick: () => {
                                setEditingVolumeId(contextMenu.id);
                                setEditingTitle(contextMenu.title);
                            }
                        },
                        {
                            label: '删除卷',
                            icon: _jsx(Trash2, { className: "h-4 w-4" }),
                            danger: true,
                            onClick: async () => {
                                // 使用不受搜索过滤影响的函数检查卷是否为空
                                const allChapters = getChaptersByVolume(contextMenu.id);
                                if (allChapters.length > 0) {
                                    alert(`无法删除卷《${contextMenu.title}》：该卷下还有 ${allChapters.length} 个章节，请先删除所有章节后再删除卷。`);
                                    return;
                                }
                                if (confirm(`确定要删除卷《${contextMenu.title}》吗？`)) {
                                    await deleteVolume(contextMenu.id);
                                }
                            }
                        }
                    ]
                    : [
                        {
                            label: '重命名',
                            icon: _jsx(Pencil, { className: "h-4 w-4" }),
                            onClick: () => {
                                setEditingChapterId(contextMenu.id);
                                setEditingTitle(contextMenu.title);
                            }
                        },
                        {
                            label: '删除章节',
                            icon: _jsx(Trash2, { className: "h-4 w-4" }),
                            danger: true,
                            onClick: async () => {
                                if (confirm(`确定要删除章节《${contextMenu.title}》吗？`)) {
                                    await deleteChapter(contextMenu.id);
                                }
                            }
                        }
                    ], onClose: () => setContextMenu(null) }))] }));
}
