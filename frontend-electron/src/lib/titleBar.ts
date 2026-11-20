/**
 * 自绘标题栏的跨平台几何 —— **唯一产地**。
 *
 * 主进程（`electron/main.js::titleBarOptions`）在两个平台给的是不同的窗口形状：
 * · macOS：`titleBarStyle: 'hiddenInset'` —— 红绿灯在**左上**，内容左边让出 70px；
 * · Windows/Linux：`titleBarStyle: 'hidden'` + `titleBarOverlay` —— 最小化/最大化/关闭由系统
 *   画在**右上**（高 40px，与这里的 `h-10` 对齐），内容右边让出按钮宽度；原生菜单栏因此
 *   没有位置了，标题栏上要放一个「菜单」按钮把应用菜单弹出来（语言切换就在里面）。
 *
 * 以前这个 70px 在 `TabBar.tsx` 和 `OutlineCanvasWindow.tsx` 各抄了一遍，靠一条测试对账；
 * 现在两边都从这里取，Windows 那一侧的 140px 也只有这一处。
 *
 * 浏览器里（纯 Vite dev，没有 preload）`platform` 是 undefined ⇒ 沿用 mac 布局，
 * 保持"页面预览"的旧观感。
 */

import type { CSSProperties } from 'react'

const platform = typeof window === 'undefined' ? undefined : window.electronAPI?.platform

/** 红绿灯在左上（mac）还是系统按钮在右上（Windows/Linux）。 */
export const isMacTitleBar = platform !== 'win32' && platform !== 'linux'

/**
 * 标题栏上要不要放「菜单」按钮：只有 Windows/Linux 需要
 * （mac 的菜单是屏幕顶端那条全局菜单栏，一直可见）。
 */
export const showAppMenuButton =
  !isMacTitleBar && typeof window !== 'undefined' && !!window.electronAPI?.popupMenu

/**
 * 标题条两端的让位。
 *
 * mac：**只加左边那 70px**（给红绿灯），右边不写 —— 组件原本的内边距保持不变，
 * 这是"不改变 mac 已有观感"的那条底线；
 * Windows/Linux：左边不需要让位，右边让出三个系统按钮（≈46px × 3）。
 */
export const titleBarInsets: CSSProperties = isMacTitleBar
  ? { paddingLeft: '70px' }
  : { paddingLeft: '8px', paddingRight: '140px' }
