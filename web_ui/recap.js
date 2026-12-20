/* ============================================================================
   HaidouKit v5 · 「海斗回顾」年度总结 & 分享卡片工坊
   - 3 大视角：分享卡片工坊 (Studio) / 冰桥互动回顾 / 全维度数据墙 (Bento)
   - 6 套差异化高定视觉模板 + 3 种导出比例 (3:4 典藏卡 / 9:16 战报长图 / 16:9 横幅)
   - 3D 鼠标追踪全息炫光 + 纯 Canvas 超清 PNG 渲染器 + 一键落盘/写入剪贴板
   ============================================================================ */

const RECAP_TEMPLATES = [
  {
    id: "hextech",
    name: "海克斯棱彩",
    desc: "黑金海克斯 · 棱彩微光",
    swatch: "linear-gradient(135deg, #061428 0%, #0bc6e3 50%, #e27cff 78%, #f0c975 100%)",
    stageGlow: "rgba(11, 198, 227, 0.22)",
    stageGlow2: "rgba(226, 124, 255, 0.16)",
    canvas: {
      bg: "#050d1c",
      accent: "#f2d28b",
      accent2: "#0bc6e3",
      accent3: "#e27cff",
      text: "#f7f1e3",
      sub: "rgba(240, 230, 210, 0.72)",
      panel: "rgba(8, 20, 40, 0.76)",
      border: "rgba(200, 170, 110, 0.42)",
      outerBorder: "#c8aa6e",
      titleGrad: ["#fff7e0", "#e6c374"],
      badgeBg: "rgba(11, 198, 227, 0.22)",
      badgeText: "#80efff",
      radius: 34,
      style: "hextech",
    },
  },
  {
    id: "pulse",
    name: "声浪霓虹",
    desc: "Wrapped 撞色 · 酸性波普",
    swatch: "linear-gradient(135deg, #120624 0%, #ff2e88 46%, #7c3aed 72%, #c8ff00 100%)",
    stageGlow: "rgba(255, 46, 136, 0.24)",
    stageGlow2: "rgba(200, 255, 0, 0.15)",
    canvas: {
      bg: "#0b0518",
      accent: "#c8ff00",
      accent2: "#ff2e88",
      accent3: "#7c3aed",
      text: "#ffffff",
      sub: "rgba(242, 232, 255, 0.78)",
      panel: "rgba(22, 10, 46, 0.80)",
      border: "rgba(200, 255, 0, 0.42)",
      outerBorder: "#c8ff00",
      titleGrad: ["#ffffff", "#f9ffad"],
      badgeBg: "#c8ff00",
      badgeText: "#0b0518",
      radius: 36,
      style: "pulse",
    },
  },
  {
    id: "holo",
    name: "黑金箔收藏卡",
    desc: "TCG 闪卡 · 鎏金边框",
    swatch: "linear-gradient(135deg, #2b1f0b 0%, #f5cc6a 44%, #ff9be5 72%, #8ef2ff 100%)",
    stageGlow: "rgba(245, 204, 106, 0.24)",
    stageGlow2: "rgba(226, 124, 255, 0.16)",
    canvas: {
      bg: "#0c0905",
      accent: "#ffd978",
      accent2: "#f5c256",
      accent3: "#e27cff",
      text: "#fff6e0",
      sub: "rgba(255, 235, 188, 0.74)",
      panel: "rgba(22, 17, 10, 0.82)",
      border: "rgba(246, 202, 101, 0.52)",
      outerBorder: "#e4be67",
      titleGrad: ["#fff7d8", "#f6c963"],
      badgeBg: "#f3ce74",
      badgeText: "#1a1204",
      radius: 34,
      style: "holo",
    },
  },
  {
    id: "cyber",
    name: "赛博终端档案",
    desc: "战术 HUD · 故障霓虹",
    swatch: "linear-gradient(135deg, #07090f 0%, #ff3b5c 52%, #00f0ff 100%)",
    stageGlow: "rgba(255, 59, 92, 0.22)",
    stageGlow2: "rgba(0, 240, 255, 0.18)",
    canvas: {
      bg: "#07090f",
      accent: "#00f0ff",
      accent2: "#ff3b5c",
      accent3: "#00f0ff",
      text: "#f2faff",
      sub: "rgba(195, 232, 248, 0.74)",
      panel: "rgba(10, 15, 26, 0.84)",
      border: "rgba(255, 59, 92, 0.52)",
      outerBorder: "#ff3b5c",
      titleGrad: ["#ffffff", "#8ef7ff"],
      badgeBg: "#ff3b5c",
      badgeText: "#ffffff",
      radius: 10,
      style: "cyber",
    },
  },
  {
    id: "ink",
    name: "浮世水墨鎏金",
    desc: "国风宣墨 · 朱砂印章",
    swatch: "linear-gradient(135deg, #181411 0%, #b8322a 52%, #dfba74 100%)",
    stageGlow: "rgba(212, 168, 92, 0.20)",
    stageGlow2: "rgba(184, 50, 42, 0.18)",
    canvas: {
      bg: "#13110e",
      accent: "#e8c37c",
      accent2: "#c73930",
      accent3: "#dfba74",
      text: "#f7ecd7",
      sub: "rgba(242, 224, 194, 0.72)",
      panel: "rgba(28, 24, 19, 0.82)",
      border: "rgba(212, 168, 92, 0.42)",
      outerBorder: "#cfa962",
      titleGrad: ["#fbf2de", "#dfba74"],
      badgeBg: "#b8322a",
      badgeText: "#fff2e0",
      radius: 24,
      style: "ink",
    },
  },
  {
    id: "aurora",
    name: "极光玻璃画报",
    desc: "流体极光 · 磨砂质感",
    swatch: "linear-gradient(135deg, #070b18 0%, #06b6d4 38%, #8b5cf6 70%, #34d399 100%)",
    stageGlow: "rgba(139, 92, 246, 0.24)",
    stageGlow2: "rgba(6, 182, 212, 0.20)",
    canvas: {
      bg: "#070b18",
      accent: "#a5f3fc",
      accent2: "#a78bfa",
      accent3: "#34d399",
      text: "#f6faff",
      sub: "rgba(226, 240, 255, 0.74)",
      panel: "rgba(255, 255, 255, 0.10)",
      border: "rgba(255, 255, 255, 0.24)",
      outerBorder: "rgba(255, 255, 255, 0.36)",
      titleGrad: ["#ffffff", "#a5f3fc"],
      badgeBg: "rgba(255, 255, 255, 0.18)",
      badgeText: "#e6faff",
      radius: 38,
      style: "aurora",
    },
  },
];

const RECAP_FORMATS = [
  { id: "tcg", name: "典藏全息卡", ratio: "3:4", width: 1080, height: 1440 },
  { id: "poster", name: "年度战报长图", ratio: "9:16", width: 1080, height: 1920 },
  { id: "banner", name: "宽屏纪念横幅", ratio: "16:9", width: 1600, height: 900 },
];

const RECAP_STORY_LABELS = [
  "海克斯回顾",
  "战绩总览",
  "开局时钟",
  "英雄出场榜",
  "强化选择台",
  "宿命搭子",
  "高光时刻",
  "单局纪录",
  "收藏卡加冕",
];

/* 极简海克斯细线 SVG 图标库（零 Emoji，统一单色 currentColor 工业鎏金质感） */
const _RC_ICON_PATHS = {
  card: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M7 9h4M7 13h10M7 16h6"/>',
  cinema: '<polygon points="6,4 20,12 6,20" fill="none"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  spark: '<path d="M12 2.5L14.4 9.6L21.5 12L14.4 14.4L12 21.5L9.6 14.4L2.5 12L9.6 9.6Z"/>',
  diamond: '<polygon points="12,3 20,12 12,21 4,12"/>',
  download: '<path d="M12 4v11"/><path d="M7.5 11.5L12 16l4.5-4.5"/><path d="M4.5 19.5h15"/>',
  copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7.5a2 2 0 0 0 2 2h2.5"/>',
  folder: '<path d="M3.5 7.5a2 2 0 0 1 2-2h4.2l2 2h6.8a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
  volume: '<polygon points="4,9.5 8.5,9.5 13.5,5.5 13.5,18.5 8.5,14.5 4,14.5"/><path d="M17 9a4.5 4.5 0 0 1 0 6"/><path d="M19.5 6.5a8 8 0 0 1 0 11"/>',
  mute: '<polygon points="4,9.5 8.5,9.5 13.5,5.5 13.5,18.5 8.5,14.5 4,14.5"/><path d="M17 9.5l5 5M22 9.5l-5 5"/>',
  expand: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  arrowRight: '<path d="M5 12h14"/><path d="M13.5 6.5L19 12l-5.5 5.5"/>',
  chevronLeft: '<path d="M14.5 5.5L8 12l6.5 6.5"/>',
  chevronRight: '<path d="M9.5 5.5L16 12l-6.5 6.5"/>',
  refresh: '<path d="M19.5 11.5a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4.5v4.5h-4.5"/>',
  hex: '<polygon points="12,2.5 20,7 20,17 12,21.5 4,17 4,7"/>',
};

function _rcIcon(name, size = 14) {
  const path = _RC_ICON_PATHS[name] || _RC_ICON_PATHS.diamond;
  return `<svg class="rc-svg-ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
}

function _renderSkinChipImage(skin) {
  const url = skin.tileUrl || skin.portraitUrl || "";
  const championId = Number(skin.championId);
  const fallback = Number.isSafeInteger(championId) && championId > 0
    ? `/assets/heroes/${championId}.png`
    : "";
  const image = url || fallback;
  const hint = "皮肤图需要启动英雄联盟客户端加载";
  const img = image ? `<img src="${_rcEsc(image)}" alt="" title="${url ? "皮肤缩略图" : "英雄头像占位"} · ${hint}"
    ${url && fallback ? `data-fallback="${_rcEsc(fallback)}"` : ""}
    onerror="if(this.dataset.fallback){const f=this.dataset.fallback;delete this.dataset.fallback;this.title='英雄头像占位 · ${hint}';this.src=f;}else{this.remove();}" />` : "";
  return `<span class="rc-skin-thumb" title="${hint}">${_rcIcon("diamond", 18)}${img}</span>`;
}

const recapState = {
  view: "studio", // studio | story | bento
  period: "all",
  mode: "all",
  puuid: "",
  template: "hextech",
  format: "tcg",
  heroIdx: 0,
  selectedSkinId: null, // 若选中已拥有皮肤，则影院与分享卡均切换该皮肤高清原画
  customQuote: "",
  showTag: true,
  showElo: false,
  showDuo: true,
  holoFx: true,
  storyStep: 0,
  storyFullscreen: true,
  storyMuted: false,
  loading: false,
  exporting: false,
  data: null,
  error: "",
  _keyBound: false,
};

function _recapTpl(id) {
  return RECAP_TEMPLATES.find((t) => t.id === (id || recapState.template)) || RECAP_TEMPLATES[0];
}

function _recapFmt(id) {
  return RECAP_FORMATS.find((f) => f.id === (id || recapState.format)) || RECAP_FORMATS[0];
}

function _rcEsc(s) {
  if (typeof esc === "function") return esc(s == null ? "" : String(s));
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function _rcFmtNum(n) {
  if (!Number.isFinite(Number(n))) return "—";
  return Number(n).toLocaleString("zh-CN");
}

function _rcCompact(n) {
  const v = Number(n);
  if (!Number.isFinite(v)) return "—";
  if (v >= 100000000) return `${(v / 100000000).toFixed(2)}亿`;
  if (v >= 10000) return `${(v / 10000).toFixed(1)}万`;
  return v.toLocaleString("zh-CN");
}

function invalidateRecapCache() {
  recapState.data = null;
}

async function loadRecapData(force = false) {
  if (recapState.loading && !force) return;
  recapState.loading = true;
  recapState.error = "";
  if (state.tab === "recap") renderTab();
  try {
    const res = await api().recap_build(recapState.period, recapState.mode, recapState.puuid || null);
    if (!res || !res.ok) {
      throw new Error(res?.error || "生成回顾数据失败");
    }
    recapState.data = res;
    recapState.heroIdx = 0;
    // 默认优先挑选玩家最常玩英雄的已拥有珍藏皮肤（若有），否则走本命英雄原画
    const skins = res?.wardrobe?.featuredSkins || [];
    recapState.selectedSkinId = res.wardrobe?.live && skins.length ? skins[0].id : null;
  } catch (err) {
    recapState.error = err?.message || String(err);
  } finally {
    recapState.loading = false;
    if (state.tab === "recap") renderTab();
  }
}

/* ----------------------------------------------------------------------------
   公共控制动作
   ---------------------------------------------------------------------------- */
function setRecapView(v) {
  if (recapState.view === v) return;
  _stopStoryDirector();
  recapState.view = v;
  if (v === "story") {
    if (!recapState.storyMuted) RecapAudio.unlock();
    recapState.storyStep = 0;
    recapState.storyFullscreen = true;
  } else {
    _exitBrowserFullscreenSafe();
  }
  renderTab();
}

function exitRecapCinema() {
  _stopStoryDirector();
  _exitBrowserFullscreenSafe();
  recapState.view = "studio";
  renderTab();
}

function _exitBrowserFullscreenSafe() {
  try {
    if (typeof document !== "undefined" && document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  } catch (_) {}
}

function toggleRecapOsFullscreen() {
  try {
    if (typeof document === "undefined") return;
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  } catch (_) {}
}

function setRecapPeriod(val) {
  recapState.period = val;
  recapState.data = null;
  loadRecapData(true);
}

function setRecapMode(val) {
  recapState.mode = val;
  recapState.data = null;
  loadRecapData(true);
}

function setRecapPlayer(puuid) {
  recapState.puuid = puuid || "";
  recapState.customQuote = "";
  recapState.data = null;
  loadRecapData(true);
}

function setRecapTemplate(id) {
  recapState.template = id;
  renderTab();
}

function setRecapFormat(id) {
  recapState.format = id;
  renderTab();
}

function setRecapHeroIdx(idx) {
  recapState.heroIdx = Number(idx) || 0;
  recapState.selectedSkinId = null;
  renderTab();
}

function setRecapSkin(skinId) {
  recapState.selectedSkinId = skinId ? Number(skinId) : null;
  const skin = _selectedOwnedSkin(recapState.data);
  if (_cinema && skin) { _cinema.select(skin); return; }
  renderTab();
}

function _selectedOwnedSkin(data) {
  if (!recapState.selectedSkinId) return null;
  const skins = data?.wardrobe?.featuredSkins || [];
  return skins.find((s) => s.id === recapState.selectedSkinId) || null;
}

function _resolveBackdropArt(data, preferWide = false) {
  const skin = _selectedOwnedSkin(data);
  if (skin) {
    if (data.wardrobe.live === false && Number.isSafeInteger(skin.championId) && skin.championId > 0) {
      return { url: `/assets/heroes/${skin.championId}_splash.jpg`, label: skin.championName, sub: "英雄原画", isSkin: false };
    }
    return {
      url: preferWide ? (skin.splashUrl || skin.portraitUrl) : (skin.portraitUrl || skin.splashUrl),
      label: skin.skinName,
      sub: `${skin.championName} · 珍藏皮肤`,
      isSkin: true,
    };
  }
  const hero = _selectedHero(data);
  if (data.wardrobe?.live === false) {
    return { url: hero?.splashUrl || hero?.iconUrl || "", label: hero?.name || "嚎哭深渊",
      sub: hero?.alias || "ABYSS", isSkin: false };
  }
  return {
    url: preferWide ? (hero?.preferredWideUrl || hero?.splashUrl || hero?.iconUrl || "") : (hero?.preferredSplashUrl || hero?.splashUrl || hero?.iconUrl || ""),
    label: hero?.preferredSkinName || (hero ? `${hero.name}` : "嚎哭深渊"),
    sub: hero ? (hero.alias || hero.name) : "ABYSS",
    isSkin: Boolean(hero?.preferredSkinName),
  };
}

function setRecapToggle(key, checked) {
  recapState[key] = !!checked;
  renderTab();
}

function onRecapQuoteInput(val) {
  recapState.customQuote = String(val || "").slice(0, 48);
  const el = document.getElementById("rc-live-quote");
  if (el && recapState.data && !recapState.data.empty) {
    el.textContent = recapState.customQuote.trim() || recapState.data.persona.tagline;
  }
}

function makeRecapForDuo() {
  const duo = recapState.data?.social?.bestDuo;
  if (!duo || !duo.puuid) return;
  _stopStoryDirector();
  _exitBrowserFullscreenSafe();
  recapState.view = "studio";
  setRecapPlayer(duo.puuid);
}

function _ensureRecapKeyHandler() {
  if (recapState._keyBound || typeof document === "undefined" || !document.addEventListener) return;
  recapState._keyBound = true;
  document.addEventListener("keydown", (e) => {
    if (state.tab !== "recap" || recapState.view !== "story" ||
        document.getElementById("rc-route-map")?.open || document.getElementById("rc-awards")?.open ||
        document.getElementById("rc-match")?.open) return;
    if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT")) return;
    if (e.key === " " && (e.repeat || e.target?.tagName === "BUTTON" ||
        (recapState.storyStep === 6 && document.getElementById("rc-film-charge")?.hidden === false))) return;
    if(e.repeat&&["ArrowRight","ArrowLeft"].includes(e.key))return;
    if (e.key === "ArrowRight") {
      e.preventDefault();
      stepRecapStory(1);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      stepRecapStory(-1);
    } else if (e.key === " ") {
      e.preventDefault();
      stepRecapStory(1);
    } else if (e.key === "Escape" && recapState.storyFullscreen) {
      e.preventDefault();
      exitRecapCinema();
    }
  });
}

/* ----------------------------------------------------------------------------
   SVG 矢量六维雷达（预览卡片 + Story + Bento 复用）
   ---------------------------------------------------------------------------- */
function buildRecapRadarSvg(axes, accentColor = "#0bc6e3", size = 160) {
  if (!Array.isArray(axes) || axes.length !== 6) return "";
  const cx = size / 2;
  const cy = size / 2;
  const r = size * 0.34;
  const rings = [0.33, 0.66, 1.0];
  const pt = (idx, ratio) => {
    const ang = -Math.PI / 2 + (idx * Math.PI * 2) / 6;
    return [cx + Math.cos(ang) * r * ratio, cy + Math.sin(ang) * r * ratio];
  };
  const ringPolys = rings
    .map((ratio) => {
      const pts = axes.map((_, i) => pt(i, ratio).map((n) => n.toFixed(1)).join(",")).join(" ");
      return `<polygon points="${pts}" fill="none" stroke="rgba(255,255,255,0.14)" stroke-width="1"/>`;
    })
    .join("");
  const spokes = axes
    .map((_, i) => {
      const [x, y] = pt(i, 1);
      return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(255,255,255,0.12)" stroke-width="1"/>`;
    })
    .join("");
  const dataPts = axes
    .map((ax, i) => pt(i, Math.max(0.15, Math.min(1, Number(ax.value || 0) / 100))).map((n) => n.toFixed(1)).join(","))
    .join(" ");
  const dots = axes
    .map((ax, i) => {
      const [x, y] = pt(i, Math.max(0.15, Math.min(1, Number(ax.value || 0) / 100)));
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.8" fill="${_rcEsc(accentColor)}" stroke="#fff" stroke-width="1"/>`;
    })
    .join("");
  const labels = axes
    .map((ax, i) => {
      const [x, y] = pt(i, 1.24);
      const anchor = Math.abs(x - cx) < 6 ? "middle" : x > cx ? "start" : "end";
      return `<text x="${x.toFixed(1)}" y="${(y + 3).toFixed(1)}" text-anchor="${anchor}" fill="rgba(245,240,230,0.82)" font-size="9.5" font-weight="700">${_rcEsc(ax.label)}</text>`;
    })
    .join("");

  return `
    <svg class="rc-radar-svg" viewBox="0 0 ${size} ${size}" xmlns="http://www.w3.org/2000/svg">
      ${ringPolys}
      ${spokes}
      <polygon points="${dataPts}" fill="${_rcEsc(accentColor)}" fill-opacity="0.26" stroke="${_rcEsc(accentColor)}" stroke-width="2" stroke-linejoin="round"/>
      ${dots}
      ${labels}
    </svg>`;
}

/* ----------------------------------------------------------------------------
   顶部指挥条
   ---------------------------------------------------------------------------- */
function _renderRecapTopbar(data) {
  const meta = data?.meta || {};
  const players = meta.availablePlayers || [];
  const years = meta.availableYears || [];
  const periodOptions = [
    { v: "all", l: "全部生涯记录" },
    ...years.map((y) => ({ v: `year_${y}`, l: `${y} 年度回顾` })),
    { v: "90d", l: "近 90 天" },
    { v: "30d", l: "近 30 天" },
  ];
  const modeOptions = [
    { v: "all", l: "全部海斗模式" },
    { v: "hex_aram", l: "海克斯大乱斗" },
    { v: "arena", l: "斗魂竞技场" },
    { v: "aram", l: "极地大乱斗" },
  ];

  const playerSelectHtml = players.length > 1
    ? `<select class="recap-select" title="切换回顾对象（可给开黑搭子生成卡片！）" onchange="setRecapPlayer(this.value)">
        ${players.map((p) => {
          const sel = (recapState.puuid || meta.puuid) === p.puuid ? "selected" : "";
          const badge = p.isSelf ? " (我)" : "";
          return `<option value="${_rcEsc(p.puuid)}" ${sel}>${_rcEsc(p.name)}${badge} · ${p.games}局</option>`;
        }).join("")}
      </select>`
    : "";

  return `
    <div class="recap-topbar">
      <div class="recap-mode-tabs">
        <button class="recap-mode-btn ${recapState.view === "studio" ? "active" : ""}" onclick="setRecapView('studio')">
          ${_rcIcon("card", 14)}<span>分享卡片工坊</span>
        </button>
        <button class="recap-mode-btn ${recapState.view === "story" ? "active" : ""}" onclick="setRecapView('story')">
          ${_rcIcon("cinema", 14)}<span>冰桥互动回顾</span>
        </button>
        <button class="recap-mode-btn ${recapState.view === "bento" ? "active" : ""}" onclick="setRecapView('bento')">
          ${_rcIcon("grid", 14)}<span>全维度数据墙</span>
        </button>
      </div>
      <div class="recap-filters">
        ${playerSelectHtml}
        <select class="recap-select" title="回顾时间窗口" onchange="setRecapPeriod(this.value)">
          ${periodOptions.map((o) => `<option value="${o.v}" ${recapState.period === o.v ? "selected" : ""}>${o.l}</option>`).join("")}
        </select>
        <select class="recap-select" title="模式筛选" onchange="setRecapMode(this.value)">
          ${modeOptions.map((o) => `<option value="${o.v}" ${recapState.mode === o.v ? "selected" : ""}>${o.l}</option>`).join("")}
        </select>
        <button class="btn" style="height:32px;padding:0 11px;font-size:12px;" onclick="loadRecapData(true)" title="重新聚合最新战绩">刷新数据</button>
      </div>
    </div>`;
}

/* ----------------------------------------------------------------------------
   一、分享卡片工坊（Card Studio）
   ---------------------------------------------------------------------------- */
function _selectedHero(data) {
  const top5 = data?.champions?.top5 || [];
  if (!top5.length) return null;
  const idx = Math.max(0, Math.min(top5.length - 1, recapState.heroIdx));
  return top5[idx];
}

function _renderShareCardHtml(data) {
  const tpl = _recapTpl();
  const fmt = recapState.format;
  const m = data.meta;
  const ov = data.overview;
  const ps = data.persona;
  const rh = data.rhythm;
  const ch = data.champions;
  const au = data.augments;
  const so = data.social;
  const hero = _selectedHero(data);
  const art = _resolveBackdropArt(data, fmt === "banner");

  const splashUrl = art.url || hero?.splashUrl || hero?.iconUrl || "";
  const quoteText = recapState.customQuote.trim() || ps.tagline;
  const playerTitle = recapState.showTag && m.tagLine ? `${m.name} #${m.tagLine}` : m.name;
  const serialText = `${m.regionCode} · NO.${String(ov.games).padStart(4, "0")}`;

  const topChampsForCard = ch.top5.slice(0, fmt === "poster" ? 4 : 3);
  const topAugsForCard = (au.topAugments || []).slice(0, 3);
  const topRecordsForCard = (data.records || []).slice(0, 3);
  const maxHourGames = Math.max(1, ...(rh.hours || []).map((h) => h.games));

  const headHtml = `
    <div class="rc-head">
      <div class="rc-brand">
        <img src="/assets/haidoukit.png" alt="" />
        <span>HAIDOU RECAP · ${_rcEsc(m.periodLabel)}</span>
      </div>
      <div class="rc-serial">${_rcEsc(serialText)}</div>
    </div>`;

  const identityHtml = `
    <div class="rc-identity">
      <div class="rc-avatar-wrap">
        <img class="rc-avatar" src="${_rcEsc(m.profileIconUrl || hero?.iconUrl || "/assets/haidoukit.png")}" alt="" />
      </div>
      <div class="rc-player-meta">
        <div class="rc-player-name">${_rcEsc(playerTitle)}</div>
        <div class="rc-player-sub">
          <span>${_rcEsc(m.regionName)}</span>
          <span>·</span>
          <span>${_rcEsc(ov.firstGameDate)} - ${_rcEsc(ov.lastGameDate)}</span>
        </div>
      </div>
      ${recapState.showElo && m.elo ? `<div class="rc-elo-chip" style="color:${_rcEsc(m.elo.tierColor)}">${_rcEsc(m.elo.tier)} ${m.elo.score}</div>` : ""}
    </div>`;

  const titleHtml = `
    <div class="rc-hero-title-block">
      <div class="rc-persona-kicker">${_rcEsc(ps.rarity)} · ${_rcEsc(m.modeLabel)}</div>
      <h2 class="rc-persona-title">${_rcEsc(ps.title)}</h2>
      <div class="rc-persona-en">${_rcEsc(ps.enTitle)}</div>
      <div class="rc-quote" id="rc-live-quote">${_rcEsc(quoteText)}</div>
    </div>
    <div class="rc-tags">
      ${(ps.tags || []).map((t) => `<span class="rc-tag"># ${_rcEsc(t)}</span>`).join("")}
    </div>`;

  const isBannerFmt = fmt === "banner";
  const kpiHtml = `
    <div class="rc-kpi-grid">
      <div class="rc-kpi"><div class="rc-kpi-val">${ov.games}</div><div class="rc-kpi-lbl">${isBannerFmt ? "总场次" : "总征战场次"}</div></div>
      <div class="rc-kpi"><div class="rc-kpi-val">${ov.winRate.toFixed(1)}%</div><div class="rc-kpi-lbl">${isBannerFmt ? "胜率" : "综合胜率"}</div></div>
      <div class="rc-kpi"><div class="rc-kpi-val">${ov.kda.toFixed(2)}</div><div class="rc-kpi-lbl">${isBannerFmt ? "KDA" : "生涯 KDA"}</div></div>
      <div class="rc-kpi"><div class="rc-kpi-val">${ov.totalHours.toFixed(0)}h</div><div class="rc-kpi-lbl">${isBannerFmt ? "时长" : "激战时长"}</div></div>
    </div>`;

  const champsAndRadarHtml = `
    <div class="rc-mid-grid">
      <div class="rc-panel">
        <div class="rc-panel-title"><span>本命英雄</span><span>${ch.uniqueCount} 位已出战</span></div>
        <div class="rc-champ-list">
          ${topChampsForCard.map((c) => `
            <div class="rc-champ-row">
              <img src="${_rcEsc(c.iconUrl)}" alt="" />
              <div class="rc-champ-info">
                <div class="rc-champ-name">${_rcEsc(c.name)}</div>
                <div class="rc-champ-sub">${isBannerFmt ? `${c.games}局 · ${c.winRate.toFixed(0)}%胜` : `${c.games}局 · ${c.winRate.toFixed(0)}%胜 · ${c.kda} KDA`}</div>
              </div>
            </div>`).join("")}
        </div>
      </div>
      <div class="rc-panel">
        <div class="rc-panel-title"><span>战力六维</span><span>${ov.maxWinStreak}连胜</span></div>
        <div class="rc-radar-box">${buildRecapRadarSvg(ps.radar, tpl.canvas.accent2, isBannerFmt ? 136 : 152)}</div>
      </div>
    </div>`;

  const augRowHtml = topAugsForCard.length
    ? `<div class="rc-aug-row">
        ${topAugsForCard.map((a) => `
          <div class="rc-aug-pill">
            ${a.iconUrl ? `<img src="${_rcEsc(a.iconUrl)}" alt="" />` : ""}
            <div class="rc-aug-txt">
              <div class="rc-aug-name" style="color:${_rcEsc(a.rarityColor)}">${_rcEsc(a.name)}</div>
              <div class="rc-aug-meta">${a.games}次 · ${a.winRate.toFixed(0)}%胜</div>
            </div>
          </div>`).join("")}
      </div>`
    : "";

  const duoHtml = recapState.showDuo && so.bestDuo
    ? `<div class="rc-duo-card">
        <img src="${_rcEsc(so.bestDuo.profileIconUrl || "/assets/haidoukit.png")}" alt="" />
        <div class="rc-duo-main">
          <div class="rc-duo-title">${isBannerFmt ? `灵魂搭子 · ${_rcEsc(so.bestDuo.name)}` : `${_rcEsc(so.bestDuo.synergyLabel)} · ${_rcEsc(so.bestDuo.name)}`}</div>
          <div class="rc-duo-sub">${isBannerFmt ? `同队 ${so.bestDuo.share.toFixed(0)}% · ${so.bestDuo.wins}胜 (${so.bestDuo.winRate.toFixed(1)}%)` : `同队占比 ${so.bestDuo.share.toFixed(0)}% · 携手拿下 ${so.bestDuo.wins} 胜 (${so.bestDuo.winRate.toFixed(1)}%)`}</div>
        </div>
        <div class="rc-duo-num">
          <strong style="color:${_rcEsc(tpl.canvas.accent)}">${so.bestDuo.games}</strong>
          <span>并肩局数</span>
        </div>
      </div>`
    : "";

  const waveHtml = `
    <div class="rc-panel" style="padding:8px 11px;">
      <div class="rc-panel-title">
        <span>24H 战意波谱 · ${_rcEsc(rh.chronotype.badge)}</span>
        <span>峰值 ${_rcEsc(rh.peakHourLabel)} (${rh.peakHourGames}局)</span>
      </div>
      <div class="rc-mini-wave">
        ${(rh.hours || []).map((h) => {
          const pct = Math.max(8, Math.round((h.games / maxHourGames) * 100));
          const bg = h.hour === rh.peakHour ? tpl.canvas.accent : tpl.canvas.accent2;
          return `<div class="rc-mini-bar" style="height:${pct}%;background:${bg}" title="${h.hour}:00 · ${h.games}局"></div>`;
        }).join("")}
      </div>
    </div>`;

  const recordStripHtml = topRecordsForCard.length
    ? `<div class="rc-record-strip">
        ${topRecordsForCard.map((r) => `
          <div class="rc-rec-mini">
            <div class="rc-rec-mini-val" style="color:${_rcEsc(tpl.canvas.accent)}">${_rcEsc(r.valueText)}</div>
            <div class="rc-rec-mini-lbl">${_rcEsc(r.label)} · ${_rcEsc(r.championName)}</div>
          </div>`).join("")}
      </div>`
    : "";

  const footHtml = `
    <div class="rc-foot">
      <span>${art.isSkin ? `SKIN · ${_rcEsc(art.label)}` : `HERO · ${_rcEsc(_selectedOwnedSkin(data) ? art.label : hero?.alias || art.label)}`}</span>
      <span>HAIDOUKIT v5 · ${_rcEsc(m.generatedAt)}</span>
    </div>`;

  let bodyHtml = "";
  if (fmt === "banner") {
    bodyHtml = `
      <div style="display:flex;flex-direction:column;gap:11px;justify-content:space-between;">
        ${headHtml}
        ${identityHtml}
        ${titleHtml}
        ${footHtml}
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;justify-content:space-between;">
        ${kpiHtml}
        ${champsAndRadarHtml}
        ${augRowHtml}
        ${duoHtml || waveHtml}
      </div>`;
  } else if (fmt === "poster") {
    bodyHtml = `
      ${headHtml}
      ${identityHtml}
      ${titleHtml}
      ${kpiHtml}
      ${champsAndRadarHtml}
      ${augRowHtml}
      ${waveHtml}
      ${recordStripHtml}
      ${duoHtml}
      ${footHtml}`;
  } else {
    // tcg 3:4 典藏全息卡
    bodyHtml = `
      ${headHtml}
      ${identityHtml}
      ${titleHtml}
      ${kpiHtml}
      ${champsAndRadarHtml}
      ${augRowHtml}
      ${duoHtml}
      ${footHtml}`;
  }

  return `
    <div id="rc-preview-card" class="rc-card tpl-${tpl.id} fmt-${fmt} ${recapState.holoFx ? "" : "no-holo"} is-resting">
      <div class="rc-backdrop">
        ${splashUrl ? `<img class="rc-backdrop-img" src="${_rcEsc(splashUrl)}" alt="" />` : ""}
        <div class="rc-backdrop-scrim"></div>
      </div>
      <div class="rc-frame-ornament"></div>
      <div class="rc-noise"></div>
      <div class="rc-holo-sheen"></div>
      <div class="rc-inner">${bodyHtml}</div>
    </div>`;
}

function _renderStudioView(data) {
  const tpl = _recapTpl();
  const top5 = data.champions?.top5 || [];
  const hero = _selectedHero(data);

  return `
    <div class="recap-studio">
      <div class="recap-stage-wrap" style="--stage-glow:${tpl.stageGlow};--stage-glow-2:${tpl.stageGlow2};">
        <div class="recap-stage-grid"></div>
        <div class="recap-stage-3d" id="rc-stage-3d">
          ${_renderShareCardHtml(data)}
        </div>
        <div class="recap-stage-hint">
          <span>移动鼠标预览 3D 全息倾角与光晕</span>
          <span>·</span>
          <span>导出规格 ${_recapFmt().width} × ${_recapFmt().height} px PNG</span>
        </div>
      </div>

      <aside class="recap-controls">
        <div class="rc-ctrl-section">
          <div class="rc-ctrl-label"><span>视觉模板库</span><span class="sub">6 套高定主题</span></div>
          <div class="rc-tpl-grid">
            ${RECAP_TEMPLATES.map((t) => `
              <button class="rc-tpl-chip ${recapState.template === t.id ? "active" : ""}" onclick="setRecapTemplate('${t.id}')">
                <div class="rc-tpl-swatch" style="background:${t.swatch}"></div>
                <div class="rc-tpl-name">${_rcEsc(t.name)}</div>
                <div class="rc-tpl-desc">${_rcEsc(t.desc)}</div>
              </button>`).join("")}
          </div>
        </div>

        <div class="rc-ctrl-section">
          <div class="rc-ctrl-label"><span>卡片版式比例</span><span class="sub">适配朋友圈 / 群聊 / 桌面</span></div>
          <div class="rc-fmt-row">
            ${RECAP_FORMATS.map((f) => `
              <button class="rc-fmt-btn ${recapState.format === f.id ? "active" : ""}" onclick="setRecapFormat('${f.id}')">
                <strong>${f.name}</strong>
                <span>${f.ratio}</span>
              </button>`).join("")}
          </div>
        </div>

        ${top5.length ? `
          <div class="rc-ctrl-section">
            <div class="rc-ctrl-label"><span>背景英雄原画</span><span class="sub">${_rcEsc(_resolveBackdropArt(data, false).label)}</span></div>
            <div class="rc-hero-picker">
              ${top5.map((c, idx) => `
                <button class="rc-hero-pick ${!recapState.selectedSkinId && recapState.heroIdx === idx ? "active" : ""}" title="${_rcEsc(c.name)} (${c.games}局 · ${c.winRate}%胜率)" onclick="setRecapHeroIdx(${idx})">
                  <img src="${_rcEsc(c.iconUrl)}" alt="" />
                </button>`).join("")}
            </div>
          </div>` : ""}

        ${(data.wardrobe?.featuredSkins || []).length ? `
          <div class="rc-ctrl-section">
            <div class="rc-ctrl-label"><span>已拥有珍藏皮肤</span><span class="sub">共 ${data.wardrobe.totalOwnedSkins} 款 · ${data.wardrobe.live ? "点击切换" : "离线显示英雄原画"}</span></div>
            <div class="rc-skin-strip">
              ${data.wardrobe.featuredSkins.slice(0, 10).map((sk) => `
                <button class="rc-skin-chip ${recapState.selectedSkinId === sk.id ? "active" : ""}" title="${_rcEsc(sk.skinName)} (${_rcEsc(sk.championName)} · ${sk.games}局)" onclick="setRecapSkin(${sk.id})">
                  ${_renderSkinChipImage(sk)}
                  <div class="rc-skin-chip-txt">
                    <div class="rc-skin-chip-name">${_rcEsc(sk.skinName)}</div>
                    <div class="rc-skin-chip-sub">${_rcEsc(sk.championName)} · ${sk.games}局</div>
                  </div>
                </button>`).join("")}
            </div>
          </div>` : ""}

        <div class="rc-ctrl-section">
          <div class="rc-ctrl-label"><span>自定义卡片金句</span><span class="sub">留空使用自动生成</span></div>
          <input class="rc-input" type="text" maxlength="48"
            value="${_rcEsc(recapState.customQuote)}"
            placeholder="${_rcEsc(data.persona.tagline)}"
            oninput="onRecapQuoteInput(this.value)" />
        </div>

        <div class="rc-ctrl-section">
          <div class="rc-ctrl-label"><span>元素与特效开关</span></div>
          <div class="rc-toggles">
            <label class="rc-toggle"><input type="checkbox" ${recapState.showDuo ? "checked" : ""} onchange="setRecapToggle('showDuo', this.checked)" />展示灵魂搭子</label>
            <label class="rc-toggle"><input type="checkbox" ${recapState.showTag ? "checked" : ""} onchange="setRecapToggle('showTag', this.checked)" />显示 #编号</label>
            <label class="rc-toggle"><input type="checkbox" ${recapState.holoFx ? "checked" : ""} onchange="setRecapToggle('holoFx', this.checked)" />3D 全息炫光</label>
          </div>
        </div>

        <div class="rc-export-bar">
          <button class="rc-btn-primary" ${recapState.exporting ? "disabled" : ""} onclick="exportRecapImage('save')">
            ${_rcIcon("download", 15)}<span>${recapState.exporting ? "正在渲染超清海报…" : "保存高清 PNG 分享卡"}</span>
          </button>
          <div class="rc-export-subrow">
            <button class="rc-btn-sec" ${recapState.exporting ? "disabled" : ""} onclick="exportRecapImage('copy')">${_rcIcon("copy", 13)}<span>复制发微信/QQ</span></button>
            <button class="rc-btn-sec" onclick="openRecapExportFolder()">${_rcIcon("folder", 13)}<span>打开导出目录</span></button>
          </div>
        </div>
      </aside>
    </div>`;
}

/* ----------------------------------------------------------------------------
   3D 鼠标追踪全息倾角交互
   ---------------------------------------------------------------------------- */
function _bindRecapCardTilt() {
  const card = document.getElementById("rc-preview-card");
  const stage = document.getElementById("rc-stage-3d");
  if (!card) return;

  // 若 16:9 横幅宽于当前展台，按比例整体 zoom 缩放，彻底避免内部网格挤压裁切
  if (stage && recapState.format === "banner") {
    const availW = Math.max(320, stage.clientWidth - 8);
    const ratio = Math.min(1, availW / 760);
    card.style.zoom = ratio < 0.99 ? String(ratio.toFixed(3)) : "";
  } else {
    card.style.zoom = "";
  }

  let rafId = 0;
  let nextX = 0;
  let nextY = 0;
  let active = false;

  const apply = () => {
    rafId = 0;
    if (!active) return;
    const rx = (0.5 - nextY) * 14;
    const ry = (nextX - 0.5) * 16;
    card.style.setProperty("--rx", `${rx.toFixed(2)}deg`);
    card.style.setProperty("--ry", `${ry.toFixed(2)}deg`);
    card.style.setProperty("--mx", `${(nextX * 100).toFixed(1)}%`);
    card.style.setProperty("--my", `${(nextY * 100).toFixed(1)}%`);
    card.style.setProperty("--holo-opacity", "1");
  };

  card.onpointerenter = () => {
    active = true;
    card.classList.remove("is-resting");
  };
  card.onpointermove = (ev) => {
    const rect = card.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    nextX = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
    nextY = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
    if (!rafId) rafId = requestAnimationFrame(apply);
  };
  card.onpointerleave = () => {
    active = false;
    card.classList.add("is-resting");
    card.style.setProperty("--rx", "0deg");
    card.style.setProperty("--ry", "0deg");
    card.style.setProperty("--holo-opacity", "0");
  };
}

/* 手动回顾。只有明确的导航或开团手势才能改变当前阅读位置。 */
let _cinema = null;
function _stopStoryDirector() {
  _cinema?.dispose();
  _cinema = null;
}
function stepRecapStory(delta) {
  _cinema?.move(delta);
}
function toggleRecapStoryMute() {
  _cinema?.mute();
}

function _rcAwardIcon(row) {
  return row.iconUrl ? `<img src="${_rcEsc(row.iconUrl)}" alt="" loading="lazy">` : "";
}

function _rcHeroAwards(ch) {
  function board(title, subtitle, rows, mvp) {
    return `<section class="rc-award">
      <h3>${title}</h3><p>${subtitle}</p>
      ${rows?.length ? rows.map((c, i) => `
        <div class="rc-ranking">
          <i>0${i + 1}</i>${_rcAwardIcon(c)}
          <div><b>${_rcEsc(c.name)}</b><small>${mvp ? `${c.scoredGames} 局有评分 · MVP 率 ${(100 * c.mvp / c.scoredGames).toFixed(1)}%` : `${c.wins} 胜 ${c.games - c.wins} 负 · KDA ${c.kda}`}</small></div>
          <strong>${mvp ? `${c.mvp} 次` : `${c.winRate}%`}</strong>
        </div>`).join("") : `<p class="rc-award-empty">${mvp ? "这段时间还没有胜方 MVP 记录" : "还没有英雄达到出场门槛"}</p>`}
    </section>`;
  }
  return `<div class="rc-award-pair">
    ${board("拿手英雄 · 胜率榜", `本期出场至少 ${ch.minGames} 局，胜率相同时场次多的在前`, ch.winLeaders, false)}
    ${board("全场焦点 · MVP 榜", "按本地复盘评分，完整 5v5 胜方队内第一计一次", ch.mvpLeaders, true)}
  </div>`;
}

function _rcLoadout(p, common = []) {
  const augments = (p.augments || []).map((a,i) =>
    `<span class="rc-rune ${common.includes(a.name) ? "is-shared" : ""}" data-common="${common.indexOf(a.name)}"
      style="--order:${i};--tier:${({棱彩:"#dd94ff",黄金:"#ffda82",白银:"#b7d5e9"})[a.rarity] || "#9debed"}" title="${_rcEsc(a.rarity)}">
      ${_rcAwardIcon(a)}${_rcEsc(a.name)}</span>`).join("");
  const items = (p.items || []).map((item,i) => `<span style="--order:${i}" title="${_rcEsc(item.name)}">
    ${_rcAwardIcon(item) || _rcEsc(item.name)}</span>`).join("");
  return `<span class="rc-loadout">
    <span class="rc-loadout-row"><small>海克斯</small>${augments || "暂无记录"}</span>
    <span class="rc-loadout-row rc-final-items"><small>出装</small>${items || "暂无记录"}</span>
  </span>`;
}

function _rcShowdown({ peak, unusual }) {
  if (!peak || !unusual) return "";
  const common = (peak.augments || []).map(a => a.name)
    .filter(name => unusual.augments?.some(a => a.name === name));
  const scale = Math.max(1, peak.damage || 0, unusual.damage || 0);
  const count = unusual.rareItems?.length || 0;
  const trick = unusual.rareItems?.some(item => item.id === 3089)
    ? `给${_rcEsc(unusual.championName)}买了顶大帽子` : "解锁了隐藏出装";
  const punchline = unusual.damage > peak.damage ? "整活归整活，伤害还真让队友打赢了。" :
    common.length ? `都拿了「${_rcEsc(common[0])}」，你刷新了伤害纪录，队友${trick}。` :
    `${_rcEsc(peak.championName)}在刷新伤害纪录，${_rcEsc(unusual.championName)}在给商店写攻略。`;
  function card(p, key, label) {
    return `<button type="button" class="rc-duel-card" aria-haspopup="dialog"
      onclick="openRecapMatch('${key}')" aria-label="查看${_rcEsc(p.championName)}本局战绩">
      <span class="rc-duel-art">
        ${p.splashUrl ? `<img src="${_rcEsc(p.splashUrl)}" alt="">` : ""}
        <span class="rc-duel-info">
          <span class="rc-duel-kicker">${label}</span>
          <b>${_rcEsc(p.championName)}</b>
          <span>${_rcEsc(p.name)} · ${p.win ? "胜利" : "落败"} · ${_rcEsc(p.kda)}</span>
          <strong><span data-damage="${p.damage ?? ""}">${p.damage == null ? "—" : _rcFmtNum(p.damage)}</span> <small>对英雄伤害</small></strong>
          <span class="rc-duel-meter"><i style="width:${100 * (p.damage || 0) / scale}%"></i></span>
          <span>${_rcEsc(p.date)}　${_rcEsc(p.mode)} · ${_rcEsc(p.durationText)}</span>
        </span>
      </span>
      ${_rcLoadout(p, common)}
      <span class="rc-duel-link">查看本局战绩　→</span>
    </button>`;
  }
  return `<section class="rc-duel">
    <div class="rc-duel-sides">
      ${card(peak, "peak", "单局最高输出")}
      ${card(unusual, "unusual", "商店整活奖")}
      <svg class="rc-duel-bolt" viewBox="0 0 90 220" aria-hidden="true">
        <path d="M58 0 31 75 48 71 32 121 54 110 29 186 48 175 35 220"/>
      </svg>
      <svg class="rc-duel-links" aria-hidden="true"></svg>
    </div>
    <p>${common.length ? `<b>${peak.gameId === unusual.gameId ? "同局默契" : "隔空默契"}</b>　` : ""}${punchline}
      ${count ? `<small>${_rcEsc(unusual.championName)}的 ${count} 件罕见成装，其他 ${unusual.referenceGames} 局同英雄记录里各自出场率都不超过 5%。</small>` : ""}</p>
  </section>`;
}

// 根据实际换行位置连接同名强化，弧线走在图标下方。
function _rcAnimateDuel(host, reduced) {
  const duel = host.querySelector(".rc-duel-sides");
  if (!duel) return;
  const links = duel.querySelector(".rc-duel-links");
  const drawLinks = () => {
    const box = links.getBoundingClientRect();
    const [left, right] = duel.querySelectorAll(".rc-duel-card");
    links.replaceChildren();
    if (!box.width || left.offsetTop !== right.offsetTop) return;
    for (const node of left.querySelectorAll(".is-shared")) {
      const peer = right.querySelector('[data-common="' + node.dataset.common + '"]');
      if (!peer) continue;
      const at = el => {
        const r = el.getBoundingClientRect();
        return [r.left - box.left + r.width / 2, r.bottom - box.top + 3];
      };
      const [x, y] = at(node), [X, Y] = at(peer);
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", `M${x} ${y} C${x+20} ${y+8} ${X-20} ${Y+8} ${X} ${Y}`);
      links.append(path);
    }
  };
  const observer = new ResizeObserver(drawLinks);
  observer.observe(duel);
  const onStamp = event => {
    if (event.target.classList.contains("is-shared")) drawLinks();
  };
  duel.addEventListener("animationend", onStamp);
  let frame;
  if (!reduced) {
    const nums = [...duel.querySelectorAll("[data-damage]")].filter(el => el.dataset.damage);
    const start = performance.now() + 410;
    function count(now) {
      const u = Math.min(1, Math.max(0, (now - start) / 1050));
      for (const n of nums) n.textContent = _rcFmtNum(Math.round(Number(n.dataset.damage) * (1 - (1-u)**3)));
      if (u < 1) frame = requestAnimationFrame(count);
      else drawLinks();
    }
    count(performance.now());
  }
  return () => {
    observer.disconnect();
    duel.removeEventListener("animationend", onStamp);
    cancelAnimationFrame(frame);
  };
}

function _rcFunPage(list) {
  if (!list?.length) return "";
  const quips = {
    deaths:"泉水的地砖，闭着眼都能数清。", unusual:"推荐出装看了都想点个问号。",
    svp:"队伍输了，评分没输。", tank:"技能往这儿扔，队友还要输出。", kp:"团战结束了，导航还在规划路线。",
    support:"队友的第二条命，记在你的账上。", obsession:"再来一把，这次一定。", night:"说好最后一把，又点了开始。"
  };
  return `<section class="rc-fun"><h2>年度抽象大赏</h2>
    <p>${list.length} 项提名　·　点开任意奖项，回到那一局</p>
    <div class="rc-fun-grid">${list.map((a,i) => `<button type="button" class="rc-fun-card" style="--order:${i}"
      aria-haspopup="dialog" onclick="openRecapMatch(${i})">
      ${a.splashUrl ? `<img loading="lazy" src="${_rcEsc(a.splashUrl)}" alt="">` : ""}
      <span class="rc-fun-title">${_rcEsc(a.title)}</span><b>${_rcEsc(a.value)}</b>
      <span>${_rcEsc(a.championName)} · ${_rcEsc(a.kda)}</span>
      <small>${_rcEsc(a.note)}</small><em>${_rcEsc(quips[a.key])}</em>
      <span class="rc-fun-date">${_rcEsc(a.date)}　查看战绩 →</span>
    </button>`).join("")}</div></section>`;
}

async function openRecapMatch(key) {
  const awards = recapState.data?.awards;
  const fun = Number.isInteger(key);
  const p = fun ? awards?.fun?.[key] : awards?.[key];
  if (!p?.gameId || document.getElementById("rc-match")) return;
  const dialog = document.createElement("dialog");
  dialog.id = "rc-match";
  dialog.setAttribute("aria-label", "本局战绩");
  dialog.innerHTML = `<header><strong>${_rcEsc(p.championName)} · 本局战绩</strong>
    <span>${_rcEsc(p.date)}　${_rcEsc(p.mode)} · ${_rcEsc(p.durationText)}</span>
    <form method="dialog"><button class="btn">${fun ? "返回大赏" : "返回对比"} ×</button></form></header>
    ${_rcLoadout(p)}<div class="rc-match-body" role="status">正在读取本局战绩…</div>`;
  const host = document.getElementById("rc-story-shell") || document.querySelector(".recap-root");
  if (!host) return;
  host.append(dialog);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.showModal();
  const body = dialog.querySelector(".rc-match-body");
  try {
    const detail = await api().review_from_game(p.gameId);
    if (!dialog.open) return;
    if (!detail?.ok || !detail.rows?.length || String(detail.match?.matchId) !== String(p.gameId))
      throw new Error(detail?.error || "本地没有这局战绩");
    const playerIndex = detail.rows.findIndex(r => p.puuid ? r.puuid === p.puuid :
      r.championId === p.championId && r.name === p.name);
    body.innerHTML = renderScoreboardHtml(detail, { playerIndex, readOnly: true });
  } catch (error) {
    body.textContent = "读取战绩失败，" + (error.message || "请稍后再试");
  }
}

function _rcTeamAwards(awards) {
  const { lowest, unusual, conversions = {}, utility = [] } = awards;
  const teammate = p => `<div class="rc-ranking">${_rcAwardIcon(p)}
    <div><b>${_rcEsc(p.name)}</b><small>${_rcEsc(p.championName)} · ${_rcEsc(p.date)}</small></div>
    <strong>${_rcEsc(p.kda)}<small>${p.win ? "胜利" : "落败"}</small></strong>
  </div>`;
  const record = row => row.games ? `${row.winRate}% <small>${row.wins} 胜 ${row.games - row.wins} 负</small>` : "暂无样本";
  const gear = utility.map(item => {
    const { personal, withItem, withoutItem } = item;
    const bow = item.id === 3033;
    const context = withItem.perMinute != null && withoutItem.perMinute != null
      ? `对手每分钟${bow ? "总治疗" : "给队友的护盾"}　出装组 ${_rcFmtNum(withItem.perMinute)} / 未出组 ${_rcFmtNum(withoutItem.perMinute)}`
      : "对手数据不足，暂不比较";
    return `<section class="rc-award">
      <h3>${_rcAwardIcon(item)}${_rcEsc(item.name)} · ${bow ? "重伤弓" : "破盾"}</h3>
      <div class="rc-gear-stat"><span>个人出装</span><b>${record(personal)}</b></div>
      <div class="rc-gear-stat"><span>全场出装</span><b>${record(withItem)}</b></div>
      <div class="rc-gear-stat"><span>全场未出</span><b>${record(withoutItem)}</b></div>
      <p>${context}</p>
    </section>`;
  }).join("");
  return `${_rcShowdown(awards)}
  <div class="rc-award-pair">
    <section class="rc-award">
      <h3>峡谷迷路奖</h3>
      ${lowest ? `${teammate(lowest)}
        <p>本地复盘评分 <b>${lowest.score}</b>，${awards.scoredGames} 局可评分的 5v5 中，队友单局最低。</p>
        <p>${lowest.win ? "人还在找团战，队友已经把对面基地推了。" : "这把的高光，可能在下一局。"}</p>`
        : "<p>没有评分完整的 5v5 对局，本期免于提名。</p>"}
    </section>
    ${awards.hexGames ? `<section class="rc-award">
      <h3>${awards.peak ? "这套出装有多罕见？" : "商店整活奖"}</h3>
      ${unusual ? `${awards.peak ? "" : teammate(unusual)}
        <div class="rc-rare-items">${unusual.rareItems.map(item => `<span>${_rcAwardIcon(item)}${_rcEsc(item.name)} <b>${item.count}/${unusual.referenceGames}</b></span>`).join("")}</div>
        <p>同英雄其他对局里，这几件装备的出场率都不超过 5%。</p>`
        : "<p>至少需要 10 局同英雄对照和两件罕见成装，本期无人入选。</p>"}
      <p>已排除物转法 ${conversions.toMagic || 0} 人次、法转物 ${conversions.toPhysical || 0} 人次，重伤和破盾装不计。</p>
    </section>` : ""}
  </div>
  ${gear ? `<h3 class="rc-award-heading">团队装胜率 <small>海克斯大乱斗 · ${awards.hexGames} 局</small></h3>
    <div class="rc-award-pair">${gear}</div>
    <p class="rc-award-note">按双方终局背包计人次，治疗和护盾均值只用记录完整的对局。看不到买装备时的局势，胜率差不能说明装备效果。</p>` : ""}`;
}

function _renderStoryView(data) {
  const skins = data.wardrobe?.featuredSkins || [];
  const iconButton = (id, title, icon, action) =>
    `<button type="button" id="${id}" title="${title}" aria-label="${title}" onclick="${action}">${_rcIcon(icon, 18)}</button>`;
  return `<div class="rc-story-shell" id="rc-story-shell" role="region" aria-label="海斗冰桥互动回顾">
    <canvas id="rc-film" width="1600" height="900" aria-label="年度回顾画面"></canvas>
    <div id="rc-fun-page" hidden>${_rcFunPage(data.awards?.fun)}</div>
    <div id="rc-laurels" role="group" aria-label="英雄殿堂" hidden></div>
    <div class="rc-cinema-hud">
      <span id="rc-scene-label" aria-live="polite">${RECAP_STORY_LABELS[recapState.storyStep]}</span>
      <span id="rc-place"></span><span class="rc-film-period">${_rcEsc(data.meta.periodLabel)}</span>
      <button id="rc-route-open" type="button" aria-haspopup="dialog">路线地图</button>
      <button id="rc-film-report" type="button" onclick="setRecapView('bento')">完整战报</button>
      ${iconButton("rc-story-mute-btn", "切换声音", recapState.storyMuted ? "mute" : "volume", "toggleRecapStoryMute()")}
      ${iconButton("rc-film-expand", "全屏", "expand", "toggleRecapOsFullscreen()")}
      ${iconButton("rc-film-exit", "退出回顾 (Esc)", "close", "exitRecapCinema()")}
    </div>
    <dialog id="rc-route-map" aria-label="探索路线">
      <section><header><strong>探索路线</strong><span>点选地点前往　·　金色标记为当前位置</span><button id="rc-route-close" type="button">返回场景 ×</button></header><div class="rc-atlas"></div></section>
    </dialog>
    <dialog id="rc-awards" aria-labelledby="rc-awards-title">
      <header><strong id="rc-awards-title"></strong><button id="rc-awards-close" type="button">返回场景 ×</button></header>
      <div class="rc-awards-body"></div>
    </dialog>
    <div class="rc-film-tools">
      <button hidden id="rc-awards-open" type="button" aria-haspopup="dialog"></button>
      <div hidden id="rc-film-roll">
        <span aria-live="polite" id="rc-pick-summary"></span>
        <button id="rc-reroll" type="button">${_rcIcon("refresh", 15)} 换一批</button>

      </div>
      <button hidden id="rc-film-roster" type="button">下一位英雄</button>

      <button hidden id="rc-wardrobe-open" aria-expanded="false">切换珍藏皮肤</button>
      <div hidden id="rc-film-skins" class="rc-skin-strip">
       ${skins
         .map(
           (
             sk,
           ) => `<button class="rc-skin-chip" data-skin-id="${Number(sk.id)}" onclick="setRecapSkin(${Number(sk.id)})">
        ${_renderSkinChipImage(sk)}<span class="rc-skin-chip-txt"><span class="rc-skin-chip-name">${_rcEsc(sk.skinName)}</span></span>
       </button>`,
         )
         .join("")}
      </div>
      <div hidden id="rc-film-hint" role="status"></div>
      <button id="rc-film-explore" hidden type="button">返回纪录</button>
      <button hidden id="rc-film-duo" onclick="makeRecapForDuo()">为队友做回顾卡</button>
      <button hidden id="rc-film-charge">按住蓄力，松开发射</button>
      <div hidden id="rc-film-end">
        <button id="rc-encore">重播谢幕</button>
        <button id="rc-film-save">保存分享卡</button>
        <button class="primary" onclick="exitRecapCinema()">定制分享卡</button>
        <button onclick="setRecapView('bento')">完整战报</button>
        <button id="rc-restart">从头回顾</button>
      </div>
    </div>
    <div class="rc-cinema-footer">
      <button id="rc-film-prev" onclick="stepRecapStory(-1)" title="上一步 (←)">←　上一步</button>
      <div class="rc-route">
        <span id="rc-film-tip"></span>
        <div class="rc-film-track" role="group" aria-label="跳转步骤"></div>
      </div>
      <span id="rc-film-count"></span>
      <button id="rc-film-next" onclick="stepRecapStory(1)">下一步　→</button>
    </div>
  </div>`;
}

function _mountStoryDirector(data) {
  _stopStoryDirector();
  const shell = document.getElementById("rc-story-shell");
  if (!shell || typeof requestAnimationFrame !== "function") return;
  const $ = (id) => shell.querySelector("#rc-" + id);
  const canvas = $("film"),
    charge = $("film-charge"),
    mute = $("story-mute-btn");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const renderer = RecapFilm.create(canvas, data, reduced);
  const control = renderer.control,
    roster = data.champions.top5,
    picks = data.augments.topAugments || [];
  const stops = renderer.stops;
  const events = new AbortController();
  const on = (el, name, fn) => el.addEventListener(name, fn, { signal: events.signal });

  const wardrobe = $("film-skins"),
    hint = $("film-hint"),
    wardrobeBtn = $("wardrobe-open");
  const nav = shell.querySelector(".rc-film-track");
  const track = stops.map((row, i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.title = row.place + " · " + row.label;
    button.setAttribute("aria-label", row.label);
    button.append(document.createElement("i"));
    on(button, "click", () => go(i, i < position ? "back" : "step"));
    return button;
  });
  nav.replaceChildren(...track);
  const mapDialog = $("route-map"),
    openMap = $("route-open");
  const places = RecapWorld.places;
  const atlas = mapDialog.querySelector(".rc-atlas");
  atlas.style.backgroundImage =
    'linear-gradient(#04132958,#020c2080),url("' + RecapWorld.asset(data, "atlas") + '")';
  const coords = stops.map((row) => row.coords || places[row.zone]);
  const path = coords
    .map(([x, y], i) =>
      i === 0
        ? "M" + x + " " + y
        : `C${(coords[i - 1][0] + x) / 2} ${coords[i - 1][1]},${(coords[i - 1][0] + x) / 2} ${y},${x} ${y}`,
    )
    .join(" ");
  atlas.innerHTML = `<svg aria-hidden="true" viewBox="0 0 1100 680" preserveAspectRatio="none">
  <path d="${path}" stroke="#051019" stroke-width="18" fill="none"/>
  <path d="${path}" stroke="#38677d" stroke-width="10" fill="none"/>
  <path d="${path}" stroke="#f4da96" stroke-width="2.5" stroke-dasharray="6 7" fill="none"/>
  </svg>`;
  const markers = stops.map((row, i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.style.left = coords[i][0] / 11 + "%";
    button.style.top = coords[i][1] / 6.8 + "%";
    button.innerHTML = `<b>${String(i + 1).padStart(2, "0")}</b><strong>${row.place}</strong><small>${row.label}</small>`;
    const thumbnail = button.querySelector("b");
    thumbnail.style.backgroundImage = 'url("' + RecapWorld.asset(data, row.zone) + '")';
    thumbnail.dataset.number = thumbnail.textContent;
    thumbnail.textContent = "";
    on(button, "click", () => {
      mapDialog.close();
      go(i, i < position ? "back" : "step");
    });
    mapDialog.querySelector(".rc-atlas").append(button);
    return button;
  });
  on(openMap, "click", () => {
    cancel();
    mapDialog.showModal();
    markers[position].focus({ preventScroll: true });
    cue("inspect");
  });
  on($("route-close"), "click", () => mapDialog.close());
  on(mapDialog, "close", () => paint());
  on(mapDialog, "click", (e) => {
    if (e.target === mapDialog) mapDialog.close();
  });
  const awardDialog = $("awards"), awardButton = $("awards-open");
  let stopDuel;
  function showPanel(title, html) {
    $("awards-title").textContent = title;
    awardDialog.querySelector(".rc-awards-body").innerHTML = html;
    awardDialog.showModal();
    awardDialog.scrollTop = 0;
    stopDuel = _rcAnimateDuel(awardDialog, reduced);
    cue(stopDuel ? "impact" : "inspect");
  }
  on(awardButton, "click", () => {
    showPanel(awardButton.textContent, current.scene === 3 ? _rcHeroAwards(data.champions) :
      current.scene === 6 ? _rcShowdown(data.awards) : _rcTeamAwards(data.awards));
  });
  on($("awards-close"), "click", () => awardDialog.close());
  on(awardDialog, "close", () => { stopDuel?.(); stopDuel = null; paint(); });
  const months = (data.rhythm?.monthly || []).slice(-12);
  const laurels = $("laurels");
  renderer.honors.forEach(({label}, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = label;
    on(btn, "click", () => {
      control.honor = i;
      control.hero = 0;
      control.heroStart = nowTime();
      pulse(286, -124, "crown");
    });
    laurels.append(btn);
  });

  const indexFor = (scene) =>
    Math.max(
      0,
      stops.findIndex((row) => row.scene === scene),
    );
  let position = indexFor(recapState.storyStep),
    current = stops[position];
  let af = 0,
    disposed = false,
    previous = null,
    arrival = 0,
    startRoad = position,
    road = position,
    span = 1.52,
    holding = null,
    flight = null,
    flash = null,
    epoch = performance.now(),
    lastDraw = 0;
  const nowTime = () => (performance.now() - epoch) * 0.001;
  let finaleStart = 0, scoredFinale = false;
  function encore(delay = 0) {
    finaleStart = nowTime() + delay;
    scoredFinale = false;
    paint();
  }
  const cue = (kind) => {
    if (!recapState.storyMuted)
      RecapAudio.unlock().then((ok) => {
        if (ok && !disposed && !recapState.storyMuted) RecapAudio.cue(kind);
      });
  };
  function size() {
    const w = shell.clientWidth || 1600,
      h = shell.clientHeight || 900;
    const ratio = Math.min(window.devicePixelRatio || 1, 1920 / w, 1080 / h);
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    paint();
  }
  const resize = new ResizeObserver(size);
  function updateUi() {
    const index = current.scene,
      side = current.side;
    const detail = control.detail != null;
    const next = stops[position + 1];
    shell.dataset.stop = String(position);
    $("fun-page").hidden = !current.fun;
    laurels.hidden = index !== 3 || !wardrobe.hidden || renderer.honors.length < 2;
    [...laurels.children].forEach((btn,i) => btn.setAttribute("aria-pressed", String(i === control.honor)));
    $("scene-label").textContent = current.label;
    $("place").textContent = current.place;
    $("film-count").textContent = String(position + 1).padStart(2, "0") + " / " + stops.length;
    $("film-prev").disabled = position === 0;
    const primary = $("film-next");
    primary.hidden = !next;
    primary.disabled = !!flight || !!holding;
    primary.textContent =
      index === 3 && roster.length
        ? "锁定出战   →"
        : index === 4 && picks.length
          ? "装配强化   →"
          : index === 6 && !side
            ? "直接击破   →"
            : index === 0
              ? "踏上冰桥   →"
              : "下一步   →";
    if (next && index !== 0 && index !== 3 && index !== 4 && (index !== 6 || side))
      primary.textContent = "前往" + next.place + "   →";
    primary.title = next ? "前往" + next.place + " · " + next.label + "  (→)" : "";
    track.forEach((el, i) => {
      if (i === position) markers[i].setAttribute("aria-current", "location");
      else markers[i].removeAttribute("aria-current");
      el.classList.toggle("is-past", i < position);
      if (i === position) el.setAttribute("aria-current", "step");
      else el.removeAttribute("aria-current");
    });
    const tips = [
      "点击召唤师徽记，踏上冰桥",
      side ? "星体越大，场次越多。点选星体，打开当月战报" : "点选定位条，查看出场占比",
      side ? "点选亮起的冰砖，查看当天战绩" : "点选时刻，查看这一小时的胜负",
      "点选头像，更换出战英雄",
      "点选符文，再装配强化",
      side ? "点选月份，查看同队胜率" : "",
      side ? "" : "拖动调整弹道，松手击碎水晶",
      current.fun ? "点选奖项，查看本局战绩" : detail ? "" : data.records?.length > 1 ? "点选战旗，查看当局战绩和强化" : "",
      "",
    ];
    if (
      (index === 3 && roster.length < 2) ||
      (index === 4 && !picks.length) ||
      (index === 1 && side && !data.rhythm?.monthly?.length)
    )
      tips[index] = "";
    $("film-tip").textContent = flight ? "" : tips[index];
    $("film-explore").hidden = !detail;
    $("film-roster").hidden = index !== 3 || roster.length < 2 || !wardrobe.hidden;
    const showDuel = index === 6 && side && data.awards?.peak && data.awards?.unusual;
    awardButton.hidden = !data.awards || !wardrobe.hidden || !!flight ||
      !(index === 3 || showDuel || (index === 5 && !side && (data.awards.scoredGames || data.awards.hexGames)));
    awardButton.textContent = index === 3 ? "胜率榜与 MVP 榜" : showDuel ? "最高输出 VS 整活队友" :
      data.awards?.hexGames ? "队友趣事与团队装" : "队友趣事";
    $("film-roll").hidden = index !== 4 || !picks.length;
    $("reroll").hidden = picks.length <= 3;
    const pick = picks[control.page * 3 + control.focus];
    $("pick-summary").textContent =
      pick?.wins != null
        ? pick.name + "  ·  " + pick.wins + " 胜 " + (pick.games - pick.wins) + " 负"
        : pick?.name || "";
    charge.hidden = index !== 6 || side || !!flight;
    wardrobeBtn.hidden = index !== 3 || !data.wardrobe?.featuredSkins?.length;
    $("film-duo").hidden = index !== 5 || side || !data.social?.bestDuo?.puuid;
    $("film-end").hidden = index !== 8;
    $("encore").hidden = reduced;
    $("film-report").hidden = index === 8;
  }
  function paint() {
    if (disposed || mapDialog.open || awardDialog.open) return;
    const now = nowTime();
    const progress = previous && !reduced ? Math.min(1, (now - arrival) / span) : 1;
    if (progress >= 1) previous = null;
    shell.classList.toggle("rc-traveling", progress < 0.68);
    const elapsed = flight ? now - flight.start : 0;
    let local = flight ? Math.min(8.95, 4.54 + elapsed + 0.85 * Math.max(0, elapsed - 0.7)) : current.time;
    if (current.scene === 8) {
      const age = now - finaleStart;
      if (!reduced) local = Math.min(current.time, Math.max(0, age));
      if (age >= 0 && !scoredFinale && !recapState.storyMuted) {
        scoredFinale = true;
        RecapAudio.play(8, local);
      }
    }
    const v = flight ? Math.min(1, Math.max(0, (elapsed - 0.16) / 0.88)) : progress;
    const start = flight ? position - 1 : startRoad;
    road = start + (position - start) * v * v * (3 - 2 * v);
    renderer.draw(current.scene, local, {
      road,
      startRoad,
      now: reduced ? 0 : now,
      progress,
      previous,
      current,
      flash: reduced ? null : flash,
      charging: !!holding,
    });
  }
  function tick(now) {
    if (disposed) return;
    if (!shell.isConnected || state.tab !== "recap" || recapState.view !== "story") {
      _stopStoryDirector();
      return;
    }
    if (document.hidden) return;
    if (holding) {
      const amount = Math.min(1, Math.max(0, (now - holding.start) / 1150));
      control.force = amount;
      if (!recapState.storyMuted) RecapAudio.charge(amount);
      charge.style.setProperty("--charged", Math.round(amount * 100) + "%");
      charge.textContent = amount === 1 ? "松开发射" : "蓄力 " + Math.round(amount * 100) + "%";
    }
    if (flight) {
      const age = nowTime() - flight.start;
      if (age > 0.66 && !flight.hit) {
        cue("impact");
        flight.hit = true;
      }
      if (age >= 2.72) {
        flight = null;
        updateUi();
      }
    }
    if (flash && nowTime() - flash.at > 1) flash = null;
    const animate = previous || holding || flight || flash;
    if ((!reduced || animate) && now - lastDraw >= (animate ? 14 : 41)) {
      lastDraw = now;
      paint();
    }
    af = requestAnimationFrame(tick);
  }
  function cancel() {
    if (!holding) return;
    holding = null;
    control.force = undefined;
    control.aimX = control.aimY = undefined;
    RecapAudio.stop();
    charge.style.removeProperty("--charged");
    charge.textContent = "按住蓄力，松开发射";
    updateUi();
    paint();
  }
  function go(target, kind = "step") {
    if (disposed || target < 0 || target >= stops.length) return;
    cancel();
    const before = current;
    if (target === position && kind !== "restart" && control.detail == null && !flight) return;
    if (flight || before.scene === 8) RecapAudio.stop();
    flight = null;
    flash = null;
    if (kind === "restart")
      Object.assign(control, {
        hero: 0,
        honor: 0,
        page: 0,
        focus: 0,
        date: null,
        month: null,
        role: null,
        hour: null,
        ledgerMonth: null,
      });
    Object.assign(control, { detail: null, aimX: undefined, aimY: undefined, force: undefined });
    wardrobe.hidden = true;
    wardrobeBtn.setAttribute("aria-expanded", "false");
    hint.hidden = true;
    startRoad = road;
    span = 1.52 + 0.14 * Math.max(0, Math.abs(target - startRoad) - 1);
    position = target;
    current = stops[target];
    control.hoverMonth = null;
    previous =
      before !== current && kind !== "restart"
        ? { ...before, inTransit: Math.abs(startRoad - before.station) > 0.06 }
        : null;
    arrival = nowTime();
    if (current.scene === 3) control.heroStart = arrival + span * .75;
    if (current.scene === 8) {
      finaleStart = arrival + (reduced ? 0 : span * .78);
      scoredFinale = false;
    }
    recapState.storyStep = current.scene;
    updateUi();
    paint();
    cue(current.fun ? "crown" : kind === "back" ? "back" : kind);
  }
  function move(delta) {
    if (delta < 0 && control.detail != null) {
      closeDetail();
      return;
    }
    if (delta > 0 && current.scene === 6 && !current.side) {
      launch();
      return;
    }
    if (delta > 0 && (holding || flight)) return;
    go(position + delta, delta < 0 ? "back" : [3, 4].includes(current.scene) ? "lock" : "step");
  }
  function toggleMute() {
    recapState.storyMuted = !recapState.storyMuted;
    mute.innerHTML = _rcIcon(recapState.storyMuted ? "mute" : "volume", 18);
    mute.title = recapState.storyMuted ? "开启声音" : "静音";
    if (recapState.storyMuted) RecapAudio.stop();
    else if (current.scene === 8) { scoredFinale = false; paint(); }
    else cue("inspect");
  }
  function point(e) {
    const box = canvas.getBoundingClientRect(),
      z = Math.min(box.width / 1280, box.height / 900);
    return [(e.clientX - box.left - box.width / 2) / z, (e.clientY - box.top - box.height / 2) / z];
  }
  function aim(e) {
    if (!holding || holding.id !== e.pointerId) return;
    const [x, y] = point(e);
    control.aimX = Math.max(-325, Math.min(325, x));
    control.aimY = Math.max(70, Math.min(250, y));
  }
  function begin(e) {
    if (mapDialog.open || holding || flight || current.scene !== 6 || current.side || e.button > 0) return;
    e.preventDefault();
    previous = null;
    if (e.pointerId != null) e.currentTarget.setPointerCapture(e.pointerId);
    holding = { start: performance.now(), id: e.pointerId };
    control.force = 0;
    if (e.currentTarget === canvas) aim(e);
    else {
      control.aimX = undefined;
      control.aimY = undefined;
    }
    if (!recapState.storyMuted) RecapAudio.unlock();
    updateUi();
  }
  function launch() {
    if (current.scene !== 6 || current.side || flight) return;
    const power = holding ? Math.max(0.12, control.force || 0) : 1;
    const { aimX, aimY } = control;
    cancel();
    Object.assign(control, { aimX, aimY });
    previous = null;
    control.force = power;
    current = stops[++position];
    recapState.storyStep = current.scene;
    flight = reduced ? null : { start: nowTime(), hit: false };
    cue(reduced ? "impact" : "fire");
    updateUi();
    paint();
  }
  function release(e) {
    if (holding && holding.id === e.pointerId) launch();
  }
  on(canvas, "pointermove", aim);
  for (const el of [canvas, charge]) {
    on(el, "pointerdown", begin);
    on(el, "pointerup", release);
    on(el, "pointercancel", cancel);
    on(el, "lostpointercapture", cancel);
  }
  on(charge, "contextmenu", (e) => e.preventDefault());
  on(window, "blur", cancel);
  on(document, "keydown", (e) => {
    if (
      e.code === "Space" &&
      current.scene === 6 &&
      !current.side &&
      (e.target === charge || e.target?.tagName !== "BUTTON")
    ) {
      if (!e.repeat) begin(e);
      e.preventDefault();
    }
  });
  on(document, "keyup", (e) => {
    if (e.code === "Space" && holding && holding.id == null) release(e);
  });
  on(wardrobeBtn, "click", () => {
    wardrobe.hidden = !wardrobe.hidden;
    wardrobeBtn.setAttribute("aria-expanded", String(!wardrobe.hidden));
    updateUi();
  });
  async function select(skin) {
    if (current.scene === 3) {
      control.hero = 0;
      control.honor = 0;
      updateUi();
    }
    const selected = skin.id;
    wardrobe
      .querySelectorAll("button")
      .forEach((btn) => btn.classList.toggle("active", Number(btn.dataset.skinId) === selected));
    const ok = await renderer.chooseSkin(skin);
    if (disposed || recapState.selectedSkinId !== selected) return;
    hint.hidden = current.scene !== 3;
    hint.textContent = ok
      ? (skin.championId === data.champions.top5[0]?.id ? "已切换原画" : "已应用至片尾收藏卡") +
        " · " +
        skin.skinName
      : "皮肤原画暂不可用，已使用英雄原画";
    paint();
  }
  function pulse(x, y, kind = "inspect") {
    flash = { x, y, at: nowTime(), kind };
    cue(kind);
    updateUi();
    paint();
  }
  function closeDetail() {
    control.detail = null;
    updateUi();
    paint();
    cue("back");
  }
  function changeHero(i) {
    if (!roster[i]) return;
    control.hero = i;
    control.honor = 0;
    control.heroStart = nowTime();
    pulse((i - (roster.length - 1) / 2) * 236 - 74, 232, "lock");
  }
  on($("film-explore"), "click", closeDetail);
  on($("film-roster"), "click", () => changeHero((control.hero + 1) % roster.length));
  on($("reroll"), "click", () => {
    control.page = (control.page + 1) % Math.ceil(picks.length / 3);
    control.focus = 0;
    pulse(0, -72, "roll");
  });
  on($("restart"), "click", () => go(0, "restart"));
  on($("encore"), "click", () => { RecapAudio.stop(); encore(); });
  on($("film-save"), "click", async () => {
    const btn = $("film-save");
    btn.disabled = true;
    btn.textContent = "生成中…";
    try { await exportRecapImage("save"); }
    finally { btn.disabled = false; btn.textContent = "保存分享卡"; }
  });
  on(canvas, "click", (e) => {
    if (flight || current.fun) return;
    const [x, y] = point(e),
      index = current.scene;
    if (index === 0) {
      if (Math.hypot(x - 309, y + 42) < 305) move(1);
      return;
    }
    if (index === 3 && Math.abs(y - 232) < 49) {
      changeHero(Math.round(x / 236 + (roster.length - 1) / 2));
      return;
    }
    if (index === 4 && Math.abs(y) < 208) {
      const n = Math.min(3, picks.length - control.page * 3),
        i = Math.round(x / 381 + (n - 1) / 2);
      if (i >= 0 && i < n) {
        control.focus = i;
        pulse((i - (n - 1) / 2) * 381, -82, "lock");
      }
      return;
    }
    if (renderer.inspect(index, current.time, x, y)) {
      if (index === 1 && current.side) {
        const month = months[control.ledgerMonth];
        if (month) {
          control.hoverMonth = null;
          showPanel(month.month.replace("-", " 年 ") + " 月 · 月度战报", _rcMonthReport(month));
          return;
        }
      }
      pulse(x, y);
    }
  });
  on(canvas, "pointermove", e => {
    if (current.scene !== 1 || !current.side) return;
    const [x,y] = point(e);
    const i = Math.round(x / Math.min(161, 1172 / Math.max(1, months.length)) + (months.length - 1)/2);
    const hover = y >= -175 && y <= 185 && months[i] ? i : null;
    if (control.hoverMonth !== hover) {
      control.hoverMonth = hover;
      if (reduced) paint();
    }
  });
  on(canvas, "pointerleave", () => { control.hoverMonth = null; if (reduced) paint(); });
  on(shell, "pointermove", (e) => {
    if (!reduced) {
      const [x, y] = point(e);
      control.x = x / 1550;
      control.y = y / 900;
    }
  });
  on(shell, "click", (e) => {
    if (e.detail > 0) e.target.closest("button")?.blur();
  });
  on(document, "visibilitychange", () => {
    cancelAnimationFrame(af);
    if (document.hidden) {
      cancel();
      RecapAudio.stop();
    } else {
      paint();
      af = requestAnimationFrame(tick);
    }
  });
  function dispose() {
    disposed = true;
    stopDuel?.();
    cancelAnimationFrame(af);
    events.abort();
    resize.disconnect();
    renderer.dispose();
    RecapAudio.stop();
  }
  _cinema = { move, mute: toggleMute, select, dispose, renderer };

  updateUi();
  resize.observe(shell);
  size();
  renderer.ready.then(paint);
  const skin = _selectedOwnedSkin(data);
  if (skin) renderer.chooseSkin(skin).then(paint);
  af = requestAnimationFrame(tick);
}

/* ----------------------------------------------------------------------------
   三、全维度数据墙（Bento Overview）
   ---------------------------------------------------------------------------- */
function _rcMonthReport(m) {
  const favorite = m.favorite;
  return `<div class="rc-month-report">
    <div>${favorite ? _rcAwardIcon(favorite) : ""}<strong>${favorite ? _rcEsc(favorite.name) : "—"}</strong>
      <span>最常出场${favorite ? " · " + favorite.games + " 局" : ""}</span></div>
    <div><strong>${_rcFmtNum(m.peakDamage)}</strong><span>单局最高伤害</span></div>
    <div><strong>${m.maxWinStreak ?? "—"}</strong><span>最长连胜</span></div>
    <p>${m.games} 局　·　${m.wins} 胜 ${m.games-m.wins} 负　·　胜率 ${m.winRate}%</p>
  </div>`;
}

function _rcMonthlyChart(months) {
  if (!months?.length) return "";
  const width = Math.max(540, months.length * 51);
  const gap = width / months.length, step = 134 / Math.max(1, ...months.map(m => m.games));
  const points = months.map((m, i) => ({ x: (i + .5) * gap, total: 164 - m.games * step, wins: 164 - m.wins * step }));
  const edge = { total: 164, wins: 164 };
  const nodes = [{ ...edge, x: 0 }, ...points, { ...edge, x: width }];
  const ridge = (list, key) => list.slice(1).map((b, i) => {
    const a = list[i], dx = (b.x - a.x) / 3;
    return `C${a.x + dx} ${a[key]} ${b.x - dx} ${b[key]} ${b.x} ${b[key]}`;
  }).join(" ");
  return `<div class="rc-victories">
    <svg viewBox="0 0 ${width} 214" style="min-width:${months.length * 45}px" role="img" aria-label="月度胜负与胜率">
      <defs>${[["win","#52f8e6"],["loss","#c6a4ff"]].map(([id, color]) => `
        <linearGradient id="rc-ridge-${id}" x2="0" y2="1">
          <stop stop-color="${color}" stop-opacity=".6"/><stop offset="1" stop-color="${color}" stop-opacity=".06"/>
        </linearGradient>`).join("")}
      </defs>
      <path d="M0 164 ${ridge(nodes,"total")} ${ridge([...nodes].reverse(),"wins")}" fill="url(#rc-ridge-loss)" stroke="#cbb0ff"/>
      <path d="M0 164 ${ridge(nodes,"wins")}" stroke="#71e7de" fill="url(#rc-ridge-win)"/>
      ${points.map(({x,total}, i) => {
        const m = months[i];
        return `<g transform="translate(${x} 0)">
          <title>${_rcEsc(m.month)} · ${m.wins} 胜 ${m.games - m.wins} 负</title>
          <circle cy="${total}" r="3"/><text y="${total - 12}" fill="#ffe4a3">${m.games}</text>
          <text y="185">${_rcEsc(m.label)}</text><text y="203" font-size="11">${m.winRate}%</text>
          <rect x="${-gap/2}" width="${gap}" height="210" fill="transparent"/>
        </g>`;
      }).join("")}
    </svg></div>`;
}

function _renderBentoView(data) {
  const m = data.meta;
  const ov = data.overview;
  const ps = data.persona;
  const rh = data.rhythm;
  const ch = data.champions;
  const au = data.augments;
  const so = data.social;
  const maxH = Math.max(1, ...(rh.hours || []).map((h) => h.games));

  return `
    <div class="rc-bento">
      <div class="rc-bento-card rc-span-8" style="display:flex;align-items:center;justify-content:space-between;gap:18px;">
        <div>
          <div style="font-size:11px;font-family:var(--font-mono);color:var(--cyan-glow);letter-spacing:2px;">${_rcEsc(m.periodLabel)} · ${_rcEsc(m.modeLabel)}</div>
          <div style="font-size:28px;font-weight:900;color:#fff;margin:4px 0;">${_rcEsc(ps.title)} <span style="font-size:13px;color:var(--gold);font-family:var(--font-mono);">${_rcEsc(ps.enTitle)}</span></div>
          <div style="font-size:13px;color:var(--dim);max-width:600px;">${_rcEsc(ps.bio)}</div>
          <div style="display:flex;gap:14px;margin-top:14px;flex-wrap:wrap;font-family:var(--font-mono);">
            <span><strong style="color:#f6e0a5;font-size:18px;">${ov.games}</strong> 场</span>
            <span><strong style="color:var(--ok);font-size:18px;">${ov.winRate.toFixed(1)}%</strong> 胜率</span>
            <span><strong style="color:var(--cyan);font-size:18px;">${ov.kda.toFixed(2)}</strong> KDA</span>
            <span><strong style="color:#e27cff;font-size:18px;">${ov.totalHours.toFixed(1)}h</strong> 时长</span>
            <span><strong style="color:var(--warn);font-size:18px;">${ov.maxWinStreak}</strong> 最长连胜</span>
          </div>
        </div>
        <div style="flex-shrink:0;">
          <button class="rc-btn-primary" style="width:auto;padding:0 18px;" onclick="setRecapView('studio')">${_rcIcon("card", 15)}<span>制作分享卡</span></button>
        </div>
      </div>

      <div class="rc-bento-card rc-span-4" style="display:flex;flex-direction:column;align-items:center;justify-content:center;">
        <div class="rc-bento-h" style="width:100%;"><span class="rc-bento-title">战力六维雷达</span><span class="rc-bento-sub">${_rcEsc(ps.rarity)}</span></div>
        ${buildRecapRadarSvg(ps.radar, ps.accentColor || "#0bc6e3", 172)}
      </div>

      <div class="rc-bento-card rc-span-7">
        <div class="rc-bento-h">
          <span class="rc-bento-title">每月胜负</span>
          <span class="rc-bento-sub"><b style="color:#76e6da">胜场</b> · <b style="color:#c890fa">负场</b>　共 ${ov.activeDays} 天出战</span>
        </div>
        ${_rcMonthlyChart(rh.monthly)}
      </div>
      <div class="rc-bento-card rc-span-5">
        <div class="rc-bento-h"><span class="rc-bento-title">对局模式</span><span class="rc-bento-sub">场次 / 胜率</span></div>
        ${(ov.modeBreakdown||[]).map(row=>`
          <div class="rc-mode-stats">
            <span>${_rcEsc(row.name)}</span>
            <i><em style="width:${row.games*100/Math.max(1,ov.games)}%"></em></i>
            <strong>${row.games} 局</strong><b>${row.winRate}%</b>
          </div>`).join("")}
      </div>
      <div class="rc-bento-card rc-span-12 rc-game-totals">
        ${[["场均击杀",ov.avgKills],["场均死亡",ov.avgDeaths],["场均助攻",ov.avgAssists],["总伤害",ov.totalDamage],["总承伤",ov.totalDamageTaken],["治疗与护盾",ov.totalHealShield],["控制时长（秒）",ov.totalCcSeconds],["总金币",ov.totalGold]].filter(([,v])=>v!=null).map(([name,v])=>`<div><b>${_rcFmtNum(v)}</b>${name}</div>`).join("")}
      </div>
      ${data.awards ? `<div class="rc-span-12">${_rcHeroAwards(ch)}</div>` : ""}
      <div class="rc-bento-card rc-span-12">
        <div class="rc-bento-h">
          <span class="rc-bento-title">本命英雄殿堂 Top 5</span>
          <span class="rc-bento-sub">共出战 ${ch.uniqueCount} 位英雄 · 按出场次数排名</span>
        </div>
        <div class="rc-hero-gallery">
          ${(ch.top5 || []).map((c, i) => `
            <div class="rc-hero-tile">
              ${c.splashUrl ? `<img class="bg" src="${_rcEsc(c.splashUrl)}" alt="" />` : ""}
              <span class="rc-hero-rank">#${i + 1}</span>
              <div class="rc-hero-tile-body">
                <div style="font-size:14px;font-weight:900;color:#fff;">${_rcEsc(c.name)}</div>
                <div style="font-size:11px;color:#f3d997;font-family:var(--font-mono);">${c.games} 局 · ${c.winRate.toFixed(1)}% 胜率${c.scoredGames ? ` · ${c.mvp} MVP` : ""}</div>
                <div style="font-size:10.5px;color:var(--dim);">KDA ${c.kda} · 最佳 ${_rcEsc(c.bestGame)}</div>
              </div>
            </div>`).join("")}
        </div>
      </div>

      ${data.awards?.scoredGames || data.awards?.hexGames ? `<div class="rc-span-12">${_rcTeamAwards(data.awards)}</div>` : ""}
      ${data.awards?.fun?.length ? `<div class="rc-bento-card rc-span-12">${_rcFunPage(data.awards.fun)}</div>` : ""}
      <div class="rc-bento-card rc-span-7">
        <div class="rc-bento-h">
          <span class="rc-bento-title">24 小时出没波谱 · ${_rcEsc(rh.chronotype.title)}</span>
          <span class="rc-bento-sub">峰值 ${_rcEsc(rh.peakHourLabel)} · 深夜占比 ${rh.nightRatio.toFixed(1)}%</span>
        </div>
        <div class="rc-hour-chart" style="height:126px;">
          ${(rh.hours || []).map((h) => {
            const pct = Math.max(5, Math.round((h.games / maxH) * 100));
            const bg = h.hour === rh.peakHour ? "#f6c963" : (h.hour >= 22 || h.hour <= 3 ? "#c084fc" : "#0bc6e3");
            return `<div class="rc-hour-col" title="${h.hour}:00 · ${h.games}局 (${h.winRate}%胜)"><div class="rc-hour-bar" style="height:${pct}%;background:${bg};"></div>${h.hour % 3 === 0 ? `<span class="rc-hour-lbl">${h.hour}</span>` : ""}</div>`;
          }).join("")}
        </div>
        <div style="margin-top:12px;">
          <div class="rc-bento-sub">近期活跃日历　${_rcEsc(rh.heatmap?.startDate)} — ${_rcEsc(rh.heatmap?.endDate)}</div>
          <div class="rc-heatmap">${(rh.heatmap?.cells || []).map((c) => `<div class="rc-hm-cell l${c.level}" title="${c.date} · ${c.games}局 (${c.wins}胜)"></div>`).join("")}</div>
        </div>
      </div>

      <div class="rc-bento-card rc-span-5">
        <div class="rc-bento-h">
          <span class="rc-bento-title">宿命开黑榜</span>
          <span class="rc-bento-sub">组排占比 ${so.partyRatio.toFixed(1)}%</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${(so.topTeammates || []).map((p, i) => `
            <div style="display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:10px;background:rgba(5,13,26,0.72);border:1px solid ${i === 0 ? "rgba(243,217,151,0.42)" : "rgba(255,255,255,0.08)"};">
              ${p.profileIconUrl?`<img src="${_rcEsc(p.profileIconUrl)}" alt="" style="width:32px;height:32px;border-radius:50%;object-fit:cover;" />`:`<span class="rc-teammate-initial">${_rcEsc((p.name||"?")[0])}</span>`}
              <div style="flex:1;min-width:0;">
                <div style="font-size:12.5px;font-weight:800;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${_rcEsc(p.name)}</div>
                <div style="font-size:10.5px;color:var(--dim);">${_rcEsc(p.synergyLabel)}</div>
              </div>
              <div style="text-align:right;font-family:var(--font-mono);font-size:11.5px;">
                <strong style="color:#f6e0a5;">${p.games}局</strong>
                <div style="font-size:10px;color:${p.winRate >= 50 ? "var(--ok)" : "var(--bad)"};">${p.winRate.toFixed(1)}% 胜</div>
              </div>
            </div>`).join("") || `<div style="color:var(--dim);font-size:12px;">暂无常驻队友数据</div>`}
        </div>
      </div>

      <div class="rc-bento-card rc-span-6">
        <div class="rc-bento-h">
          <span class="rc-bento-title">天命海克斯强化榜</span>
          <span class="rc-bento-sub">棱彩 ${au.prismaticRate.toFixed(1)}% · 共选 ${au.totalPicked} 次</span>
        </div>
        <div class="rc-aug-grid">
          ${(au.topAugments || []).slice(0, 6).map((a) => `
            <div class="rc-aug-item" style="border-color:${_rcEsc(a.rarityColor)}44;">
              ${a.iconUrl ? `<img src="${_rcEsc(a.iconUrl)}" alt="" />` : ""}
              <div style="min-width:0;flex:1;">
                <div style="font-size:12px;font-weight:800;color:${_rcEsc(a.rarityColor)};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${_rcEsc(a.name)}</div>
                <div style="font-size:10.5px;color:var(--dim);font-family:var(--font-mono);">${a.games}次 · ${a.winRate.toFixed(1)}%胜</div>
              </div>
            </div>`).join("") || `<div style="color:var(--dim);font-size:12px;">当前筛选下暂无海克斯强化记录</div>`}
        </div>
        ${au.luckyAugments?.length?`<div class="rc-bento-h" style="margin-top:18px"><span class="rc-bento-title">高胜率强化</span><span class="rc-bento-sub">按实际选择次数统计</span></div>
        <div class="rc-aug-grid">${au.luckyAugments.map(a=>`
          <div class="rc-aug-item">
            ${a.iconUrl?`<img src="${_rcEsc(a.iconUrl)}" alt="">`:""}
            <div><strong style="font-size:12px;color:${_rcEsc(a.rarityColor)}">${_rcEsc(a.name)}</strong>
              <div class="rc-bento-sub">${a.wins} 胜 / ${a.games} 次 · ${a.winRate}%</div></div>
          </div>`).join("")}</div>`:""}
      </div>

      <div class="rc-bento-card rc-span-6">
        <div class="rc-bento-h">
          <span class="rc-bento-title">生涯封神记录碑</span>
          <span class="rc-bento-sub">单局极致高光</span>
        </div>
        <div class="rc-records-grid" style="grid-template-columns:repeat(2,minmax(0,1fr));">
          ${(data.records || []).map((r) => `
            <div class="rc-record-card">
              ${r.championIconUrl ? `<img src="${_rcEsc(r.championIconUrl)}" alt="" />` : ""}
              <div style="min-width:0;flex:1;">
                <div style="font-size:10.5px;color:var(--dim);">${_rcEsc(r.label)}</div>
                <div class="rc-record-val" style="font-size:17px;">${_rcEsc(r.valueText)}</div>
                <div style="font-size:10.5px;color:var(--dim);">${_rcEsc(r.championName)} · ${_rcEsc(r.kdaText)}</div>
              </div>
            </div>`).join("")}
        </div>
      </div>
    </div>`;
}

/* ----------------------------------------------------------------------------
   主页面渲染入口（与 app.js renderTab 对接）
   ---------------------------------------------------------------------------- */
async function renderRecap(box, seq) {
  if (seq && seq !== state._renderSeq) return;
  _stopStoryDirector();
  _ensureRecapKeyHandler();
  if (!recapState.data && !recapState.loading && !recapState.error) {
    loadRecapData(false);
  }
  if (recapState.loading && !recapState.data) {
    box.innerHTML = `
      <div class="recap-root">
        <div class="rc-empty">
          <div style="color:var(--gold);margin-bottom:10px;">${_rcIcon("hex", 30)}</div>
          <div style="font-size:16px;font-weight:800;color:var(--gold-bright);">正在编织你的海斗年度档案…</div>
          <div style="font-size:12.5px;color:var(--dim);margin-top:6px;">正在聚合英雄羁绊、海克斯强化、深夜波谱与宿命搭子</div>
        </div>
      </div>`;
    return;
  }
  if (recapState.error) {
    box.innerHTML = `
      <div class="recap-root">
        <div class="rc-empty">
          <div style="font-size:16px;font-weight:800;color:var(--bad);">加载海斗回顾失败</div>
          <div style="font-size:12.5px;color:var(--dim);margin:8px 0 14px;">${_rcEsc(recapState.error)}</div>
          <button class="btn btn-gold" onclick="loadRecapData(true)">重试</button>
        </div>
      </div>`;
    return;
  }
  const data = recapState.data;
  if (!data) return;
  if (seq && seq !== state._renderSeq) return;

  if (data.empty) {
    box.innerHTML = `
      <div class="recap-root">
        ${_renderRecapTopbar(data)}
        <div class="rc-empty">
          <div style="color:var(--gold);margin-bottom:10px;">${_rcIcon("hex", 30)}</div>
          <div style="font-size:16px;font-weight:800;color:var(--gold-bright);">暂无可回顾的对局记录</div>
          <div style="font-size:12.5px;color:var(--dim);margin:8px 0 16px;">${_rcEsc(data.message || "请先同步战绩或切换时间/模式筛选")}</div>
          <button class="btn btn-gold" onclick="setRecapPeriod('all');setRecapMode('all')">切回全部生涯记录</button>
        </div>
      </div>`;
    return;
  }

  let bodyHtml = "";
  if (recapState.view === "story") bodyHtml = _renderStoryView(data);
  else if (recapState.view === "bento") bodyHtml = _renderBentoView(data);
  else bodyHtml = _renderStudioView(data);

  box.innerHTML = recapState.view === "story" ? bodyHtml : `<div class="recap-root">${_renderRecapTopbar(data)}${bodyHtml}</div>`;
  if (recapState.view === "studio") {
    _bindRecapCardTilt();
  } else if (recapState.view === "story") {
    _mountStoryDirector(data);
  }
}

/* ============================================================================
   纯 Canvas 2× 超清 PNG 分享海报 / 典藏卡渲染引擎
   100% 离线、零外部依赖，直接绘制英雄原画 + 模板光影 + 矢量雷达 + 图标矩阵
   ============================================================================ */
function _rcLoadImage(url) {
  return new Promise((resolve) => {
    if (!url) return resolve(null);
    const loadOne = (src, useCors) => new Promise((ok) => {
      const img = new Image();
      if (useCors) img.crossOrigin = "anonymous";
      img.onload = () => ok(img);
      img.onerror = () => ok(null);
      img.src = src;
    });
    if (/^https?:\/\//i.test(url)) {
      loadOne("/__remote_asset?url=" + encodeURIComponent(url), false).then((hit) => {
        if (hit) resolve(hit);
        else loadOne(url, true).then(resolve);
      });
      return;
    }
    loadOne(url, true).then(resolve);
  });
}

function _rcRoundRect(ctx, x, y, w, h, r) {
  const rad = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

function _rcDrawCoverImage(ctx, img, x, y, w, h, focusY = 0.2) {
  if (!img || !img.naturalWidth || !img.naturalHeight) return;
  const ir = img.naturalWidth / img.naturalHeight;
  const tr = w / h;
  let sx = 0, sy = 0, sw = img.naturalWidth, sh = img.naturalHeight;
  if (ir > tr) {
    sw = img.naturalHeight * tr;
    sx = (img.naturalWidth - sw) / 2;
  } else {
    sh = img.naturalWidth / tr;
    sy = (img.naturalHeight - sh) * focusY;
  }
  ctx.drawImage(img, sx, sy, sw, sh, x, y, w, h);
}

function _rcFitText(ctx, text, maxW) {
  const str = String(text || "");
  if (ctx.measureText(str).width <= maxW) return str;
  let out = str;
  while (out.length > 1 && ctx.measureText(out + "…").width > maxW) {
    out = out.slice(0, -1);
  }
  return out + "…";
}

function _rcDrawPanel(ctx, x, y, w, h, r, c) {
  ctx.save();
  _rcRoundRect(ctx, x, y, w, h, r);
  ctx.fillStyle = c.panel;
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = c.border;
  ctx.stroke();
  if (c.style === "cyber") {
    ctx.fillStyle = c.accent;
    ctx.fillRect(x, y, 5, h);
  }
  ctx.restore();
}

function _rcDrawRadarCanvas(ctx, axes, cx, cy, radius, accent) {
  if (!Array.isArray(axes) || axes.length !== 6) return;
  const pt = (i, ratio) => {
    const a = -Math.PI / 2 + (i * Math.PI * 2) / 6;
    return [cx + Math.cos(a) * radius * ratio, cy + Math.sin(a) * radius * ratio];
  };
  ctx.save();
  [0.33, 0.66, 1.0].forEach((ratio) => {
    ctx.beginPath();
    axes.forEach((_, i) => {
      const [x, y] = pt(i, ratio);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.strokeStyle = "rgba(255,255,255,0.16)";
    ctx.lineWidth = 1.6;
    ctx.stroke();
  });
  axes.forEach((_, i) => {
    const [x, y] = pt(i, 1);
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(x, y);
    ctx.strokeStyle = "rgba(255,255,255,0.14)";
    ctx.lineWidth = 1.4;
    ctx.stroke();
  });
  ctx.beginPath();
  axes.forEach((ax, i) => {
    const [x, y] = pt(i, Math.max(0.16, Math.min(1, Number(ax.value || 0) / 100)));
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.closePath();
  ctx.fillStyle = accent;
  ctx.globalAlpha = 0.28;
  ctx.fill();
  ctx.globalAlpha = 1;
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3.5;
  ctx.stroke();

  axes.forEach((ax, i) => {
    const [x, y] = pt(i, Math.max(0.16, Math.min(1, Number(ax.value || 0) / 100)));
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fillStyle = accent;
    ctx.fill();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.stroke();

    const [lx, ly] = pt(i, 1.28);
    ctx.font = "700 20px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = "rgba(245,240,230,0.88)";
    ctx.textAlign = Math.abs(lx - cx) < 10 ? "center" : lx > cx ? "left" : "right";
    ctx.textBaseline = "middle";
    ctx.fillText(ax.label, lx, ly);
  });
  ctx.restore();
}

async function renderRecapCanvasPng(data) {
  const tpl = _recapTpl();
  const c = tpl.canvas;
  const fmt = _recapFmt();
  const W = fmt.width;
  const H = fmt.height;
  const isBanner = fmt.id === "banner";
  const isPoster = fmt.id === "poster";

  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");

  const m = data.meta;
  const ov = data.overview;
  const ps = data.persona;
  const rh = data.rhythm;
  const ch = data.champions;
  const au = data.augments;
  const so = data.social;
  const hero = _selectedHero(data);
  const art = _resolveBackdropArt(data, isBanner);

  const topChamps = ch.top5.slice(0, isPoster ? 4 : 3);
  const topAugs = (au.topAugments || []).slice(0, 3);

  // 并行预加载所有需要绘制的同源素材图片（支持已拥有珍藏皮肤原画！）
  const [logoImg, splashImg, avatarImg, duoImg, champImgs, augImgs] = await Promise.all([
    _rcLoadImage("/assets/haidoukit.png"),
    _rcLoadImage(art.url || hero?.splashUrl || hero?.iconUrl || ""),
    _rcLoadImage(m.profileIconUrl || hero?.iconUrl || "/assets/haidoukit.png"),
    recapState.showDuo && so.bestDuo ? _rcLoadImage(so.bestDuo.profileIconUrl || "/assets/haidoukit.png") : Promise.resolve(null),
    Promise.all(topChamps.map((x) => _rcLoadImage(x.iconUrl))),
    Promise.all(topAugs.map((x) => _rcLoadImage(x.iconUrl))),
  ]);

  // 1. 底色与英雄原画全出血背景
  ctx.fillStyle = c.bg;
  ctx.fillRect(0, 0, W, H);
  if (splashImg) {
    ctx.save();
    if (c.style === "ink") ctx.globalAlpha = 0.52;
    else if (c.style === "pulse" || c.style === "aurora") ctx.globalAlpha = 0.62;
    else ctx.globalAlpha = 0.85;
    _rcDrawCoverImage(ctx, splashImg, 0, 0, W, H, 0.16);
    ctx.restore();
  }

  // 2. 模板专属氛围光晕与遮罩
  const drawRadial = (rx, ry, r, color, alpha) => {
    ctx.save();
    ctx.globalAlpha = alpha;
    const g = ctx.createRadialGradient(rx, ry, 0, rx, ry, r);
    g.addColorStop(0, color);
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  };

  if (c.style === "pulse") {
    drawRadial(W * 0.15, H * 0.14, W * 0.65, "#ff2e88", 0.55);
    drawRadial(W * 0.88, H * 0.30, W * 0.60, "#7c3aed", 0.55);
    drawRadial(W * 0.72, H * 0.90, W * 0.50, "#c8ff00", 0.28);
  } else if (c.style === "aurora") {
    drawRadial(W * 0.18, H * 0.15, W * 0.65, "#06b6d4", 0.48);
    drawRadial(W * 0.86, H * 0.25, W * 0.62, "#8b5cf6", 0.50);
    drawRadial(W * 0.52, H * 0.92, W * 0.60, "#10b981", 0.36);
  } else if (c.style === "cyber") {
    drawRadial(W * 0.14, H * 0.20, W * 0.55, "#ff3b5c", 0.34);
    drawRadial(W * 0.88, H * 0.75, W * 0.55, "#00f0ff", 0.24);
  } else if (c.style === "ink") {
    drawRadial(W * 0.86, H * 0.12, W * 0.42, "#b8322a", 0.42);
    drawRadial(W * 0.20, H * 0.82, W * 0.50, "#d4a85c", 0.22);
  } else {
    drawRadial(W * 0.82, H * 0.14, W * 0.55, c.accent3, 0.30);
    drawRadial(W * 0.18, H * 0.22, W * 0.55, c.accent2, 0.28);
  }

  // 深色阅读渐变遮罩
  const scrim = ctx.createLinearGradient(0, 0, 0, H);
  scrim.addColorStop(0, "rgba(5,10,20,0.42)");
  scrim.addColorStop(0.36, "rgba(5,10,20,0.74)");
  scrim.addColorStop(0.75, "rgba(5,10,20,0.94)");
  scrim.addColorStop(1, c.bg);
  ctx.fillStyle = scrim;
  ctx.fillRect(0, 0, W, H);

  // 赛博扫描线 / 全息斜向光泽
  if (c.style === "cyber") {
    ctx.fillStyle = "rgba(0, 240, 255, 0.045)";
    for (let y = 0; y < H; y += 8) ctx.fillRect(0, y, W, 2);
  } else if (recapState.holoFx) {
    ctx.save();
    const sheen = ctx.createLinearGradient(0, 0, W, H);
    sheen.addColorStop(0, "rgba(255,255,255,0)");
    sheen.addColorStop(0.42, "rgba(255,255,255,0.06)");
    sheen.addColorStop(0.50, "rgba(11,198,227,0.10)");
    sheen.addColorStop(0.58, "rgba(226,124,255,0.08)");
    sheen.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = sheen;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  // 3. 外边框与内装饰线
  ctx.save();
  const bw = c.style === "holo" ? 14 : 6;
  _rcRoundRect(ctx, bw / 2, bw / 2, W - bw, H - bw, c.radius);
  ctx.strokeStyle = c.outerBorder;
  ctx.lineWidth = bw;
  ctx.stroke();

  _rcRoundRect(ctx, 24, 24, W - 48, H - 48, Math.max(8, c.radius - 12));
  ctx.strokeStyle = c.border;
  ctx.lineWidth = 2;
  if (c.style === "pulse") ctx.setLineDash([12, 8]);
  ctx.stroke();
  ctx.restore();

  // 国风朱砂印章点缀
  if (c.style === "ink") {
    ctx.save();
    const sx = W - 126, sy = 104;
    _rcRoundRect(ctx, sx, sy, 62, 62, 8);
    ctx.fillStyle = "#b8322a";
    ctx.fill();
    ctx.strokeStyle = "#f2d6a2";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#fff1dc";
    ctx.font = "900 22px 'STKaiti', 'KaiTi', serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("海斗", sx + 31, sy + 21);
    ctx.fillText("印记", sx + 31, sy + 44);
    ctx.restore();
  }

  // 公共绘制区块函数
  const pad = 56;
  const quoteText = recapState.customQuote.trim() || ps.tagline;
  const playerTitle = recapState.showTag && m.tagLine ? `${m.name} #${m.tagLine}` : m.name;
  const serialText = `${m.regionCode} · NO.${String(ov.games).padStart(4, "0")}`;

  const drawHeader = (x, y, w) => {
    if (logoImg) ctx.drawImage(logoImg, x, y, 36, 36);
    ctx.font = "800 22px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.text;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(`HAIDOU RECAP · ${m.periodLabel}`, x + 48, y + 18);

    ctx.font = "700 20px 'Cascadia Code', Consolas, monospace";
    const sw = ctx.measureText(serialText).width + 32;
    _rcRoundRect(ctx, x + w - sw, y + 2, sw, 34, 17);
    ctx.fillStyle = c.badgeBg;
    ctx.fill();
    ctx.fillStyle = c.badgeText;
    ctx.textAlign = "center";
    ctx.fillText(serialText, x + w - sw / 2, y + 19);
    return y + 58;
  };

  const drawIdentity = (x, y, w) => {
    const avSize = 96;
    ctx.save();
    _rcRoundRect(ctx, x, y, avSize, avSize, 24);
    const rg = ctx.createLinearGradient(x, y, x + avSize, y + avSize);
    rg.addColorStop(0, c.accent);
    rg.addColorStop(1, c.accent2);
    ctx.fillStyle = rg;
    ctx.fill();
    if (avatarImg) {
      _rcRoundRect(ctx, x + 4, y + 4, avSize - 8, avSize - 8, 20);
      ctx.clip();
      _rcDrawCoverImage(ctx, avatarImg, x + 4, y + 4, avSize - 8, avSize - 8, 0.5);
    }
    ctx.restore();

    const tx = x + avSize + 22;
    const maxNameW = w - avSize - (recapState.showElo && m.elo ? 230 : 30);
    ctx.font = "900 38px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.text;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(_rcFitText(ctx, playerTitle, maxNameW), tx, y + 10);

    ctx.font = "600 22px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.sub;
    ctx.fillText(`${m.regionName} · ${ov.firstGameDate} - ${ov.lastGameDate}`, tx, y + 60);

    if (recapState.showElo && m.elo) {
      const eloStr = `${m.elo.tier} ${m.elo.score}`;
      ctx.font = "800 22px 'Microsoft YaHei UI', sans-serif";
      const ew = ctx.measureText(eloStr).width + 32;
      _rcRoundRect(ctx, x + w - ew, y + 26, ew, 42, 21);
      ctx.fillStyle = "rgba(0,0,0,0.45)";
      ctx.fill();
      ctx.strokeStyle = m.elo.tierColor || c.accent;
      ctx.lineWidth = 2.5;
      ctx.stroke();
      ctx.fillStyle = m.elo.tierColor || c.accent;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(eloStr, x + w - ew / 2, y + 47);
    }
    return y + avSize + 28;
  };

  const drawPersona = (x, y, w) => {
    const kicker = `${ps.rarity} · ${m.modeLabel}`;
    ctx.font = "800 20px 'Cascadia Code', Consolas, monospace";
    const kw = ctx.measureText(kicker).width + 30;
    _rcRoundRect(ctx, x, y, kw, 36, 18);
    ctx.fillStyle = c.badgeBg;
    ctx.fill();
    ctx.fillStyle = c.badgeText;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(kicker, x + 15, y + 18);

    const titleY = y + 50;
    const titleFont = c.style === "ink"
      ? "900 74px 'STKaiti', 'KaiTi', serif"
      : `${c.style === "pulse" ? "italic " : ""}900 72px 'Microsoft YaHei UI', sans-serif`;
    ctx.font = titleFont;
    ctx.textBaseline = "top";
    if (c.style === "pulse") {
      ctx.fillStyle = "#ff2e88";
      ctx.fillText(ps.title, x + 5, titleY + 5);
    } else if (c.style === "cyber") {
      ctx.fillStyle = "#ff3b5c";
      ctx.fillText(ps.title, x + 4, titleY);
      ctx.fillStyle = "#00f0ff";
      ctx.fillText(ps.title, x - 3, titleY);
    }
    const tg = ctx.createLinearGradient(x, titleY, x + 420, titleY + 80);
    tg.addColorStop(0, c.titleGrad[0]);
    tg.addColorStop(1, c.titleGrad[1]);
    ctx.fillStyle = tg;
    ctx.fillText(ps.title, x, titleY);

    ctx.font = "700 22px 'Cascadia Code', Consolas, monospace";
    ctx.fillStyle = c.sub;
    ctx.fillText(ps.enTitle, x, titleY + 86);

    ctx.font = "600 25px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.text;
    ctx.fillText(_rcFitText(ctx, quoteText, w), x, titleY + 122);

    // Tags
    let tx = x;
    const tagY = titleY + 168;
    ctx.font = "700 21px 'Microsoft YaHei UI', sans-serif";
    (ps.tags || []).forEach((tag) => {
      const label = `# ${tag}`;
      const tw = ctx.measureText(label).width + 28;
      if (tx + tw > x + w) return;
      _rcRoundRect(ctx, tx, tagY, tw, 38, 19);
      ctx.fillStyle = c.panel;
      ctx.fill();
      ctx.strokeStyle = c.border;
      ctx.lineWidth = 1.8;
      ctx.stroke();
      ctx.fillStyle = c.accent;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(label, tx + tw / 2, tagY + 19);
      tx += tw + 12;
    });
    return tagY + 56;
  };

  const drawKpis = (x, y, w) => {
    const gap = 16;
    const cw = (w - gap * 3) / 4;
    const chH = 114;
    const items = [
      [String(ov.games), "总征战场次"],
      [`${ov.winRate.toFixed(1)}%`, "综合胜率"],
      [ov.kda.toFixed(2), "生涯 KDA"],
      [`${ov.totalHours.toFixed(0)}h`, "激战时长"],
    ];
    items.forEach(([val, lbl], idx) => {
      const ix = x + idx * (cw + gap);
      _rcDrawPanel(ctx, ix, y, cw, chH, 20, c);
      ctx.font = "900 42px 'Cascadia Code', Consolas, monospace";
      ctx.fillStyle = c.accent;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(val, ix + cw / 2, y + 46);
      ctx.font = "600 20px 'Microsoft YaHei UI', sans-serif";
      ctx.fillStyle = c.sub;
      ctx.fillText(lbl, ix + cw / 2, y + 86);
    });
    return y + chH + 22;
  };

  const drawChampsAndRadar = (x, y, w, h) => {
    const gap = 18;
    const leftW = Math.round(w * 0.56);
    const rightW = w - leftW - gap;
    _rcDrawPanel(ctx, x, y, leftW, h, 24, c);
    _rcDrawPanel(ctx, x + leftW + gap, y, rightW, h, 24, c);

    // Left: Champions
    ctx.font = "800 20px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.sub;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(`本命英雄殿堂 · 共 ${ch.uniqueCount} 位`, x + 24, y + 20);

    const rowH = Math.floor((h - 68) / Math.max(1, topChamps.length));
    topChamps.forEach((champ, idx) => {
      const ry = y + 58 + idx * rowH;
      const icoSize = Math.min(64, rowH - 12);
      const im = champImgs[idx];
      if (im) {
        ctx.save();
        _rcRoundRect(ctx, x + 24, ry + 4, icoSize, icoSize, 14);
        ctx.clip();
        ctx.drawImage(im, x + 24, ry + 4, icoSize, icoSize);
        ctx.restore();
      }
      const tx = x + 24 + icoSize + 16;
      ctx.font = "800 25px 'Microsoft YaHei UI', sans-serif";
      ctx.fillStyle = c.text;
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.fillText(_rcFitText(ctx, champ.name, leftW - icoSize - 64), tx, ry + 8);
      ctx.font = "600 19px 'Cascadia Code', Consolas, monospace";
      ctx.fillStyle = c.sub;
      ctx.fillText(`${champ.games}局 · ${champ.winRate.toFixed(0)}%胜 · KDA ${champ.kda}`, tx, ry + 40);
    });

    // Right: Radar
    const rx = x + leftW + gap;
    ctx.font = "800 20px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.sub;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(`战力六维 · ${ov.maxWinStreak}连胜`, rx + 24, y + 20);
    _rcDrawRadarCanvas(ctx, ps.radar, rx + rightW / 2, y + h / 2 + 16, Math.min(rightW, h - 60) * 0.34, c.accent2);
    return y + h + 20;
  };

  const drawAugments = (x, y, w) => {
    if (!topAugs.length) return y;
    const gap = 14;
    const aw = (w - gap * 2) / 3;
    const ah = 84;
    topAugs.forEach((a, i) => {
      const ax = x + i * (aw + gap);
      _rcDrawPanel(ctx, ax, y, aw, ah, 18, c);
      const im = augImgs[i];
      if (im) {
        ctx.save();
        _rcRoundRect(ctx, ax + 14, y + 14, 56, 56, 12);
        ctx.clip();
        ctx.drawImage(im, ax + 14, y + 14, 56, 56);
        ctx.restore();
      }
      const tx = ax + (im ? 82 : 16);
      ctx.font = "800 21px 'Microsoft YaHei UI', sans-serif";
      ctx.fillStyle = a.rarityColor || c.accent;
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.fillText(_rcFitText(ctx, a.name, aw - (im ? 94 : 28)), tx, y + 16);
      ctx.font = "600 18px 'Cascadia Code', Consolas, monospace";
      ctx.fillStyle = c.sub;
      ctx.fillText(`${a.games}次 · ${a.winRate.toFixed(0)}%胜`, tx, y + 48);
    });
    return y + ah + 20;
  };

  const drawWave = (x, y, w, h) => {
    _rcDrawPanel(ctx, x, y, w, h, 20, c);
    ctx.font = "800 20px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.sub;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(`24H 战意波谱 · ${rh.chronotype.title}`, x + 22, y + 16);
    ctx.textAlign = "right";
    ctx.fillStyle = c.accent;
    ctx.fillText(`峰值 ${rh.peakHourLabel} (${rh.peakHourGames}局)`, x + w - 22, y + 16);

    const hours = rh.hours || [];
    const maxH = Math.max(1, ...hours.map((v) => v.games));
    const bx0 = x + 22;
    const bwAll = w - 44;
    const barGap = 6;
    const barW = (bwAll - barGap * 23) / 24;
    const maxBarH = h - 66;
    hours.forEach((hv, i) => {
      const bh = Math.max(6, Math.round((hv.games / maxH) * maxBarH));
      const bx = bx0 + i * (barW + barGap);
      const by = y + h - 16 - bh;
      _rcRoundRect(ctx, bx, by, barW, bh, 4);
      ctx.fillStyle = hv.hour === rh.peakHour ? c.accent : c.accent2;
      ctx.globalAlpha = hv.hour === rh.peakHour ? 1 : 0.72;
      ctx.fill();
    });
    ctx.globalAlpha = 1;
    return y + h + 20;
  };

  const drawDuo = (x, y, w) => {
    if (!recapState.showDuo || !so.bestDuo) return y;
    const duo = so.bestDuo;
    const h = 104;
    _rcDrawPanel(ctx, x, y, w, h, 22, c);
    if (duoImg) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(x + 56, y + h / 2, 34, 0, Math.PI * 2);
      ctx.clip();
      _rcDrawCoverImage(ctx, duoImg, x + 22, y + h / 2 - 34, 68, 68, 0.5);
      ctx.restore();
    }
    ctx.font = "800 24px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.text;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(_rcFitText(ctx, `${duo.synergyLabel} · ${duo.name}`, w - 250), x + 106, y + 20);
    ctx.font = "600 19px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.sub;
    ctx.fillText(`同队占比 ${duo.share.toFixed(0)}% · 携手拿下 ${duo.wins} 胜 (${duo.winRate.toFixed(1)}%)`, x + 106, y + 56);

    ctx.font = "900 38px 'Cascadia Code', Consolas, monospace";
    ctx.fillStyle = c.accent;
    ctx.textAlign = "right";
    ctx.fillText(String(duo.games), x + w - 24, y + 18);
    ctx.font = "600 18px 'Microsoft YaHei UI', sans-serif";
    ctx.fillStyle = c.sub;
    ctx.fillText("并肩局数", x + w - 24, y + 62);
    return y + h + 18;
  };

  const drawRecords = (x, y, w) => {
    const recs = (data.records || []).slice(0, 3);
    if (!recs.length) return y;
    const gap = 14;
    const rw = (w - gap * 2) / 3;
    const rhH = 104;
    recs.forEach((r, i) => {
      const rx = x + i * (rw + gap);
      _rcDrawPanel(ctx, rx, y, rw, rhH, 18, c);
      ctx.font = "900 30px 'Cascadia Code', Consolas, monospace";
      ctx.fillStyle = c.accent;
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      ctx.fillText(_rcFitText(ctx, r.valueText, rw - 20), rx + rw / 2, y + 18);
      ctx.font = "600 18px 'Microsoft YaHei UI', sans-serif";
      ctx.fillStyle = c.sub;
      ctx.fillText(_rcFitText(ctx, `${r.label} · ${r.championName}`, rw - 16), rx + rw / 2, y + 62);
    });
    return y + rhH + 20;
  };

  const drawFooter = (x, y, w) => {
    ctx.save();
    ctx.strokeStyle = "rgba(255,255,255,0.16)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + w, y);
    ctx.stroke();
    ctx.font = "700 19px 'Cascadia Code', Consolas, monospace";
    ctx.fillStyle = c.sub;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(art.isSkin ? `SKIN · ${art.label}` : `HERO · ${_selectedOwnedSkin(data) ? art.label : (hero?.alias || art.label).toUpperCase()}`, x, y + 14);
    ctx.textAlign = "right";
    ctx.fillText(`HAIDOUKIT v5 · ${m.generatedAt}`, x + w, y + 14);
    ctx.restore();
  };

  // 4. 按不同版式排版绘制
  if (isBanner) {
    const colGap = 44;
    const leftW = 680;
    const rightX = pad + leftW + colGap;
    const rightW = W - rightX - pad;

    let ly = pad;
    ly = drawHeader(pad, ly, leftW);
    ly = drawIdentity(pad, ly + 12, leftW);
    drawPersona(pad, ly + 16, leftW);
    drawFooter(pad, H - 82, leftW);

    let ry = pad;
    ry = drawKpis(rightX, ry, rightW);
    ry = drawChampsAndRadar(rightX, ry, rightW, 336);
    ry = drawAugments(rightX, ry, rightW);
    if (recapState.showDuo && so.bestDuo) drawDuo(rightX, ry, rightW);
    else drawWave(rightX, ry, rightW, 130);
  } else if (isPoster) {
    const innerW = W - pad * 2;
    let y = pad;
    y = drawHeader(pad, y, innerW);
    y = drawIdentity(pad, y, innerW);
    y = drawPersona(pad, y, innerW);
    y = drawKpis(pad, y, innerW);
    y = drawChampsAndRadar(pad, y, innerW, 380);
    y = drawAugments(pad, y, innerW);
    y = drawWave(pad, y, innerW, 146);
    y = drawRecords(pad, y, innerW);
    drawDuo(pad, y, innerW);
    drawFooter(pad, H - 76, innerW);
  } else {
    // tcg 3:4 典藏全息卡 (1080×1440) — 补齐 24H 迷你战意波谱让构图上下饱满均衡
    const innerW = W - pad * 2;
    let y = pad;
    y = drawHeader(pad, y, innerW);
    y = drawIdentity(pad, y, innerW);
    y = drawPersona(pad, y, innerW);
    y = drawKpis(pad, y, innerW);
    y = drawChampsAndRadar(pad, y, innerW, 332);
    y = drawAugments(pad, y, innerW);
    y = drawDuo(pad, y, innerW);
    drawWave(pad, y, innerW, Math.max(106, H - 96 - y));
    drawFooter(pad, H - 76, innerW);
  }

  // 顶层全息炫光层（对齐预览态 .rc-holo-sheen 的 color-dodge 与径向高光效果）
  if (recapState.holoFx) {
    const isHoloTpl = c.style === "holo";
    ctx.save();
    _rcRoundRect(ctx, 0, 0, W, H, c.radius);
    ctx.clip();

    // 1) 斜向金/青/紫彩虹箔片光泽
    ctx.globalCompositeOperation = "color-dodge";
    ctx.globalAlpha = isHoloTpl ? 0.68 : 0.48;
    const foil = ctx.createLinearGradient(0, 0, W, H * 0.85);
    foil.addColorStop(0.0, "rgba(0,0,0,0)");
    foil.addColorStop(0.18, "rgba(240,185,65,0.06)");
    foil.addColorStop(0.42, "rgba(240,185,65,0.28)");
    foil.addColorStop(0.54, "rgba(11,198,227,0.34)");
    foil.addColorStop(0.65, "rgba(226,124,255,0.28)");
    foil.addColorStop(0.84, "rgba(0,0,0,0)");
    ctx.fillStyle = foil;
    ctx.fillRect(0, 0, W, H);

    // 2) 左上角径向流光高光（模拟 3D 卡片反光点）
    const gx = W * 0.30, gy = H * 0.22;
    const rad = ctx.createRadialGradient(gx, gy, 0, gx, gy, Math.max(W, H) * 0.52);
    rad.addColorStop(0.0, "rgba(255,255,255,0.34)");
    rad.addColorStop(0.22, "rgba(11,198,227,0.18)");
    rad.addColorStop(0.44, "rgba(226,124,255,0.16)");
    rad.addColorStop(0.72, "rgba(0,0,0,0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    // 3) 极细斜向镜面扫光
    ctx.globalCompositeOperation = "screen";
    ctx.globalAlpha = isHoloTpl ? 0.36 : 0.22;
    const streak = ctx.createLinearGradient(W * 0.12, 0, W * 0.88, H);
    streak.addColorStop(0.0, "rgba(255,255,255,0)");
    streak.addColorStop(0.46, "rgba(255,255,255,0)");
    streak.addColorStop(0.50, "rgba(255,244,210,0.42)");
    streak.addColorStop(0.54, "rgba(140,235,255,0.24)");
    streak.addColorStop(0.58, "rgba(255,255,255,0)");
    streak.addColorStop(1.0, "rgba(255,255,255,0)");
    ctx.fillStyle = streak;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  return canvas.toDataURL("image/png");
}

async function exportRecapImage(action) {
  if (!recapState.data || recapState.data.empty || recapState.exporting) return;
  recapState.exporting = true;
  const studio = recapState.view === "studio";
  if (studio) renderTab();
  try {
    const dataUrl = await renderRecapCanvasPng(recapState.data);
    const m = recapState.data.meta;
    const fname = `海斗回顾_${m.name}_${_recapTpl().id}_${recapState.format}.png`;
    if (action === "copy") {
      const res = await api().recap_copy_png(dataUrl);
      if (!res?.ok) throw new Error(res?.error || "写入剪贴板失败");
      showToast(`已复制超清图片 (${res.width}×${res.height})，可直接 Ctrl+V 发给好友！`);
      setStatus("海斗分享卡已复制到剪贴板", "ok");
    } else {
      const res = await api().recap_save_png(dataUrl, fname, true);
      if (res?.cancelled) {
        setStatus("已取消保存", "warn");
      } else if (!res?.ok) {
        throw new Error(res?.error || "保存图片失败");
      } else {
        showToast(`已保存高清分享卡：${res.path}`);
        setStatus("海斗分享卡已保存", "ok");
      }
    }
  } catch (err) {
    showToast(err?.message || String(err));
    setStatus("分享卡导出失败", "bad");
  } finally {
    recapState.exporting = false;
    if (studio && state.tab === "recap" && recapState.view === "studio") renderTab();
  }
}

async function openRecapExportFolder() {
  try {
    const res = await api().recap_open_exports();
    if (!res?.ok) throw new Error(res?.error || "打开目录失败");
  } catch (err) {
    showToast(err?.message || String(err));
  }
}
