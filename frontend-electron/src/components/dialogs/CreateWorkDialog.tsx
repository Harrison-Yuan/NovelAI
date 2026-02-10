import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { novelApi } from '@/api/novel.api'
import { Button } from '@/components/ui/button'
import { X, Upload, Lightbulb } from 'lucide-react'
import { GenreSelector } from '@/components/selectors/GenreSelector'
import { StyleSelector } from '@/components/selectors/StyleSelector'

interface CreateWorkDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function CreateWorkDialog({ open, onOpenChange }: CreateWorkDialogProps) {
  const { setCurrentNovel } = useNovelStore()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [genre, setGenre] = useState('')
  const [writingStyle, setWritingStyle] = useState('')
  const [coreSellingPoint, setCoreSellingPoint] = useState('')
  const [targetAudience, setTargetAudience] = useState('')
  const [protagonistArchetype, setProtagonistArchetype] = useState('')
  const [coreTheme, setCoreTheme] = useState('')
  const [platform, setPlatform] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleCreate = async () => {
    if (!title.trim()) {
      setError('请输入作品名称')
      return
    }
    if (!genre) {
      setError('请选择小说类型')
      return
    }
    if (!writingStyle) {
      setError('请选择写作风格')
      return
    }

    setLoading(true)
    setError('')
    
    try {
      // 获取选择器的显示名称
      const genreOptions = {
        'xuanhuan': '玄幻修仙',
        'urban': '都市言情',
        'scifi': '科幻未来',
        'wuxia': '武侠仙侠',
        'history': '历史军事',
        'game': '游戏竞技',
        'mystery': '悬疑推理',
        'other': '其他'
      }
      
      const styleOptions = {
        'shuangwen': '爽文',
        'nuewen': '虐文',
        'humor': '轻松幽默',
        'serious': '严肃正剧',
        'suspense': '悬疑烧脑',
        'healing': '温馨治愈'
      }
      
      // 使用统一的 API 调用（使用后端字段名）
      const newWork = await novelApi.createWork({
        work_name: title.trim(),
        novel_genre: genreOptions[genre as keyof typeof genreOptions] || genre,
        writing_style: styleOptions[writingStyle as keyof typeof styleOptions] || writingStyle,
        core_selling_point: coreSellingPoint,
        target_audience: targetAudience,
        protagonist_archetype: protagonistArchetype,
        core_theme: coreTheme,
        status: 'draft',
      })

      // 设置为当前作品
      setCurrentNovel({
        id: newWork.id,
        work_name: newWork.work_name,
        novel_genre: newWork.novel_genre,
        writing_style: newWork.writing_style,
        status: newWork.status,
        total_words: 0,
        chapters: [],
        volumes: [],
      })

      // 重置表单
      setTitle('')
      setDescription('')
      setGenre('')
      setWritingStyle('')
      setCoreSellingPoint('')
      setTargetAudience('')
      setProtagonistArchetype('')
      setCoreTheme('')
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
          <h2 className="text-xl font-semibold">新建作品</h2>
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
                  <option value="qidian">在线平台A</option>
                  <option value="jjwxc">晋江文学城</option>
                  <option value="zongheng">纵横中文网</option>
                  <option value="other">其他</option>
                </select>
              </div>
            </div>
          </div>

          {/* 分割线 */}
          <div className="border-t" />

          {/* 下方：作品配置 */}
          <div className="space-y-4">
            {/* 小说类型 - 必填 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                小说类型 <span className="text-red-500">*</span>
              </label>
              <GenreSelector
                value={genre}
                onChange={setGenre}
              />
            </div>

            {/* 写作风格 - 必填 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                写作风格 <span className="text-red-500">*</span>
              </label>
              <StyleSelector
                value={writingStyle}
                onChange={setWritingStyle}
              />
            </div>

            {/* 核心卖点 - 可选 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                核心卖点
              </label>
              <input
                type="text"
                value={coreSellingPoint}
                onChange={(e) => setCoreSellingPoint(e.target.value)}
                placeholder="例如：废材逆袭、系统辅助、穿越重生"
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            {/* 目标读者 - 可选 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                目标读者
              </label>
              <input
                type="text"
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                placeholder="例如：18-35岁男性、都市白领女性"
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            {/* 主角原型 - 可选 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                主角原型
              </label>
              <input
                type="text"
                value={protagonistArchetype}
                onChange={(e) => setProtagonistArchetype(e.target.value)}
                placeholder="例如：废材逆袭型、天才型、复仇者"
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            {/* 核心主题 - 可选 */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                核心主题
              </label>
              <input
                type="text"
                value={coreTheme}
                onChange={(e) => setCoreTheme(e.target.value)}
                placeholder="例如：永不放弃、逆天改命、守护正义"
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          {/* 提示信息 */}
          <div className="bg-blue-50 border border-blue-200 rounded-md p-3">
            <p className="text-sm text-blue-800 flex items-center gap-2">
              <Lightbulb className="h-4 w-4 flex-shrink-0" />
              创建后将自动构建作品索引，方便AI更好地理解您的作品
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
            {loading ? '创建中...' : '新建作品'}
          </Button>
        </div>
      </div>
    </div>
  )
}
