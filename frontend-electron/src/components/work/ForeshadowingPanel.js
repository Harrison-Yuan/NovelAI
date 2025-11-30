import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 伏笔追踪面板组件
 */
import { useState, useEffect } from 'react';
import { Clock, CheckCircle, AlertCircle, ChevronRight, ChevronDown } from 'lucide-react';
import { getUnresolvedForeshadowing, getForeshadowingList, getEventTimeline, markEventResolved } from '@/api/knowledge-graph.api';
export const ForeshadowingPanel = ({ workId, onChapterClick }) => {
    const [events, setEvents] = useState([]);
    const [loading, setLoading] = useState(false);
    const [filter, setFilter] = useState('unresolved');
    const [expandedEvents, setExpandedEvents] = useState(new Set());
    const [timelines, setTimelines] = useState({});
    // 加载伏笔列表
    const loadForeshadowing = async () => {
        setLoading(true);
        try {
            const result = filter === 'unresolved'
                ? await getUnresolvedForeshadowing(workId)
                : await getForeshadowingList(workId);
            setEvents(result?.items || []);
        }
        catch (error) {
            console.error('加载伏笔失败:', error);
        }
        finally {
            setLoading(false);
        }
    };
    useEffect(() => {
        if (workId) {
            loadForeshadowing();
        }
    }, [workId, filter]);
    // 展开/收起事件
    const toggleEvent = async (eventId) => {
        const newExpanded = new Set(expandedEvents);
        if (newExpanded.has(eventId)) {
            newExpanded.delete(eventId);
        }
        else {
            newExpanded.add(eventId);
            // 加载时间线
            if (!timelines[eventId]) {
                try {
                    const timeline = await getEventTimeline(workId, eventId);
                    setTimelines(prev => ({ ...prev, [eventId]: timeline }));
                }
                catch (error) {
                    console.error('加载时间线失败:', error);
                }
            }
        }
        setExpandedEvents(newExpanded);
    };
    // 标记为已解决
    const handleMarkResolved = async (eventId, chapterId) => {
        try {
            await markEventResolved(workId, eventId, chapterId);
            await loadForeshadowing();
        }
        catch (error) {
            console.error('标记失败:', error);
        }
    };
    // 获取状态图标
    const getStatusIcon = (status) => {
        switch (status) {
            case 'resolved':
                return _jsx(CheckCircle, { className: "w-4 h-4 text-green-500" });
            case 'mentioned':
                return _jsx(Clock, { className: "w-4 h-4 text-yellow-500" });
            case 'unresolved':
                return _jsx(AlertCircle, { className: "w-4 h-4 text-red-500" });
            default:
                return null;
        }
    };
    // 获取状态文本
    const getStatusText = (status) => {
        switch (status) {
            case 'resolved':
                return '已解决';
            case 'mentioned':
                return '已提到';
            case 'unresolved':
                return '未解决';
            default:
                return status;
        }
    };
    return (_jsxs("div", { className: "flex flex-col h-full bg-white", children: [_jsxs("div", { className: "p-4 border-b", children: [_jsx("h3", { className: "text-lg font-semibold mb-3", children: "\u4F0F\u7B14\u8FFD\u8E2A" }), _jsxs("div", { className: "flex gap-2", children: [_jsx("button", { onClick: () => setFilter('unresolved'), className: `px-3 py-1 rounded text-sm ${filter === 'unresolved'
                                    ? 'bg-blue-500 text-white'
                                    : 'bg-gray-100 text-gray-700 hover:bg-gray-200'}`, children: "\u672A\u89E3\u51B3" }), _jsx("button", { onClick: () => setFilter('all'), className: `px-3 py-1 rounded text-sm ${filter === 'all'
                                    ? 'bg-blue-500 text-white'
                                    : 'bg-gray-100 text-gray-700 hover:bg-gray-200'}`, children: "\u5168\u90E8" })] })] }), _jsx("div", { className: "flex-1 overflow-y-auto p-4", children: loading ? (_jsx("div", { className: "text-center text-gray-500 py-8", children: "\u52A0\u8F7D\u4E2D..." })) : events.length === 0 ? (_jsx("div", { className: "text-center text-gray-500 py-8", children: filter === 'unresolved' ? '暂无未解决的伏笔' : '暂无伏笔' })) : (_jsx("div", { className: "space-y-3", children: events.map((event) => (_jsxs("div", { className: "border rounded-lg p-3 hover:shadow-md transition-shadow", children: [_jsxs("div", { className: "flex items-start justify-between", children: [_jsxs("div", { className: "flex-1", children: [_jsxs("div", { className: "flex items-center gap-2 mb-2", children: [getStatusIcon(event.status), _jsx("span", { className: "text-sm font-medium text-gray-700", children: getStatusText(event.status) })] }), _jsx("p", { className: "text-sm text-gray-900 mb-2", children: event.description }), _jsxs("div", { className: "flex items-center gap-4 text-xs text-gray-500", children: [_jsxs("span", { children: ["\u9996\u6B21\u51FA\u73B0: \u7B2C", event.created_chapter_id, "\u7AE0"] }), event.mentioned_chapters.length > 1 && (_jsxs("span", { children: ["\u63D0\u5230 ", event.mentioned_chapters.length - 1, " \u6B21"] }))] })] }), _jsx("button", { onClick: () => toggleEvent(event.id), className: "ml-2 p-1 hover:bg-gray-100 rounded", children: expandedEvents.has(event.id) ? (_jsx(ChevronDown, { className: "w-4 h-4" })) : (_jsx(ChevronRight, { className: "w-4 h-4" })) })] }), expandedEvents.has(event.id) && (_jsxs("div", { className: "mt-3 pt-3 border-t", children: [timelines[event.id] && (_jsxs("div", { className: "space-y-2 mb-3", children: [_jsx("h4", { className: "text-xs font-semibold text-gray-700", children: "\u65F6\u95F4\u7EBF" }), timelines[event.id].timeline.map((item, index) => (_jsxs("div", { className: "flex items-center gap-2 text-xs", children: [_jsx("div", { className: `w-2 h-2 rounded-full ${item.type === 'created' ? 'bg-blue-500' :
                                                            item.type === 'mentioned' ? 'bg-yellow-500' :
                                                                'bg-green-500'}` }), _jsxs("button", { onClick: () => onChapterClick?.(item.chapter_id), className: "text-blue-600 hover:underline", children: ["\u7B2C", item.chapter_id, "\u7AE0"] }), _jsx("span", { className: "text-gray-500", children: item.type === 'created' ? '创建' :
                                                            item.type === 'mentioned' ? '提到' :
                                                                '解决' })] }, index)))] })), event.status !== 'resolved' && (_jsx("button", { onClick: () => handleMarkResolved(event.id, 'current'), className: "text-xs px-3 py-1 bg-green-500 text-white rounded hover:bg-green-600", children: "\u6807\u8BB0\u4E3A\u5DF2\u89E3\u51B3" }))] }))] }, event.id))) })) })] }));
};
