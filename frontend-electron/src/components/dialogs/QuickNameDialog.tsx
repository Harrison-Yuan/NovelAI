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
  const [locationSuffix, setLocationSuffix] = useState('')  // 地点后缀
  const [skillType, setSkillType] = useState('武功')  // 招式类型：武功、修真、魔法
  const [skillSuffix, setSkillSuffix] = useState('')  // 招式后缀
  const [equipmentType, setEquipmentType] = useState('冷兵器')  // 装备类型：冷兵器、热武器、护具、法宝
  const [equipmentSuffix, setEquipmentSuffix] = useState('')  // 装备后缀
  const [monsterType, setMonsterType] = useState('东方妖兽')  // 怪物类型：东方妖兽、西方怪物
  const [monsterSuffix, setMonsterSuffix] = useState('')  // 怪物后缀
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
      // 根据分类确定后缀
      let suffix = ''
      if (selectedCategory === 'location') {
        suffix = locationSuffix
      } else if (selectedCategory === 'skill') {
        suffix = skillSuffix
      } else if (selectedCategory === 'equipment') {
        suffix = equipmentSuffix
      } else if (selectedCategory === 'monster') {
        suffix = monsterSuffix
      }

      // 调用 DeepSeek API 生成名字
      const names = await nameApi.generateNames({
        category: selectedCategory,
        location: selectedLocation,
        gender: selectedGender,
        word_count: selectedWordCount,
        surname: customSurname,
        suffix,
        skill_type: selectedCategory === 'skill' ? skillType : undefined,
        equipment_type: selectedCategory === 'equipment' ? equipmentType : undefined,
        monster_type: selectedCategory === 'monster' ? monsterType : undefined,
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
            {/* 招式类型 - 仅招式分类显示 */}
            {selectedCategory === 'skill' && (
              <div className="space-y-2">
                <label className="text-sm font-medium">类型</label>
                <div className="flex gap-2">
                  {['武功', '修真', '魔法'].map((type) => (
                    <button
                      key={type}
                      onClick={() => setSkillType(type)}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        skillType === type
                          ? 'border-blue-500 bg-blue-50 text-blue-600'
                          : 'border-gray-300 hover:border-gray-400'
                      }`}
                    >
                      {type}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* 装备类型 - 仅装备分类显示 */}
            {selectedCategory === 'equipment' && (
              <div className="space-y-2">
                <label className="text-sm font-medium">类型</label>
                <div className="flex gap-2">
                  {['冷兵器', '热武器', '护具', '法宝'].map((type) => (
                    <button
                      key={type}
                      onClick={() => setEquipmentType(type)}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        equipmentType === type
                          ? 'border-blue-500 bg-blue-50 text-blue-600'
                          : 'border-gray-300 hover:border-gray-400'
                      }`}
                    >
                      {type}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* 怪物类型 - 仅怪物分类显示 */}
            {selectedCategory === 'monster' && (
              <div className="space-y-2">
                <label className="text-sm font-medium">类型</label>
                <div className="flex gap-2">
                  {['东方妖兽', '西方怪物'].map((type) => (
                    <button
                      key={type}
                      onClick={() => setMonsterType(type)}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        monsterType === type
                          ? 'border-blue-500 bg-blue-50 text-blue-600'
                          : 'border-gray-300 hover:border-gray-400'
                      }`}
                    >
                      {type}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* 位置 - 非招式、装备、怪物分类显示 */}
            {selectedCategory !== 'skill' && selectedCategory !== 'equipment' && selectedCategory !== 'monster' && (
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
            )}

            {/* 性别 - 仅人物分类显示 */}
            {selectedCategory === 'character' && (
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
            )}

            {/* 字数 - 仅人物分类显示 */}
            {selectedCategory === 'character' && (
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
            )}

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
                <p className="text-xs text-gray-500">{customSurname.length} / {selectedLocation === '中国' ? '8' : '20'}</p>
              </div>
            )}

            {/* 后缀 - 仅地点分类显示 */}
            {selectedCategory === 'location' && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-medium">后缀</label>
                  <button 
                    onClick={() => {
                      const suffixes = ['城', '镇', '府', '港', '湾', '岛', '郡', '州', '村', '市', '区', '县']
                      const randomSuffix = suffixes[Math.floor(Math.random() * suffixes.length)]
                      setLocationSuffix(randomSuffix)
                    }}
                    className="text-xs text-blue-600 hover:underline"
                  >
                    随机
                  </button>
                </div>
                <input
                  type="text"
                  placeholder="选填"
                  value={locationSuffix}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setLocationSuffix(e.target.value)}
                  maxLength={8}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <p className="text-xs text-gray-500">{locationSuffix.length} / 8</p>
              </div>
            )}

            {/* 后缀 - 仅招式分类显示 */}
            {selectedCategory === 'skill' && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-medium">后缀</label>
                  <button 
                    onClick={() => {
                      // 根据招式类型选择不同的后缀
                      let suffixes: string[] = []
                      if (skillType === '武功') {
                        suffixes = ['剑', '掌', '拳', '指', '腿', '刀', '枪', '棍', '步', '功', '诀', '式', '招', '手', '爪']
                      } else if (skillType === '修真') {
                        suffixes = ['诀', '术', '法', '经', '典', '咒', '印', '阵', '符', '道', '真', '元', '灵', '神', '仙']
                      } else if (skillType === '魔法') {
                        suffixes = ['术', '法', '咒', '阵', '印', '魔', '灵', '元', '力', '波', '弹', '盾', '壁', '环', '光']
                      }
                      const randomSuffix = suffixes[Math.floor(Math.random() * suffixes.length)]
                      setSkillSuffix(randomSuffix)
                    }}
                    className="text-xs text-blue-600 hover:underline"
                  >
                    随机
                  </button>
                </div>
                <input
                  type="text"
                  placeholder="选填"
                  value={skillSuffix}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setSkillSuffix(e.target.value)}
                  maxLength={8}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <p className="text-xs text-gray-500">{skillSuffix.length} / 8</p>
              </div>
            )}

            {/* 后缀 - 仅装备分类显示 */}
            {selectedCategory === 'equipment' && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-medium">后缀</label>
                  <button 
                    onClick={() => {
                      // 根据装备类型选择不同的后缀
                      let suffixes: string[] = []
                      if (equipmentType === '冷兵器') {
                        suffixes = ['剑', '刀', '枪', '戟', '斧', '锤', '弓', '弩', '鞭', '棍', '矛', '戈', '钺', '叉', '镰']
                      } else if (equipmentType === '热武器') {
                        suffixes = ['枪', '炮', '弹', '雷', '弩', '箭', '器', '机', '铳', '火', '爆', '弹', '矢', '箭', '镖']
                      } else if (equipmentType === '护具') {
                        suffixes = ['甲', '盔', '盾', '靴', '袍', '衣', '裳', '带', '环', '镯', '冠', '帽', '履', '鞋', '护']
                      } else if (equipmentType === '法宝') {
                        suffixes = ['珠', '符', '印', '镜', '钟', '鼎', '塔', '幡', '旗', '扇', '伞', '葫', '瓶', '炉', '宝']
                      }
                      const randomSuffix = suffixes[Math.floor(Math.random() * suffixes.length)]
                      setEquipmentSuffix(randomSuffix)
                    }}
                    className="text-xs text-blue-600 hover:underline"
                  >
                    随机
                  </button>
                </div>
                <input
                  type="text"
                  placeholder="选填，仅支持汉字"
                  value={equipmentSuffix}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setEquipmentSuffix(e.target.value)}
                  maxLength={8}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <p className="text-xs text-gray-500">{equipmentSuffix.length} / 8</p>
              </div>
            )}

            {/* 后缀 - 仅怪物分类显示 */}
            {selectedCategory === 'monster' && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-medium">后缀</label>
                  <button 
                    onClick={() => {
                      // 根据怪物类型选择不同的后缀
                      let suffixes: string[] = []
                      if (monsterType === '东方妖兽') {
                        suffixes = ['兽', '妖', '怪', '精', '魔', '鬼', '灵', '仙', '神', '龙', '凤', '麟', '虎', '狼', '豹']
                      } else if (monsterType === '西方怪物') {
                        suffixes = ['龙', '兽', '魔', '怪', '鬼', '灵', '妖', '精', '狼', '蝠', '蛛', '蛇', '鹰', '熊', '狮']
                      }
                      const randomSuffix = suffixes[Math.floor(Math.random() * suffixes.length)]
                      setMonsterSuffix(randomSuffix)
                    }}
                    className="text-xs text-blue-600 hover:underline"
                  >
                    随机
                  </button>
                </div>
                <input
                  type="text"
                  placeholder="选填，仅支持汉字"
                  value={monsterSuffix}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setMonsterSuffix(e.target.value)}
                  maxLength={8}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <p className="text-xs text-gray-500">{monsterSuffix.length} / 8</p>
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
