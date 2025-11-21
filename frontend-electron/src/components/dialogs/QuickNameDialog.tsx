/**
 * 快速取名对话框
 */

import { useState } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { RefreshCw } from 'lucide-react'
import { nameApi } from '@/api/name.api'

interface QuickNameDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onSelectName: (name: string) => void
}

// 分类数据
const categories = [
  { id: 'character', name: '人物' },
  { id: 'location', name: '地点' },
  { id: 'power', name: '势力' },
  { id: 'skill', name: '招式' },
  { id: 'equipment', name: '装备' },
  { id: 'monster', name: '怪物' },
  { id: 'item', name: '道具' },
]

// 位置选项
const locations = ['中国', '西方', '日本']

// 性别选项
const genders = ['不限', '男性', '女性', '中性']

// 字数选项
const wordCounts = ['不限', '1字', '2字']

// 示例名字数据
const sampleNames = [
  '梅博宇', '丁志勇', '凤暮璃', '郝晴缀', '廖语晨', '刘幼蓉',
  '顾斯年', '常诗诗', '俞来纪', '仲晨泽', '麻守诚', '高灵霄',
  '席若川', '葛向彤', '匡香旋', '廉睿达', '袁汝贤', '安皓宇',
]

export function QuickNameDialog({
  open,
  onOpenChange,
  onSelectName,
}: QuickNameDialogProps) {
  const [selectedCategory, setSelectedCategory] = useState('character')
  const [selectedLocation, setSelectedLocation] = useState('中国')
  const [selectedGender, setSelectedGender] = useState('不限')
  const [selectedWordCount, setSelectedWordCount] = useState('不限')
  const [customSurname, setCustomSurname] = useState('')
  const [requirement, setRequirement] = useState('')
  const [generatedNames, setGeneratedNames] = useState<string[]>(sampleNames)
  const [isGenerating, setIsGenerating] = useState(false)

  // 随机选择单姓
  const handleRandomSingleSurname = async () => {
    try {
      const surname = await nameApi.getRandomSurname({
        location: selectedLocation,
        surname_type: 'single'
      })
      setCustomSurname(surname)
    } catch (error) {
      console.error('获取随机单姓失败:', error)
    }
  }

  // 随机选择复姓
  const handleRandomDoubleSurname = async () => {
    try {
      const surname = await nameApi.getRandomSurname({
        location: selectedLocation,
        surname_type: 'double'
      })
      setCustomSurname(surname)
    } catch (error) {
      console.error('获取随机复姓失败:', error)
    }
  }

  const handleGenerateName = async () => {
    setIsGenerating(true)
    try {
      // 调用 DeepSeek API 生成名字
      const names = await nameApi.generateNames({
        category: selectedCategory,
        location: selectedLocation,
        gender: selectedGender,
        word_count: selectedWordCount,
        surname: customSurname,
        requirement,
      })
      
      // 更新生成的名字列表
      setGeneratedNames(names)
    } catch (error) {
      console.error('生成名字失败:', error)
      // 失败时使用示例名字
      setGeneratedNames(sampleNames)
    } finally {
      setIsGenerating(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[900px] max-h-[80vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle>快速取名</DialogTitle>
        </DialogHeader>

        <div className="flex gap-6 flex-1 overflow-hidden">
          {/* 左侧：分类和筛选 */}
          <div className="w-[200px] flex-none space-y-6 overflow-y-auto">
            {/* 分类选择 */}
            <div className="space-y-2">
              {categories.map((cat) => (
                <button
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`w-full px-4 h-[32px] text-left rounded-lg transition-colors ${
                    selectedCategory === cat.id
                      ? 'bg-blue-50 text-blue-600 font-medium'
                      : 'hover:bg-gray-100'
                  }`}
                >
                  {cat.name}
                </button>
              ))}
            </div>
          </div>

          {/* 中间：筛选条件 */}
          <div className="flex-1 space-y-6 overflow-y-auto">
            {/* 位置 */}
            <div className="space-y-2">
              <label className="text-sm font-medium">位置</label>
              <div className="flex gap-2">
                {locations.map((loc) => (
                  <button
                    key={loc}
                    onClick={() => setSelectedLocation(loc)}
                    className={`px-4 h-[32px] rounded-lg border transition-colors ${
                      selectedLocation === loc
                        ? 'border-blue-500 bg-blue-50 text-blue-600'
                        : 'border-gray-300 hover:border-gray-400'
                    }`}
                  >
                    {loc}
                  </button>
                ))}
              </div>
            </div>

            {/* 性别 */}
            <div className="space-y-2">
              <label className="text-sm font-medium">性别</label>
              <div className="flex gap-2">
                {genders.map((gender) => (
                  <button
                    key={gender}
                    onClick={() => setSelectedGender(gender)}
                    className={`px-4 h-[32px] rounded-lg border transition-colors ${
                      selectedGender === gender
                        ? 'border-blue-500 bg-blue-50 text-blue-600'
                        : 'border-gray-300 hover:border-gray-400'
                    }`}
                  >
                    {gender}
                  </button>
                ))}
              </div>
            </div>

            {/* 字数 */}
            <div className="space-y-2">
              <label className="text-sm font-medium">字数</label>
              <div className="flex gap-2">
                {wordCounts.map((count) => (
                  <button
                    key={count}
                    onClick={() => setSelectedWordCount(count)}
                    className={`px-4 h-[32px] rounded-lg border transition-colors ${
                      selectedWordCount === count
                        ? 'border-blue-500 bg-blue-50 text-blue-600'
                        : 'border-gray-300 hover:border-gray-400'
                    }`}
                  >
                    {count}
                  </button>
                ))}
              </div>
            </div>

            {/* 姓氏 - 仅人物分类显示 */}
            {selectedCategory === 'character' && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-medium">姓氏</label>
                  <div className="flex gap-2 text-xs">
                    {selectedLocation === '中国' ? (
                      <>
                        <button 
                          onClick={handleRandomSingleSurname}
                          className="text-blue-600 hover:underline"
                        >
                          单姓
                        </button>
                        <button 
                          onClick={handleRandomDoubleSurname}
                          className="text-blue-600 hover:underline"
                        >
                          复姓
                        </button>
                      </>
                    ) : (
                      <button 
                        onClick={handleRandomSingleSurname}
                        className="text-blue-600 hover:underline"
                      >
                        随机姓氏
                      </button>
                    )}
                  </div>
                </div>
                <input
                  type="text"
                  placeholder={selectedLocation === '中国' ? '选填，仅支持汉字' : '选填'}
                  value={customSurname}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setCustomSurname(e.target.value)}
                  maxLength={20}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <p className="text-xs text-gray-500">0 / {selectedLocation === '中国' ? '8' : '20'}</p>
              </div>
            )}

            {/* 取名灵感 */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-sm font-medium">取名灵感</label>
                <span className="text-xs text-gray-500">
                  剩余 <span className="text-blue-600">666</span> 次机会
                </span>
              </div>
              <textarea
                placeholder="选填，可输入一段具体要求，将为你取名灵感对应分类下的名字"
                value={requirement}
                onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setRequirement(e.target.value)}
                maxLength={150}
                rows={3}
                className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary resize-none"
              />
              <p className="text-xs text-gray-500">
                输入内容仅用于即时响应，无在何AI训练，请守妙龄使用协议
              </p>
              <p className="text-xs text-gray-500">0 / 150</p>
            </div>

            {/* 生成按钮 */}
            <Button
              onClick={handleGenerateName}
              disabled={isGenerating}
              className="w-full h-[32px] gap-2"
            >
              <RefreshCw className={`h-4 w-4 ${isGenerating ? 'animate-spin' : ''}`} />
              {isGenerating ? '生成中...' : '随机取名'}
            </Button>
          </div>

          {/* 右侧：名字列表 */}
          <div className="w-[280px] flex-none space-y-4 overflow-y-auto">
            <div className="grid grid-cols-3 gap-2">
              {generatedNames.map((name, index) => (
                <button
                  key={index}
                  onClick={() => onSelectName(name)}
                  className="px-3 h-[32px] text-center border rounded-lg hover:border-blue-500 hover:bg-blue-50 hover:text-blue-600 transition-colors"
                >
                  {name}
                </button>
              ))}
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
