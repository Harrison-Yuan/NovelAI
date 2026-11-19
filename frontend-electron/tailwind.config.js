/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ['class'],
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      /* ⚠️ `<alpha-value>` 这一套不是装饰：它是 `bg-warning/10`、`border-brand/30`、
         `bg-card/85` 这类**带透明度的写法**唯一能生效的形式（Tailwind 要把透明度塞进颜色里）。
         所以对应的那格 CSS 变量存的是「R G B 三个数」而不是一个 hex —— 见 `index.css` 的注释。
         反过来，`line-1/2/3`、`surface-2/3` 本身**就是透明度**，不能走这个模板，
         只能整格引用（`bg-surface-2/60` 那种写法对它们无效，别指望它叠第二层透明度）。 */
      colors: {
        border: 'hsl(var(--border) / <alpha-value>)',
        input: 'hsl(var(--input) / <alpha-value>)',
        ring: 'hsl(var(--ring) / <alpha-value>)',
        background: 'hsl(var(--background) / <alpha-value>)',
        foreground: 'hsl(var(--foreground) / <alpha-value>)',
        primary: {
          DEFAULT: 'hsl(var(--primary) / <alpha-value>)',
          foreground: 'hsl(var(--primary-foreground) / <alpha-value>)',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary) / <alpha-value>)',
          foreground: 'hsl(var(--secondary-foreground) / <alpha-value>)',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive) / <alpha-value>)',
          foreground: 'hsl(var(--destructive-foreground) / <alpha-value>)',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted) / <alpha-value>)',
          foreground: 'hsl(var(--muted-foreground) / <alpha-value>)',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent) / <alpha-value>)',
          foreground: 'hsl(var(--accent-foreground) / <alpha-value>)',
        },
        popover: {
          DEFAULT: 'hsl(var(--popover) / <alpha-value>)',
          foreground: 'hsl(var(--popover-foreground) / <alpha-value>)',
        },
        card: {
          DEFAULT: 'hsl(var(--card) / <alpha-value>)',
          foreground: 'hsl(var(--card-foreground) / <alpha-value>)',
        },

        /* ==================== 全站设计 tokens（值一律来自 `src/index.css` 的那族纸） =========
           ⚠️ 这里**不写颜色字面量**：色值只在 `index.css` 的 `:root` / `.dark` 定一次，
           这个文件只做"名字 → 变量"的映射。写了 hex 的那一处就不跟随换档（本仓深色
           曾经半接线就是这么来的），也不许再出现 `bg-white` / `dark:bg-[#1c1c1e]` 那种绕过 token 的写法。
           品牌与语义色**不随底色走**（DESIGN_STANDARD §2.1 / §2.5），所以它们也是一格变量。 */
        // 纸色四级（全站唯一的底色家族：field < page < card < raised）
        paper: {
          field: 'rgb(var(--paper-field-rgb) / <alpha-value>)', // 大面积底：画布场地、整窗
          page: 'rgb(var(--paper-page-rgb) / <alpha-value>)', // 页面底
          card: 'rgb(var(--paper-card-rgb) / <alpha-value>)', // 卡 / 面板 / 抽屉 / 弹窗
          raised: 'rgb(var(--paper-raised-rgb) / <alpha-value>)', // 浮在卡上的那一层
        },
        // 品牌（靛蓝一族；暗档那一提亮在 `.dark` 里做，这里不跟随底色）
        brand: {
          DEFAULT: 'rgb(var(--brand-400-rgb) / <alpha-value>)',
          300: 'rgb(var(--brand-300-rgb) / <alpha-value>)',
          400: 'rgb(var(--brand-400-rgb) / <alpha-value>)',
          500: 'rgb(var(--brand-500-rgb) / <alpha-value>)',
          600: 'rgb(var(--brand-600-rgb) / <alpha-value>)',
          blue: 'rgb(var(--brand-blue-rgb) / <alpha-value>)',
        },
        // 品牌底上的字（暗档反过来是近黑：这一格**必须**跟着品牌一起换，白字会糊成一片）
        'on-brand': 'rgb(var(--on-brand-rgb) / <alpha-value>)',
        // 遮罩与遮罩上的字：`bg-overlay/60` 取代散落的 `bg-black/60`（纯黑压在暖纸上会发青）。
        // 这一档**不随深浅换**——遮罩的职责就是压暗，所以它两档都是深的，字两档都是近的白。
        overlay: 'rgb(var(--overlay-rgb) / <alpha-value>)',
        'on-overlay': 'rgb(var(--on-overlay-rgb) / <alpha-value>)',
        // 文字三级（DESIGN_STANDARD §2.2：同一族纸上的暖墨）
        ink: {
          primary: 'rgb(var(--paper-ink-rgb) / <alpha-value>)',
          secondary: 'rgb(var(--paper-ink-2-rgb) / <alpha-value>)',
          tertiary: 'rgb(var(--paper-ink-3-rgb) / <alpha-value>)',
        },
        // 表面层级：1 是不透明的页面底（可带透明度），2/3 本身就是叠层，只能整格引用
        surface: {
          1: 'rgb(var(--paper-page-rgb) / <alpha-value>)',
          2: 'var(--surface-2)',
          3: 'var(--surface-3)',
        },
        // 细线三级：它们**就是透明度**，所以同样不套 `<alpha-value>`
        line: {
          1: 'var(--line-1)',
          2: 'var(--line-2)',
          3: 'var(--line-3)',
        },
        // 语义色（DESIGN_STANDARD §2.5；**墨调档**——浅档压深到能承载白字，暗档在 `.dark` 里提亮）
        success: 'rgb(var(--success-rgb) / <alpha-value>)',
        warning: 'rgb(var(--warning-rgb) / <alpha-value>)',
        error: 'rgb(var(--error-rgb) / <alpha-value>)',
        info: 'rgb(var(--info-rgb) / <alpha-value>)',
        /* 分类色板八档：图表（关系图/泳道图/Markmap）与画布标签**共用这一族**（等明度等彩度，
           只靠色相分）。以前它们是各自一套荧光色，两张图放一起就不是同一个产品。 */
        chart: {
          0: 'rgb(var(--chart-0-rgb) / <alpha-value>)',
          1: 'rgb(var(--chart-1-rgb) / <alpha-value>)',
          2: 'rgb(var(--chart-2-rgb) / <alpha-value>)',
          3: 'rgb(var(--chart-3-rgb) / <alpha-value>)',
          4: 'rgb(var(--chart-4-rgb) / <alpha-value>)',
          5: 'rgb(var(--chart-5-rgb) / <alpha-value>)',
          6: 'rgb(var(--chart-6-rgb) / <alpha-value>)',
          7: 'rgb(var(--chart-7-rgb) / <alpha-value>)',
        },
        // 编辑器里的标注底色（查找命中 / AI 改稿的增删）：低彩度，字永远是墨色
        mark: {
          find: 'rgb(var(--mark-find-rgb) / <alpha-value>)',
          'find-current': 'rgb(var(--mark-find-current-rgb) / <alpha-value>)',
          add: 'rgb(var(--mark-add-rgb) / <alpha-value>)',
          del: 'rgb(var(--mark-del-rgb) / <alpha-value>)',
        },
        /* 第三方登录的品牌色：**外来识别色，不许跟着纸色走**（改了就认不出是哪个入口）。
           它们也是全站唯一"合法写死"的一族，产地在 `index.css`，组件里只准引这个名字。 */
        oauth: {
          wechat: 'rgb(var(--oauth-wechat-rgb) / <alpha-value>)',
          'wechat-hover': 'rgb(var(--oauth-wechat-hover-rgb) / <alpha-value>)',
          'google-blue': 'rgb(var(--oauth-google-blue-rgb) / <alpha-value>)',
          'google-green': 'rgb(var(--oauth-google-green-rgb) / <alpha-value>)',
          'google-yellow': 'rgb(var(--oauth-google-yellow-rgb) / <alpha-value>)',
          'google-red': 'rgb(var(--oauth-google-red-rgb) / <alpha-value>)',
        },
      },
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
        // Apple 圆角系统（官网统一，桌面紧凑版）
        apple: '1rem',
        appleLg: '1.25rem',
      },
      // 阴影三层与 `index.css` 的 `--shadow-1/2/3` 同一处（暖棕、暗档自动加深）
      boxShadow: {
        apple: 'var(--shadow-2)',
        appleLg: 'var(--shadow-3)',
        'apple-sm': 'var(--shadow-1)',
      },
      backgroundImage: {
        /* 品牌渐变：**双色，靛蓝 → 蓝**（原来是三段 `靛蓝→蓝→紫`）。
           三段那套的毛病不是颜色而是"花"：一个按钮底上跑过三种色相，眼睛先看见渐变、
           后看见按钮上的字，而它只是个"新建"按钮。收成两段并落在同一明度带上
           （500 → blue，白字 5.69 → 4.62，全程过 AA），它就退成一件家具。
           ⚠️ 起点必须是承载白字的那一档（brand-500），不是图形档（brand-400，白字只有 4.04）。 */
        'brand-gradient':
          'linear-gradient(135deg, rgb(var(--brand-500-rgb)) 0%, rgb(var(--brand-blue-rgb)) 100%)',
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

