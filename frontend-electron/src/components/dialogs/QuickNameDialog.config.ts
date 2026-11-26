/**
 * 快速取名对话框配置文件
 * 集中管理所有分类的配置，提高可维护性和可扩展性
 */

// ==================== 类型定义 ====================

export type CategoryId =
  | 'character'
  | 'location'
  | 'power'
  | 'skill'
  | 'equipment'
  | 'monster'
  | 'item'

export interface CategoryConfig {
  id: CategoryId
  name: string
  hasLocation?: boolean // 是否显示位置选择
  hasGender?: boolean // 是否显示性别选择
  hasWordCount?: boolean // 是否显示字数选择
  hasSurname?: boolean // 是否显示姓氏输入
  typeField?: TypeFieldConfig // 类型字段配置
  suffixField?: SuffixFieldConfig // 后缀字段配置
  presetNames?: string[] // 预设名称（如道具）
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
  randomOptions: Record<string, string[]> | string[] // 随机后缀选项
}

// ==================== 配置数据 ====================

/**
 * 分类配置
 * 新增分类只需在此数组中添加配置即可
 */
export const CATEGORY_CONFIGS: CategoryConfig[] = [
  {
    id: 'character',
    name: '角色',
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
      randomOptions: ['城', '镇', '府', '港', '湾', '岛', '郡', '州', '村', '市', '区', '县'],
    },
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
      stateKey: 'skillType',
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'skillSuffix',
      randomOptions: {
        武功: [
          '剑',
          '掌',
          '拳',
          '指',
          '腿',
          '刀',
          '枪',
          '棍',
          '步',
          '功',
          '诀',
          '式',
          '招',
          '手',
          '爪',
        ],
        修真: [
          '诀',
          '术',
          '法',
          '经',
          '典',
          '咒',
          '印',
          '阵',
          '符',
          '道',
          '真',
          '元',
          '灵',
          '神',
          '仙',
        ],
        魔法: [
          '术',
          '法',
          '咒',
          '阵',
          '印',
          '魔',
          '灵',
          '元',
          '力',
          '波',
          '弹',
          '盾',
          '壁',
          '环',
          '光',
        ],
      },
    },
  },
  {
    id: 'equipment',
    name: '装备',
    typeField: {
      label: '类型',
      options: ['冷兵器', '热武器', '护具', '法宝'],
      defaultValue: '冷兵器',
      stateKey: 'equipmentType',
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填，仅支持汉字',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'equipmentSuffix',
      randomOptions: {
        冷兵器: [
          '剑',
          '刀',
          '枪',
          '戟',
          '斧',
          '锤',
          '弓',
          '弩',
          '鞭',
          '棍',
          '矛',
          '戈',
          '钺',
          '叉',
          '镰',
        ],
        热武器: [
          '枪',
          '炮',
          '弹',
          '雷',
          '弩',
          '箭',
          '器',
          '机',
          '铳',
          '火',
          '爆',
          '弹',
          '矢',
          '箭',
          '镖',
        ],
        护具: [
          '甲',
          '盔',
          '盾',
          '靴',
          '袍',
          '衣',
          '裳',
          '带',
          '环',
          '镯',
          '冠',
          '帽',
          '履',
          '鞋',
          '护',
        ],
        法宝: [
          '珠',
          '符',
          '印',
          '镜',
          '钟',
          '鼎',
          '塔',
          '幡',
          '旗',
          '扇',
          '伞',
          '葫',
          '瓶',
          '炉',
          '宝',
        ],
      },
    },
  },
  {
    id: 'monster',
    name: '怪物',
    typeField: {
      label: '类型',
      options: ['东方妖兽', '西方怪物'],
      defaultValue: '东方妖兽',
      stateKey: 'monsterType',
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填，仅支持汉字',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'monsterSuffix',
      randomOptions: {
        东方妖兽: [
          '兽',
          '妖',
          '怪',
          '精',
          '魔',
          '鬼',
          '灵',
          '仙',
          '神',
          '龙',
          '凤',
          '麟',
          '虎',
          '狼',
          '豹',
        ],
        西方怪物: [
          '龙',
          '兽',
          '魔',
          '怪',
          '鬼',
          '灵',
          '妖',
          '精',
          '狼',
          '蝠',
          '蛛',
          '蛇',
          '鹰',
          '熊',
          '狮',
        ],
      },
    },
  },
  {
    id: 'item',
    name: '道具',
    typeField: {
      label: '类型',
      options: ['天材地宝', '丹药', '西方宝物'],
      defaultValue: '天材地宝',
      stateKey: 'itemType',
    },
    suffixField: {
      label: '后缀',
      placeholder: '选填',
      maxLength: 8,
      defaultValue: '',
      stateKey: 'itemSuffix',
      randomOptions: {
        天材地宝: [
          '木',
          '土',
          '石',
          '晶',
          '玉',
          '珠',
          '草',
          '花',
          '果',
          '叶',
          '根',
          '芝',
          '参',
          '髓',
          '精',
        ],
        丹药: [
          '丹',
          '药',
          '丸',
          '散',
          '膏',
          '露',
          '液',
          '粉',
          '片',
          '锭',
          '剂',
          '汤',
          '酒',
          '茶',
          '水',
        ],
        西方宝物: [
          '石',
          '珠',
          '晶',
          '玉',
          '宝',
          '钻',
          '金',
          '银',
          '铜',
          '铁',
          '矿',
          '砂',
          '粉',
          '尘',
          '片',
        ],
      },
    },
    presetNames: [
      '方寸木',
      '宝象龟壳木',
      '乌翅木',
      '创世神木',
      '蔷薇木',
      '瑶池晶木',
      '护法木',
      '天然灵芝木',
      '神秘兰木',
      '火麟木',
      '天蓝染木',
      '雪莲掌心木',
      '金丝楠木',
      '兔子木',
      '轩辕木',
      '龙魂木',
      '镇魔木',
      '玻璃珊木',
      '飞狐木',
      '白虎木',
      '菊花木',
    ],
  },
]

/**
 * 通用选项配置
 */
export const COMMON_OPTIONS = {
  locations: ['中国', '西方', '日本'],
  genders: ['不限', '男性', '女性', '中性'],
  wordCounts: ['不限', '1字', '2字'],
}

// ==================== 本地示例 ====================

/**
 * 打开面板时右侧先看到的那一份示例词库（**不是** AI 生成的，界面上要这么说）。
 *
 * ⚠️ 2026-11-26 之前这里是 `prefixes[i % 18] + suffixes[i % 18]` 拼 75 个 ——
 * 两个数组都是 18 长，`i % 18` 同步循环 ⇒ 周期 18：**75 个里只有 18 个不重复，
 * 其余是同一批名字原样重复四遍**，右侧看着"铺满了"，其实是一眼假的密度。
 * 现在改成：全组合（几百个都互不相同）→ 洗牌 → 取 30 个（与 AI 一次生成的数量对齐，
 * 两种列表的视觉密度不再跳）。
 */
const SAMPLE_POOLS: Record<string, { prefixes: string[]; suffixes: string[] }> = {
  character: {
    prefixes: [
      '梅',
      '丁',
      '凤',
      '郝',
      '廖',
      '刘',
      '顾',
      '常',
      '俞',
      '仲',
      '麻',
      '高',
      '席',
      '葛',
      '匡',
      '廉',
      '袁',
      '安',
    ],
    suffixes: [
      '博宇',
      '志勇',
      '暮璃',
      '晴缀',
      '语晨',
      '幼蓉',
      '斯年',
      '诗诗',
      '来纪',
      '晨泽',
      '守诚',
      '灵霄',
      '若川',
      '向彤',
      '香旋',
      '睿达',
      '汝贤',
      '皓宇',
    ],
  },
  location: {
    prefixes: [
      '青云',
      '天元',
      '紫霄',
      '玄武',
      '朱雀',
      '白虎',
      '苍龙',
      '凤鸣',
      '龙渊',
      '神木',
      '灵泉',
      '仙霞',
      '碧落',
      '九霄',
      '太虚',
      '混元',
      '无极',
      '太乙',
    ],
    suffixes: [
      '城',
      '镇',
      '府',
      '港',
      '湾',
      '岛',
      '郡',
      '州',
      '村',
      '山',
      '谷',
      '峰',
      '崖',
      '洞',
      '宫',
      '殿',
      '阁',
      '楼',
    ],
  },
  power: {
    prefixes: [
      '天',
      '地',
      '玄',
      '黄',
      '青',
      '赤',
      '白',
      '黑',
      '紫',
      '金',
      '银',
      '铜',
      '铁',
      '木',
      '水',
      '火',
      '土',
      '风',
    ],
    suffixes: [
      '门',
      '派',
      '宗',
      '教',
      '会',
      '盟',
      '帮',
      '堂',
      '阁',
      '楼',
      '殿',
      '宫',
      '府',
      '院',
      '社',
      '团',
      '组',
      '联',
    ],
  },
  skill: {
    prefixes: [
      '天罡',
      '地煞',
      '九霄',
      '太虚',
      '混元',
      '无极',
      '太乙',
      '玄冥',
      '紫霄',
      '青云',
      '碧落',
      '赤霄',
      '金刚',
      '龙象',
      '凤舞',
      '虎啸',
      '狮吼',
      '鹰击',
    ],
    suffixes: [
      '剑',
      '掌',
      '拳',
      '指',
      '腿',
      '刀',
      '枪',
      '棍',
      '诀',
      '术',
      '法',
      '功',
      '式',
      '招',
      '手',
      '爪',
      '步',
      '身',
    ],
  },
  equipment: {
    prefixes: [
      '龙渊',
      '凤鸣',
      '虎啸',
      '狮吼',
      '麒麟',
      '玄武',
      '朱雀',
      '白虎',
      '青龙',
      '天罡',
      '地煞',
      '紫霄',
      '碧落',
      '赤霄',
      '金刚',
      '银月',
      '铜雀',
      '铁血',
    ],
    suffixes: [
      '剑',
      '刀',
      '枪',
      '戟',
      '斧',
      '锤',
      '弓',
      '弩',
      '甲',
      '盔',
      '盾',
      '靴',
      '袍',
      '珠',
      '符',
      '印',
      '镜',
      '钟',
    ],
  },
  monster: {
    prefixes: [
      '赤炎',
      '冰霜',
      '雷电',
      '暗影',
      '光明',
      '毒瘴',
      '狂风',
      '巨石',
      '深渊',
      '血月',
      '幽冥',
      '烈焰',
      '寒冰',
      '雷霆',
      '暗黑',
      '圣光',
      '剧毒',
      '狂暴',
    ],
    suffixes: [
      '兽',
      '妖',
      '怪',
      '精',
      '魔',
      '鬼',
      '灵',
      '龙',
      '凤',
      '虎',
      '狼',
      '豹',
      '熊',
      '狮',
      '鹰',
      '蛇',
      '蝎',
      '蛛',
    ],
  },
}

/** 与 AI 一次生成的数量对齐（后端 prompt 要的也是 30）。 */
export const SAMPLE_COUNT = 30

/**
 * 某分类的本地示例：全组合洗牌取 30；道具用配置里的预设名。
 * 返回的每一项**互不相同**（全组合本就互不相同，洗牌不引入重复）。
 */
export function getSampleNames(category: CategoryId): string[] {
  const pool = SAMPLE_POOLS[category]
  if (!pool) {
    // 道具：预设名就是它的示例（原先注释这么写、代码却返回 [] ⇒ 切到道具右侧一片空白）
    return [...(getCategoryConfig(category).presetNames ?? [])]
  }
  const all: string[] = []
  for (const prefix of pool.prefixes) {
    for (const suffix of pool.suffixes) all.push(prefix + suffix)
  }
  // Fisher–Yates
  for (let i = all.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[all[i], all[j]] = [all[j], all[i]]
  }
  return all.slice(0, SAMPLE_COUNT)
}

/**
 * 获取随机后缀选项
 * @param config 分类配置
 * @param currentType 当前类型值（如武功、修真等）
 * @returns 后缀选项数组
 */
export function getRandomSuffixOptions(config: CategoryConfig, currentType?: string): string[] {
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
  const config = CATEGORY_CONFIGS.find((c) => c.id === categoryId)
  if (!config) {
    throw new Error(`Category config not found: ${categoryId}`)
  }
  return config
}
