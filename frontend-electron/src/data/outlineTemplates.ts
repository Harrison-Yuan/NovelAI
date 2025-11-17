/**
 * 大纲模板示例数据
 */

import { OutlineTemplate, OutlineCategory } from '@/types/outline.types'

/**
 * 大纲模板分类
 */
export const outlineCategories: OutlineCategory[] = [
  { id: 'all', name: '全部', count: 12 },
  { id: 'xuanhuan', name: '玄幻', count: 3 },
  { id: 'dushi', name: '都市', count: 2 },
  { id: 'yanqing', name: '言情', count: 2 },
  { id: 'xuanyi', name: '悬疑', count: 2 },
  { id: 'kehuan', name: '科幻', count: 3 },
]

/**
 * 大纲模板列表（示例数据）
 */
export const outlineTemplates: OutlineTemplate[] = [
  {
    id: 'template-1',
    name: '莲花地图',
    description: '核心舞台埋藏着一堆秘密，解密牵引起不同地图的探索。',
    category: 'xuanyi',
    mindMap: {
      id: 'root',
      topic: '莲花地图',
      children: [
        {
          id: 'node-1',
          topic: '核心舞台',
          direction: 'right',
          children: [
            {
              id: 'node-1-1',
              topic: '秘密线索',
              children: [
                { id: 'node-1-1-1', topic: '古老符文' },
                { id: 'node-1-1-2', topic: '隐藏机关' },
                { id: 'node-1-1-3', topic: '神秘传说' },
              ]
            },
            {
              id: 'node-1-2',
              topic: '关键人物',
              children: [
                { id: 'node-1-2-1', topic: '守护者' },
                { id: 'node-1-2-2', topic: '探索者' },
              ]
            }
          ]
        },
        {
          id: 'node-2',
          topic: '地图探索',
          direction: 'left',
          children: [
            {
              id: 'node-2-1',
              topic: '东方区域',
              children: [
                { id: 'node-2-1-1', topic: '遗迹废墟' },
                { id: 'node-2-1-2', topic: '神秘森林' },
              ]
            },
            {
              id: 'node-2-2',
              topic: '西方区域',
              children: [
                { id: 'node-2-2-1', topic: '沙漠绿洲' },
                { id: 'node-2-2-2', topic: '雪山秘境' },
              ]
            },
            {
              id: 'node-2-3',
              topic: '中央区域',
              children: [
                { id: 'node-2-3-1', topic: '莲花圣地' },
              ]
            }
          ]
        }
      ]
    },
    author: '系统模板',
    usageCount: 1234,
    createdAt: '2024-01-01',
  },
  {
    id: 'template-2',
    name: '修仙升级体系',
    description: '经典修仙小说的境界划分和升级路线图',
    category: 'xuanhuan',
    mindMap: {
      id: 'root',
      topic: '修仙体系',
      children: [
        {
          id: 'node-1',
          topic: '凡人境界',
          direction: 'right',
          children: [
            { id: 'node-1-1', topic: '炼气期' },
            { id: 'node-1-2', topic: '筑基期' },
            { id: 'node-1-3', topic: '金丹期' },
          ]
        },
        {
          id: 'node-2',
          topic: '仙人境界',
          direction: 'right',
          children: [
            { id: 'node-2-1', topic: '元婴期' },
            { id: 'node-2-2', topic: '化神期' },
            { id: 'node-2-3', topic: '渡劫期' },
          ]
        },
        {
          id: 'node-3',
          topic: '修炼资源',
          direction: 'left',
          children: [
            { id: 'node-3-1', topic: '灵石' },
            { id: 'node-3-2', topic: '丹药' },
            { id: 'node-3-3', topic: '法宝' },
          ]
        }
      ]
    },
    author: '系统模板',
    usageCount: 2341,
    createdAt: '2024-01-02',
  },
  {
    id: 'template-3',
    name: '都市霸总人设',
    description: '都市言情小说中霸道总裁的人物设定框架',
    category: 'dushi',
    mindMap: {
      id: 'root',
      topic: '霸总人设',
      children: [
        {
          id: 'node-1',
          topic: '外在形象',
          direction: 'right',
          children: [
            { id: 'node-1-1', topic: '外貌特征' },
            { id: 'node-1-2', topic: '穿衣风格' },
            { id: 'node-1-3', topic: '气质气场' },
          ]
        },
        {
          id: 'node-2',
          topic: '性格特点',
          direction: 'right',
          children: [
            { id: 'node-2-1', topic: '霸道强势' },
            { id: 'node-2-2', topic: '温柔细腻' },
            { id: 'node-2-3', topic: '占有欲强' },
          ]
        },
        {
          id: 'node-3',
          topic: '背景设定',
          direction: 'left',
          children: [
            { id: 'node-3-1', topic: '家族背景' },
            { id: 'node-3-2', topic: '商业帝国' },
            { id: 'node-3-3', topic: '过往经历' },
          ]
        }
      ]
    },
    author: '系统模板',
    usageCount: 3456,
    createdAt: '2024-01-03',
  },
  {
    id: 'template-4',
    name: '悬疑推理结构',
    description: '悬疑推理小说的情节结构和线索布局',
    category: 'xuanyi',
    mindMap: {
      id: 'root',
      topic: '悬疑推理',
      children: [
        {
          id: 'node-1',
          topic: '案件设定',
          direction: 'right',
          children: [
            { id: 'node-1-1', topic: '案发现场' },
            { id: 'node-1-2', topic: '受害者' },
            { id: 'node-1-3', topic: '作案手法' },
          ]
        },
        {
          id: 'node-2',
          topic: '线索布局',
          direction: 'right',
          children: [
            { id: 'node-2-1', topic: '明线' },
            { id: 'node-2-2', topic: '暗线' },
            { id: 'node-2-3', topic: '红鲱鱼' },
          ]
        },
        {
          id: 'node-3',
          topic: '人物关系',
          direction: 'left',
          children: [
            { id: 'node-3-1', topic: '侦探' },
            { id: 'node-3-2', topic: '嫌疑人' },
            { id: 'node-3-3', topic: '证人' },
          ]
        }
      ]
    },
    author: '系统模板',
    usageCount: 1876,
    createdAt: '2024-01-04',
  },
  {
    id: 'template-5',
    name: '星际文明设定',
    description: '科幻小说的星际文明体系和科技树',
    category: 'kehuan',
    mindMap: {
      id: 'root',
      topic: '星际文明',
      children: [
        {
          id: 'node-1',
          topic: '文明等级',
          direction: 'right',
          children: [
            { id: 'node-1-1', topic: '一级文明' },
            { id: 'node-1-2', topic: '二级文明' },
            { id: 'node-1-3', topic: '三级文明' },
          ]
        },
        {
          id: 'node-2',
          topic: '科技体系',
          direction: 'right',
          children: [
            { id: 'node-2-1', topic: '能源技术' },
            { id: 'node-2-2', topic: '武器系统' },
            { id: 'node-2-3', topic: '空间跳跃' },
          ]
        },
        {
          id: 'node-3',
          topic: '种族设定',
          direction: 'left',
          children: [
            { id: 'node-3-1', topic: '人类联邦' },
            { id: 'node-3-2', topic: '外星种族' },
            { id: 'node-3-3', topic: '机械文明' },
          ]
        }
      ]
    },
    author: '系统模板',
    usageCount: 2109,
    createdAt: '2024-01-05',
  },
  {
    id: 'template-6',
    name: '古风言情设定',
    description: '古代言情小说的世界观和人物关系',
    category: 'yanqing',
    mindMap: {
      id: 'root',
      topic: '古风言情',
      children: [
        {
          id: 'node-1',
          topic: '女主设定',
          direction: 'right',
          children: [
            { id: 'node-1-1', topic: '身份背景' },
            { id: 'node-1-2', topic: '性格特点' },
            { id: 'node-1-3', topic: '特殊技能' },
          ]
        },
        {
          id: 'node-2',
          topic: '男主设定',
          direction: 'right',
          children: [
            { id: 'node-2-1', topic: '王爷/将军' },
            { id: 'node-2-2', topic: '性格魅力' },
            { id: 'node-2-3', topic: '权力地位' },
          ]
        },
        {
          id: 'node-3',
          topic: '情感线',
          direction: 'left',
          children: [
            { id: 'node-3-1', topic: '初遇' },
            { id: 'node-3-2', topic: '误会' },
            { id: 'node-3-3', topic: '和解' },
            { id: 'node-3-4', topic: '圆满' },
          ]
        }
      ]
    },
    author: '系统模板',
    usageCount: 4567,
    createdAt: '2024-01-06',
  },
]
