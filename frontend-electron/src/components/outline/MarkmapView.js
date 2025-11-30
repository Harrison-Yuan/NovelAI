import { jsx as _jsx } from "react/jsx-runtime";
/**
 * Markmap 思维导图组件
 * 使用 markmap-view 和 markmap-lib 渲染思维导图
 */
import { useEffect, useRef } from 'react';
import { Markmap } from 'markmap-view';
import { Transformer } from 'markmap-lib';
/**
 * 将 MindMapNode 转换为 Markdown 格式
 * Markmap 使用 Markdown 的标题层级来表示思维导图结构
 */
function convertToMarkdown(node, level = 1) {
    // 使用 # 的数量表示层级
    let markdown = `${'#'.repeat(level)} ${node.topic}\n\n`;
    // 如果有备注，添加到节点下方
    if (node.note) {
        markdown += `${node.note}\n\n`;
    }
    // 如果有标签，添加为列表
    if (node.tags && node.tags.length > 0) {
        markdown += `- 标签: ${node.tags.join(', ')}\n\n`;
    }
    // 递归处理子节点
    if (node.children && node.children.length > 0) {
        node.children.forEach(child => {
            markdown += convertToMarkdown(child, level + 1);
        });
    }
    return markdown;
}
export function MarkmapView({ rootNode }) {
    const svgRef = useRef(null);
    const markmapRef = useRef(null);
    useEffect(() => {
        if (!svgRef.current)
            return;
        // 转换数据为 Markdown
        const markdown = convertToMarkdown(rootNode);
        // 创建 transformer
        const transformer = new Transformer();
        // 转换 Markdown 为 Markmap 数据结构
        const { root } = transformer.transform(markdown);
        // 如果是首次创建
        if (!markmapRef.current) {
            // 创建 Markmap 实例
            markmapRef.current = Markmap.create(svgRef.current, {
                duration: 500, // 动画持续时间
                nodeMinHeight: 16, // 节点最小高度
                spacingVertical: 5, // 垂直间距
                spacingHorizontal: 80, // 水平间距
                paddingX: 8, // 节点内边距 X
                color: (node) => {
                    // 根据层级设置颜色
                    const colors = [
                        '#1e88e5', // 蓝色 - 根节点
                        '#43a047', // 绿色 - 一级节点
                        '#fb8c00', // 橙色 - 二级节点
                        '#8e24aa', // 紫色 - 三级节点
                        '#e53935', // 红色 - 四级节点
                    ];
                    const depth = node.state?.depth || 0;
                    return colors[Math.min(depth, colors.length - 1)];
                },
            });
        }
        // 设置数据并渲染
        markmapRef.current.setData(root);
        markmapRef.current.fit(); // 自动适应视图大小
        // 清理函数
        return () => {
            if (markmapRef.current) {
                markmapRef.current.destroy();
                markmapRef.current = null;
            }
        };
    }, [rootNode]);
    return (_jsx("div", { className: "w-full h-full bg-background", children: _jsx("svg", { ref: svgRef, className: "w-full h-full", style: {
                // 确保 SVG 填满容器
                display: 'block',
            } }) }));
}
