import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 思维导图视图组件
 * 使用递归渲染树形结构
 */
import { useState } from 'react';
import { ChevronDown, ChevronRight, Circle } from 'lucide-react';
import { cn } from '@/lib/utils';
function MindMapNodeComponent({ node, level, direction }) {
    const [expanded, setExpanded] = useState(node.expanded !== false);
    const hasChildren = node.children && node.children.length > 0;
    // 根节点样式
    if (level === 0) {
        return (_jsxs("div", { className: "flex flex-col items-center", children: [_jsx("div", { className: "relative", children: _jsx("div", { className: "px-8 py-4 bg-primary text-primary-foreground rounded-2xl shadow-lg text-xl font-bold", children: node.topic }) }), hasChildren && (_jsxs("div", { className: "flex gap-16 mt-12", children: [_jsx("div", { className: "flex flex-col gap-6", children: node.children
                                .filter(child => child.direction === 'left')
                                .map(child => (_jsx(MindMapNodeComponent, { node: child, level: level + 1, direction: "left" }, child.id))) }), _jsx("div", { className: "flex flex-col gap-6", children: node.children
                                .filter(child => child.direction === 'right' || !child.direction)
                                .map(child => (_jsx(MindMapNodeComponent, { node: child, level: level + 1, direction: "right" }, child.id))) })] }))] }));
    }
    // 一级子节点样式
    if (level === 1) {
        return (_jsxs("div", { className: cn("flex flex-col", direction === 'left' ? 'items-end' : 'items-start'), children: [_jsxs("div", { className: cn("group relative cursor-pointer", "transition-all duration-200 hover:scale-105"), onClick: () => hasChildren && setExpanded(!expanded), children: [_jsx("div", { className: cn("absolute top-1/2 w-8 h-0.5 bg-primary/30", direction === 'left' ? 'right-full' : 'left-full') }), _jsxs("div", { className: cn("px-6 py-3 rounded-xl shadow-md", "bg-blue-50 dark:bg-blue-900/20 border-2 border-blue-200 dark:border-blue-800", "text-blue-900 dark:text-blue-100 font-semibold", "flex items-center gap-2"), children: [hasChildren && (expanded ? _jsx(ChevronDown, { className: "w-4 h-4" }) : _jsx(ChevronRight, { className: "w-4 h-4" })), node.topic] })] }), hasChildren && expanded && (_jsx("div", { className: cn("mt-4 ml-8 flex flex-col gap-3", direction === 'left' && 'mr-8 ml-0'), children: node.children.map(child => (_jsx(MindMapNodeComponent, { node: child, level: level + 1, direction: direction }, child.id))) }))] }));
    }
    // 二级及以下子节点样式
    return (_jsxs("div", { className: "flex flex-col", children: [_jsxs("div", { className: cn("group relative cursor-pointer", "transition-all duration-200 hover:translate-x-1"), onClick: () => hasChildren && setExpanded(!expanded), children: [_jsx("div", { className: cn("absolute top-1/2 w-4 h-0.5 bg-muted-foreground/20", direction === 'left' ? 'right-full' : 'left-full') }), _jsxs("div", { className: cn("px-4 py-2 rounded-lg", "bg-card border border-border", "text-sm flex items-center gap-2", "hover:border-primary/50 hover:shadow-sm"), children: [hasChildren ? (expanded ? _jsx(ChevronDown, { className: "w-3 h-3" }) : _jsx(ChevronRight, { className: "w-3 h-3" })) : (_jsx(Circle, { className: "w-2 h-2 fill-current text-muted-foreground" })), node.topic] })] }), hasChildren && expanded && (_jsx("div", { className: cn("mt-2 ml-6 flex flex-col gap-2", direction === 'left' && 'mr-6 ml-0'), children: node.children.map(child => (_jsx(MindMapNodeComponent, { node: child, level: level + 1, direction: direction }, child.id))) }))] }));
}
export function MindMapView({ rootNode }) {
    return (_jsx("div", { className: "w-full h-full overflow-auto p-12 bg-background", children: _jsx("div", { className: "flex justify-center", children: _jsx(MindMapNodeComponent, { node: rootNode, level: 0 }) }) }));
}
