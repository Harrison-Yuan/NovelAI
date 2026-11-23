import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * 站点顶部条的外壳 —— HeaderBar 与认证页共用同一份"位置口径"。
 *
 * 位置由三段决定：固定贴顶（`header`）、`container` 的左右内边距、64px 行高垂直居中。
 * 这一段在这里，行那一段是下面导出的 `SITE_TOP_BAR_ROW` —— 两处都从这里取，
 * 站内任何一页的产品标记才落在同一个像素上，切页时 logo 不会横跳或上下移。
 * 背景 / 毛玻璃 / 导航不在这里：那是各页自己的事。
 *
 * ⚠️ 认证页曾经用 `absolute left-6 top-6` 自己摆 logo，与 HeaderBar 的
 * `container + h-16` 在宽屏下差出几十像素（`container` 居中留白 + 行高居中），
 * 于是"登录页 ↔ 首页"时 logo 会跳一下。再要动这条的位置，改这里一处，
 * 不要在某个页面里另写 left / top。
 */
export const SITE_TOP_BAR_ROW = "flex h-16 items-center justify-between";

export default function SiteTopBar({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <header className={cn("fixed top-0 z-50 w-full", className)}>
      <div className="container mx-auto px-4">{children}</div>
    </header>
  );
}
