/**
 * 全局快捷键统一清单
 *
 * 单一数据源：注册（useShortcut）与参考浮层（KeyboardShortcutsDialog）共用。
 * 新增快捷键：在此登记 + 在对应组件用 useShortcut 注册，参考面板自动展示。
 */

export interface ShortcutDef {
  id: string
  label: string
  /** 程序匹配 combo：cmd / ctrl / mod + shift / alt + 键名，支持数组（多组合） */
  combo: string | string[]
  /** 展示用按键序列，如 ['⌘', '⇧', 'P'] 或复合键 '⌘/' */
  keys: string[]
  group: '编辑' | '导航' | '通用'
  /** 输入框/编辑器内不触发 */
  skipWhenTyping?: boolean
}

export const SHORTCUTS: ShortcutDef[] = [
  { id: 'editor.find', label: '查找', combo: 'cmd+f', keys: ['⌘', 'F'], group: '编辑' },
  { id: 'editor.replace', label: '替换', combo: 'cmd+h', keys: ['⌘', 'H'], group: '编辑' },
  { id: 'editor.save', label: '保存当前章节（含版本备份）', combo: 'cmd+s', keys: ['⌘', 'S'], group: '编辑' },
  { id: 'editor.repair-paragraphs', label: '段落格式修复', combo: 'cmd+shift+p', keys: ['⌘', '⇧', 'P'], group: '编辑' },
  { id: 'editor.proposal-prev', label: '上一处 AI 改动', combo: 'cmd+shift+[', keys: ['⌘', '⇧', '['], group: '编辑' },
  { id: 'editor.proposal-next', label: '下一处 AI 改动', combo: 'cmd+shift+]', keys: ['⌘', '⇧', ']'], group: '编辑' },
  { id: 'app.command-palette', label: '命令面板', combo: 'cmd+k', keys: ['⌘', 'K'], group: '导航' },
  {
    id: 'app.shortcuts',
    label: '快捷键参考',
    combo: ['?', 'cmd+/'],
    keys: ['?', '⌘/'],
    group: '通用',
    skipWhenTyping: true,
  },
  { id: 'app.close', label: '关闭浮层 / 对话框', combo: 'esc', keys: ['Esc'], group: '通用' },
]

/** 分组顺序（展示用） */
export const SHORTCUT_GROUPS: Array<ShortcutDef['group']> = ['编辑', '导航', '通用']
