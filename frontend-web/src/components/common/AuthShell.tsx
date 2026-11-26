import React from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { cn } from "@/lib/utils";
import Logo from "@/components/common/Logo";
import SiteTopBar, { SITE_TOP_BAR_ROW } from "@/components/common/SiteTopBar";
import { fadeUp } from "@/lib/motion";

/**
 * 认证页统一布局（Cursor 风格深色玻璃卡片）
 * 登录/注册/找回密码/重置密码/设备授权等页面共享同一套背景、光晕与卡片样式
 */
export default function AuthShell({
  title,
  subtitle,
  children,
  className,
}: {
  title: string;
  subtitle?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className="relative flex min-h-screen w-full flex-col items-center justify-center px-4 py-10 overflow-hidden">
      {/* 品牌光晕背景 */}
      <div className="pointer-events-none fixed inset-0">
        <div className="absolute top-[-10%] left-1/2 -translate-x-1/2 w-[700px] h-[700px] rounded-full bg-brand-600/[0.08] blur-[120px]" />
        <div className="absolute bottom-[-15%] right-[-5%] w-[500px] h-[500px] rounded-full bg-brand-purple/[0.05] blur-[120px]" />
        <div className="absolute top-[40%] left-[-10%] w-[500px] h-[500px] rounded-full bg-brand-blue/[0.05] blur-[120px]" />
      </div>

      {/* 左上角：产品标记 + 名称，点回首页。位置口径与 HeaderBar 同源（SiteTopBar + 64px 行高），
          站内从首页切到登录/注册时 logo 不横跳也不上下移 */}
      <SiteTopBar>
        <div className={SITE_TOP_BAR_ROW}>
          <Link
            to="/"
            aria-label="返回首页"
            className="mr-4 rounded-xl outline-none transition-opacity duration-200 hover:opacity-80 focus-visible:ring-2 focus-visible:ring-brand-400/40"
          >
            <Logo size="md" />
          </Link>
        </div>
      </SiteTopBar>

      <motion.div
        initial="hidden"
        animate="visible"
        className={cn(
          "relative w-full max-w-md rounded-appleLg border border-line-1 bg-surface-1 backdrop-blur-xl p-8 md:p-10",
          className
        )}
      >
        {/* 标题 */}
        <motion.div variants={fadeUp} custom={1} className="text-center mb-8">
          <h1 className="text-2xl md:text-3xl font-semibold tracking-tight text-ink-primary">
            {title}
          </h1>
          {subtitle && (
            <div className="mt-3 text-sm text-ink-secondary">{subtitle}</div>
          )}
        </motion.div>

        {/* 内容 */}
        <motion.div variants={fadeUp} custom={2}>
          {children}
        </motion.div>
      </motion.div>
    </div>
  );
}
