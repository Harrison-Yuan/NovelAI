import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { X, Upload } from 'lucide-react'

interface CreateWorkDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function CreateWorkDialog({ open, onOpenChange }: CreateWorkDialogProps) {
  const { setCurrentNovel } = useNovelStore()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [genre, setGenre] = useState('')
  const [platform, setPlatform] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleCreate = async () => {
    if (!title.trim()) {
      setError('请输入作品名称')
      return
    }
    if (!platform) {
      setError('请选择首发平台')
      return
    }

    setLoading(true)
    setError('')
    
    try {
      const token = localStorage.getItem('authToken')
      console.log('🔑 创建作品请求 token:', token ? token.substring(0, 20) + '...' : 'null')
      
      // 调用 API 创建作品
      const response = await fetch('http://localhost:8888/api/works', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`,
        },
        body: JSON.stringify({
          title: title.trim(),
          description: description.trim(),
          genre: genre || '其他',
          status: 'draft',
        }),
      })

      if (!response.ok) {
        throw new Error('创建作品失败')
      }

      const data = await response.json()
      const newWork = data.data

      // 设置为当前作品
      setCurrentNovel({
        id: newWork.id,
        title: newWork.title,
        description: newWork.description,
        genre: newWork.genre,
        status: newWork.status,
        totalWords: 0,
        chapters: [],
        volumes: [],
      })

      // 重置表单
      setTitle('')
      setDescription('')
      setGenre('')
      setPlatform('')
      onOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : '创建失败，请重试')
    } finally {
      setLoading(false)
    }
  }

  if (!open) return null

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-lg w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto">
        {/* 头部 */}
        <div className="flex items-center justify-between p-6 border-b">
          <h2 className="text-xl font-semibold">新建阅文作品</h2>
          <button
            onClick={() => onOpenChange(false)}
            className="p-1 hover:bg-gray-100 rounded-md transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 内容 */}
        <div className="p-6 space-y-6">
          {/* 左侧：封面和名称 */}
          <div className="flex gap-6">
            {/* 封面区域 */}
            <div className="flex-shrink-0">
              <div className="w-32 h-40 bg-gray-100 rounded-lg border-2 border-dashed border-gray-300 flex flex-col items-center justify-center cursor-pointer hover:bg-gray-50 transition-colors">
                <Upload className="w-8 h-8 text-gray-400 mb-2" />
                <span className="text-xs text-gray-500 text-center px-2">上传封面</span>
              </div>
              <p className="text-xs text-gray-500 mt-3 text-center">作品名称</p>
              <p className="text-xs text-gray-500 mt-1 text-center">可在作品设置中修改</p>
            </div>

            {/* 右侧：表单 */}
            <div className="flex-1 space-y-4">
              {/* 作品名称 */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  作品名称
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="作家Pi1yBG的第2本作品"
                  maxLength={15}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <div className="text-right text-xs text-gray-500 mt-1">
                  {title.length} / 15
                </div>
              </div>

              {/* 首发平台 */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  首发平台 <span className="text-red-500">*</span>
                </label>
                <select
                  value={platform}
                  onChange={(e) => setPlatform(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value="">请选择</option>
                  <option value="qidian">起点中文网</option>
                  <option value="jjwxc">晋江文学城</option>
                  <option value="zongheng">纵横中文网</option>
                  <option value="other">其他</option>
                </select>
              </div>
            </div>
          </div>

          {/* 分割线 */}
          <div className="border-t" />

          {/* 下方：描述和类型 */}
          <div className="space-y-4">
            {/* 描述 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                作品描述
              </label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="请输入作品描述..."
                rows={3}
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
              />
            </div>

            {/* 类型 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                作品类型
              </label>
              <input
                type="text"
                value={genre}
                onChange={(e) => setGenre(e.target.value)}
                placeholder="例如：悬疑、恐怖、科幻等"
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          {/* 提示信息 */}
          <div className="bg-blue-50 border border-blue-200 rounded-md p-3">
            <p className="text-sm text-blue-800">
              💡 发布歉认书封，可以在作品设置中修改
            </p>
          </div>

          {/* 错误提示 */}
          {error && (
            <div className="bg-red-50 border border-red-200 rounded-md p-3">
              <p className="text-sm text-red-800">{error}</p>
            </div>
          )}
        </div>

        {/* 底部按钮 */}
        <div className="flex justify-end gap-3 p-6 border-t bg-gray-50">
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={loading}
          >
            取消
          </Button>
          <Button
            onClick={handleCreate}
            disabled={loading}
            className="bg-blue-500 hover:bg-blue-600 text-white"
          >
            {loading ? '创建中...' : '新建阅文作品'}
          </Button>
        </div>
      </div>
    </div>
  )
}
