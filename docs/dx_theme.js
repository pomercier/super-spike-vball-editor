/* NES DX Remaster Theme Engine: HD-2D Pixel Parallax Canvas, CRT Toggle, 8-Bit SFX & Mini NES Controller */
(() => {
  const THEMES = [
    { id: "daytona",  label: "🌴 DAYTONA",  skyTop: "#0b1124", skyMid: "#0284c7", skyLow: "#fb923c", skyHor: "#fde047", ocean: "#0369a1", sand: "#d97706", sandLight: "#fbbf24", kind: "beach" },
    { id: "quebec",   label: "⚜️ QUEBEC",   skyTop: "#061026", skyMid: "#1d4ed8", skyLow: "#0891b2", skyHor: "#7dd3fc", ocean: "#0c4a6e", sand: "#b45309", sandLight: "#f59e0b", kind: "quebec" },
    { id: "newyork",  label: "🗽 NEW YORK", skyTop: "#140f33", skyMid: "#4c1d95", skyLow: "#db2777", skyHor: "#fb923c", ocean: "#1e3a8a", sand: "#b45309", sandLight: "#f59e0b", kind: "city" },
    { id: "lasvegas", label: "🎰 VEGAS",    skyTop: "#090514", skyMid: "#2e1065", skyLow: "#701a75", skyHor: "#f43f5e", ocean: "#1e1b4b", sand: "#92400e", sandLight: "#d97706", kind: "vegas" },
    { id: "hawaii",   label: "🌋 HAWAII",   skyTop: "#064e3b", skyMid: "#0891b2", skyLow: "#f97316", skyHor: "#fef08a", ocean: "#0d9488", sand: "#ca8a04", sandLight: "#fde047", kind: "hawaii" },
  ];

  let themeIdx = Math.max(0, THEMES.findIndex(t => t.id === localStorage.getItem("spike_dx_theme")));
  let crtOn = localStorage.getItem("spike_dx_crt") !== "off";
  let sfxOn = localStorage.getItem("spike_dx_sfx") !== "off";

  /* --- Authentic 8-Bit WebAudio UI SFX --- */
  const SFX = {
    ctx: null,
    init() {
      if (!this.ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) this.ctx = new AC();
      }
      if (this.ctx && this.ctx.state === "suspended") this.ctx.resume().catch(() => {});
    },
    tone(freq, dur, type = "square", vol = 0.045, slideTo = null) {
      if (!sfxOn) return;
      try {
        this.init();
        if (!this.ctx) return;
        const t = this.ctx.currentTime;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, t);
        if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, t + dur);
        gain.gain.setValueAtTime(vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0008, t + dur);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(t);
        osc.stop(t + dur);
      } catch (_) {}
    },
    click() { this.tone(523.25, 0.045, "square", 0.045); setTimeout(() => this.tone(783.99, 0.07, "square", 0.045), 40); },
    hover() { this.tone(659.25, 0.03, "square", 0.02); },
    fanfare() { [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => setTimeout(() => this.tone(f, 0.09, "square", 0.055), i * 65)); },
  };
  window.SPIKE_DX_SFX = SFX;

  /* --- Sync HUD Toggle Buttons --- */
  function syncUI() {
    document.body.classList.toggle("crt-active", crtOn);
    const bCrt = document.getElementById("btn-crt");
    if (bCrt) {
      bCrt.classList.toggle("dx-on", crtOn);
      bCrt.innerHTML = `<span class="dx-dot"></span> CRT: ${crtOn ? "ON" : "OFF"}`;
    }
    const bSfx = document.getElementById("btn-sfx");
    if (bSfx) {
      bSfx.classList.toggle("dx-on", sfxOn);
      bSfx.textContent = sfxOn ? "🔊 SFX: ON" : "🔇 SFX: OFF";
    }
    const bTheme = document.getElementById("btn-theme");
    if (bTheme) {
      bTheme.textContent = THEMES[themeIdx].label;
    }
  }

  function bindControls() {
    const bCrt = document.getElementById("btn-crt");
    if (bCrt) bCrt.addEventListener("click", () => {
      crtOn = !crtOn;
      localStorage.setItem("spike_dx_crt", crtOn ? "on" : "off");
      SFX.click();
      syncUI();
    });

    const bSfx = document.getElementById("btn-sfx");
    if (bSfx) bSfx.addEventListener("click", () => {
      sfxOn = !sfxOn;
      localStorage.setItem("spike_dx_sfx", sfxOn ? "on" : "off");
      if (sfxOn) SFX.click();
      syncUI();
    });

    const bTheme = document.getElementById("btn-theme");
    if (bTheme) bTheme.addEventListener("click", () => {
      themeIdx = (themeIdx + 1) % THEMES.length;
      localStorage.setItem("spike_dx_theme", THEMES[themeIdx].id);
      SFX.click();
      syncUI();
    });

    // Global subtle click SFX on navigation & primary buttons
    document.addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (!btn || btn.disabled) return;
      if (btn.id === "build") SFX.fanfare();
      else if (btn.closest("nav") || btn.classList.contains("primary")) SFX.click();
    });

    // Mini NES Controller Footer Navigation
    const navBtns = () => [...document.querySelectorAll("#nav button")];
    const stepNav = (delta) => {
      const list = navBtns();
      if (!list.length) return;
      const cur = Math.max(0, list.findIndex(b => b.classList.contains("active")));
      list[(cur + delta + list.length) % list.length].click();
    };
    const bindPad = (id, fn) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener("click", () => {
        el.classList.add("pressed");
        setTimeout(() => el.classList.remove("pressed"), 130);
        SFX.click();
        fn();
      });
    };
    bindPad("pad-up", () => stepNav(-1));
    bindPad("pad-down", () => stepNav(1));
    bindPad("pad-start", () => document.getElementById("build")?.click());
    bindPad("pad-select", () => { themeIdx = (themeIdx + 1) % THEMES.length; localStorage.setItem("spike_dx_theme", THEMES[themeIdx].id); syncUI(); });
    bindPad("pad-b", () => document.getElementById("undo")?.click());
    bindPad("pad-a", () => document.getElementById("saveProject")?.click());
  }

  /* --- Dynamic HD-2D Pixel Parallax Background Canvas --- */
  function startCanvas() {
    const canvas = document.getElementById("bg-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const resize = () => {
      canvas.width = Math.max(320, Math.floor(window.innerWidth / 2));
      canvas.height = Math.max(200, Math.floor(window.innerHeight / 2));
    };
    window.addEventListener("resize", resize);
    resize();

    let last = 0;
    function frame(time) {
      // Cap background canvas at ~30fps so pixel editors stay ultra-snappy
      if (time - last >= 33) {
        last = time;
        const w = canvas.width;
        const h = canvas.height;
        const c = THEMES[themeIdx];
        const t = time * 0.001;

        // 1. Sky gradient
        const sky = ctx.createLinearGradient(0, 0, 0, h * 0.66);
        sky.addColorStop(0, c.skyTop);
        sky.addColorStop(0.48, c.skyMid);
        sky.addColorStop(0.82, c.skyLow);
        sky.addColorStop(1, c.skyHor);
        ctx.fillStyle = sky;
        ctx.fillRect(0, 0, w, h);

        // 2. Retro scan-cut sun / moon
        const sunX = w * 0.76;
        const sunY = h * 0.34;
        const sunR = Math.min(w, h) * 0.12;
        ctx.fillStyle = c.kind === "vegas" ? "#f43f5e" : (c.kind === "quebec" ? "#e0f2fe" : "#fef08a");
        ctx.beginPath();
        ctx.arc(sunX, sunY, sunR, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = c.skyLow;
        for (let i = 0; i < 5; i++) {
          ctx.fillRect(sunX - sunR, sunY + sunR * 0.15 + i * (sunR * 0.16), sunR * 2, 2 + i * 0.4);
        }

        // 3. Parallax pixel clouds (or subtle northern aurora in Quebec theme)
        ctx.fillStyle = c.kind === "quebec" ? "rgba(56, 239, 175, 0.16)" : "rgba(255, 255, 255, 0.18)";
        for (let i = 0; i < 5; i++) {
          const cx = ((i * 190 + t * (7 + i * 2)) % (w + 140)) - 70;
          const cy = h * 0.11 + (i % 3) * 24;
          ctx.fillRect(cx, cy, 56, 8);
          ctx.fillRect(cx + 10, cy - 6, 34, 6);
        }

        // 4. Distant silhouettes
        const horizonY = h * 0.64;
        if (c.kind === "city" || c.kind === "vegas") {
          for (let x = 0; x < w; x += 32) {
            const bh = 26 + ((x * 37) % 68);
            ctx.fillStyle = "rgba(10, 14, 34, 0.85)";
            ctx.fillRect(x, horizonY - bh, 26, bh);
            ctx.fillStyle = c.kind === "vegas" ? "#ff2a85" : "#fde047";
            for (let wy = horizonY - bh + 6; wy < horizonY - 8; wy += 10) {
              if ((x + wy) % 3 !== 0) {
                ctx.fillRect(x + 5, wy, 4, 5);
                ctx.fillRect(x + 15, wy, 4, 5);
              }
            }
          }
        } else if (c.kind === "hawaii") {
          ctx.fillStyle = "rgba(10, 18, 35, 0.8)";
          ctx.beginPath();
          ctx.moveTo(w * 0.18, horizonY);
          ctx.lineTo(w * 0.36, horizonY - 76);
          ctx.lineTo(w * 0.43, horizonY - 76);
          ctx.lineTo(w * 0.62, horizonY);
          ctx.closePath();
          ctx.fill();
          ctx.fillStyle = "#ff4500";
          ctx.fillRect(w * 0.37, horizonY - 79, w * 0.05, 4);
        } else if (c.kind === "quebec") {
          // Northern pines & skyline silhouette
          ctx.fillStyle = "rgba(8, 22, 42, 0.85)";
          for (let x = 0; x < w; x += 22) {
            const ph = 18 + ((x * 29) % 26);
            ctx.beginPath();
            ctx.moveTo(x, horizonY);
            ctx.lineTo(x + 11, horizonY - ph);
            ctx.lineTo(x + 22, horizonY);
            ctx.closePath();
            ctx.fill();
          }
        } else {
          // Swaying Daytona palm trees
          const sway = Math.sin(t * 1.6) * 5;
          [0.08, 0.17, 0.87, 0.94].forEach((pos, idx) => {
            const px = w * pos;
            const ph = 64 + (idx % 2) * 20;
            ctx.strokeStyle = "#0b1224";
            ctx.lineWidth = 6;
            ctx.beginPath();
            ctx.moveTo(px, horizonY + 8);
            ctx.quadraticCurveTo(px + sway, horizonY - ph * 0.5, px + sway * 1.5, horizonY - ph);
            ctx.stroke();
            ctx.fillStyle = "#064e3b";
            for (let a = 0; a < 5; a++) {
              const ang = (a / 5) * Math.PI * 2 + t * 0.18;
              ctx.beginPath();
              ctx.ellipse(px + sway * 1.5 + Math.cos(ang) * 14, horizonY - ph + Math.sin(ang) * 7, 16, 4, ang, 0, Math.PI * 2);
              ctx.fill();
            }
          });
        }

        // 5. Animated pixel ocean waves
        ctx.fillStyle = c.ocean;
        ctx.fillRect(0, horizonY, w, h * 0.16);
        ctx.fillStyle = "rgba(255, 255, 255, 0.28)";
        for (let row = 0; row < 4; row++) {
          const wy = horizonY + 6 + row * 12;
          const speed = (row + 1) * 14;
          for (let wx = -40; wx < w + 40; wx += 58) {
            ctx.fillRect(wx + ((t * speed) % 58), wy, 22 - row * 2, 2);
          }
        }

        // 6. Golden sand foreground
        const sandY = horizonY + h * 0.15;
        const sand = ctx.createLinearGradient(0, sandY, 0, h);
        sand.addColorStop(0, c.sandLight);
        sand.addColorStop(1, c.sand);
        ctx.fillStyle = sand;
        ctx.fillRect(0, sandY, w, h - sandY);

        // Subtle dark veil so workspace cards remain effortless to read
        ctx.fillStyle = "rgba(7, 10, 22, 0.42)";
        ctx.fillRect(0, 0, w, h);
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  document.addEventListener("DOMContentLoaded", () => {
    syncUI();
    bindControls();
    startCanvas();
  });
})();
