import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Tailwind 类名合并的唯一入口：后写覆盖先写，冲突的 `px-2` / `px-4` 只留后者。
 *
 * ⚠️ 这个文件**曾经不存在**：23 个模块 `import { cn } from "@/lib/utils"`，而 `src/lib/` 下
 * 只有 `motion.ts`。实测 `npx tsc -b` 退出码 1、23 条 `TS2307: Cannot find module '@/lib/utils'`
 * ⇒ `pnpm run build`（= `tsc -b && vite build`）**根本跑不出产物**，也就是官网当时构建不出来。
 * 而它没有红过任何判据：发布门禁跑的是 `frontend-electron` 的构建，不是这个站点
 * （见 scripts/release_gate.py 的官网那一步）。
 * ⇒ 记下来是因为形状值得认：**import 写了 23 次，也没有任何东西因此失败**——
 * 一条没人走的通路等于没有那条通路，而"没人走"包括"没人试着构建过"。
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
