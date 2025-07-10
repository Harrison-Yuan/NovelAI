import React from 'react';

interface AnimatedTagProps {
  children: React.ReactNode;
  variant?: 'genre' | 'style';
  className?: string;
}

export const AnimatedTag: React.FC<AnimatedTagProps> = ({ 
  children, 
  variant = 'genre',
  className = ''
}) => {
  const baseClasses = `
    relative inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium
    transition-all duration-300 ease-in-out
    hover:scale-105 hover:shadow-md
    overflow-hidden
    border border-white/20
  `;

  const variantClasses = {
    genre: `
      bg-gradient-to-r from-indigo-500/90 to-purple-600/90
      text-white shadow-lg
      hover:from-indigo-600 hover:to-purple-700
    `,
    style: `
      bg-gradient-to-r from-emerald-500/90 to-teal-600/90
      text-white shadow-lg
      hover:from-emerald-600 hover:to-teal-700
    `
  };

  return (
    <span className={`${baseClasses} ${variantClasses[variant]} ${className}`}>
      {/* 扫光特效 */}
      <div className="absolute inset-0 -translate-x-full animate-[shimmer_2s_ease-in-out_infinite] bg-gradient-to-r from-transparent via-white/20 to-transparent" />
      
      {/* 标签内容 */}
      <span className="relative z-10 flex items-center gap-1.5">
        {children}
      </span>
    </span>
  );
};

export default AnimatedTag; 