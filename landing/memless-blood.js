/* =====================================================================
   MEMLESS × BLOOD AMBIENT ENGINE
   - Cursor-reactive crimson ink wash (--ink-x / --ink-y)
   - Falling micro blood-droplets + subtle graph nodes canvas
   - Subtle click ripple in crimson
   - Reusable numeric slot-scramble helper (window.MemlessBlood.scramble)
   ===================================================================== */
(function () {
  "use strict";
  const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* 1. Cursor-reactive crimson glow */
  if (!REDUCED) {
    window.addEventListener("pointermove", (e) => {
      const x = ((e.clientX / Math.max(1, window.innerWidth)) * 100).toFixed(1) + "%";
      const y = ((e.clientY / Math.max(1, window.innerHeight)) * 100).toFixed(1) + "%";
      document.documentElement.style.setProperty("--ink-x", x);
      document.documentElement.style.setProperty("--ink-y", y);
    }, { passive: true });
  }

  /* 2. Ambient falling blood-drops & graph-dot field canvas */
  function initDropsCanvas() {
    if (REDUCED) return;
    let canvas = document.getElementById("bloodDropsCanvas");
    if (!canvas) {
      canvas = document.createElement("canvas");
      canvas.id = "bloodDropsCanvas";
      canvas.setAttribute("aria-hidden", "true");
      document.body.prepend(canvas);
    }
    const ctx = canvas.getContext("2d");
    let w = 0, h = 0, drops = [], ripples = [];

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.max(1, Math.floor(w * dpr));
      canvas.height = Math.max(1, Math.floor(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.min(34, Math.max(14, Math.floor(w / 46)));
      drops = Array.from({ length: count }, (_, i) => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: 1.2 + Math.random() * 2.2,
        vy: 0.25 + Math.random() * 0.55,
        tail: 8 + Math.random() * 22,
        alpha: 0.14 + Math.random() * 0.34,
        hot: i % 3 === 0,
      }));
    }

    window.addEventListener("pointerdown", (e) => {
      ripples.push({ x: e.clientX, y: e.clientY, r: 2, alpha: 0.45 });
    }, { passive: true });

    function tick() {
      ctx.clearRect(0, 0, w, h);
      // Falling crimson droplets
      for (const d of drops) {
        d.y += d.vy;
        if (d.y - d.tail > h) {
          d.y = -20 - Math.random() * 60;
          d.x = Math.random() * w;
        }
        const grad = ctx.createLinearGradient(d.x, d.y - d.tail, d.x, d.y);
        grad.addColorStop(0, "rgba(255,23,57,0)");
        grad.addColorStop(1, d.hot ? `rgba(255,23,57,${d.alpha})` : `rgba(255,124,131,${d.alpha * 0.55})`);
        ctx.strokeStyle = grad;
        ctx.lineWidth = d.r * 0.9;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(d.x, d.y - d.tail);
        ctx.lineTo(d.x, d.y);
        ctx.stroke();

        // Droplet head bead
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
        ctx.fillStyle = d.hot ? `rgba(255,23,57,${d.alpha + 0.16})` : `rgba(255,221,212,${d.alpha * 0.7})`;
        ctx.fill();
      }

      // Click ink ripples
      for (let i = ripples.length - 1; i >= 0; i--) {
        const rp = ripples[i];
        rp.r += 2.6;
        rp.alpha -= 0.015;
        if (rp.alpha <= 0) {
          ripples.splice(i, 1);
          continue;
        }
        ctx.beginPath();
        ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(255,23,57,${rp.alpha})`;
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }
      requestAnimationFrame(tick);
    }

    resize();
    window.addEventListener("resize", resize);
    requestAnimationFrame(tick);
  }

  /* 3. Blood-style numeric slot scramble */
  function scramble(el, finalText, dur) {
    if (!el || REDUCED) return;
    const ms = dur || 460;
    const start = performance.now();
    function frame(now) {
      const p = Math.min(1, (now - start) / ms);
      let out = "";
      for (let i = 0; i < finalText.length; i++) {
        const c = finalText[i];
        if (/[0-9]/.test(c) && i / finalText.length >= p) {
          out += String((Math.floor(now / 30) + i * 7) % 10);
        } else {
          out += c;
        }
      }
      el.textContent = out;
      if (p < 1) requestAnimationFrame(frame);
      else el.textContent = finalText;
    }
    requestAnimationFrame(frame);
  }

  window.MemlessBlood = { scramble };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initDropsCanvas);
  } else {
    initDropsCanvas();
  }
})();
