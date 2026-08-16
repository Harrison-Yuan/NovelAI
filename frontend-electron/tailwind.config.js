/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ['class'],
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary))',
          foreground: 'hsl(var(--secondary-foreground))',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        popover: {
          DEFAULT: 'hsl(var(--popover))',
          foreground: 'hsl(var(--popover-foreground))',
        },
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },

        /* ==================== 官网统一设计 tokens（Apple 风格，桌面浅色版） ==================== */
        // 品牌渐变主色（靛蓝→蓝→紫，与官网一致）
        brand: {
          DEFAULT: '#818cf8', // indigo-400（主品牌色，bg-brand/text-brand 等默认值）
          300: '#a5b4fc', // indigo-300
          400: '#818cf8', // indigo-400（主品牌色）
          500: '#6366f1', // indigo-500
          600: '#4f46e5', // indigo-600
          blue: '#60a5fa', // blue-400
          purple: '#c084fc', // purple-400
        },
        // 文字层级（对齐官网 Apple HIG；值来自 DESIGN_STANDARD.md，CSS 变量支持明暗双模式）
        ink: {
          primary: 'var(--ink-primary)',
          secondary: 'var(--ink-secondary)',
          tertiary: 'var(--ink-tertiary)',
        },
        // 表面层级（玻璃卡片；CSS 变量明暗双模式）
        surface: {
          1: 'var(--surface-1)',
          2: 'var(--surface-2)',
          3: 'var(--surface-3)',
        },
        // 边框层级（细腻细线；CSS 变量明暗双模式）
        line: {
          1: 'var(--line-1)',
          2: 'var(--line-2)',
          3: 'var(--line-3)',
        },
        // 语义色（DESIGN_STANDARD.md §2.5，明暗一致 Apple 语义）
        success: '#34c759',
        warning: '#ff9500',
        error: '#ff3b30',
        info: '#5ac8fa',
      },
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
        // Apple 圆角系统（官网统一，桌面紧凑版）
        apple: '1rem',
        appleLg: '1.25rem',
      },
      boxShadow: {
        // Apple 柔和多层阴影（浅色版）
        apple: '0 1px 2px rgba(0,0,0,0.04), 0 4px 12px rgba(0,0,0,0.06)',
        appleLg: '0 8px 24px rgba(0,0,0,0.08), 0 2px 8px rgba(0,0,0,0.06)',
      },
      backgroundImage: {
        // 品牌渐变（全站统一，与官网一致）
        'brand-gradient': 'linear-gradient(to right, #818cf8, #60a5fa, #c084fc)',
      },
      keyframes: {
        'accordion-down': {
          from: { height: '0' },
          to: { height: 'var(--radix-accordion-content-height)' },
        },
        'accordion-up': {
          from: { height: 'var(--radix-accordion-content-height)' },
          to: { height: '0' },
        },
        'fade-in': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        'accordion-down': 'accordion-down 0.2s ease-out',
        'accordion-up': 'accordion-up 0.2s ease-out',
        'fade-in': 'fade-in 0.25s ease-out',
      },
    },
  },
  plugins: [
    require('tailwindcss-animate'),
    require('@tailwindcss/typography'),
  ],
}

