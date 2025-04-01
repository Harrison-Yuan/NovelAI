import React from "react";

interface LogoProps {
  size?: "sm" | "md" | "lg" | "xl";
  mode?: "light" | "dark" | "color";
  className?: string;
}

export default function Logo({
  size = "md",
  mode = "color",
  className = "",
}: LogoProps) {
  // 根据尺寸设置类名
  const sizeClasses = {
    sm: "h-8 w-8",
    md: "h-10 w-10",
    lg: "h-12 w-12",
    xl: "h-16 w-16",
  };

  // 根据尺寸设置文字大小
  const textSizeClasses = {
    sm: "text-lg",
    md: "text-xl",
    lg: "text-2xl",
    xl: "text-3xl",
  };

  // 根据模式设置颜色
  const logoColors = {
    light: {
      primary: "text-white",
      secondary: "text-gray-200",
      gradient: "from-white to-gray-200",
    },
    dark: {
      primary: "text-gray-900",
      secondary: "text-gray-800",
      gradient: "from-gray-800 to-gray-900",
    },
    color: {
      primary: "text-indigo-500",
      secondary: "text-purple-500",
      gradient: "from-indigo-400 to-purple-500",
    },
  };

  const colors = logoColors[mode];

  return (
    <div className={`flex items-center ${className}`}>
      {/* Logo图标 */}
      <div className={`${sizeClasses[size]} mr-2 relative`}>
        <svg
          viewBox="0 0 64 64"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className={`${sizeClasses[size]}`}
        >
          {/* 书本外形 */}
          <path
            d="M10 12C10 10.8954 10.8954 10 12 10H48C49.1046 10 50 10.8954 50 12V52C50 53.1046 49.1046 54 48 54H12C10.8954 54 10 53.1046 10 52V12Z"
            className={`fill-current ${colors.primary}`}
          />

          {/* 书页 */}
          <path
            d="M14 14C14 13.4477 14.4477 13 15 13H45C45.5523 13 46 13.4477 46 14V50C46 50.5523 45.5523 51 45 51H15C14.4477 51 14 50.5523 14 50V14Z"
            className="fill-white"
          />

          {/* 书页线条 */}
          <path
            d="M18 20H42M18 26H42M18 32H36M18 38H30"
            stroke="#CBD5E0"
            strokeWidth="2"
            strokeLinecap="round"
          />

          {/* 魔法效果 */}
          <path
            d="M30 8L32 4L34 8L38 10L34 12L32 16L30 12L26 10L30 8Z"
            className={`fill-current ${colors.secondary}`}
          />
          <circle
            cx="44"
            cy="44"
            r="3"
            className={`fill-current ${colors.secondary}`}
          />
          <circle
            cx="49"
            cy="36"
            r="2"
            className={`fill-current ${colors.secondary}`}
          />
        </svg>
      </div>

      {/* 文字标志 */}
      <div className={`font-bold ${textSizeClasses[size]}`}>
        {/* <span
          className={`bg-gradient-to-r ${colors.gradient} bg-clip-text text-transparent`}
        >
          AINovel
        </span> */}
        <div className="text-2xl font-bold bg-gradient-to-r from-indigo-400 to-purple-300 bg-clip-text text-transparent">
          AINovel
        </div>
      </div>
    </div>
  );
}
