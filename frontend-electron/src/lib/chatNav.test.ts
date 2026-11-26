/**
 * `chatNav.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的是"导航会骗人"的那几种形状：漏一句、把作废轮当正常、把空消息列成一项、
 * 跳过去之后高亮落在前一项。这一族错了都不会报错，只会在作者回头找话时让他多滚几屏。
 */
import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  activeNavIndex,
  buildChatNavItems,
  chatNavPreview,
  CHAT_NAV_PREVIEW_MAX,
} from './chatNav.ts'

// ==================== 预览那一行 ====================

test('换行与连续空白折成一行：列表是一行一行的，留着换行会把一条撑成好几行', () => {
  assert.equal(chatNavPreview('帮我改一下\n\n第 20 章那段对话'), '帮我改一下 第 20 章那段对话')
  assert.equal(chatNavPreview('  前后都有空白  '), '前后都有空白')
})

test('超长的那句截断并带省略号（导航是索引，不是正文）', () => {
  const long = '一'.repeat(CHAT_NAV_PREVIEW_MAX + 10)
  const shown = chatNavPreview(long)
  assert.equal(Array.from(shown).length, CHAT_NAV_PREVIEW_MAX + 1, '多出来的是那枚省略号')
  assert.ok(shown.endsWith('…'))
  assert.ok(!chatNavPreview('短句').includes('…'), '没超长的句子不许被截')
})

test('按字素截断：emoji 不许被劈成半格方块', () => {
  // 每个 👩‍🚀 是"女 + ZWJ + 火箭"三个码点、一个可见字形。
  // 按码点切会把第二个字素切成 `👩‍`，屏幕上留下半格方块。
  const shown = chatNavPreview('👩‍🚀👩‍🚀👩‍🚀', 2)
  assert.equal(shown, '👩‍🚀👩‍🚀…')
})

test('只有空白的消息不占一格', () => {
  assert.equal(chatNavPreview('   \n\t '), '')
})

// ==================== 摊平 ====================

const turn = (n: number, text: string, voided = false) => ({ turn: n, user_text: text, voided })

test('按屏幕顺序摊平：先是各轮，后是没人接住的那几句', () => {
  const items = buildChatNavItems(
    [turn(1, '先改第一章'), turn(2, '再改第二章')],
    [{ seq: 42, text: '这句当时没人接住' }],
  )

  assert.deepEqual(items.map((i) => i.key), ['turn:1', 'turn:2', 'unclaimed:42'])
  assert.deepEqual(items.map((i) => i.kind), ['turn', 'turn', 'unclaimed'])
  assert.deepEqual(items.map((i) => i.preview), ['先改第一章', '再改第二章', '这句当时没人接住'])
})

test('没人接住的那几句必须在列表里：它们屏幕上占着一格，导航里找不到就是丢了', () => {
  const items = buildChatNavItems([], [{ seq: 7, text: '在吗' }])
  assert.equal(items.length, 1)
  assert.equal(items[0].key, 'unclaimed:7')
  assert.equal(items[0].voided, false, '它没有被撤回这回事，别借用那一档颜色')
})

test('作废轮带着标记进来：记录还在，但模型不再记得它', () => {
  const items = buildChatNavItems([turn(3, '那一段删掉', true)])
  assert.equal(items[0].voided, true, '不标出来，作者照它去问会得到"查无此轮"')
})

test('空输入不占一格（那种消息点过去是一片空）', () => {
  const items = buildChatNavItems(
    [turn(1, '   '), turn(2, '有内容')],
    [{ seq: 9, text: '\n' }],
  )
  assert.deepEqual(items.map((i) => i.key), ['turn:2'])
})

test('key 用轮号与 seq，不用下标：下标在补丁插入之后会整体漂', () => {
  const items = buildChatNavItems([turn(11, 'a'), turn(12, 'b')])
  assert.deepEqual(items.map((i) => i.key), ['turn:11', 'turn:12'])
})

test('每一格都留着原文：列表那一行已经被截过，悬停再给同一份就看不到全句', () => {
  const long = `帮我看看这段\n\n${'一'.repeat(80)}`
  const items = buildChatNavItems([turn(1, long)])
  assert.equal(items[0].full, long, '原文一字不改（换行也留着，悬停里读得完整）')
  assert.notEqual(items[0].preview, items[0].full, '显示的那行确实是被折过、截过的')
})

// ==================== 现在滚到第几项 ====================

test('取"上沿已越过视口顶部"的最后一个', () => {
  const offsets = [0, 400, 900, 1500]
  assert.equal(activeNavIndex([], 0), -1, '没有项就没有高亮')
  assert.equal(activeNavIndex(offsets, 0), 0)
  // 第二项在 400，默认留了 24px 余量：滚到 370 还没进那块余量，高亮仍在第一项
  assert.equal(activeNavIndex(offsets, 370), 0, '还没到第二项')
  assert.equal(activeNavIndex(offsets, 400), 1)
  assert.equal(activeNavIndex(offsets, 1500), 3)
})

test('lead 是顶部内边距的余量：刚跳过去的那一项不许被判成"还没到"', () => {
  const offsets = [0, 400]
  // 跳到第二项时滚动位置是 400 - 8（留了 8px 呼吸），没有余量就会高亮成第一项
  assert.equal(activeNavIndex(offsets, 392), 1)
  assert.equal(activeNavIndex(offsets, 392, 0), 0, '把余量调成 0 就复现那个错')
})

test('滚在最顶上而第一项有上边距时，高亮落在第一项而不是空着', () => {
  // 一支空高亮看着像坏了 —— 作者会以为导航没跟上来
  assert.equal(activeNavIndex([30, 400], 0), 0)
})

test('量不到的那一格跳过，不把后面的整串废掉', () => {
  // 某一轮还没被渲染出来 / 已被卸载时给的是 NaN
  assert.equal(activeNavIndex([0, Number.NaN, 800], 900), 2)
})
