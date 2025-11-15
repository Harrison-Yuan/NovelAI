import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useState } from 'react'
import {
  FileText,
  ChevronRight,
  ChevronDown,
  BookOpen,
  Menu,
  Folder,
  Search,
  Clock,
  Pencil,
  Trash2,
} from 'lucide-react'

export function Sidebar() {
  const {
    currentNovel,
    currentChapter,
    setCurrentChapter,
    sidebarOpen,
    toggleSidebar,
    addVolume,
    addChapterToVolume,
    renameVolume,
    deleteVolume,
    deleteChapter,
    renameChapter,
  } = useNovelStore()

  const volumes = currentNovel?.volumes?.slice().sort((a, b) => a.order - b.order) || []
  const chapters = currentNovel?.chapters || []
  const [openVolumeIds, setOpenVolumeIds] = useState<Record<number, boolean>>({})
  const [activeVolumeId, setActiveVolumeId] = useState<number | null>(null)
  const [query, setQuery] = useState('')
  const [editingVolumeId, setEditingVolumeId] = useState<number | null>(null)
  const [editingChapterId, setEditingChapterId] = useState<number | null>(null)
  const [editingTitle, setEditingTitle] = useState('')

  const filteredChaptersByVolume = (volumeId: number) =>
    chapters
      .filter((ch) => ch.volumeId === volumeId)
      .filter((ch) => (query ? ch.title.toLowerCase().includes(query.toLowerCase()) : true))
      .sort((a, b) => a.order - b.order)

  const unGroupedChapters = chapters
    .filter((ch) => !ch.volumeId)
    .filter((ch) => (query ? ch.title.toLowerCase().includes(query.toLowerCase()) : true))
    .sort((a, b) => a.order - b.order)

  if (!sidebarOpen) {
    return (
      <div className="w-12 border-r bg-background flex flex-col items-center py-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          title="展开侧边栏"
        >
          <Menu className="h-5 w-5" />
        </Button>
      </div>
    )
  }

  return (
    <div className="w-64 border-r bg-background flex flex-col">
      {/* 头部 */}
      <div className="flex items-center justify-between p-4 border-b flex-shrink-0">
        <div className="flex items-center gap-2">
          <BookOpen className="h-5 w-5" />
          <span className="font-semibold truncate">
            {currentNovel?.title || '未选择作品'}
          </span>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          title="收起侧边栏"
        >
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>

      {/* 固定区域：搜索框和按钮 */}
      <div className="p-3 border-b flex-shrink-0">
        <div className="flex items-center gap-2 mb-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 absolute left-2 top-2.5 text-muted-foreground" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="全书"
              className="w-full h-9 pl-8 pr-2 rounded-md border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
        </div>

        <div className="flex items-center gap-2 mb-3">
          <Button
            onClick={async () => {
              if (!currentNovel) {
                console.warn('未选择作品')
                return
              }
              const targetVolumeId = activeVolumeId ?? (volumes[0]?.id ?? null)
              if (!targetVolumeId) {
                const created = await addVolume(`第${volumes.length + 1}卷`)
                if (created) {
                  addChapterToVolume(created.id, '新章节')
                  setActiveVolumeId(created.id)
                  setOpenVolumeIds((s) => ({ ...s, [created.id]: true }))
                }
              } else {
                addChapterToVolume(targetVolumeId, '新章节')
              }
            }}
            className="flex-1"
            disabled={!currentNovel}
          >
            新建章
          </Button>
          <Button
            onClick={async () => {
              if (!currentNovel) {
                console.warn('未选择作品')
                return
              }
              const created = await addVolume(`第${volumes.length + 1}卷`)
              if (created) {
                setActiveVolumeId(created.id)
                setOpenVolumeIds((s) => ({ ...s, [created.id]: true }))
              }
            }}
            className="flex-1"
            variant="secondary"
            disabled={!currentNovel}
          >
            新建卷
          </Button>
        </div>
      </div>

      {/* 可滚动区域：卷和章节列表 */}
      <div className="flex-1 overflow-y-auto p-3">
        {volumes.length === 0 && unGroupedChapters.length === 0 ? (
          <div className="text-center py-8 text-sm text-muted-foreground">暂无内容</div>
        ) : (
          <div className="space-y-1">
            {volumes.map((v) => {
              const open = openVolumeIds[v.id] ?? true
              const list = filteredChaptersByVolume(v.id)
              return (
                <div key={v.id}>
                  <div className="group w-full flex items-center gap-2 p-2 rounded-md hover:bg-accent">
                    <button
                      onClick={() => {
                        setOpenVolumeIds((s) => ({ ...s, [v.id]: !open }))
                        setActiveVolumeId(v.id)
                      }}
                      className="flex items-center gap-2 flex-1 min-w-0"
                      title={v.title}
                    >
                      {open ? (
                        <ChevronDown className="h-4 w-4 flex-shrink-0" />
                      ) : (
                        <ChevronRight className="h-4 w-4 flex-shrink-0" />
                      )}
                      <Folder className="h-4 w-4 flex-shrink-0" />
                      {editingVolumeId === v.id ? (
                        <input
                          type="text"
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onBlur={() => {
                            if (editingTitle.trim()) {
                              renameVolume(v.id, editingTitle.trim())
                            }
                            setEditingVolumeId(null)
                          }}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              if (editingTitle.trim()) {
                                renameVolume(v.id, editingTitle.trim())
                              }
                              setEditingVolumeId(null)
                            } else if (e.key === 'Escape') {
                              setEditingVolumeId(null)
                            }
                          }}
                          onClick={(e) => e.stopPropagation()}
                          autoFocus
                          className="flex-1 px-1 text-sm border rounded"
                        />
                      ) : (
                        <span className="truncate text-sm">{v.title}</span>
                      )}
                      {v.pending && (
                        <div title="同步中...">
                          <Clock className="h-3 w-3 text-yellow-500 animate-spin" />
                        </div>
                      )}
                      <span className="ml-auto text-xs text-muted-foreground">{list.length} 章节</span>
                    </button>
                    
                    {/* 编辑和删除按钮 */}
                    <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100">
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          setEditingVolumeId(v.id)
                          setEditingTitle(v.title)
                        }}
                        className="p-1 hover:bg-gray-200 rounded"
                        title="编辑卷名"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        onClick={async (e) => {
                          e.stopPropagation()
                          // 检查卷下是否有章节
                          if (list.length > 0) {
                            alert(`无法删除卷《${v.title}》：该卷下还有 ${list.length} 个章节，请先删除所有章节后再删除卷。`)
                            return
                          }
                          if (confirm(`确定要删除卷《${v.title}》吗？`)) {
                            await deleteVolume(v.id)
                          }
                        }}
                        className="p-1 hover:bg-red-200 rounded"
                        title="删除卷"
                      >
                        <Trash2 className="h-3 w-3 text-red-600" />
                      </button>
                    </div>
                  </div>

                  {open && (
                    <div className="pl-6 space-y-1">
                      {list.length === 0 ? (
                        <div className="text-xs text-muted-foreground px-2 py-1">该卷暂无章节</div>
                      ) : (
                        list.map((chapter) => (
                          <div
                            key={chapter.id}
                            className={cn(
                              'group w-full flex items-start gap-2 p-2 rounded-md transition-colors',
                              'hover:bg-accent',
                              currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'
                            )}
                          >
                            <button
                              onClick={() => setCurrentChapter(chapter)}
                              className="flex items-start gap-2 flex-1 min-w-0 text-left"
                            >
                              <FileText className="h-4 w-4 mt-0.5 flex-shrink-0" />
                              <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-1">
                                  {editingChapterId === chapter.id ? (
                                    <input
                                      type="text"
                                      value={editingTitle}
                                      onChange={(e) => setEditingTitle(e.target.value)}
                                      onBlur={() => {
                                        if (editingTitle.trim()) {
                                          renameChapter(chapter.id, editingTitle.trim())
                                        }
                                        setEditingChapterId(null)
                                      }}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter') {
                                          if (editingTitle.trim()) {
                                            renameChapter(chapter.id, editingTitle.trim())
                                          }
                                          setEditingChapterId(null)
                                        } else if (e.key === 'Escape') {
                                          setEditingChapterId(null)
                                        }
                                      }}
                                      onClick={(e) => e.stopPropagation()}
                                      autoFocus
                                      className="flex-1 px-1 text-sm border rounded"
                                    />
                                  ) : (
                                    <span className="truncate text-sm">{chapter.title}</span>
                                  )}
                                  {chapter.pending && (
                                    <Clock className="h-3 w-3 text-yellow-500 animate-spin flex-shrink-0" />
                                  )}
                                </div>
                                <div className="text-xs text-muted-foreground">{(chapter.wordCount || 0).toLocaleString()} 字</div>
                              </div>
                            </button>
                            
                            {/* 编辑和删除按钮 */}
                            <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 mt-0.5">
                              <button
                                onClick={(e) => {
                                  e.stopPropagation()
                                  setEditingChapterId(chapter.id)
                                  setEditingTitle(chapter.title)
                                }}
                                className="p-1 hover:bg-gray-200 rounded"
                                title="编辑章节名"
                              >
                                <Pencil className="h-3 w-3" />
                              </button>
                              <button
                                onClick={async (e) => {
                                  e.stopPropagation()
                                  if (confirm(`确定要删除章节《${chapter.title}》吗？`)) {
                                    await deleteChapter(chapter.id)
                                  }
                                }}
                                className="p-1 hover:bg-red-200 rounded"
                                title="删除章节"
                              >
                                <Trash2 className="h-3 w-3 text-red-600" />
                              </button>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              )
            })}

            {/* 未分卷章节 */}
            {unGroupedChapters.length > 0 && (
              <div>
                <div className="w-full flex items-center gap-2 p-2 rounded-md">
                  <Folder className="h-4 w-4" />
                  <span className="text-sm">未分卷</span>
                  <span className="ml-auto text-xs text-muted-foreground">{unGroupedChapters.length} 章节</span>
                </div>
                <div className="pl-6 space-y-1">
                  {unGroupedChapters.map((chapter) => (
                    <div
                      key={chapter.id}
                      className={cn(
                        'group w-full flex items-start gap-2 p-2 rounded-md transition-colors',
                        'hover:bg-accent',
                        currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'
                      )}
                    >
                      <button
                        onClick={() => setCurrentChapter(chapter)}
                        className="flex items-start gap-2 flex-1 min-w-0 text-left"
                      >
                        <FileText className="h-4 w-4 mt-0.5 flex-shrink-0" />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-1">
                            {editingChapterId === chapter.id ? (
                              <input
                                type="text"
                                value={editingTitle}
                                onChange={(e) => setEditingTitle(e.target.value)}
                                onBlur={() => {
                                  if (editingTitle.trim()) {
                                    renameChapter(chapter.id, editingTitle.trim())
                                  }
                                  setEditingChapterId(null)
                                }}
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') {
                                    if (editingTitle.trim()) {
                                      renameChapter(chapter.id, editingTitle.trim())
                                    }
                                    setEditingChapterId(null)
                                  } else if (e.key === 'Escape') {
                                    setEditingChapterId(null)
                                  }
                                }}
                                onClick={(e) => e.stopPropagation()}
                                autoFocus
                                className="flex-1 px-1 text-sm border rounded"
                              />
                            ) : (
                              <span className="truncate text-sm">{chapter.title}</span>
                            )}
                            {chapter.pending && (
                              <Clock className="h-3 w-3 text-yellow-500 animate-spin flex-shrink-0" />
                            )}
                          </div>
                          <div className="text-xs text-muted-foreground">{(chapter.wordCount || 0).toLocaleString()} 字</div>
                        </div>
                      </button>
                      
                      {/* 编辑和删除按钮 */}
                      <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 mt-0.5">
                        <button
                          onClick={(e) => {
                            e.stopPropagation()
                            setEditingChapterId(chapter.id)
                            setEditingTitle(chapter.title)
                          }}
                          className="p-1 hover:bg-gray-200 rounded"
                          title="编辑章节名"
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                        <button
                          onClick={async (e) => {
                            e.stopPropagation()
                            if (confirm(`确定要删除章节《${chapter.title}》吗？`)) {
                              await deleteChapter(chapter.id)
                            }
                          }}
                          className="p-1 hover:bg-red-200 rounded"
                          title="删除章节"
                        >
                          <Trash2 className="h-3 w-3 text-red-600" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

