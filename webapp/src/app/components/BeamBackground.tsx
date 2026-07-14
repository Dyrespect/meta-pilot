import { useEffect, useRef } from "react";

export type BeamState = "idle" | "running" | "completed";

interface BeamBackgroundProps {
  state?: BeamState;
  reducedInCenter?: boolean;
  themeMode?: "light" | "dark";
}

/**
 * BeamBackground — 高密度蓝色极光光束背景（性能优化版）
 *
 * 性能策略：
 *  1. 彻底移除 shadowBlur（每帧 120 次高斯模糊是卡顿的元凶）
 *     → 多层宽度递减叠加本身已模拟辉光，视觉几乎无差
 *  2. Canvas 固定 DPR=1（背景本来就是模糊光效，高分辨率没意义）
 *  3. 曲线段数 80→48（quadraticBezier 插值下肉眼无区别）
 *  4. 帧率限制 30fps（背景动画不需要 60fps）
 *  5. 预分配坐标数组，避免每帧 GC
 */
export function BeamBackground({ state = "idle", reducedInCenter = true, themeMode = "dark" }: BeamBackgroundProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animRef = useRef<number>(0);

  const targetRef = useRef({ speed: 0.6, brightness: 0.6, pulseAmp: 0 });
  const currentRef = useRef({ speed: 0.6, brightness: 0.6, pulseAmp: 0 });

  useEffect(() => {
    switch (state) {
      case "running":
        targetRef.current = { speed: 3.2, brightness: 2.0, pulseAmp: 0.18 };
        break;
      case "completed":
        targetRef.current = { speed: 1.0, brightness: 1.15, pulseAmp: 0 };
        break;
      default:
        targetRef.current = { speed: 0.6, brightness: 0.6, pulseAmp: 0 };
    }
  }, [state]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;

    let w = 0;
    let h = 0;

    const resize = () => {
      // ★ 固定 DPR=1 —— 背景光效不需要 Retina 分辨率
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w;
      canvas.height = h;
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    // ---- Beam 定义 ----
    interface Beam {
      yBase: number;
      amp: number;
      freq: number;
      phase: number;
      speed: number;
      width: number;
      opacity: number;
      hueOff: number;
      lightness: number;
    }

    const beams: Beam[] = [
      // Layer 1 — 超宽背景慢束 (6)
      { yBase: 0.15, amp: 0.14, freq: 0.50, phase: 0.0, speed: 0.10, width: 280, opacity: 0.05, hueOff: -10, lightness: 44 },
      { yBase: 0.28, amp: 0.16, freq: 0.55, phase: 1.4, speed: 0.08, width: 300, opacity: 0.04, hueOff: 4, lightness: 42 },
      { yBase: 0.42, amp: 0.18, freq: 0.45, phase: 2.9, speed: 0.09, width: 260, opacity: 0.05, hueOff: 8, lightness: 46 },
      { yBase: 0.58, amp: 0.15, freq: 0.60, phase: 4.1, speed: 0.11, width: 240, opacity: 0.05, hueOff: -6, lightness: 48 },
      { yBase: 0.72, amp: 0.12, freq: 0.50, phase: 5.3, speed: 0.10, width: 220, opacity: 0.04, hueOff: 10, lightness: 43 },
      { yBase: 0.85, amp: 0.10, freq: 0.55, phase: 6.2, speed: 0.08, width: 200, opacity: 0.04, hueOff: -4, lightness: 40 },

      // Layer 2 — 中等宽度中束 (9)
      { yBase: 0.18, amp: 0.10, freq: 1.0, phase: 0.3, speed: 0.18, width: 110, opacity: 0.09, hueOff: -3, lightness: 56 },
      { yBase: 0.27, amp: 0.11, freq: 1.2, phase: 1.0, speed: 0.20, width: 95, opacity: 0.10, hueOff: 5, lightness: 58 },
      { yBase: 0.35, amp: 0.13, freq: 0.9, phase: 2.2, speed: 0.17, width: 120, opacity: 0.08, hueOff: 12, lightness: 55 },
      { yBase: 0.44, amp: 0.10, freq: 1.3, phase: 3.4, speed: 0.22, width: 88, opacity: 0.11, hueOff: -7, lightness: 60 },
      { yBase: 0.52, amp: 0.12, freq: 1.1, phase: 0.8, speed: 0.19, width: 100, opacity: 0.10, hueOff: 9, lightness: 57 },
      { yBase: 0.60, amp: 0.09, freq: 1.4, phase: 4.6, speed: 0.23, width: 82, opacity: 0.11, hueOff: -2, lightness: 61 },
      { yBase: 0.68, amp: 0.14, freq: 1.0, phase: 5.1, speed: 0.18, width: 105, opacity: 0.09, hueOff: 7, lightness: 56 },
      { yBase: 0.76, amp: 0.08, freq: 1.3, phase: 2.7, speed: 0.21, width: 90, opacity: 0.10, hueOff: -5, lightness: 59 },
      { yBase: 0.84, amp: 0.11, freq: 1.1, phase: 6.0, speed: 0.19, width: 98, opacity: 0.08, hueOff: 3, lightness: 54 },

      // Layer 3 — 窄前景明亮束 (9)
      { yBase: 0.20, amp: 0.06, freq: 1.7, phase: 0.2, speed: 0.26, width: 48, opacity: 0.14, hueOff: 2, lightness: 66 },
      { yBase: 0.30, amp: 0.07, freq: 1.9, phase: 1.3, speed: 0.28, width: 42, opacity: 0.16, hueOff: 8, lightness: 69 },
      { yBase: 0.38, amp: 0.05, freq: 2.1, phase: 2.5, speed: 0.30, width: 38, opacity: 0.17, hueOff: -4, lightness: 71 },
      { yBase: 0.46, amp: 0.08, freq: 1.6, phase: 3.6, speed: 0.25, width: 52, opacity: 0.13, hueOff: 6, lightness: 67 },
      { yBase: 0.53, amp: 0.06, freq: 2.0, phase: 4.8, speed: 0.29, width: 40, opacity: 0.16, hueOff: -3, lightness: 70 },
      { yBase: 0.61, amp: 0.07, freq: 1.8, phase: 0.6, speed: 0.27, width: 45, opacity: 0.15, hueOff: 10, lightness: 68 },
      { yBase: 0.70, amp: 0.05, freq: 2.2, phase: 5.5, speed: 0.31, width: 36, opacity: 0.17, hueOff: -6, lightness: 72 },
      { yBase: 0.78, amp: 0.06, freq: 1.7, phase: 3.0, speed: 0.26, width: 44, opacity: 0.14, hueOff: 4, lightness: 66 },
      { yBase: 0.86, amp: 0.04, freq: 2.0, phase: 1.8, speed: 0.28, width: 34, opacity: 0.13, hueOff: 7, lightness: 64 },

      // Layer 4 — 超细高亮强调线 (6)
      { yBase: 0.32, amp: 0.04, freq: 2.4, phase: 0.9, speed: 0.34, width: 14, opacity: 0.24, hueOff: 0, lightness: 80 },
      { yBase: 0.42, amp: 0.03, freq: 2.7, phase: 2.1, speed: 0.37, width: 10, opacity: 0.28, hueOff: 6, lightness: 84 },
      { yBase: 0.50, amp: 0.05, freq: 2.3, phase: 3.3, speed: 0.33, width: 16, opacity: 0.22, hueOff: -4, lightness: 78 },
      { yBase: 0.58, amp: 0.03, freq: 2.8, phase: 4.5, speed: 0.38, width: 8, opacity: 0.30, hueOff: 8, lightness: 86 },
      { yBase: 0.66, amp: 0.04, freq: 2.5, phase: 5.7, speed: 0.35, width: 12, opacity: 0.25, hueOff: -2, lightness: 81 },
      { yBase: 0.74, amp: 0.03, freq: 2.6, phase: 1.5, speed: 0.36, width: 10, opacity: 0.26, hueOff: 5, lightness: 83 },
    ];

    const baseHue = 210;
    const cpuThreads = Math.max(1, Number(window.navigator.hardwareConcurrency || 0));
    const deviceMemory = Number((window.navigator as Navigator & { deviceMemory?: number }).deviceMemory || 0);
    const lowPowerMode = reducedInCenter || cpuThreads <= 6 || (deviceMemory > 0 && deviceMemory <= 4);

    // 低负载档：更少线条、更少采样点、更低帧率
    const activeBeams = lowPowerMode ? beams.filter((_, idx) => idx % 2 === 0) : beams;
    const STEPS = lowPowerMode ? 28 : 40;
    const FRAME_MS = lowPowerMode ? 50 : 33; // ~20fps / ~30fps

    // ★ 预分配坐标避免 GC
    const ptX = new Float32Array(STEPS + 1);
    const ptY = new Float32Array(STEPS + 1);

    // 辉光层定义（无 shadowBlur，纯宽度叠加模拟发光）
    const glowLayers = lowPowerMode
      ? [
        { widthMul: 0.55, opMul: 0.36 },
        { widthMul: 0.16, opMul: 0.86 },
      ]
      : [
      { widthMul: 1.0, opMul: 0.20 },
      { widthMul: 0.50, opMul: 0.40 },
      { widthMul: 0.22, opMul: 0.70 },
      { widthMul: 0.06, opMul: 1.00 },
    ];

    let time = 0;
    let lastFrame = 0;
    const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

    const draw = (now: number) => {
      animRef.current = requestAnimationFrame(draw);

      // ★ 帧率节流
      if (now - lastFrame < FRAME_MS) return;
      lastFrame = now;
      if (document.hidden) return;

      // 平滑过渡
      const lf = 0.025;
      const cur = currentRef.current;
      const tgt = targetRef.current;
      cur.speed = lerp(cur.speed, tgt.speed, lf);
      cur.brightness = lerp(cur.brightness, tgt.brightness, lf);
      cur.pulseAmp = lerp(cur.pulseAmp, tgt.pulseAmp, lf);

      const speedMul = cur.speed;
      const brightMul = cur.brightness;
      const pulse = 1 + cur.pulseAmp * Math.sin(time * 3.5);

      time += 0.008 * speedMul;
      ctx.clearRect(0, 0, w, h);

      // ★ 关闭 shadowBlur（性能提升最大的一步）
      ctx.shadowBlur = 0;
      ctx.shadowColor = "transparent";
      ctx.lineCap = "round";
      ctx.lineJoin = "round";

      for (const beam of activeBeams) {
        // 计算曲线坐标（写入预分配数组）
        const ampH = beam.amp * h;
        const yOff = beam.yBase * h;
        const spd = beam.speed;
        const ph = beam.phase;
        const fr = beam.freq;

        for (let i = 0; i <= STEPS; i++) {
          const t = i / STEPS;
          ptX[i] = t * w;
          ptY[i] =
            yOff +
            Math.sin(t * 6.2832 * fr + time * spd * 10 + ph) * ampH +
            Math.sin(t * 9.4248 * fr * 0.7 + time * spd * 6.5 + ph * 1.3) * ampH * 0.4 +
            Math.sin(t * 15.708 * fr * 0.3 + time * spd * 4.2 + ph * 0.7) * ampH * 0.15;
        }

        const hue = baseHue + beam.hueOff;
        const eb = brightMul * pulse;

        for (const layer of glowLayers) {
          ctx.beginPath();
          ctx.moveTo(ptX[0], ptY[0]);
          for (let i = 1; i < STEPS; i++) {
            const xc = (ptX[i] + ptX[i + 1]) * 0.5;
            const yc = (ptY[i] + ptY[i + 1]) * 0.5;
            ctx.quadraticCurveTo(ptX[i], ptY[i], xc, yc);
          }
          ctx.lineTo(ptX[STEPS], ptY[STEPS]);

          const alpha = Math.min(beam.opacity * layer.opMul * eb * (themeMode === "light" ? 1.5 : 1), 1);
          const lit = themeMode === "light"
            ? Math.max(beam.lightness - 35, 20)
            : Math.min(beam.lightness + (eb - 1) * 10, 94);
          ctx.strokeStyle = `hsla(${hue},92%,${lit}%,${alpha})`;
          ctx.lineWidth = beam.width * layer.widthMul;
          ctx.stroke();
        }
      }

      // 中心光晕
      const radGrad = ctx.createRadialGradient(
        w * 0.5, h * 0.45, 0,
        w * 0.5, h * 0.45, Math.max(w, h) * 0.7
      );
      const caBase = lowPowerMode ? 0.022 : 0.035;
      const ca = caBase * brightMul * pulse * (themeMode === "light" ? 1.5 : 1);
      if (themeMode === "light") {
        radGrad.addColorStop(0, `rgba(0,180,255,${Math.min(ca, 0.15)})`);
        radGrad.addColorStop(0.35, `rgba(0,120,240,${Math.min(ca * 0.5, 0.08)})`);
        radGrad.addColorStop(1, "rgba(255,255,255,0)");
      } else {
        radGrad.addColorStop(0, `rgba(0,213,255,${Math.min(ca, 0.14)})`);
        radGrad.addColorStop(0.35, `rgba(0,120,240,${Math.min(ca * 0.5, 0.07)})`);
        radGrad.addColorStop(1, "rgba(0,0,0,0)");
      }
      ctx.fillStyle = radGrad;
      ctx.fillRect(0, 0, w, h);
    };

    animRef.current = requestAnimationFrame(draw);

    const onVisibility = () => {
      if (document.hidden) {
        if (animRef.current) {
          cancelAnimationFrame(animRef.current);
          animRef.current = 0;
        }
        return;
      }
      if (!animRef.current) {
        lastFrame = performance.now();
        animRef.current = requestAnimationFrame(draw);
      }
    };
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      cancelAnimationFrame(animRef.current);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("resize", resize);
    };
  }, [themeMode, reducedInCenter]);

  const centerMask =
    themeMode === "light"
      ? "radial-gradient(ellipse 82% 125% at 50% 54%, rgba(255,255,255,0.5) 0%, rgba(255,255,255,0.8) 38%, rgba(255,255,255,0.95) 78%, rgba(255,255,255,1) 100%)"
      : "radial-gradient(ellipse 82% 125% at 50% 54%, rgba(0,0,0,0.16) 0%, rgba(0,0,0,0.26) 38%, rgba(0,0,0,0.84) 78%, rgba(0,0,0,1) 100%)";
  const canvasStyle = reducedInCenter
    ? {
      zIndex: 0,
      opacity: 0.76,
      WebkitMaskImage: centerMask,
      maskImage: centerMask,
    }
    : {
      zIndex: 0,
      opacity: 0.82,
    };

  return (
    <canvas
      ref={canvasRef}
      className="fixed inset-0 pointer-events-none"
      style={canvasStyle}
    />
  );
}
