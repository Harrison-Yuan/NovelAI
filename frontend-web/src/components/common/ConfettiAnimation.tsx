import React, { useRef, useEffect, useImperativeHandle, forwardRef } from 'react';

// 粒子接口定义
interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  color: string;
  size: number;
  shape: 'rect' | 'circle' | 'star' | 'heart';
  rotation: number;
  rotationSpeed: number;
  life: number;
  maxLife: number;
  gravity: number;
  drag: number;
  opacity: number;
}

// 组件属性接口
interface ConfettiAnimationProps {
  width?: number;
  height?: number;
  className?: string;
  particleCount?: number;
  colors?: string[];
  duration?: number;
  gravity?: number;
  spread?: number;
  startVelocity?: number;
  shapes?: Array<'rect' | 'circle' | 'star' | 'heart'>;
}

// 组件方法接口
export interface ConfettiAnimationRef {
  celebrate: (originX?: number, originY?: number) => void;
  stop: () => void;
}

const ConfettiAnimation = forwardRef<ConfettiAnimationRef, ConfettiAnimationProps>(({
  width = 800,
  height = 600,
  className = '',
  particleCount = 150,
  colors = ['#ff6b6b', '#4ecdc4', '#45b7d1', '#96ceb4', '#feca57', '#ff9ff3', '#54a0ff'],
  duration = 3000,
  gravity = 0.3,
  spread = 60,
  startVelocity = 15,
  shapes = ['rect', 'circle', 'star', 'heart']
}, ref) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>();
  const particlesRef = useRef<Particle[]>([]);
  const startTimeRef = useRef<number>(0);

  // 随机数生成工具
  const random = (min: number, max: number) => Math.random() * (max - min) + min;

  // 角度转弧度
  const toRadian = (angle: number) => (angle * Math.PI) / 180;

  // 创建粒子
  const createParticle = (originX: number, originY: number): Particle => {
    const angle = random(-spread, spread);
    const velocity = random(startVelocity * 0.5, startVelocity);
    const vx = Math.sin(toRadian(angle)) * velocity;
    const vy = -Math.cos(toRadian(angle)) * velocity;

    return {
      x: originX,
      y: originY,
      vx: vx + random(-2, 2),
      vy: vy + random(-2, 2),
      color: colors[Math.floor(Math.random() * colors.length)],
      size: random(3, 8),
      shape: shapes[Math.floor(Math.random() * shapes.length)],
      rotation: random(0, 360),
      rotationSpeed: random(-5, 5),
      life: duration,
      maxLife: duration,
      gravity: gravity + random(-0.1, 0.1),
      drag: random(0.95, 0.99),
      opacity: 1
    };
  };

  // 更新粒子状态
  const updateParticle = (particle: Particle, deltaTime: number) => {
    // 更新位置
    particle.x += particle.vx * deltaTime;
    particle.y += particle.vy * deltaTime;

    // 应用重力
    particle.vy += particle.gravity * deltaTime;

    // 应用阻力
    particle.vx *= particle.drag;
    particle.vy *= particle.drag;

    // 更新旋转
    particle.rotation += particle.rotationSpeed * deltaTime;

    // 更新生命周期
    particle.life -= deltaTime;

    // 计算透明度（淡出效果）
    const lifeRatio = particle.life / particle.maxLife;
    particle.opacity = Math.max(0, lifeRatio);

    return particle.life > 0;
  };

  // 绘制不同形状
  const drawShape = (ctx: CanvasRenderingContext2D, particle: Particle) => {
    ctx.save();
    ctx.translate(particle.x, particle.y);
    ctx.rotate(toRadian(particle.rotation));
    ctx.globalAlpha = particle.opacity;
    ctx.fillStyle = particle.color;

    const size = particle.size;

    switch (particle.shape) {
      case 'rect':
        ctx.fillRect(-size / 2, -size / 2, size, size);
        break;

      case 'circle':
        ctx.beginPath();
        ctx.arc(0, 0, size / 2, 0, Math.PI * 2);
        ctx.fill();
        break;

      case 'star':
        drawStar(ctx, 0, 0, size / 2, size / 4, 5);
        break;

      case 'heart':
        drawHeart(ctx, 0, 0, size / 2);
        break;
    }

    ctx.restore();
  };

  // 绘制星形
  const drawStar = (ctx: CanvasRenderingContext2D, cx: number, cy: number, outerRadius: number, innerRadius: number, points: number) => {
    ctx.beginPath();
    for (let i = 0; i < points * 2; i++) {
      const radius = i % 2 === 0 ? outerRadius : innerRadius;
      const angle = (i / (points * 2)) * Math.PI * 2 - Math.PI / 2;
      const x = cx + Math.cos(angle) * radius;
      const y = cy + Math.sin(angle) * radius;
      
      if (i === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.closePath();
    ctx.fill();
  };

  // 绘制爱心
  const drawHeart = (ctx: CanvasRenderingContext2D, cx: number, cy: number, size: number) => {
    ctx.beginPath();
    ctx.moveTo(cx, cy + size / 4);
    
    // 左侧弧线
    ctx.bezierCurveTo(
      cx - size / 2, cy - size / 4,
      cx - size, cy + size / 8,
      cx, cy + size
    );
    
    // 右侧弧线
    ctx.bezierCurveTo(
      cx + size, cy + size / 8,
      cx + size / 2, cy - size / 4,
      cx, cy + size / 4
    );
    
    ctx.closePath();
    ctx.fill();
  };

  // 动画循环
  const animate = (currentTime: number) => {
    if (!startTimeRef.current) {
      startTimeRef.current = currentTime;
    }

    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const deltaTime = 1; // 固定时间步长，简化计算

    // 清空画布
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // 更新和绘制粒子
    particlesRef.current = particlesRef.current.filter(particle => {
      const isAlive = updateParticle(particle, deltaTime);
      if (isAlive) {
        drawShape(ctx, particle);
      }
      return isAlive;
    });

    // 如果还有粒子，继续动画
    if (particlesRef.current.length > 0) {
      animationRef.current = requestAnimationFrame(animate);
    }
  };

  // 停止动画
  const stop = () => {
    if (animationRef.current) {
      cancelAnimationFrame(animationRef.current);
      animationRef.current = undefined;
    }
    particlesRef.current = [];
    startTimeRef.current = 0;

    // 清空画布
    const canvas = canvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
      }
    }
  };

  // 开始庆祝动画
  const celebrate = (originX: number = width / 2, originY: number = height / 2) => {
    // 停止当前动画
    stop();

    // 创建新的粒子
    particlesRef.current = [];
    for (let i = 0; i < particleCount; i++) {
      particlesRef.current.push(createParticle(originX, originY));
    }

    // 开始动画
    startTimeRef.current = 0;
    animationRef.current = requestAnimationFrame(animate);
  };

  // 暴露方法给父组件
  useImperativeHandle(ref, () => ({
    celebrate,
    stop
  }));

  // 组件卸载时清理
  useEffect(() => {
    return () => {
      stop();
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      width={width}
      height={height}
      className={`pointer-events-none ${className}`}
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        zIndex: 1000,
      }}
    />
  );
});

ConfettiAnimation.displayName = 'ConfettiAnimation';

export default ConfettiAnimation; 