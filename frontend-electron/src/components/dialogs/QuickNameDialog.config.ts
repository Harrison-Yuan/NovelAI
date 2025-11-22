/**
 * 快速取名对话框配置文件
 * 集中管理所有分类的配置，提高可维护性和可扩展性
 */

// ==================== 类型定义 ====================

export type CategoryId = 'character' | 'location' | 'power' | 'skill' | 'equipment' | 'monster' | 'item'

export interface CategoryConfig {
  id: CategoryId
  name: string
  hasLocation?: boolean  // 是否显示位置选择
  hasGender?: boolean    // 是否显示性别选择
  hasWordCount?: boolean // 是否显示字数选择
  hasSurname?: boolean   // 是否显示姓氏输入
  typeField?: TypeFieldConfig  // 类型字段配置
  suffixField?: SuffixFieldConfig  // 后缀字段配置
  presetNames?: string[]  // 预设名称（如道具）
}

export interface TypeFieldConfig {
  label: string
  options: string[]
  defaultValue: string
  stateKey: string
}

export interface SuffixFieldConfig {
  label: string
  placeholder: string
  maxLength: number
  defaultValue: string
  stateKey: string
  randomOptions: Record<string, string[]> | string[]  // 随机后缀选项
}

// ==================== 配置数据 ====================

/**
 * 分类配置
 * 新增分类只需在此数组中添加配置即可
 */
export const CATEGORY_CONFIGS: CategoryConfig[] = [
  {
    id: 'character',
    name: '人物',
    hasLocation: true,
    hasGender: true,
    hasWordCount: true,
    hasSurname: true,
  },
  {
    id: 'location',
    name: '地点',
    hasLocation: true,
    suffixField: {
      label: '后缀',
      placeholder: '选填',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'locationSuffix',
      randomOptions: ['城', '镇', '府', '港', '湾', '岛', '郡', '州', '村', '市', '区', '县']
    }
  },
  {
    id: 'power',
    name: '势力',
    hasLocation: true,
  },
  {
    id: 'skill',
    name: '招式',
    typeField: {
      label: '类型',
      options: ['武功', '修真', '魔法'],
      defaultValue: '武功',
      stateKey: 'skillType'
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'skillSuffix',
      randomOptions: {
        '武功': ['剑', '掌', '拳', '指', '腿', '刀', '枪', '棍', '步', '功', '诀', '式', '招', '手', '爪'],
        '修真': ['诀', '术', '法', '经', '典', '咒', '印', '阵', '符', '道', '真', '元', '灵', '神', '仙'],
        '魔法': ['术', '法', '咒', '阵', '印', '魔', '灵', '元', '力', '波', '弹', '盾', '壁', '环', '光']
      }
    }
  },
  {
    id: 'equipment',
    name: '装备',
    typeField: {
      label: '类型',
      options: ['冷兵器', '热武器', '护具', '法宝'],
      defaultValue: '冷兵器',
      stateKey: 'equipmentType'
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填，仅支持汉字',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'equipmentSuffix',
      randomOptions: {
        '冷兵器': ['剑', '刀', '枪', '戟', '斧', '锤', '弓', '弩', '鞭', '棍', '矛', '戈', '钺', '叉', '镰'],
        '热武器': ['枪', '炮', '弹', '雷', '弩', '箭', '器', '机', '铳', '火', '爆', '弹', '矢', '箭', '镖'],
        '护具': ['甲', '盔', '盾', '靴', '袍', '衣', '裳', '带', '环', '镯', '冠', '帽', '履', '鞋', '护'],
        '法宝': ['珠', '符', '印', '镜', '钟', '鼎', '塔', '幡', '旗', '扇', '伞', '葫', '瓶', '炉', '宝']
      }
    }
  },
  {
    id: 'monster',
    name: '怪物',
    typeField: {
      label: '类型',
      options: ['东方妖兽', '西方怪物'],
      defaultValue: '东方妖兽',
      stateKey: 'monsterType'
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填，仅支持汉字',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'monsterSuffix',
      randomOptions: {
        '东方妖兽': ['兽', '妖', '怪', '精', '魔', '鬼', '灵', '仙', '神', '龙', '凤', '麟', '虎', '狼', '豹'],
        '西方怪物': ['龙', '兽', '魔', '怪', '鬼', '灵', '妖', '精', '狼', '蝠', '蛛', '蛇', '鹰', '熊', '狮']
      }
    }
  },
  {
    id: 'item',
    name: '道具',
    typeField: {
      label: '类型',
      options: ['天材地宝', '丹药', '西方宝物'],
      defaultValue: '天材地宝',
      stateKey: 'itemType'
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'itemSuffix',
      randomOptions: {
        '天材地宝': ['木', '土', '石', '晶', '玉', '珠', '草', '花', '果', '叶', '根', '芝', '参', '髓', '精'],
        '丹药': ['丹', '药', '丸', '散', '膏', '露', '液', '粉', '片', '锭', '剂', '汤', '酒', '茶', '水'],
        '西方宝物': ['石', '珠', '晶', '玉', '宝', '钻', '金', '银', '铜', '铁', '矿', '砂', '粉', '尘', '片']
      }
    },
    presetNames: [
      '方寸木', '宝象龟壳木', '乌翅木',
      '创世神木', '蔷薇木', '瑶池晶木',
      '护法木', '天然灵芝木', '神秘兰木',
      '火麟木', '天蓝染木', '雪莲掌心木',
      '金丝楠木', '兔子木', '轩辕木',
      '龙魂木', '镇魔木', '玻璃珊木',
      '飞狐木', '白虎木', '菊花木',
    ]
  }
]

/**
 * 通用选项配置
 */
export const COMMON_OPTIONS = {
  locations: ['中国', '西方', '日本'],
  genders: ['不限', '男性', '女性', '中性'],
  wordCounts: ['不限', '1字', '2字'],
}

/**
 * 获取随机后缀选项
 * @param config 分类配置
 * @param currentType 当前类型值（如武功、修真等）
 * @returns 后缀选项数组
 */
export function getRandomSuffixOptions(
  config: CategoryConfig,
  currentType?: string
): string[] {
  if (!config.suffixField) return []
  
  const { randomOptions } = config.suffixField
  
  // 如果是数组，直接返回
  if (Array.isArray(randomOptions)) {
    return randomOptions
  }
  
  // 如果是对象，根据当前类型返回对应选项
  if (currentType && randomOptions[currentType]) {
    return randomOptions[currentType]
  }
  
  // 返回第一个类型的选项作为默认值
  const firstKey = Object.keys(randomOptions)[0]
  return randomOptions[firstKey] || []
}

/**
 * 获取分类配置
 * @param categoryId 分类ID
 * @returns 分类配置对象
 */
export function getCategoryConfig(categoryId: CategoryId): CategoryConfig {
  const config = CATEGORY_CONFIGS.find(c => c.id === categoryId)
  if (!config) {
    throw new Error(`Category config not found: ${categoryId}`)
  }
  return config
}
