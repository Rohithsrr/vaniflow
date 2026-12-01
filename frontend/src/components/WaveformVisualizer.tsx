import { useEffect, useRef } from 'react';

interface Props {
  isActive: boolean;
  color?: string;
}

export function WaveformVisualizer({ isActive, color = '#f97316' }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animRef = useRef<number>(0);
  const barsRef = useRef<number[]>(Array(32).fill(0.1));

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const draw = () => {
      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);

      if (isActive) {
        barsRef.current = barsRef.current.map(v => {
          const target = 0.1 + Math.random() * 0.9;
          return v + (target - v) * 0.3;
        });
      } else {
        barsRef.current = barsRef.current.map(v => v + (0.1 - v) * 0.1);
      }

      const barW = width / barsRef.current.length;
      barsRef.current.forEach((val, i) => {
        const h = val * height;
        const x = i * barW;
        const y = (height - h) / 2;
        ctx.fillStyle = color;
        ctx.globalAlpha = isActive ? 0.85 : 0.3;
        ctx.beginPath();
        ctx.roundRect(x + 1, y, barW - 2, h, 2);
        ctx.fill();
      });

      animRef.current = requestAnimationFrame(draw);
    };

    draw();
    return () => cancelAnimationFrame(animRef.current);
  }, [isActive, color]);

  return <canvas ref={canvasRef} width={300} height={80} className="w-full h-20 rounded-lg" />;
}
