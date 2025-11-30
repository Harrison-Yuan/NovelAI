import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 情节管理面板
 * 显示在编辑器右侧
 */
import { useState, useEffect } from 'react';
import { Plus, Search, Clock } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { getPlots } from '@/api/plot.api';
import { PlotDetail } from './PlotDetail';
import { PlotTimeline } from './PlotTimeline';
import { AddPlotDialog } from './AddPlotDialog';
export function PlotPanel({ workId }) {
    const [plots, setPlots] = useState([]);
    const [selectedPlot, setSelectedPlot] = useState(null);
    const [viewMode, setViewMode] = useState('list');
    const [searchQuery, setSearchQuery] = useState('');
    const [showAddDialog, setShowAddDialog] = useState(false);
    const [loading, setLoading] = useState(true);
    // 加载情节列表
    const loadPlots = async () => {
        try {
            setLoading(true);
            const result = await getPlots(workId);
            setPlots(result.items || []);
            if (result.items.length > 0 && !selectedPlot) {
                setSelectedPlot(result.items[0]);
            }
        }
        catch (error) {
            console.error('加载情节列表失败:', error);
        }
        finally {
            setLoading(false);
        }
    };
    useEffect(() => {
        if (workId) {
            loadPlots();
        }
    }, [workId]);
    // 过滤情节
    const filteredPlots = plots.filter(plot => plot.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        plot.description?.toLowerCase().includes(searchQuery.toLowerCase()));
    // 获取情节类型标签
    const getTypeLabel = (type) => {
        const labels = {
            main: '主线',
            sub: '支线',
            background: '背景'
        };
        return labels[type] || type;
    };
    // 获取情节状态标签
    const getStatusLabel = (status) => {
        const labels = {
            planning: '规划中',
            ongoing: '进行中',
            completed: '已完成'
        };
        return labels[status] || status;
    };
    // 获取情节状态颜色
    const getStatusColor = (status) => {
        const colors = {
            planning: 'text-gray-500',
            ongoing: 'text-blue-500',
            completed: 'text-green-500'
        };
        return colors[status] || 'text-gray-500';
    };
    return (_jsxs("div", { className: "w-[500px] bg-white border-l border-gray-200 flex flex-col h-full", children: [_jsxs("div", { className: "p-4 border-b border-gray-200", children: [_jsxs("div", { className: "flex items-center justify-between mb-3", children: [_jsx("h2", { className: "text-lg font-semibold", children: "\u60C5\u8282\u4F53\u7CFB" }), _jsxs(Button, { size: "sm", onClick: () => setShowAddDialog(true), className: "h-8", children: [_jsx(Plus, { className: "w-4 h-4 mr-1" }), "\u65B0\u5EFA\u60C5\u8282"] })] }), _jsxs("div", { className: "relative", children: [_jsx(Search, { className: "absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" }), _jsx(Input, { placeholder: "\u641C\u7D22\u60C5\u8282...", value: searchQuery, onChange: (e) => setSearchQuery(e.target.value), className: "pl-9 h-9" })] }), _jsxs("div", { className: "flex gap-1 mt-3", children: [_jsx(Button, { size: "sm", variant: viewMode === 'list' ? 'default' : 'ghost', onClick: () => setViewMode('list'), className: "flex-1 h-8", children: "\u5217\u8868" }), _jsxs(Button, { size: "sm", variant: viewMode === 'timeline' ? 'default' : 'ghost', onClick: () => setViewMode('timeline'), className: "flex-1 h-8", children: [_jsx(Clock, { className: "w-4 h-4 mr-1" }), "\u65F6\u95F4\u7EBF"] })] })] }), loading ? (_jsx("div", { className: "flex-1 flex items-center justify-center", children: _jsx("div", { className: "text-sm text-gray-500", children: "\u52A0\u8F7D\u4E2D..." }) })) : viewMode === 'list' ? (_jsxs("div", { className: "flex-1 flex overflow-hidden", children: [_jsx("div", { className: "w-48 border-r border-gray-200", children: _jsx(ScrollArea, { className: "h-full", children: _jsx("div", { className: "p-2 space-y-1", children: filteredPlots.length === 0 ? (_jsx("div", { className: "text-center py-8 text-sm text-gray-500", children: searchQuery ? '未找到匹配的情节' : '还没有创建情节' })) : (filteredPlots.map((plot) => (_jsxs("button", { onClick: () => setSelectedPlot(plot), className: `w-full text-left p-3 rounded-lg transition-colors ${selectedPlot?.id === plot.id
                                        ? 'bg-blue-50 border border-blue-200'
                                        : 'hover:bg-gray-50 border border-transparent'}`, children: [_jsxs("div", { className: "flex items-start justify-between mb-1", children: [_jsx("span", { className: "font-medium text-sm line-clamp-1", children: plot.name }), _jsx("span", { className: "text-xs px-1.5 py-0.5 bg-gray-100 rounded", children: getTypeLabel(plot.type) })] }), _jsxs("div", { className: "flex items-center gap-2 text-xs", children: [_jsx("span", { className: getStatusColor(plot.status), children: getStatusLabel(plot.status) }), plot.character_names && plot.character_names.length > 0 && (_jsxs("span", { className: "text-gray-500", children: [plot.character_names.length, "\u4E2A\u89D2\u8272"] }))] })] }, plot.id)))) }) }) }), _jsx("div", { className: "flex-1", children: selectedPlot ? (_jsx(PlotDetail, { workId: workId, plot: selectedPlot, onUpdate: loadPlots, onDelete: () => {
                                loadPlots();
                                setSelectedPlot(null);
                            } })) : (_jsx("div", { className: "flex items-center justify-center h-full text-sm text-gray-500", children: "\u8BF7\u9009\u62E9\u4E00\u4E2A\u60C5\u8282\u67E5\u770B\u8BE6\u60C5" })) })] })) : (_jsx(PlotTimeline, { workId: workId, plot: selectedPlot, onUpdate: loadPlots })), showAddDialog && (_jsx(AddPlotDialog, { workId: workId, onClose: () => setShowAddDialog(false), onSuccess: () => {
                    setShowAddDialog(false);
                    loadPlots();
                } }))] }));
}
