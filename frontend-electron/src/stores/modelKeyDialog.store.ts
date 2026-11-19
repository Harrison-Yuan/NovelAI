/**
 * "配置模型 key" 弹窗的开关（L0-2 b2）。
 *
 * 为什么是 zustand store + 一个函数式入口，而不是另外两种现成的写法：
 *
 * 1. **不穿参。** 入口有两处，而且相距很远：标题栏的 `UserMenu`（走 App → TabBar → UserMenu），
 *    与 AI 面板那句"还没有配置模型 key"旁边的按钮（走 App → 驻留面板 → ChatPanel）。
 *    穿参要给中间每一层加一对 `onOpenModelKey`，而"哪一层忘了传"不会报错，只是那颗按钮没了。
 * 2. **不用 `confirmDialog()` 那套命令式宿主。** 那一格的形状是"问一句话、拿一个值、立刻 resolve"，
 *    宿主里没有任何业务状态。这个弹窗不是：它自己读配置、发保存请求、按 provider 记验真结果，
 *    是一个有状态的组件——`QuickNameDialog` / `CreateWorkDialog` 这些都是"组件 + open/onOpenChange"
 *    的形状，跟着它们走，而不是把它塞进 feedback.tsx 那种一次性队列里。
 * 3. **它必须挂在 App 上，不能挂在 UserMenu 里。** 未登录时 `UserMenu` 画的是那颗"登录"按钮、
 *    整块菜单（含设置项）都不存在。挂在它内部，就等于"没登录的作者没有配 key 的地方"——
 *    而桌面后端在开发/桌面形态下并不拦他（本机单用户）。
 *
 * 于是调用方只需要 `openModelKeyDialog()`（与 `toast.error(...)` 同形：不 hook、不知道谁在渲染它），
 * 渲染方只需要在 App 里挂一次 `<ModelKeyDialog />`。
 *
 * 这里**不存任何配置内容**：那份文件与它的答案各有产地（后端 `model_config.py` 与
 * `GET /api/model-config`），缓存进 store 就是第三个产地。
 */
import { create } from 'zustand'

interface ModelKeyDialogState {
  open: boolean
  show: () => void
  hide: () => void
}

export const useModelKeyDialogStore = create<ModelKeyDialogState>((set) => ({
  open: false,
  show: () => set({ open: true }),
  hide: () => set({ open: false }),
}))

/** 命令式入口：任何组件都能唤起，不需要拿到 ref、也不需要 hook */
export function openModelKeyDialog(): void {
  useModelKeyDialogStore.getState().show()
}
