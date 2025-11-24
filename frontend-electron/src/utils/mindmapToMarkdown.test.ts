/**
 * mindmapToMarkdown 转换示例
 * 
 * 这个文件展示了各种数据格式如何被转换为可读的 Markdown
 */

import { mindmapToMarkdown } from './mindmapToMarkdown'

// ============ 示例 1：标准思维导图格式 ============
const mindmapData = {
  content: "玄幻小说大纲",
  children: [
    {
      content: "第一卷：崛起之路",
      children: [
        { content: "第1章：废材少年" },
        { content: "第2章：神秘传承" },
        { content: "第3章：初露锋芒" }
      ]
    },
    {
      content: "第二卷：修炼之途",
      children: [
        { content: "第4章：突破瓶颈" },
        { content: "第5章：宗门大比" }
      ]
    }
  ]
}

console.log('示例 1 - 思维导图格式:')
console.log(mindmapToMarkdown(mindmapData))
console.log('\n' + '='.repeat(50) + '\n')

// 输出：
// # 玄幻小说大纲
// 
// ## 第一卷：崛起之路
// 
// ### 第1章：废材少年
// 
// ### 第2章：神秘传承
// 
// ### 第3章：初露锋芒
// 
// ## 第二卷：修炼之途
// 
// ### 第4章：突破瓶颈
// 
// ### 第5章：宗门大比


// ============ 示例 2：普通对象格式 ============
const objectData = {
  title: "都市重生小说大纲",
  background: "主角意外重生回到十年前，决心改变命运",
  mainCharacter: "林峰，30岁重生回18岁",
  plotPoints: [
    "重生觉醒，发现记忆完整",
    "利用先知优势投资比特币",
    "拯救初恋，改写悲剧",
    "建立商业帝国"
  ],
  theme: "珍惜当下，把握机会"
}

console.log('示例 2 - 对象格式:')
console.log(mindmapToMarkdown(objectData))
console.log('\n' + '='.repeat(50) + '\n')

// 输出：
// # 都市重生小说大纲
// 
// ## Background
// 
// 主角意外重生回到十年前，决心改变命运
// 
// ## Main Character
// 
// 林峰，30岁重生回18岁
// 
// ## Plot Points
// 
// 1. 重生觉醒，发现记忆完整
// 2. 利用先知优势投资比特币
// 3. 拯救初恋，改写悲剧
// 4. 建立商业帝国
// 
// ## Theme
// 
// 珍惜当下，把握机会


// ============ 示例 3：纯 Markdown 字符串 ============
const markdownString = `# 仙侠小说大纲

## 世界观设定

修仙世界分为九重天，每一重天都有不同的修炼境界。

## 主要角色

- **主角**：叶凡，资质平平但心性坚韧
- **师父**：云中子，隐世高人
- **反派**：魔尊血影，千年前的魔道巨擘

## 故事线索

1. 意外获得上古传承
2. 修炼神功，突破境界
3. 与魔道对抗
4. 最终飞升成仙
`

console.log('示例 3 - Markdown 字符串:')
console.log(mindmapToMarkdown(markdownString))
console.log('\n' + '='.repeat(50) + '\n')

// 输出：直接返回原始 Markdown 字符串


// ============ 示例 4：嵌套的复杂结构 ============
const complexData = {
  title: "三国穿越小说",
  outline: {
    content: "故事主线",
    children: [
      {
        content: "穿越到三国",
        children: [
          { content: "成为刘备军师" },
          { content: "改变赤壁之战" }
        ]
      },
      {
        content: "统一天下",
        children: [
          { content: "联合孙权" },
          { content: "击败曹操" }
        ]
      }
    ]
  }
}

console.log('示例 4 - 复杂嵌套:')
console.log(mindmapToMarkdown(complexData))

// 输出：
// # 三国穿越小说
// 
// ## Outline
// 
// # 故事主线
// 
// ## 穿越到三国
// 
// ### 成为刘备军师
// 
// ### 改变赤壁之战
// 
// ## 统一天下
// 
// ### 联合孙权
// 
// ### 击败曹操
