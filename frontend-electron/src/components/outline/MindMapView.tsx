/**
 * 思维导图视图组件
 * 使用递归渲染树形结构
 */

import { useState } from 'react'
import { MindMapNode } from '@/types/outline.types'
import { ChevronDown, ChevronRight, Circle } from 'lucide-react'
import { cn } from '@/lib/utils'

interface MindMapViewProps {
  rootNode: MindMapNode
}

interface NodeProps {
  node: MindMapNode
  level: number
  direction?: 'left' | 'right'
}

function MindMapNodeComponent({ node, level, direction }: NodeProps) {
  const [expanded, setExpanded] = useState(node.expanded !== false)
  const hasChildren = node.children && node.children.length > 0

  // 根节点样式
  if (level === 0) {
    return (
      <div className="flex flex-col items-center">
        {/* 根节点 */}
        <div className="relative">
          <div className="px-8 py-4 bg-primary text-primary-foreground rounded-2xl shadow-lg text-xl font-bold">
            {node.topic}
          </div>
        </div>

        {/* 子节点 - 左右分布 */}
        {hasChildren && (
          <div className="flex gap-16 mt-12">
            {/* 左侧节点 */}
            <div className="flex flex-col gap-6">
              {node.children!
                .filter(child => child.direction === 'left')
                .map(child => (
                  <MindMapNodeComponent
                    key={child.id}
                    node={child}
                    level={level + 1}
                    direction="left"
                  />
                ))}
            </div>

            {/* 右侧节点 */}
            <div className="flex flex-col gap-6">
              {node.children!
                .filter(child => child.direction === 'right' || !child.direction)
                .map(child => (
                  <MindMapNodeComponent
                    key={child.id}
                    node={child}
                    level={level + 1}
                    direction="right"
                  />
                ))}
            </div>
          </div>
        )}
      </div>
    )
  }

  // 一级子节点样式
  if (level === 1) {
    return (
      <div className={cn("flex flex-col", direction === 'left' ? 'items-end' : 'items-start')}>
        <div
          className={cn(
            "group relative cursor-pointer",
            "transition-all duration-200 hover:scale-105"
          )}
          onClick={() => hasChildren && setExpanded(!expanded)}
        >
          {/* 连接线 */}
          <div className={cn(
            "absolute top-1/2 w-8 h-0.5 bg-primary/30",
            direction === 'left' ? 'right-full' : 'left-full'
          )} />

          {/* 节点内容 */}
          <div className={cn(
            "px-6 py-3 rounded-xl shadow-md",
            "bg-blue-50 dark:bg-blue-900/20 border-2 border-blue-200 dark:border-blue-800",
            "text-blue-900 dark:text-blue-100 font-semibold",
            "flex items-center gap-2"
          )}>
            {hasChildren && (
              expanded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />
            )}
            {node.topic}
          </div>
        </div>

        {/* 子节点 */}
        {hasChildren && expanded && (
          <div className={cn(
            "mt-4 ml-8 flex flex-col gap-3",
            direction === 'left' && 'mr-8 ml-0'
          )}>
            {node.children!.map(child => (
              <MindMapNodeComponent
                key={child.id}
                node={child}
                level={level + 1}
                direction={direction}
              />
            ))}
          </div>
        )}
      </div>
    )
  }

  // 二级及以下子节点样式
  return (
    <div className="flex flex-col">
      <div
        className={cn(
          "group relative cursor-pointer",
          "transition-all duration-200 hover:translate-x-1"
        )}
        onClick={() => hasChildren && setExpanded(!expanded)}
      >
        {/* 连接线 */}
        <div className={cn(
          "absolute top-1/2 w-4 h-0.5 bg-muted-foreground/20",
          direction === 'left' ? 'right-full' : 'left-full'
        )} />

        {/* 节点内容 */}
        <div className={cn(
          "px-4 py-2 rounded-lg",
          "bg-card border border-border",
          "text-sm flex items-center gap-2",
          "hover:border-primary/50 hover:shadow-sm"
        )}>
          {hasChildren ? (
            expanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />
          ) : (
            <Circle className="w-2 h-2 fill-current text-muted-foreground" />
          )}
          {node.topic}
        </div>
      </div>

      {/* 子节点 */}
      {hasChildren && expanded && (
        <div className={cn(
          "mt-2 ml-6 flex flex-col gap-2",
          direction === 'left' && 'mr-6 ml-0'
        )}>
          {node.children!.map(child => (
            <MindMapNodeComponent
              key={child.id}
              node={child}
              level={level + 1}
              direction={direction}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export function MindMapView({ rootNode }: MindMapViewProps) {
  return (
    <div className="w-full h-full overflow-auto p-12 bg-background">
      <div className="flex justify-center">
        <MindMapNodeComponent node={rootNode} level={0} />
      </div>
    </div>
  )
}
