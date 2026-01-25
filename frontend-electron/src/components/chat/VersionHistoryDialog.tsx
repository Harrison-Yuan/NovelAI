import { useState, useEffect } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { chatApi } from '@/api/chat.api'
import { useToast } from '@/hooks/use-toast'
import {
  Clock,
  RotateCcw,
  Bookmark,
  Loader2,
  ChevronRight,
} from 'lucide-react'
import { cn } from '@/lib/utils'

interface Version {
  checkpoint_id: string
  parent_checkpoint_id: string | null
  created_at: string
  metadata: Record<string, any>
  is_savepoint: boolean
  next_nodes: string[]
}

interface Savepoint {
  checkpoint_id: string
  name: string
  description?: string
  created_at: string
}

interface VersionHistoryDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  sessionId: string | null
}

export function VersionHistoryDialog({
  open,
  onOpenChange,
  sessionId,
}: VersionHistoryDialogProps) {
  const { toast } = useToast()
  const [versions, setVersions] = useState<Version[]>([])
  const [savepoints, setSavepoints] = useState<Savepoint[]>([])
  const [loading, setLoading] = useState(false)
  const [activeTab, setActiveTab] = useState<'versions' | 'savepoints'>('versions')
  const [savepointName, setSavepointName] = useState('')
  const [savepointDescription, setSavepointDescription] = useState('')
  const [creatingSavepoint, setCreatingSavepoint] = useState(false)

  // 加载版本历史
  useEffect(() => {
    if (open && sessionId) {
      loadVersions()
      loadSavepoints()
    }
  }, [open, sessionId])

  const loadVersions = async () => {
    if (!sessionId) return

    setLoading(true)
    try {
      const data = await chatApi.listVersions(sessionId, 20, false)
      setVersions(data.versions)
    } catch (error) {
      console.error('加载版本历史失败:', error)
      toast({
        title: '加载失败',
        description: '无法加载版本历史',
        variant: 'destructive',
      })
    } finally {
      setLoading(false)
    }
  }

  const loadSavepoints = async () => {
    if (!sessionId) return

    try {
      const data = await chatApi.listSavepoints(sessionId)
      setSavepoints(data.savepoints)
    } catch (error) {
      console.error('加载保存点失败:', error)
    }
  }

  const handleRollback = async (checkpointId: string) => {
    if (!sessionId) return

    try {
      await chatApi.rollbackToVersion(sessionId, checkpointId)
      toast({
        title: '回滚成功',
        description: '已回滚到选定的版本',
      })
      onOpenChange(false)
      // 刷新页面以加载回滚后的状态
      window.location.reload()
    } catch (error) {
      console.error('回滚失败:', error)
      toast({
        title: '回滚失败',
        description: '无法回滚到该版本',
        variant: 'destructive',
      })
    }
  }

  const handleCreateSavepoint = async () => {
    if (!sessionId || !savepointName.trim()) return

    setCreatingSavepoint(true)
    try {
      await chatApi.createSavepoint(
        sessionId,
        savepointName,
        savepointDescription || undefined
      )
      toast({
        title: '保存点已创建',
        description: `保存点"${savepointName}"已创建`,
      })
      setSavepointName('')
      setSavepointDescription('')
      loadSavepoints()
    } catch (error) {
      console.error('创建保存点失败:', error)
      toast({
        title: '创建失败',
        description: '无法创建保存点',
        variant: 'destructive',
      })
    } finally {
      setCreatingSavepoint(false)
    }
  }

  const formatTime = (isoString: string) => {
    const date = new Date(isoString)
    const now = new Date()
    const diff = now.getTime() - date.getTime()
    const minutes = Math.floor(diff / 60000)
    const hours = Math.floor(diff / 3600000)
    const days = Math.floor(diff / 86400000)

    if (minutes < 1) return '刚刚'
    if (minutes < 60) return `${minutes}分钟前`
    if (hours < 24) return `${hours}小时前`
    if (days < 7) return `${days}天前`
    return date.toLocaleDateString('zh-CN')
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[80vh] flex flex-col">
        <DialogHeader>
          <DialogTitle>版本历史</DialogTitle>
          <DialogDescription>
            查看和管理会话的版本历史，可以回滚到任意版本
          </DialogDescription>
        </DialogHeader>

        {/* 标签页 */}
        <div className="flex gap-2 border-b">
          <button
            className={cn(
              'px-4 py-2 text-sm font-medium border-b-2 transition-colors',
              activeTab === 'versions'
                ? 'border-blue-600 text-blue-600'
                : 'border-transparent text-muted-foreground hover:text-foreground'
            )}
            onClick={() => setActiveTab('versions')}
          >
            <Clock className="inline h-4 w-4 mr-1" />
            版本历史 ({versions.length})
          </button>
          <button
            className={cn(
              'px-4 py-2 text-sm font-medium border-b-2 transition-colors',
              activeTab === 'savepoints'
                ? 'border-blue-600 text-blue-600'
                : 'border-transparent text-muted-foreground hover:text-foreground'
            )}
            onClick={() => setActiveTab('savepoints')}
          >
            <Bookmark className="inline h-4 w-4 mr-1" />
            保存点 ({savepoints.length})
          </button>
        </div>

        {/* 内容区域 */}
        <div className="flex-1 overflow-y-auto">
          {activeTab === 'versions' && (
            <div className="space-y-2 py-4">
              {loading ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                </div>
              ) : versions.length === 0 ? (
                <div className="text-center py-8 text-muted-foreground">
                  暂无版本历史
                </div>
              ) : (
                versions.map((version, index) => (
                  <div
                    key={version.checkpoint_id}
                    className="flex items-center gap-3 p-3 rounded-lg border hover:bg-muted/50 transition-colors"
                  >
                    <div className="flex-shrink-0">
                      {version.is_savepoint ? (
                        <Bookmark className="h-5 w-5 text-yellow-600" />
                      ) : (
                        <Clock className="h-5 w-5 text-muted-foreground" />
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium">
                          版本 #{versions.length - index}
                        </span>
                        {version.is_savepoint && (
                          <span className="text-xs px-2 py-0.5 rounded-full bg-yellow-100 text-yellow-800">
                            保存点
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-muted-foreground">
                        {formatTime(version.created_at)}
                      </div>
                      {version.metadata.savepoint && (
                        <div className="text-xs text-muted-foreground mt-1">
                          {version.metadata.savepoint}
                        </div>
                      )}
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleRollback(version.checkpoint_id)}
                    >
                      <RotateCcw className="h-3 w-3 mr-1" />
                      回滚
                    </Button>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === 'savepoints' && (
            <div className="space-y-4 py-4">
              {/* 创建保存点表单 */}
              <div className="p-4 rounded-lg border bg-muted/30">
                <h4 className="text-sm font-medium mb-3">创建新保存点</h4>
                <div className="space-y-3">
                  <div>
                    <Label htmlFor="savepoint-name" className="text-xs">
                      名称 *
                    </Label>
                    <Input
                      id="savepoint-name"
                      placeholder="例如：完成第一章"
                      value={savepointName}
                      onChange={(e) => setSavepointName(e.target.value)}
                      className="mt-1"
                    />
                  </div>
                  <div>
                    <Label htmlFor="savepoint-desc" className="text-xs">
                      描述（可选）
                    </Label>
                    <Input
                      id="savepoint-desc"
                      placeholder="添加一些说明..."
                      value={savepointDescription}
                      onChange={(e) => setSavepointDescription(e.target.value)}
                      className="mt-1"
                    />
                  </div>
                  <Button
                    onClick={handleCreateSavepoint}
                    disabled={!savepointName.trim() || creatingSavepoint}
                    className="w-full"
                  >
                    {creatingSavepoint ? (
                      <>
                        <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                        创建中...
                      </>
                    ) : (
                      <>
                        <Bookmark className="h-4 w-4 mr-2" />
                        创建保存点
                      </>
                    )}
                  </Button>
                </div>
              </div>

              {/* 保存点列表 */}
              <div className="space-y-2">
                {savepoints.length === 0 ? (
                  <div className="text-center py-8 text-muted-foreground text-sm">
                    暂无保存点
                  </div>
                ) : (
                  savepoints.map((savepoint) => (
                    <div
                      key={savepoint.checkpoint_id}
                      className="flex items-center gap-3 p-3 rounded-lg border hover:bg-muted/50 transition-colors"
                    >
                      <Bookmark className="h-5 w-5 text-yellow-600 flex-shrink-0" />
                      <div className="flex-1 min-w-0">
                        <div className="text-sm font-medium">{savepoint.name}</div>
                        {savepoint.description && (
                          <div className="text-xs text-muted-foreground mt-0.5">
                            {savepoint.description}
                          </div>
                        )}
                        <div className="text-xs text-muted-foreground mt-1">
                          {formatTime(savepoint.created_at)}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleRollback(savepoint.checkpoint_id)}
                      >
                        <ChevronRight className="h-3 w-3 mr-1" />
                        跳转
                      </Button>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

