import logoMark from "@/assets/logo.png";

interface LogoProps {
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
}

/**
 * 官网的品牌标记：图标与产品图标同源（`scripts/make_icons.py` 产出的 logo.png），
 * 文字用产品名「神作」。
 *
 * 不再用内联 SVG 手绘：那样等于给同一枚标记开了第二个产地，产品图标换版后
 * 官网会继续挂着旧图形，而构建与类型检查都不会报错。
 * 图标自带圆角、渐变与透明留白，这里不再额外裁形或加底。
 */
export default function Logo({ size = "md", className = "" }: LogoProps) {
  const markSizeClasses = {
    sm: "h-8 w-8",
    md: "h-10 w-10",
    lg: "h-12 w-12",
    xl: "h-16 w-16",
  };

  const textSizeClasses = {
    sm: "text-lg",
    md: "text-xl",
    lg: "text-2xl",
    xl: "text-3xl",
  };

  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <img
        src={logoMark}
        alt="神作"
        className={markSizeClasses[size]}
        draggable={false}
      />
      <span
        className={`font-bold ${textSizeClasses[size]} bg-gradient-to-r from-indigo-400 to-purple-300 bg-clip-text text-transparent`}
      >
        神作
      </span>
    </div>
  );
}
