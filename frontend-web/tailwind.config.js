/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: [
    './pages/**/*.{ts,tsx}',
    './components/**/*.{ts,tsx}',
    './app/**/*.{ts,tsx}',
    './src/**/*.{ts,tsx}',
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  prefix: "",
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: {
        "2xl": "1400px",
      },
    },
    extend: {
      colors: {
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        popover: {
          DEFAULT: "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },

        /* ==================== Apple 深色设计体系语义色 ==================== */
        // 品牌渐变主色（靛蓝→蓝→紫）
        brand: {
          300: "#a5b4fc", // indigo-300
          400: "#818cf8", // indigo-400（主品牌色）
          500: "#6366f1", // indigo-500
          600: "#4f46e5", // indigo-600
          "blue": "#60a5fa", // blue-400
          "purple": "#c084fc", // purple-400
        },
        // 文字层级（Apple HIG 柔和高级）
        ink: {
          primary: "#f5f5f7", // 柔和白（比纯白更舒适）
          secondary: "#86868b", // Apple 次级文字灰
          tertiary: "#6e6e73",
          inverse: "#000000",
        },
        // 表面层级（深色玻璃卡片）
        surface: {
          1: "rgba(255, 255, 255, 0.02)",
          2: "rgba(255, 255, 255, 0.05)",
          3: "rgba(255, 255, 255, 0.08)",
          overlay: "rgba(0, 0, 0, 0.6)",
        },
        // 边框层级（细腻细线）
        line: {
          1: "rgba(255, 255, 255, 0.05)",
          2: "rgba(255, 255, 255, 0.1)",
          3: "rgba(255, 255, 255, 0.16)",
        },
      },
      fontSize: {
        /* Apple 排版系统 */
        display: ["5.25rem", { lineHeight: "1.05", letterSpacing: "-0.02em" }],   // 84px
        hero: ["3.5rem", { lineHeight: "1.1", letterSpacing: "-0.02em" }],        // 56px
        section: ["3.75rem", { lineHeight: "1.1", letterSpacing: "-0.02em" }],   // 60px
        cardTitle: ["1.75rem", { lineHeight: "1.25", letterSpacing: "-0.01em" }],// 28px
        eyebrow: ["0.75rem", { lineHeight: "1", letterSpacing: "0.28em" }],      // 12px
      },
      borderRadius: {
        /* Apple 圆角系统 */
        apple: "1.75rem",       // 28px 卡片
        appleLg: "2rem",        // 32px 大容器
        appleXl: "2.5rem",      // 40px
      },
      boxShadow: {
        /* Apple 柔和多层阴影 */
        apple: "0 1px 2px rgba(0,0,0,0.3), 0 4px 12px rgba(0,0,0,0.25)",
        appleLg: "0 8px 24px rgba(0,0,0,0.4), 0 2px 8px rgba(0,0,0,0.3)",
        glow: "0 0 40px rgba(99,102,241,0.15)",
      },
      transitionTimingFunction: {
        /* Apple 标准缓动 */
        "apple-out": "cubic-bezier(0.22, 1, 0.36, 1)",
        "apple-in": "cubic-bezier(0.4, 0, 0.2, 1)",
      },
      keyframes: {
        "accordion-down": {
          from: { height: "0" },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: "0" },
        },
        "float": {
          "0%, 100%": {
            transform: "translateY(0)",
          },
          "50%": {
            transform: "translateY(-10px)",
          },
        },
        "pulse-slow": {
          "0%, 100%": {
            opacity: 1,
          },
          "50%": {
            opacity: 0.6,
          },
        },
        'fade-in': {
          '0%': { opacity: '0', transform: 'translateY(20px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'shimmer': {
          '0%': { transform: 'translateX(-100%) skewX(-12deg)' },
          '100%': { transform: 'translateX(200%) skewX(-12deg)' },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
        "float": "float 6s ease-in-out infinite",
        "pulse-slow": "pulse-slow 4s ease-in-out infinite",
        'fade-in': 'fade-in 0.5s ease-out',
        'shimmer': 'shimmer 2s ease-in-out infinite',
      },
      backgroundImage: {
        "gradient-radial": "radial-gradient(var(--tw-gradient-stops))",
        /* 品牌渐变（全站统一） */
        "brand-gradient": "linear-gradient(to right, #818cf8, #60a5fa, #c084fc)",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
}
