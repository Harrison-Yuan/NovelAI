/**
 * 统一动画预设（Apple HIG 标准）
 * 全站 framer-motion 动画共享同一套缓动与时长，保证视觉一致性
 */

/** Apple 标准缓动曲线（easeOutExpo） */
export const EASE_APPLE = [0.22, 1, 0.36, 1] as const;

/** 动画时长（ms）- Apple 标准：快速丝滑 */
export const DURATION = {
  fast: 0.2,
  normal: 0.3,
  slow: 0.45,
  slower: 0.7,
};

/** 视图可见判定（滚动进入动画） */
export const VIEWPORT_ONCE = { once: true, margin: "-60px" } as const;

/** 单个元素渐显上移 */
export const fadeUp = {
  hidden: { opacity: 0, y: 16 },
  visible: (delay: number = 0) => ({
    opacity: 1,
    y: 0,
    transition: { duration: DURATION.normal, delay, ease: EASE_APPLE },
  }),
};

/** 单个元素渐显（无位移） */
export const fadeIn = {
  hidden: { opacity: 0 },
  visible: (delay: number = 0) => ({
    opacity: 1,
    transition: { duration: DURATION.fast, delay, ease: EASE_APPLE },
  }),
};

/** 单个元素缩放渐显 */
export const scaleIn = {
  hidden: { opacity: 0, scale: 0.95 },
  visible: (delay: number = 0) => ({
    opacity: 1,
    scale: 1,
    transition: { duration: DURATION.slow, delay, ease: EASE_APPLE },
  }),
};

/** 父容器 stagger（子元素通过 fadeUp/自定义 variants 逐次显现） */
export const staggerContainer = {
  hidden: {},
  visible: {
    transition: { staggerChildren: 0.08, delayChildren: 0.1 },
  },
};

/** 子元素（需配合 staggerContainer 使用） */
export const staggerItem = {
  hidden: { opacity: 0, y: 24 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: DURATION.normal, ease: EASE_APPLE },
  },
};
