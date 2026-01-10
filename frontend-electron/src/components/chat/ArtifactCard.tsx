/**
 * Artifact 卡片组件 - 展示创作计划并等待用户确认
 */

import { CreationPlanArtifact } from '@/types/chat.types'
import { AlertTriangle, CheckCircle, FileText, Users, Bookmark, List } from 'lucide-react'

interface ArtifactCardProps {
    artifact: CreationPlanArtifact
    isStreaming?: boolean
}

export function ArtifactCard({ artifact, isStreaming }: ArtifactCardProps) {
    return (
        <div className="border-2 border-blue-200 rounded-lg bg-gradient-to-br from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 p-4 space-y-3 shadow-sm">
            {/* 头部 */}
            <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg bg-blue-500 flex items-center justify-center">
                    <FileText size={16} className="text-white" />
                </div>
                <div>
                    <h3 className="font-bold text-sm">
                        第{artifact.chapter_order || '?'}章 创作计划
                    </h3>
                    <div className="flex items-center gap-2">
                        <span className="text-[10px] px-1.5 py-0.5 bg-yellow-100 dark:bg-yellow-900/50 text-yellow-700 dark:text-yellow-300 rounded font-medium">
                            ⏳ 待确认
                        </span>
                        {isStreaming && (
                            <span className="text-[10px] text-blue-500 animate-pulse">规划中...</span>
                        )}
                    </div>
                </div>
            </div>

            {/* 主线剧情 */}
            <div className="bg-white/60 dark:bg-gray-800/40 rounded-lg p-3">
                <div className="text-[10px] text-gray-500 dark:text-gray-400 mb-1">主线剧情</div>
                <div className="text-sm font-medium">{artifact.main_plot || '解析中...'}</div>
            </div>

            {/* 涉及角色 */}
            {artifact.characters && artifact.characters.length > 0 && (
                <div>
                    <div className="flex items-center gap-1 text-[10px] text-gray-500 dark:text-gray-400 mb-1">
                        <Users size={10} />
                        <span>涉及角色</span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                        {artifact.characters.map((char, i) => (
                            <span
                                key={i}
                                className="px-2 py-0.5 bg-white dark:bg-gray-700 rounded text-xs border border-gray-200 dark:border-gray-600"
                            >
                                {char}
                            </span>
                        ))}
                    </div>
                </div>
            )}

            {/* 潜在冲突警告 */}
            {artifact.potential_conflicts && artifact.potential_conflicts.length > 0 && (
                <div className="bg-yellow-50 dark:bg-yellow-900/30 border border-yellow-200 dark:border-yellow-800 rounded-lg p-2">
                    <div className="flex items-center gap-1 text-[10px] font-medium text-yellow-700 dark:text-yellow-300 mb-1">
                        <AlertTriangle size={10} />
                        <span>潜在冲突</span>
                    </div>
                    <div className="space-y-0.5">
                        {artifact.potential_conflicts.map((conflict, i) => (
                            <div key={i} className="text-xs text-yellow-600 dark:text-yellow-400">
                                • {conflict}
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* 要回收的伏笔 */}
            {artifact.hooks_to_resolve && artifact.hooks_to_resolve.length > 0 && (
                <div>
                    <div className="flex items-center gap-1 text-[10px] text-gray-500 dark:text-gray-400 mb-1">
                        <Bookmark size={10} />
                        <span>将回收的伏笔</span>
                    </div>
                    <div className="space-y-0.5">
                        {artifact.hooks_to_resolve.map((hook, i) => (
                            <div key={i} className="text-xs text-green-600 dark:text-green-400 flex items-center gap-1">
                                <CheckCircle size={10} />
                                {hook}
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* 场景大纲 */}
            {artifact.scene_outline && artifact.scene_outline.length > 0 && (
                <div>
                    <div className="flex items-center gap-1 text-[10px] text-gray-500 dark:text-gray-400 mb-1">
                        <List size={10} />
                        <span>场景大纲</span>
                    </div>
                    <ol className="text-xs space-y-0.5 list-decimal list-inside text-gray-700 dark:text-gray-300">
                        {artifact.scene_outline.map((scene, i) => (
                            <li key={i}>{scene}</li>
                        ))}
                    </ol>
                </div>
            )}

            {/* 预估信息 */}
            <div className="flex gap-4 text-[10px] text-gray-500 dark:text-gray-400 pt-2 border-t border-gray-200 dark:border-gray-700">
                <span>📝 预计 {artifact.estimated_words || 2000} 字</span>
                {artifact.chapter_ending && (
                    <span>🎬 结尾：{artifact.chapter_ending}</span>
                )}
            </div>

            {/* 操作提示 */}
            <div className="bg-blue-100 dark:bg-blue-900/40 rounded-lg p-2 text-center">
                <div className="text-xs text-blue-700 dark:text-blue-300">
                    回复 <span className="font-bold">"好"</span> 开始创作，
                    或输入修改建议
                </div>
            </div>
        </div>
    )
}
