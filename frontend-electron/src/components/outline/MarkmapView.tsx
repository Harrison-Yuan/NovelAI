/**
 * Markmap 思维导图组件
 * 使用 markmap-view 和 markmap-lib 渲染思维导图
 */

import { useEffect, useRef } from 'react'
import { Markmap } from 'markmap-view'
import { Transformer } from 'markmap-lib'
import { MindMapNode } from '@/types/outline.types'
import { tokenColor } from '@/lib/themeColors'

interface MarkmapViewProps {
  rootNode: MindMapNode
}

/**
 * 将 MindMapNode 转换为 Markdown 格式
 * Markmap 使用 Markdown 的标题层级来表示思维导图结构
 */
function convertToMarkdown(node: MindMapNode, level: number = 1): string {
  // 使用 # 的数量表示层级
  let markdown = `${'#'.repeat(level)} ${node.topic}\n\n`

  // 如果有备注，添加到节点下方
  if (node.note) {
    markdown += `${node.note}\n\n`
  }

  // 如果有标签，添加为列表
  if (node.tags && node.tags.length > 0) {
    markdown += `- 标签: ${node.tags.join(', ')}\n\n`
  }

  // 递归处理子节点
  if (node.children && node.children.length > 0) {
    node.children.forEach((child) => {
      markdown += convertToMarkdown(child, level + 1)
    })
  }

  return markdown
}

export function MarkmapView({ rootNode }: MarkmapViewProps) {
  const svgRef = useRef<SVGSVGElement>(null)
  const markmapRef = useRef<Markmap | null>(null)

  useEffect(() => {
    if (!svgRef.current) return

    // 转换数据为 Markdown
    const markdown = convertToMarkdown(rootNode)

    // 创建 transformer
    const transformer = new Transformer()

    // 转换 Markdown 为 Markmap 数据结构
    const { root } = transformer.transform(markdown)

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
          // 按层级取分类色板那五档（**档位名**而不是色值，产地只有 `index.css`）。
          // markmap 把颜色拼进 SVG 的属性里，不解析 `var(...)`，所以这里现读成具体色值。
          // 以前这五格是 Material 的 `#1e88e5/#43a047/#fb8c00/#8e24aa/#e53935` ——
          // 第三套贴纸色，跟关系图、画布哪都不是一家。
          const tones = ['--chart-4', '--chart-2', '--chart-1', '--chart-5', '--chart-0']
          const depth = node.state?.depth || 0
          return tokenColor(tones[Math.min(depth, tones.length - 1)])
        },
      })
    }

    // 设置数据并渲染
    markmapRef.current.setData(root)
    markmapRef.current.fit() // 自动适应视图大小

    // 清理函数
    return () => {
      if (markmapRef.current) {
        markmapRef.current.destroy()
        markmapRef.current = null
      }
    }
  }, [rootNode])

  return (
    <div className="w-full h-full bg-background">
      <svg
        ref={svgRef}
        className="w-full h-full"
        style={{
          // 确保 SVG 填满容器
          display: 'block',
        }}
      />
    </div>
  )
}
