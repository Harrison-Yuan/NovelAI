/**
 * 原生窗口文案（标题栏 / 应用菜单）的唯一产地。
 *
 * 只管 Electron 自己画的那一层：窗口标题、菜单栏。应用内界面没有 i18n 体系，
 * 这里能切不代表界面能切 —— 别把这份字典当成 UI 多语言的开始。
 */

const fs = require('fs')
const path = require('path')
const { app } = require('electron')

const DICTS = {
  zh: {
    appName: '神作',
    menu: {
      file: '文件',
      edit: '编辑',
      view: '视图',
      window: '窗口',
      help: '帮助',
      language: '语言',
      quit: '退出',
      undo: '撤销',
      redo: '重做',
      cut: '剪切',
      copy: '复制',
      paste: '粘贴',
      selectAll: '全选',
      reload: '重新加载',
      devTools: '开发者工具',
      resetZoom: '实际大小',
      zoomIn: '放大',
      zoomOut: '缩小',
      fullscreen: '切换全屏',
      minimize: '最小化',
      close: '关闭',
      about: '关于',
      chinese: '中文',
      english: 'English',
    },
  },
  en: {
    appName: 'NovelAI',
    menu: {
      file: 'File',
      edit: 'Edit',
      view: 'View',
      window: 'Window',
      help: 'Help',
      language: 'Language',
      quit: 'Quit',
      undo: 'Undo',
      redo: 'Redo',
      cut: 'Cut',
      copy: 'Copy',
      paste: 'Paste',
      selectAll: 'Select All',
      reload: 'Reload',
      devTools: 'Developer Tools',
      resetZoom: 'Actual Size',
      zoomIn: 'Zoom In',
      zoomOut: 'Zoom Out',
      fullscreen: 'Toggle Full Screen',
      minimize: 'Minimize',
      close: 'Close',
      about: 'About',
      chinese: '中文',
      english: 'English',
    },
  },
}

const DEFAULT_LOCALE = 'zh'
const SUPPORTED = Object.keys(DICTS)

let current = DEFAULT_LOCALE

function storeFile() {
  // 放在 Electron 的 userData 里：与登录态/窗口状态同一棵树，不碰作品目录
  return path.join(app.getPath('userData'), 'ui-locale.json')
}

/** 读上次的选择；读不到/坏文件一律回中文默认值 */
function load() {
  try {
    const raw = JSON.parse(fs.readFileSync(storeFile(), 'utf-8'))
    current = SUPPORTED.includes(raw && raw.locale) ? raw.locale : DEFAULT_LOCALE
  } catch (error) {
    current = DEFAULT_LOCALE
  }
  return current
}

function get() {
  return current
}

function dict() {
  return DICTS[current]
}

/** 记住选择；写不进去不影响本次会话（沙箱里 userData 可能只读） */
function set(next) {
  if (!SUPPORTED.includes(next)) return
  current = next
  try {
    fs.mkdirSync(path.dirname(storeFile()), { recursive: true })
    fs.writeFileSync(storeFile(), JSON.stringify({ locale: next }), 'utf-8')
  } catch (error) {
    console.warn(`原生窗口语言未落盘（不影响本次会话）: ${error.message}`)
  }
}

module.exports = { load, get, set, dict, DICTS, SUPPORTED, DEFAULT_LOCALE }
