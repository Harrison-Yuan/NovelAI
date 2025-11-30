import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 矛盾管理面板
 * 显示在编辑器右侧
 */
import { useState, useEffect } from 'react';
import { Plus, Search, Zap, Network, Clock } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { getConflicts } from '@/api/conflict.api';
import { ConflictDetail } from './ConflictDetail';
import { ConflictRelationshipGraph } from './ConflictRelationshipGraph';
import { ConflictTimeline } from './ConflictTimeline';
import { AddConflictDialog } from './AddConflictDialog';
export function ConflictPanel({ workId }) {
    const [conflicts, setConflicts] = useState([]);
    const [selectedConflict, setSelectedConflict] = useState(null);
    const [viewMode, setViewMode] = useState('list');
    const [searchQuery, setSearchQuery] = useState('');
    const [showAddDialog, setShowAddDialog] = useState(false);
    const [loading, setLoading] = useState(true);
    // 加载矛盾列表
    const loadConflicts = async () => {
        try {
            setLoading(true);
            const result = await getConflicts(workId);
            setConflicts(result.items || []);
            if (result.items.length > 0 && !selectedConflict) {
                setSelectedConflict(result.items[0]);
            }
        }
        catch (error) {
            console.error('加载矛盾列表失败:', error);
        }
        finally {
            setLoading(false);
        }
    };
    useEffect(() => {
        if (workId) {
            loadConflicts();
        }
    }, [workId]);
    // 过滤矛盾
    const filteredConflicts = conflicts.filter(conflict => conflict.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        conflict.description?.toLowerCase().includes(searchQuery.toLowerCase()));
    // 获取矛盾类型标签
    const getTypeLabel = (type) => {
        const labels = {
            main: '主线',
            sub: '支线',
            micro: '微观'
        };
        return labels[type] || type;
    };
    // 获取矛盾状态标签
    const getStatusLabel = (status) => {
        const labels = {
            brewing: '酝酿中',
            active: '活跃',
            escalating: '升级中',
            resolving: '解决中',
            resolved: '已解决'
        };
        return labels[status] || status;
    };
    // 获取矛盾状态颜色
    const getStatusColor = (status) => {
        const colors = {
            brewing: 'text-gray-500',
            active: 'text-blue-500',
            escalating: 'text-red-500',
            resolving: 'text-yellow-500',
            resolved: 'text-green-500'
        };
        return colors[status] || 'text-gray-500';
    };
    return (_jsxs("div", { className: "w-[500px] bg-white border-l border-gray-200 flex flex-col h-full", children: [_jsxs("div", { className: "p-4 border-b border-gray-200", children: [_jsxs("div", { className: "flex items-center justify-between mb-3", children: [_jsx("h2", { className: "text-lg font-semibold", children: "\u77DB\u76FE\u4F53\u7CFB" }), _jsxs(Button, { size: "sm", onClick: () => setShowAddDialog(true), className: "h-8", children: [_jsx(Plus, { className: "w-4 h-4 mr-1" }), "\u65B0\u5EFA\u77DB\u76FE"] })] }), _jsxs("div", { className: "relative", children: [_jsx(Search, { className: "absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" }), _jsx(Input, { placeholder: "\u641C\u7D22\u77DB\u76FE...", value: searchQuery, onChange: (e) => setSearchQuery(e.target.value), className: "pl-9 h-9" })] }), _jsxs("div", { className: "flex gap-1 mt-3", children: [_jsx(Button, { size: "sm", variant: viewMode === 'list' ? 'default' : 'ghost', onClick: () => setViewMode('list'), className: "flex-1 h-8", children: "\u5217\u8868" }), _jsxs(Button, { size: "sm", variant: viewMode === 'graph' ? 'default' : 'ghost', onClick: () => setViewMode('graph'), className: "flex-1 h-8", children: [_jsx(Network, { className: "w-4 h-4 mr-1" }), "\u5173\u7CFB\u7F51"] }), _jsxs(Button, { size: "sm", variant: viewMode === 'timeline' ? 'default' : 'ghost', onClick: () => setViewMode('timeline'), className: "flex-1 h-8", children: [_jsx(Clock, { className: "w-4 h-4 mr-1" }), "\u65F6\u95F4\u7EBF"] })] })] }), loading ? (_jsx("div", { className: "flex-1 flex items-center justify-center", children: _jsx("div", { className: "text-sm text-gray-500", children: "\u52A0\u8F7D\u4E2D..." }) })) : viewMode === 'list' ? (_jsxs("div", { className: "flex-1 flex overflow-hidden", children: [_jsx("div", { className: "w-48 border-r border-gray-200", children: _jsx(ScrollArea, { className: "h-full", children: _jsx("div", { className: "p-2 space-y-1", children: filteredConflicts.length === 0 ? (_jsx("div", { className: "text-center py-8 text-sm text-gray-500", children: searchQuery ? '未找到匹配的矛盾' : '还没有创建矛盾' })) : (filteredConflicts.map((conflict) => (_jsxs("button", { onClick: () => setSelectedConflict(conflict), className: `w-full text-left p-3 rounded-lg transition-colors ${selectedConflict?.id === conflict.id
                                        ? 'bg-blue-50 border border-blue-200'
                                        : 'hover:bg-gray-50 border border-transparent'}`, children: [_jsxs("div", { className: "flex items-start justify-between mb-1", children: [_jsx("span", { className: "font-medium text-sm line-clamp-1", children: conflict.name }), _jsx("span", { className: "text-xs px-1.5 py-0.5 bg-gray-100 rounded", children: getTypeLabel(conflict.type) })] }), _jsxs("div", { className: "flex items-center gap-2 text-xs", children: [_jsx("span", { className: getStatusColor(conflict.status), children: getStatusLabel(conflict.status) }), _jsxs("span", { className: "flex items-center gap-1", children: [_jsx(Zap, { className: "w-3 h-3" }), conflict.intensity, "/10"] })] })] }, conflict.id)))) }) }) }), _jsx("div", { className: "flex-1", children: selectedConflict ? (_jsx(ConflictDetail, { workId: workId, conflict: selectedConflict, onUpdate: loadConflicts, onDelete: () => {
                                loadConflicts();
                                setSelectedConflict(null);
                            } })) : (_jsx("div", { className: "flex items-center justify-center h-full text-sm text-gray-500", children: "\u8BF7\u9009\u62E9\u4E00\u4E2A\u77DB\u76FE\u67E5\u770B\u8BE6\u60C5" })) })] })) : viewMode === 'graph' ? (_jsx(ConflictRelationshipGraph, { workId: workId, conflicts: conflicts, selectedConflictId: selectedConflict?.id, onConflictSelect: (conflictId) => {
                    const conflict = conflicts.find(c => c.id === conflictId);
                    if (conflict)
                        setSelectedConflict(conflict);
                } })) : (_jsx(ConflictTimeline, { workId: workId, conflict: selectedConflict, onUpdate: loadConflicts })), showAddDialog && (_jsx(AddConflictDialog, { workId: workId, onClose: () => setShowAddDialog(false), onSuccess: () => {
                    setShowAddDialog(false);
                    loadConflicts();
                } }))] }));
}
