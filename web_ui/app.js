/* HaidouKit v5 —— WebView2 前端逻辑与物理动效引擎 */
function winDragStart(e) {
  if (e) {
    if (e.button !== 0) return;
    if (e.target && e.target.closest("button, input, select, a, .btn, .pill-btn, .seg-pill, [data-nodrag]")) return;
    e.preventDefault();
  }
  try {
    api().win_drag_start().then((r) => {
      if (r && typeof r.maximized === "boolean") {
        document.body.classList.toggle("is-maximized", r.maximized);
      }
    }).catch(() => {});
  } catch (_) {}
}
function winResizeStart(e, edge) {
  if (e && e.button !== 0) return;
  e.preventDefault();
  try { api().win_resize_start(edge).catch(() => {}); } catch (_) {}
}
function winMinimize() {
  try { api().win_minimize().catch(() => {}); } catch (_) {}
}
async function winToggleMax() {
  try {
    const r = await api().win_toggle_maximize();
    if (r && typeof r.maximized === "boolean") {
      document.body.classList.toggle("is-maximized", r.maximized);
      const btn = document.getElementById("btn-win-max");
      if (btn) btn.title = r.maximized ? "还原" : "最大化";
    }
  } catch (_) {}
}
function winClose() {
  try { api().win_close().catch(() => {}); } catch (_) {}
}
const GITHUB_REPO_URL = "https://github.com/jxylisty/haidoukit-open";
function openGithubRepo() {
  try {
    const win = window.open(GITHUB_REPO_URL, "_blank", "noopener,noreferrer");
    if (win) win.opener = null;
  } catch (_) {
    window.open(GITHUB_REPO_URL, "_blank");
  }
}

const state = {
  tab: "match",
  wikiSubTab: "codex",
  autoLogOpen: false,
  fxEnabled: false,
  ovAutoStart: true,
  ovHideInGame: true,
  ovClickThrough: false,
  autoJumpMatch: true,
  moodHudEnabled: true,
  moodHudPos: "client_center",
  moodHudEveryWin: true,
  csOverlayEnabled: true,
  csOverlayBench: true,
  csOverlayTeam: true,
  csOverlaySpells: true,
  _renderSeq: 0,
  boot: null,
  match: null,
  matchReadPending: false,
  matchPrediction: null,
  matchPredOpen: false,
  codex: [],
  auto: null,
  autoPickerQuery: "",
  autoPickerRole: "all",
  manual: null,
  selectedHeroId: null,
  autoRefresh: true,
  region: "HN1",
  regionLabel: "艾欧尼亚 (HN1)",
  regionOptions: [],
  // 局内海克斯识别状态
  augStatus: null,
  synergySummary: null,
  synergySyncing: false,
  // LeagueAkari 离线战绩查询状态
  historyInitDone: false, historyInitPending: null, historyEpoch: 0, historyStats: null,
  historyTabs: [],       // [{puuid, label, isSelf}]
  activeHistoryPuuid: "",
  historyProfiles: {},   // puuid -> profile
  historyQueueFilter: "all",   // all | hex_aram | arena | aram | solo | flex | other
  historyResultFilter: "all",  // all | win | loss
  historyHeroQuery: "",
  historyHeroId: null,
  historyPage: 1,
  expandedGames: {},     // gameId -> bool
  // 手册全量筛选状态
  manualCatalog: null,
  manualTab: "heroes",
  manualQuery: "",
  manualRole: "all",
  manualBuffFilter: "all",
  manualHeroSort: "winRate",
  manualRarity: "all",
  manualTier: "all",
  manualPriceRange: "all",
  manualItemSort: "desc",
  // 个人英雄成就墙
  achMode: "arena",
  achStatus: "all",
  achRole: "all",
  achQuery: "",
  achData: {},
  // 聊天室播报模板 & LCU 外观
  chatTemplates: null,
  activeChatTplIdx: 0,
  focusedTplIdx: 0,
  lcuSkinHeroId: 157,
  lcuSkins: [],
  settingsLcuTab: "appearance",
  lcuChallenges: [],
  lcuChallengesLoaded: false,
  lcuSelectedChallengeId: "",
  lcuIconIdInput: "0",
  lcuFakeHours: "0",
  lcuPresets: [],
  lcuPresetsLoaded: false,
  lcuPresetName: "",
  // 创建对局与房间工具
  lobbyState: null,
  lobbyQueues: { available: [], unavailable: [], availableIds: [], groups: [], maps: {} },
  lobbyQueuesLoaded: false,
  lobbyQueuesLoading: false,
  lobbyQueuesFetchedAt: 0,
  lobbyQueuesError: "",
  lobbyFetchEpoch: 0,
  lobbyBusyKey: "",
  lobbySubTab: "matchmaking",
  lobbyCategory: "all",
  lobbyShowUnavailable: false,
  lobbyMaps: {},
  lobbyFriends: [],
  lobbyFriendsLoaded: false,
  lobbyFriendsLoading: false,
  lobbyFriendsError: "",
  lobbyFriendFilter: "online",
  lobbyFriendSearch: "",
  lobbySelectedFriends: [],
  lobbyBots: [],
  lobbyBotsFromLcu: false,
  lobbyQueueSearch: "",
  lobbySelectedQueueId: "",
  lobbyRawQueueId: "",
  lobbyCustom: {
    name: "HaidouKit 5v5 训练模式",
    password: "",
    gameMode: "PRACTICETOOL",
    mapId: 11,
    teamSize: 5,
    mutatorId: 1,
    spectatorPolicy: "AllAllowed",
  },
  lobbyBotTeam: "200",
  lobbyBotDiff: "MEDIUM",
  lobbyBotChampId: 1,
  // 全局 LCU 连接状态（单一数据源）
  lcu: { connected: false, phase: null, phaseCn: "客户端未连接", port: null, me: null },
  // 对局玩家战绩 / 攻略抽屉状态
  matchDrawer: { seq: 0, sideKey: "", idx: -1, mode: "history", puuid: "", cid: 0, queueFilter: "all", syncing: false },
};

async function _httpApiCall(method, args) {
  const resp = await fetch(`/__api/${encodeURIComponent(method)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ args }),
  });
  return await resp.json();
}

const _apiProxy = new Proxy({}, {
  get(_target, prop) {
    if (typeof prop !== "string") return undefined;
    return async (...args) => {
      const pw = window.pywebview;
      if (pw && pw.api && typeof pw._jsApiCallback === "function" && typeof pw.api[prop] === "function") {
        try {
          return await pw.api[prop](...args);
        } catch (e) {
          const msg = String(e && e.message ? e.message : e);
          if (!msg.includes("_jsApiCallback") && !msg.includes("pywebview")) {
            throw e;
          }
        }
      }
      return await _httpApiCall(prop, args);
    };
  },
});

const api = () => _apiProxy;

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function uiIcon(name, size = 13) {
  const s = Number(size) || 13;
  const paths = {
    refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/>',
    more: '<circle cx="5" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.6" fill="currentColor" stroke="none"/>',
    warn: '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><circle cx="12" cy="17" r="0.8" fill="currentColor" stroke="none"/>',
    crown: '<path d="M3 18h18l-1.5-10-4.5 4-3-6-3 6-4.5-4z"/><line x1="4" y1="21" x2="20" y2="21"/>',
    gift: '<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13M5 12v8a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-8"/><path d="M12 8c-1.5-3-5-3-5-.5S10 8 12 8Zm0 0c1.5-3 5-3 5-.5S14 8 12 8Z"/>',
    flame: '<path d="M12 2c.5 3.5-3 5.2-3 8.5a3 3 0 0 0 6 0c0-1.2-.5-2.3-1-3.2 2.4 1.3 4 3.7 4 6.2a6 6 0 1 1-12 0c0-3.8 2.8-6.8 6-11.5z"/>',
    snow: '<line x1="12" y1="2" x2="12" y2="22"/><line x1="3.34" y1="7" x2="20.66" y2="17"/><line x1="20.66" y1="7" x2="3.34" y2="17"/>',
    bolt: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/>',
    star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    bot: '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3" r="1"/><circle cx="9" cy="14" r="1" fill="currentColor" stroke="none"/><circle cx="15" cy="14" r="1" fill="currentColor" stroke="none"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    unlock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>',
    search: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    play: '<polygon points="6 3 20 12 6 21 6 3"/>',
    plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    swords: '<path d="M14.5 17.5L3 6V3h3l11.5 11.5"/><path d="M13 19l6-6"/><path d="M16 16l4 4"/><path d="M19 21l2-2"/><path d="M9.5 6.5L21 18v3h-3L6.5 9.5"/>',
  };
  const body = paths[name];
  if (!body) return "";
  return `<svg class="ui-ic" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

function fmtMatchTime(ts) {
  const n = Number(ts || 0);
  if (!n) return { short: "", full: "" };
  const ms = n < 1e12 ? n * 1000 : n;
  const d = new Date(ms);
  if (Number.isNaN(d.getTime())) return { short: "", full: "" };
  const p2 = (x) => String(x).padStart(2, "0");
  const y = d.getFullYear(), mo = p2(d.getMonth() + 1), da = p2(d.getDate());
  const hh = p2(d.getHours()), mm = p2(d.getMinutes()), ss = p2(d.getSeconds());
  const full = `${y}-${mo}-${da} ${hh}:${mm}:${ss}`;
  const now = new Date();
  const today0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day0 = new Date(y, d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((today0 - day0) / 86400000);
  let short = "";
  if (diffDays === 0) short = `今天 ${hh}:${mm}`;
  else if (diffDays === 1) short = `昨天 ${hh}:${mm}`;
  else if (y === now.getFullYear()) short = `${mo}-${da} ${hh}:${mm}`;
  else short = `${y}-${mo}-${da} ${hh}:${mm}`;
  return { short, full };
}

function setMePill(me, connected = false) {
  const pMe = document.getElementById("pill-me");
  if (!pMe) return;
  if (me && me.name && !me.offline) {
    pMe.className = "pill ok tb-pill tb-interactive";
    const av = me.iconUrl
      ? `<img class="me-pill-av" src="${esc(me.iconUrl)}" onerror="this.style.display='none'" />`
      : "";
    pMe.innerHTML = `${av}<span>${esc(me.name)}${me.tagLine ? `#${esc(me.tagLine)}` : ""} · ${me.level || 0}级</span>`;
  } else if (connected) {
    pMe.className = "pill ok tb-pill tb-interactive";
    pMe.textContent = "客户端已连接（读取资料中…）";
  } else {
    pMe.className = "pill warn tb-pill tb-interactive";
    pMe.textContent = "客户端未连接（点击重连）";
  }
}

function applyGlobalLcu(lcuObj, fallbackMe) {
  const prevConn = !!state.lcu.connected;
  const prevPhase = state.lcu.phase;
  const lcu = lcuObj || {
    connected: !!(fallbackMe && fallbackMe.name && !fallbackMe.offline),
    phase: null,
    phaseCn: "大厅空闲",
    port: null,
    me: fallbackMe || null,
  };
  const connected = !!lcu.connected;
  const me = lcu.me || (connected ? fallbackMe : null);
  state.lcu = {
    connected,
    phase: lcu.phase || null,
    phaseCn: lcu.phaseCn || (connected ? "大厅空闲" : "未连接"),
    port: lcu.port || null,
    me: (me && !me.offline) ? me : null,
  };

  setMePill(state.lcu.me, connected);
  const fph = document.getElementById("foot-phase");
  if (fph) fph.textContent = connected ? (state.lcu.phaseCn || "大厅空闲") : "未连接";

  if (state.tab === "auto" && (prevConn !== connected || prevPhase !== state.lcu.phase)) {
    const autoSub = document.getElementById("auto-lcu-sub");
    if (autoSub) {
      autoSub.textContent = `纯 LCU 本地 REST · ${connected ? `已连接 · 阶段：${state.lcu.phaseCn}` : "等待游戏客户端"}`;
    }
  }

  if (state.tab === "lobby") {
    if (prevConn && !connected) {
      resetLobbyState(false);
      state.lobbyState = { ok: true, connected: false, phase: null, inLobby: false, lobby: null };
      if (typeof _syncLobbyView === "function") _syncLobbyView();
    } else if (!prevConn && connected) {
      refreshLobbyData(true);
    } else {
      const phaseChanged = prevPhase !== state.lcu.phase;
      const needSync = phaseChanged
        || state.lcu.phase === "Lobby"
        || state.lcu.phase === "Matchmaking"
        || !state.lobbyState
        || (!!state.lobbyState.connected !== connected);
      if (needSync) refreshLobbyLiveOnly();
      if (phaseChanged && (state.lcu.phase === "Lobby" || prevPhase === "Lobby")) {
        const age = Date.now() - (state.lobbyQueuesFetchedAt || 0);
        if (age > 10000) fetchLobbyQueues(true);
      }
    }
  } else if (prevConn && !connected) {
    resetLobbyState(false);
  }
  if (state.tab === "chroma" && !prevConn && connected && typeof onChromaLcuConnected === "function") {
    onChromaLcuConnected();
  }
}

async function handleAccountSwitch(newPuuid) {
  invalidateAnalysisHistory();
  state.historyInitDone = false;
  state.historyInitPending = null;
  state.historyEpoch += 1;
  state.historyPage = 1;
  state.expandedGames = {};
  state.historyTabs = state.historyTabs.filter((t) => !t.isSelf);
  state.historyProfiles = {};
  state.activeHistoryPuuid = newPuuid || "";
  state.achData = {};
  if (typeof resetLobbyState === "function") resetLobbyState(true);
  if (typeof resetChromaStoreState === "function") resetChromaStoreState();
  if (state.tab === "chroma" && typeof renderTab === "function") renderTab();
  if (state.tab === "lobby" && typeof refreshLobbyData === "function") refreshLobbyData(true);
  if (state.tab === "history") {
    await initHistoryWorkspace();
    if (state.tab === "history") renderTab();
  } else if (["review", "elo", "wiki"].includes(state.tab)) {
    renderTab();
  }
}

async function reconnectGlobalLcu() {
  if (!api()) return;
  setStatus("正在检测英雄联盟客户端…", "cyan");
  const prevPuuid = state.lcu && state.lcu.me ? state.lcu.me.puuid : null;
  try {
    const r = await api().lcu_reconnect();
    if (r && r.ok && r.lcu) {
      applyGlobalLcu(r.lcu, r.lcu.me);
      const curPuuid = state.lcu && state.lcu.me ? state.lcu.me.puuid : null;
      if (r.lcu.connected) {
        const who = r.lcu.me && r.lcu.me.name ? `：${r.lcu.me.name}` : "";
        showToast(`已连接客户端${who}`);
        setStatus("客户端已连接", "ok");
        if (curPuuid && curPuuid !== prevPuuid) {
          await handleAccountSwitch(curPuuid);
        }
        if (state.tab === "lobby") await refreshLobbyData(true);
      } else {
        showToast("未检测到运行中的英雄联盟客户端");
        setStatus("客户端未连接", "warn");
        if (state.tab === "lobby") await refreshLobbyLiveOnly();
      }
    }
  } catch (_) {
    showToast("检测客户端失败");
  }
}

function setStatus(msg, kind = "dim") {
  const el = document.getElementById("foot-status");
  const dot = document.getElementById("foot-dot");
  if (el) el.textContent = msg;
  const col = kind === "ok" ? "var(--ok)" : kind === "bad" ? "var(--bad)" : kind === "warn" ? "var(--warn)" : "var(--cyan)";
  if (dot) {
    dot.style.background = col;
    dot.style.boxShadow = `0 0 10px ${col}`;
  }
}

let toastTimer = null;
function showToast(msg) {
  const t = document.getElementById("toast");
  if (!t) return;
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.classList.remove("show"); }, 2600);
}

/* ================================================================ 物理微粒引擎 */
class FxEngine {
  constructor() {
    this.canvas = document.getElementById("fx-canvas");
    this.ctx = this.canvas.getContext("2d");
    this.motes = [];
    this.ripples = [];
    this.sparks = [];
    this.mx = -9999;
    this.my = -9999;
    this.raf = null;
    this.lastT = performance.now();
    this._lastDraw = 0;
    this._reducedMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    this.init();
  }

  init() {
    const resize = () => {
      this.w = this.canvas.width = window.innerWidth;
      this.h = this.canvas.height = window.innerHeight;
    };
    resize();
    window.addEventListener("resize", resize);

    const cols = ["#0bc6e3", "#c8aa6e", "#f0e6d2", "#0ac8b9"];
    for (let i = 0; i < 28; i++) {
      this.motes.push({
        x: Math.random() * this.w,
        y: Math.random() * this.h,
        vx: (Math.random() - 0.5) * 14,
        vy: -8 - Math.random() * 14,
        r: 1.2 + Math.random() * 2.2,
        phase: Math.random() * Math.PI * 2,
        col: cols[i % cols.length],
        alpha: 0.30 + Math.random() * 0.45,
      });
    }

    window.addEventListener("mousemove", (e) => {
      this.mx = e.clientX;
      this.my = e.clientY;
    }, { passive: true });
    window.addEventListener("mouseleave", () => { this.mx = -9999; this.my = -9999; });
    window.addEventListener("mousedown", (e) => {
      if (!state.fxEnabled || this._reducedMotion) return;
      this.ripples.push({ x: e.clientX, y: e.clientY, r: 4, life: 1 });
      for (let i = 0; i < 6; i++) {
        const ang = (i / 6) * Math.PI * 2 + (Math.random() - 0.5) * 0.4;
        const spd = 55 + Math.random() * 75;
        this.sparks.push({
          x: e.clientX, y: e.clientY,
          vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd,
          life: 1, col: i % 2 ? "#0bc6e3" : "#f0e6d2",
        });
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && state.fxEnabled && !this._reducedMotion && !this.raf) {
        this.lastT = performance.now();
        this.loop();
      }
    });
    this.loop();
  }

  loop() {
    this.raf = null;
    if (!state.fxEnabled || this._reducedMotion || document.hidden) {
      if (this.canvas) this.canvas.style.display = "none";
      this.ctx.clearRect(0, 0, this.w, this.h);
      return;
    }
    if (this.canvas && this.canvas.style.display === "none") {
      this.canvas.style.display = "";
    }
    const now = performance.now();
    const isBurst = this.ripples.length > 0 || this.sparks.length > 0;
    if (!isBurst && now - this._lastDraw < 32) {
      this.raf = requestAnimationFrame(() => this.loop());
      return;
    }
    this._lastDraw = now;
    const dt = Math.min(0.033, Math.max(0.008, (now - this.lastT) / 1000));
    this.lastT = now;
    const t = now / 1000;
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.w, this.h);

    for (const m of this.motes) {
      m.vx += Math.sin(t * 1.2 + m.phase) * 9 * dt;
      m.vy += (-12 - m.vy) * 0.6 * dt;
      const dx = m.x - this.mx;
      const dy = m.y - this.my;
      const d2 = dx * dx + dy * dy;
      if (d2 > 1 && d2 < 14400) {
        const d = Math.sqrt(d2);
        const f = (1 - d / 120) * 320 * dt;
        m.vx += (dx / d) * f;
        m.vy += (dy / d) * f;
      }
      m.vx *= 0.94;
      m.vy *= 0.96;
      m.x += m.vx * dt;
      m.y += m.vy * dt;
      if (m.y < -10) { m.y = this.h + 10; m.x = Math.random() * this.w; }
      if (m.x < -10) m.x = this.w + 10;
      if (m.x > this.w + 10) m.x = -10;

      ctx.globalAlpha = m.alpha;
      ctx.fillStyle = m.col;
      ctx.beginPath();
      ctx.arc(m.x, m.y, m.r, 0, Math.PI * 2);
      ctx.fill();
    }

    this.ripples = this.ripples.filter((rp) => {
      rp.life -= dt * 2.1;
      if (rp.life <= 0) return false;
      rp.r += dt * 110;
      ctx.globalAlpha = rp.life * 0.55;
      ctx.strokeStyle = "#0bc6e3";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
      ctx.stroke();
      return true;
    });

    this.sparks = this.sparks.filter((sp) => {
      sp.life -= dt * 2.4;
      if (sp.life <= 0) return false;
      sp.vx *= 0.9;
      sp.vy *= 0.9;
      sp.x += sp.vx * dt;
      sp.y += sp.vy * dt;
      ctx.globalAlpha = sp.life;
      ctx.fillStyle = sp.col;
      ctx.beginPath();
      ctx.arc(sp.x, sp.y, 1.8 * sp.life, 0, Math.PI * 2);
      ctx.fill();
      return true;
    });

    ctx.globalAlpha = 1;
    this.raf = requestAnimationFrame(() => this.loop());
  }
}

function animateSpringBar(el, targetPct) {
  if (!el) return;
  if (!state.fxEnabled) {
    el.style.width = `${Math.max(0, Math.min(100, targetPct))}%`;
    return;
  }
  let x = 0, v = 0, last = performance.now();
  const k = 185, c = 18;
  function step(now) {
    const dt = Math.min(0.033, Math.max(0.004, (now - last) / 1000));
    last = now;
    const a = k * (targetPct - x) - c * v;
    v += a * dt;
    x += v * dt;
    el.style.width = `${Math.max(0, Math.min(100, x))}%`;
    if (Math.abs(x - targetPct) > 0.08 || Math.abs(v) > 0.1) {
      requestAnimationFrame(step);
    } else {
      el.style.width = `${targetPct}%`;
    }
  }
  requestAnimationFrame(step);
}

function attachTilt(el) {
  if (!el || !state.fxEnabled) return;
  el.addEventListener("mousemove", (e) => {
    const r = el.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width - 0.5;
    const py = (e.clientY - r.top) / r.height - 0.5;
    el.style.transform = `perspective(500px) rotateX(${(-py * 10).toFixed(2)}deg) rotateY(${(px * 10).toFixed(2)}deg) translateY(-2px)`;
  });
  el.addEventListener("mouseleave", () => {
    el.style.transform = "";
  });
}

/* ================================================================ 顶部动作 & 控制中心 */
function toggleCtrlPopover(ev) {
  if (ev) ev.stopPropagation();
  const pop = document.getElementById("ctrl-popover");
  if (pop) pop.classList.toggle("open");
}

function syncCtrlSwitches() {
  const sw = (id, on) => {
    const el = document.getElementById(id);
    if (el) el.classList.toggle("on", !!on);
  };
  sw("sw-fx", state.fxEnabled);
  sw("sw-ov-auto", state.ovAutoStart);
  sw("sw-ov-hide", state.ovHideInGame);
  sw("sw-ov-ct", state.ovClickThrough);
  sw("sw-auto-jump", state.autoJumpMatch);
  sw("sw-mood-hud", state.moodHudEnabled);
  sw("sw-mood-every-win", state.moodHudEveryWin);
  sw("sw-cs-ov", state.csOverlayEnabled);
  sw("sw-cs-bench", state.csOverlayBench);
  sw("sw-cs-team", state.csOverlayTeam);
  sw("sw-cs-spells", state.csOverlaySpells);
  const dot = document.getElementById("ov-ct-dot");
  if (dot) dot.style.display = state.ovClickThrough ? "inline-block" : "none";
}

async function toggleFx() {
  state.fxEnabled = !state.fxEnabled;
  syncCtrlSwitches();
  if (api()) await api().set_fx(state.fxEnabled);
  if (state.fxEnabled && window._fx && !window._fx.raf) {
    window._fx.lastT = performance.now();
    window._fx.loop();
  }
}

function syncOverlayCtBtn(ct) {
  state.ovClickThrough = !!ct;
  syncCtrlSwitches();
}

async function toggleOverlayCtFromMain() {
  if (!api()) return;
  const r = await api().toggle_overlay_click_through();
  if (r && r.ok) {
    syncOverlayCtBtn(r.clickThrough);
    showToast(r.clickThrough ? "已开启悬浮窗穿透（移至悬浮窗顶栏可拖动或按 Alt+F9 取消）" : "已关闭悬浮窗鼠标穿透");
  }
}

async function toggleOvAuto() {
  state.ovAutoStart = !state.ovAutoStart;
  syncCtrlSwitches();
  if (api()) await api().set_overlay_prefs(state.ovAutoStart, state.ovHideInGame);
  showToast(state.ovAutoStart ? "已开启悬浮窗随软件/选人自动弹出" : "已关闭悬浮窗自动弹出");
}

async function toggleOvHide() {
  state.ovHideInGame = !state.ovHideInGame;
  syncCtrlSwitches();
  if (api()) await api().set_overlay_prefs(state.ovAutoStart, state.ovHideInGame);
  showToast(state.ovHideInGame ? "进入游戏对局后将自动隐藏悬浮窗" : "已关闭游戏内自动隐藏");
}

async function toggleAutoJump() {
  state.autoJumpMatch = !state.autoJumpMatch;
  syncCtrlSwitches();
  if (api()) await api().set_auto_jump(state.autoJumpMatch);
  showToast(state.autoJumpMatch ? "进入选人/对局时将自动切换到「对局」页" : "已关闭自动切换对局页");
}

async function toggleMoodHud() {
  state.moodHudEnabled = !state.moodHudEnabled;
  syncCtrlSwitches();
  if (api()) await api().set_mood_hud(state.moodHudEnabled, state.moodHudPos, state.moodHudEveryWin);
  showToast(state.moodHudEnabled ? "已开启客户端胜利庆贺 / 连败降血压 HUD" : "已关闭胜利/连败提示 HUD");
}

async function toggleMoodEveryWin() {
  state.moodHudEveryWin = !state.moodHudEveryWin;
  syncCtrlSwitches();
  if (api()) await api().set_mood_hud(state.moodHudEnabled, state.moodHudPos, state.moodHudEveryWin);
  showToast(state.moodHudEveryWin ? "已开启每赢一局弹出客户端鼓励横幅" : "已切换为仅连胜/连败时弹出");
}

async function changeMoodHudPos(pos) {
  state.moodHudPos = pos || "client_center";
  if (api()) await api().set_mood_hud(state.moodHudEnabled, state.moodHudPos, state.moodHudEveryWin);
  showToast("HUD 显示位置已更新");
}

async function previewMoodHud(kind) {
  if (!api()) return;
  const r = await api().preview_mood_hud(kind);
  if (r && r.ok) {
    const msg = kind === "win"
      ? "已弹出单局胜利客户端横幅预览"
      : (kind === "hot" ? "已弹出连胜金光客户端横幅预览" : "已弹出降血压穿透预览（不挡鼠标）");
    showToast(msg);
  } else {
    showToast((r && r.error) || "预览失败");
  }
}

async function toggleCsOverlay(part) {
  if (part === "main") state.csOverlayEnabled = !state.csOverlayEnabled;
  else if (part === "bench") state.csOverlayBench = !state.csOverlayBench;
  else if (part === "team") state.csOverlayTeam = !state.csOverlayTeam;
  else if (part === "spells") state.csOverlaySpells = !state.csOverlaySpells;
  syncCtrlSwitches();
  if (api()) {
    await api().set_champ_select_overlay(
      state.csOverlayEnabled,
      state.csOverlayBench,
      state.csOverlayTeam,
      state.csOverlaySpells
    );
  }
  showToast(state.csOverlayEnabled ? "选人阶段原生绘制设置已更新" : "已关闭选人阶段原生绘制");
}

async function previewCsOverlay(mode) {
  if (!api()) return;
  const r = await api().preview_champ_select_overlay(mode || "aram");
  if (r && r.ok) showToast(`已在大厅客户端上预览${mode === "sr" ? "峡谷" : "大乱斗"}原生绘制（6 秒）`);
  else showToast((r && r.error) || "预览失败");
}

async function syncSpellStatsNow() {
  if (!api()) return;
  showToast("正在同步 OP.GG 召唤师技能胜率数据...");
  const r = await api().sync_spell_stats_now();
  if (r && r.ok) showToast(`同步完成：大乱斗 ${r.aramCount} 英雄 / 峡谷 ${r.srCount} 英雄 (${r.version})`);
  else showToast((r && r.error) || "同步失败");
}

window.jumpToPlayerHistory = async function (puuid) {
  if (!puuid) return;
  switchTab("query");
  await openPlayerHistory(puuid);
};

async function toggleOverlay() {
  if (!api()) return;
  const res = await api().toggle_overlay();
  if (res && res.ok) {
    const sp = document.querySelector("#btn-overlay span");
    if (sp) sp.textContent = res.open ? "收起悬浮窗" : "悬浮窗";
    syncOverlayCtBtn(res.clickThrough);
    showToast(res.open ? "已开启海克斯悬浮窗（已锁定在屏幕安全区）" : "悬浮窗已隐藏");
  }
}

async function resetOverlayPos() {
  if (!api()) return;
  const res = await api().reset_overlay_pos();
  if (res && res.ok) showToast(`悬浮窗已归位 (${res.x}, ${res.y})`);
}

async function syncAll() {
  if (!api()) return;
  setStatus("正在同步公开数据源…", "warn");
  const r = await api().sync_all();
  if (r && r.ok) {
    state.codex = [];
    state.manualCatalog = null;
    showToast("公开数据同步完成");
    setStatus("数据已是最新", "ok");
    if (state.tab === "wiki" || state.tab === "settings") renderTab();
  } else {
    setStatus((r && r.error) || "同步失败", "bad");
  }
}

/* ================================================================ 渲染路由 */
function switchTab(tab) {
  const previousTab = state.tab;
  if (tab === "query") {
    state.tab = "history";
  } else if (tab === "codex") {
    state.tab = "wiki";
    state.wikiSubTab = "codex";
  } else if (tab === "manual") {
    state.tab = "wiki";
    state.wikiSubTab = "manual";
  } else {
    state.tab = tab;
  }
  document.querySelectorAll(".nav-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === state.tab);
  });
  renderTab();
  if (state.tab === "lobby" && state.tab !== previousTab && typeof ensureLobbyFresh === "function") {
    ensureLobbyFresh(false);
  }
  if (state.tab !== previousTab) {
    const main = document.getElementById("main-area");
    if (main) {
      main.scrollTop = 0;
      main.classList.remove("tab-enter");
      void main.offsetWidth;
      main.classList.add("tab-enter");
    }
  }
}

function renderTab() {
  const box = document.getElementById("main-area");
  if (!box) return;
  const seq = ++state._renderSeq;
  if (state.tab === "match") renderMatch(box);
  else if (state.tab === "history") renderQuery(box, seq);
  else if (state.tab === "review") renderMatchReview(box, seq);
  else if (state.tab === "elo") renderEloAnalysis(box, seq);
  else if (state.tab === "recap") renderRecap(box, seq);
  else if (state.tab === "wiki") renderWiki(box, seq);
  else if (state.tab === "auto") renderAuto(box, seq);
  else if (state.tab === "lobby") renderLobby(box, seq);
  else if (state.tab === "chroma") renderChromaStore(box, seq);
  else if (state.tab === "settings") renderSettings(box, seq);
  if (typeof enhanceSelects === "function") enhanceSelects(box);
}

function closeAllDropdowns() {
  document.querySelectorAll(".dd-menu.open").forEach((m) => m.classList.remove("open"));
}

function toggleMatchDropdown(id, ev) {
  if (ev) ev.stopPropagation();
  const el = document.getElementById(id);
  const wasOpen = el && el.classList.contains("open");
  closeAllDropdowns();
  if (el && !wasOpen) el.classList.add("open");
}

/* ------------------------------------------------ 1. 对局页（5v5 左右分栏 + 常驻胜率条 + 播报下拉） */
function renderMatchSummaryBar(m) {
  if (!m) return "";
  const pr = state.matchPrediction;
  const names = { general: "综合模型", base: "纯英雄胜率" };
  if (pr && pr.side && pr.side.length) {
    const main = pr.side.find((x) => x.mode === "general") || pr.side[0];
    const bluePct = Math.max(5, Math.min(95, main.adjusted || 50));
    const redPct = 100 - bluePct;
    const sourceBadge = `<span class="pill" style="padding:2px 8px;font-size:11px;border-color:rgba(200,155,60,0.45);color:var(--gold-bright);">本地模型 · ${esc(pr.patch || "")}</span>`;
    const factorsHtml = Array.isArray(pr.factors) && pr.factors.length
      ? pr.factors.slice(0, 3).map((f) => {
          const isPos = f.impact === "pos";
          const col = isPos ? "var(--ok)" : "var(--bad)";
          const bdr = isPos ? "rgba(46,229,157,0.35)" : "rgba(255,107,107,0.35)";
          return `<span class="pill" style="padding:2px 7px;font-size:11px;color:${col};border-color:${bdr};">${esc(f.label)}</span>`;
        }).join("")
      : "";
    return `
      <div class="card match-summary-bar">
        <div style="display:flex;align-items:center;gap:10px;min-width:260px;flex:1;">
          <span class="mono" style="color:var(--blue);font-weight:800;font-size:14px;">我方 ${bluePct.toFixed(1)}%</span>
          <div class="split-bar-track" title="本地 5v5 胜率预测">
            <div class="split-bar-blue" style="width:${bluePct}%;"></div>
            <div class="split-bar-mid"></div>
          </div>
          <span class="mono" style="color:var(--red);font-weight:800;font-size:14px;">${redPct.toFixed(1)}% 对方</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          ${sourceBadge}
          ${pr.side.map((item) => {
            const col = item.adjusted >= 55 ? "var(--ok)" : item.adjusted <= 45 ? "var(--bad)" : "var(--gold-bright)";
            return `<span class="pill" style="padding:2px 8px;font-size:11.5px;">${names[item.mode] || item.mode} <strong class="mono" style="color:${col};">${item.adjusted.toFixed(1)}%</strong></span>`;
          }).join("")}
          ${factorsHtml}
          <button class="btn btn-xs" title="重新测算胜率" onclick="doPredictCurrent()">${uiIcon("refresh", 13)}</button>
        </div>
      </div>
    `;
  }
  return `
    <div class="card match-summary-bar">
      <div style="display:flex;align-items:center;gap:12px;font-size:12.5px;color:var(--dim);">
        <span>我方阵容 <strong class="mono" style="color:var(--blue);font-size:13.5px;">${(m.myTeam || []).length} 人</strong></span>
        <span>vs</span>
        <span>对方阵容 <strong class="mono" style="color:var(--red);font-size:13.5px;">${(m.theirTeam || []).length} 人</strong></span>
        ${m.verdict ? `<span class="pill gold" style="padding:2px 8px;font-size:11.5px;">${esc(m.verdict)}</span>` : ""}
      </div>
      <button class="btn btn-gold" style="height:28px;padding:0 12px;font-size:12px;" onclick="doPredictCurrent()">测算 5v5 胜率</button>
    </div>
  `;
}

function renderMatchAlertsBar(m) {
  const alerts = (m && m.alerts) || [];
  if (!alerts.length) return "";
  const enemy = alerts.filter((a) => a.side === "their");
  const ally = alerts.filter((a) => a.side !== "their");
  return `
    <div class="card intel-alert-bar">
      ${enemy.length ? `
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="color:var(--red);font-weight:800;display:inline-flex;align-items:center;gap:5px;">${uiIcon("warn", 13)}敌方预警</span>
          ${enemy.map((a) => `<span class="mini-tag ${a.level === "danger" ? "danger" : "warn"}">${esc(a.text)}</span>`).join("")}
        </div>
      ` : ""}
      ${ally.length ? `
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="color:var(--cyan);font-weight:700;">我方情报</span>
          ${ally.map((a) => `<span class="mini-tag ${a.level === "danger" ? "danger" : "cyan"}">${esc(a.text)}</span>`).join("")}
        </div>
      ` : ""}
    </div>
  `;
}

function _renderBalancePills(bb, compact = true) {
  if (!bb || !bb.items || !bb.items.length) return "";
  const items = compact ? bb.items.slice(0, 3) : bb.items;
  return `<span class="buff-row">${items.map((it) => {
    const cls = it.isBuff ? "up" : "down";
    const lbl = compact ? it.short : it.label;
    const tip = `${it.label} ${it.text}${bb.patch ? ` (v${bb.patch})` : ""}`;
    return `<span class="buff-pill ${cls}${compact ? " compact" : ""}" title="${esc(tip)}">${esc(lbl)}${esc(it.text)}</span>`;
  }).join("")}</span>`;
}

function _renderPlayerCard(r, sideKey, idx) {
  const badges = [];
  const pushBadge = (prio, html, tipText = "") => badges.push({ prio, html, tipText });
  if (r.isMe && r.achieveBadge) {
    pushBadge(2, `<span class="mini-tag warn" title="${esc(r.achieveBadge.tip)}">${esc(r.achieveBadge.text)}</span>`, r.achieveBadge.text);
  }
  if (r.tag) pushBadge(2, `<span class="mini-tag">${esc(r.tag)}</span>`, r.tag);
  if (r.seen >= 1) pushBadge(2, `<span class="mini-tag cyan">第${r.seen + 1}次</span>`, `第${r.seen + 1}次遇到`);
  if (r.premade) {
    let pmCls = `pm-c${r.premadeColorIdx || 0}`;
    let pmIcon = "";
    let pmTxt = r.premade;
    let pmPrio = 2;
    const tips = [];
    if (r.premadeEmperorTeam) {
      pmCls = "danger";
      pmIcon = uiIcon("crown", 11);
      pmTxt = `${r.premade}·皇帝车`;
      pmPrio = 1;
      if (r.premadeEmperorTeam.detail) tips.push(r.premadeEmperorTeam.detail);
    } else if (r.premadeDamageTeam) {
      pmCls = "danger";
      pmIcon = uiIcon("gift", 11);
      pmTxt = `${r.premade}·红包车`;
      pmPrio = 1;
      if (r.premadeDamageTeam.detail) tips.push(r.premadeDamageTeam.detail);
    } else if (r.premadeWinRateTeam) {
      pmCls = "danger";
      pmIcon = uiIcon("flame", 11);
      pmTxt = r.premadeTeamWinRate != null ? `${r.premade} ${r.premadeTeamWinRate}%` : `${r.premade}`;
      pmPrio = 1;
    }
    if (r.premadeMates && r.premadeMates.length) tips.push(`同队：${r.premadeMates.join("、")}`);
    pushBadge(pmPrio, `<span class="mini-tag ${pmCls}" title="${esc(tips.join(" | "))}">${pmIcon}${esc(pmTxt)}</span>`, pmTxt);
  }
  const it = r.intel || null;
  if (it) {
    if (it.isEmperor) {
      pushBadge(1, `<span class="mini-tag danger" title="疑似皇帝局核心收割位">${uiIcon("crown", 11)}皇帝</span>`, "皇帝");
    }
    if (it.flashSwap) {
      const fsPrefix = it.isSuspectBooster ? "疑似代练·" : "";
      pushBadge(1, `<span class="mini-tag danger" title="${esc(it.flashSwap.detail || "")}">${uiIcon("bolt", 11)}${fsPrefix}${esc(it.flashSwap.label)}</span>`, `${fsPrefix}${it.flashSwap.label}`);
    }
    if ((it.streak || 0) >= 4) {
      pushBadge(2, `<span class="mini-tag ${sideKey === "their" ? "danger" : "ok"}">${it.streak}连胜</span>`, `${it.streak}连胜`);
    } else if ((it.streak || 0) <= -4) {
      pushBadge(2, `<span class="mini-tag mute">${Math.abs(it.streak)}连败</span>`, `${Math.abs(it.streak)}连败`);
    }
  }
  badges.sort((a, b) => a.prio - b.prio);
  const visibleBadges = badges.slice(0, 3);
  const hiddenTips = badges.slice(3).map((b) => b.tipText).filter(Boolean);
  const badgeHtml = visibleBadges.map((b) => b.html).join("")
    + (hiddenTips.length ? `<span class="mini-tag mute" title="${esc(hiddenTips.join(" · "))}">+${hiddenTips.length}</span>` : "");
  const recentTxt = (it && it.games >= 3) ? `近${it.games}局 ${it.winRate}% · KDA ${it.kda}` : "";

  const cardTip = r.isMe
    ? "点击查看本英雄攻略与海克斯（抽屉顶部可切战绩）"
    : "点击查看该玩家近期战绩";

  return `
    <div class="player-card ${r.isMe ? "is-me" : ""}" title="${cardTip}" onclick="openMatchPlayerDrawer('${sideKey}', ${idx})">
      ${r.iconUrl ? `<img class="avatar-44 ${sideKey === "my" ? "avatar-blue" : "avatar-red"}" src="${r.iconUrl}" />` : `<div class="avatar-44"></div>`}
      <div style="min-width:0;">
        <div style="display:flex;align-items:center;gap:6px;min-width:0;">
          <span style="font-weight:700;font-size:13.5px;color:${r.isMe ? "var(--gold-bright)" : "var(--fg)"};white-space:nowrap;">${esc(r.heroName)}</span>
          ${r.summonerIconUrl ? `<img class="summoner-avatar-xs" style="width:16px;height:16px;" src="${esc(r.summonerIconUrl)}" onerror="this.style.display='none'" />` : ""}
          <span style="font-size:12px;color:${r.isMe ? "var(--gold)" : "var(--dim)"};overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
            ${esc(r.name)}${r.tagLine ? `<span style="opacity:0.65;">#${esc(r.tagLine)}</span>` : ""}
          </span>
        </div>
        <div style="display:flex;align-items:center;gap:8px;margin-top:3px;font-size:11.5px;color:var(--dim);flex-wrap:wrap;">
          <span class="mono">胜率 <strong style="color:${(r.winRate ?? 50) >= 52 ? "var(--ok)" : (r.winRate ?? 50) <= 48 ? "var(--bad)" : "var(--fg)"};">${r.winRate != null ? `${r.winRate.toFixed(1)}%` : "—"}</strong></span>
          ${recentTxt ? `<span class="mono" style="color:${it.winRate >= 65 ? "var(--warn)" : "var(--dim)"};">${esc(recentTxt)}</span>` : `<span class="mono">选取 ${r.pickRate != null ? `${r.pickRate.toFixed(1)}%` : "—"}</span>`}
          ${r.damageType ? `<span>${esc(r.damageType)}</span>` : ""}
          ${_renderBalancePills(r.balanceBuffs, true)}
          ${badgeHtml ? `<span class="pc-badges">${badgeHtml}</span>` : ""}
        </div>
      </div>
      <div style="display:flex;flex-direction:column;align-items:flex-end;gap:3px;">
        <div style="display:flex;align-items:center;gap:4px;">
          <button class="btn card-send-btn" onclick="event.stopPropagation();openMatchPlayerDrawer('${sideKey}', ${idx}, 'history')" title="查看该玩家近期战绩">战绩</button>
          <button class="btn card-send-btn" onclick="event.stopPropagation();broadcastSinglePlayerBySide('${sideKey}', ${idx})" title="按默认模板发送到选人聊天室">发送</button>
          <span class="mono" style="font-size:15px;font-weight:800;color:${r.tierColor || "var(--fg)"};">${r.score ?? "—"}</span>
        </div>
        <span style="font-size:11.5px;color:${r.tierColor || "var(--dim)"};">${esc(r.tier) || "未查"}</span>
      </div>
    </div>
  `;
}

function renderMatch(box) {
  const m = state.match;
  if (!state.chatTemplates && !chatTemplatesRequest && api()) {
    _ensureChatTemplates().then(() => {
      if (state.chatTemplates && state.tab === "match") renderTab();
    }).catch(() => {});
  }
  const tpls = state.chatTemplates || [];
  const activeIdx = state.activeChatTplIdx || 0;

  box.innerHTML = `
    <div class="page-head">
      <div style="display:flex;align-items:baseline;">
        <h2 class="page-title">当前对局</h2>
        <span class="page-sub">${m ? `${esc(m.queueName)} · ${esc(m.phase)}${m.verdict ? ` · ${esc(m.verdict)}` : ""}` : "读取客户端当前选人或对局"}</span>
      </div>
      <div class="toolbar">
        <button class="btn btn-sm btn-gold" style="font-size:13px;" onclick="doPredictCurrent()">测算 5v5 胜率</button>
        <div class="dd-wrap">
          <button class="btn btn-sm" style="font-size:13px;" onclick="toggleMatchDropdown('dd-broadcast', event)">播报 ▾</button>
          <div id="dd-broadcast" class="dd-menu" onclick="event.stopPropagation()">
            ${m ? `<button class="dd-item" onclick="closeAllDropdowns();broadcastTeamBrief()"><span>一键发送队伍速报</span><span style="color:var(--cyan);font-size:11px;">聊天室</span></button><div class="dd-sep"></div>` : ""}
            <div style="padding:3px 10px;font-size:11px;color:var(--mute);">当前单人模板：</div>
            ${tpls.length ? tpls.map((t, i) => `
              <button class="dd-item ${i === activeIdx ? "active" : ""}" onclick="selectActiveTpl(${i});closeAllDropdowns()">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(t.name)}</span>
                ${i === activeIdx ? `<span style="font-size:11px;">✓</span>` : ""}
              </button>
            `).join("") : `<div style="padding:4px 10px;font-size:12px;color:var(--dim);">加载模板中…</div>`}
            <div class="dd-sep"></div>
            <button class="dd-item" onclick="closeAllDropdowns();openTemplateModal()"><span>管理播报模板…</span><span style="color:var(--gold);display:inline-flex;">${uiIcon("edit", 13)}</span></button>
          </div>
        </div>
        <button class="btn btn-icon" title="${state.matchReadPending ? "正在读取对局" : "立即刷新对局"}" onclick="doDetectMatch()" ${state.matchReadPending ? "disabled" : ""}>${state.matchReadPending ? "…" : uiIcon("refresh", 14)}</button>
        <div class="dd-wrap">
          <button class="btn btn-icon" title="更多操作" onclick="toggleMatchDropdown('dd-match-more', event)">${uiIcon("more", 15)}</button>
          <div id="dd-match-more" class="dd-menu" onclick="event.stopPropagation()">
            <button class="dd-item" onclick="closeAllDropdowns();openEncountersModal()"><span>最近遇到</span></button>
            <button class="dd-item" onclick="closeAllDropdowns();doPredictCurrent()"><span>测算 5v5 胜率</span></button>
            <button class="dd-item" onclick="closeAllDropdowns();switchTab('auto')"><span>自动化设置</span></button>
          </div>
        </div>
      </div>
    </div>

    ${renderMatchSummaryBar(m)}
    ${renderMatchAlertsBar(m)}

    ${m ? `
      <div class="match-split">
        <div class="card team-panel team-blue">
          <div class="team-head">
            <span style="font-weight:800;color:var(--blue);font-size:14px;">我方阵容 (${m.myTeam.length})</span>
            <span style="font-size:11.5px;color:var(--dim);">点击自己看攻略 · 点击队友查战绩</span>
          </div>
          ${m.myTeam.map((p, i) => _renderPlayerCard(p, "my", i)).join("")}
        </div>
        <div class="card team-panel team-red">
          <div class="team-head">
            <span style="font-weight:800;color:var(--red);font-size:14px;">对方阵容 (${m.theirTeam.length})</span>
            <span style="font-size:11.5px;color:var(--dim);">点击卡片查战绩 · 悬停可播报</span>
          </div>
          ${m.theirTeam.map((p, i) => _renderPlayerCard(p, "their", i)).join("")}
        </div>
      </div>
    ` : `
      <div class="card" style="padding:52px 20px;text-align:center;">
        <div style="font-size:18px;font-weight:700;color:var(--gold-bright);margin-bottom:8px;">等待海克斯对局接入</div>
        <div style="color:var(--dim);margin-bottom:18px;">进入大乱斗选人或对局后，软件会自动检测并载入双方阵容、英雄数据与历史相遇标记；也可点击右上角刷新按钮立即读取。</div>
        <button class="btn btn-accent" onclick="doDetectMatch()" ${state.matchReadPending ? "disabled" : ""}>${state.matchReadPending ? "正在读取对局…" : "立即读取对局"}</button>
      </div>
    `}
  `;
}

async function doDetectMatch() {
  if (state.matchReadPending) return;
  state.matchReadPending = true;
  setStatus("正在读取 LCU 对局…", "warn");
  if (state.tab === "match") renderTab();
  try {
    const r = await api().detect_match();
    if (r?.ok) {
      state.match = r.match;
      setStatus("已读取当前对局", "ok");
    } else {
      showToast(r?.message || r?.error || "未读到对局");
      setStatus(r?.empty ? "未检测到对局" : "读取对局失败", r?.empty ? "dim" : "bad");
    }
  } catch (error) {
    setStatus("读取对局失败", "bad");
    showToast(error.message);
  } finally {
    state.matchReadPending = false;
    if (state.tab === "match") renderTab();
  }
}

/* ------------------------------------------------ 2. 自动化页（LeagueAkari 级定制 + 可编辑播报模板 + 备战席点选） */
const TPL_VARS = [
  ["{name}", "召唤师名"],
  ["{hero}", "英雄"],
  ["{winRate}", "胜率%"],
  ["{kda}", "KDA"],
  ["{tier}", "段位"],
  ["{premade}", "组排"],
  ["{side}", "阵营"],
];

function _samplePlayerForTpl() {
  const p = state.match && state.match.myTeam && state.match.myTeam[0];
  if (p) return { ...p, side: "我方" };
  return { name: "示例召唤师", tagLine: "12345", heroName: "寒冰射手", winRate: 53.6, kda: 4.2, score: 1760, tier: "大师", premade: "双排", side: "我方" };
}

async function renderAuto(box, seq) {
  if (!state.auto && api()) {
    const r = await api().get_automation();
    if (seq !== state._renderSeq) return;
    if (r && r.ok) state.auto = r;
  }
  if (!state.augStatus && api()) {
    try { await refreshAugStatus(); } catch (_) {}
    if (seq !== state._renderSeq) return;
  }
  if (!state.codex.length && api()) {
    const cr = await api().get_codex_list("");
    if (seq !== state._renderSeq) return;
    if (cr && cr.ok) state.codex = cr.champions;
  }
  if (seq !== state._renderSeq) return;

  const snap = (state.auto && state.auto.snapshot) || { enabled: false, cfg: {}, client: false, phase_cn: "空闲", log: [], counts: {} };
  const bench = (state.auto && state.auto.benchList) || [];
  const cfg = snap.cfg || {};
  const aug = state.augStatus || {};
  const roleOpts = [["all", "全部"], ["fighter", "战士"], ["mage", "法师"], ["assassin", "刺客"], ["marksman", "射手"], ["tank", "坦克"], ["support", "辅助"], ["topwr", "高胜率"]];

  const renderSwitchItem = (k, t, d, subHtml = "") => `
    <div style="padding:7px 0;border-bottom:1px solid rgba(255,255,255,0.06);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
        <div style="min-width:0;">
          <div style="font-weight:700;font-size:13px;">${t}</div>
          <div style="font-size:11.5px;color:var(--dim);">${d}</div>
        </div>
        <div class="switch ${cfg[k] ? "on" : ""}" style="flex-shrink:0;" onclick="toggleAutoKey('${k}', ${!cfg[k]})"></div>
      </div>
      ${subHtml}
    </div>
  `;

  const benchSub = cfg.bench_swap ? `
    <div class="auto-subparam">
      <span style="color:var(--dim);">备战席抓取延迟</span>
      <div class="seg-pills">
        ${[0, 1.2, 2.5, 4].map((v) => `<button class="seg-pill ${Number(cfg.bench_delay ?? 1.2) === v ? "active" : ""}" onclick="toggleAutoKey('bench_delay', ${v})">${v === 0 ? "立即" : v + "秒"}</button>`).join("")}
      </div>
    </div>
  ` : "";

  const spellsSub = cfg.auto_spells ? `
    <div class="auto-subparam">
      <span style="color:var(--dim);">闪现键位偏好</span>
      <div class="seg-pills">
        ${[["auto", "自适应"], ["D", "固定 D"], ["F", "固定 F"]].map(([v, lbl]) => `<button class="seg-pill ${(cfg.flash_pos || "auto") === v ? "active" : ""}" onclick="toggleAutoKey('flash_pos', '${v}')">${lbl}</button>`).join("")}
      </div>
    </div>
  ` : "";

  const skinSub = cfg.auto_random_skin ? `
    <div class="auto-subparam">
      <span style="color:var(--dim);">随机换肤策略</span>
      <div class="seg-pills">
        ${[["chroma_first", "炫彩优先"], ["all_owned", "全部已拥有"], ["chroma_only", "仅随机炫彩"]].map(([v, lbl]) => `<button class="seg-pill ${(cfg.skin_random_mode || "chroma_first") === v ? "active" : ""}" onclick="toggleAutoKey('skin_random_mode', '${v}')">${lbl}</button>`).join("")}
      </div>
    </div>
  ` : "";

  const chatSub = cfg.auto_chat_brief ? `
    <div class="auto-subparam">
      <span style="color:var(--dim);">使用「播报模板」中的默认模板</span>
      <button class="btn" style="height:24px;padding:0 9px;font-size:11.5px;" onclick="openTemplateModal()">编辑模板</button>
    </div>
  ` : "";

  const acceptSub = cfg.auto_accept ? `
    <div class="auto-subparam">
      <span style="color:var(--dim);">自动接受延迟</span>
      <div class="seg-pills">
        ${[0, 1.5, 3, 5].map((v) => `<button class="seg-pill ${Number(cfg.accept_delay || 0) === v ? "active" : ""}" onclick="toggleAutoKey('accept_delay', ${v})">${v === 0 ? "立即" : v + "秒"}</button>`).join("")}
      </div>
    </div>
  ` : "";

  const againSub = cfg.auto_play_again ? `
    <div class="auto-subparam">
      <span style="color:var(--dim);">结算回房延迟</span>
      <div class="seg-pills">
        ${[1, 3, 6, 10].map((v) => `<button class="seg-pill ${Number(cfg.again_delay ?? 3) === v ? "active" : ""}" onclick="toggleAutoKey('again_delay', ${v})">${v}秒</button>`).join("")}
      </div>
    </div>
  ` : "";

  const lastLog = (snap.log && snap.log.length) ? snap.log[snap.log.length - 1] : null;

  const lcuOk = state.lcu.connected || snap.client;
  const lcuPhase = state.lcu.connected ? state.lcu.phaseCn : snap.phase_cn;

  box.innerHTML = `
    <div class="page-head">
      <div style="display:flex;align-items:baseline;">
        <h2 class="page-title">自动化</h2>
        <span id="auto-lcu-sub" class="page-sub">纯 LCU 本地 REST · ${lcuOk ? `已连接 · 阶段：${esc(lcuPhase)}` : "等待游戏客户端"}</span>
      </div>
      <div class="toolbar">
        <span style="color:var(--gold-bright);font-weight:700;font-size:13px;">总开关</span>
        <div class="switch ${cfg.enabled ? "on" : ""}" onclick="toggleAutoKey('enabled', ${!cfg.enabled})"></div>
      </div>
    </div>

    <div class="auto-layout">
      <div class="card">
        <div class="auto-group-title">选人阶段</div>
        ${renderSwitchItem("bench_swap", "备战席自动换英雄", "目标英雄出现在备战席时立即交换（大乱斗）", benchSub)}
        ${renderSwitchItem("auto_trade", "自动处理交换请求", "队友用更优先英雄发起交换时自动接受")}
        ${renderSwitchItem("auto_runes", "选人自动套用推荐符文", "英雄锁定/变更时自动写入并切到推荐符文页")}
        ${renderSwitchItem("auto_spells", "选人自动设置推荐技能", "自动带雪球/闪现等模式推荐技能", spellsSub)}
        ${renderSwitchItem("auto_item_set", "选人自动写入局内出装", "英雄锁定/变更时将 HaidouKit 推荐出装同步至 LOL 局内商店")}
        ${renderSwitchItem("auto_random_skin", "选人自动随机已拥有皮肤 / 炫彩", "随到英雄后自动换上已拥有的炫彩或皮肤", skinSub)}
        ${renderSwitchItem("auto_chat_brief", "进选人自动播报战绩", "进入选人 3 秒后按默认模板发一条队伍播报", chatSub)}

        <div class="auto-group-title">匹配与通用</div>
        ${renderSwitchItem("auto_accept", "自动接受对局", "匹配成功后自动点击接受，支持延迟防秒退", acceptSub)}
        ${renderSwitchItem("auto_reconnect", "自动重连", "掉线后等待 8 秒，再核对对局状态并尝试一次")}

        <div class="auto-group-title">结算后</div>
        ${renderSwitchItem("auto_honor", "自动点赞", "结算时自动把票投给队友，票用完为止")}
        ${renderSwitchItem("auto_play_again", "自动回到房间", "结算后按设定延迟自动回房", againSub)}

        <div class="auto-group-title" style="display:flex;align-items:center;justify-content:space-between;">
          <span>局内海克斯与 Tab 辅助</span>
          <span class="pill ${(aug.enabled || aug.tabHud) ? "ok" : ""}" style="padding:1px 7px;font-size:11px;font-weight:600;">${(aug.enabled || aug.tabHud) ? "运行中" : "已关闭"}</span>
        </div>
        <div style="font-size:11.5px;color:var(--dim);line-height:1.5;margin-bottom:4px;">
          三选一或按住 Tab 时在游戏内原生显示推荐；<span style="color:var(--warn);">游戏请用「无边框」模式</span>。
        </div>
        <div style="padding:7px 0;border-bottom:1px solid rgba(255,255,255,0.06);display:flex;align-items:center;justify-content:space-between;gap:10px;">
          <div style="min-width:0;">
            <div style="font-weight:700;font-size:13px;">开启局内识别</div>
            <div style="font-size:11.5px;color:var(--dim);">自动捕获海克斯三选一与刷新重随</div>
          </div>
          <div class="switch ${aug.enabled ? "on" : ""}" style="flex-shrink:0;" onclick="toggleAugOcr()"></div>
        </div>
        <div style="padding:7px 0;border-bottom:1px solid rgba(255,255,255,0.06);display:flex;align-items:center;justify-content:space-between;gap:10px;">
          <div style="min-width:0;">
            <div style="font-weight:700;font-size:13px;">卡下原生叠加显示</div>
            <div style="font-size:11.5px;color:var(--dim);">在三张卡下方直接绘制排名、协同与配装预告</div>
          </div>
          <div class="switch ${aug.overlay ? "on" : ""}" style="flex-shrink:0;" onclick="toggleAugOverlay()"></div>
        </div>
        <div style="padding:7px 0;display:flex;align-items:center;justify-content:space-between;gap:10px;">
          <div style="min-width:0;">
            <div style="font-weight:700;font-size:13px;">按住 Tab 显示动态胜率与连携出装</div>
            <div style="font-size:11.5px;color:var(--dim);">仅游戏前台按住 Tab 时贴于记分板下方，松开即隐（只读 2999）</div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
            <button class="btn" style="height:24px;padding:0 8px;font-size:11px;" onclick="previewTabHud()">预览</button>
            <div class="switch ${aug.tabHud ? "on" : ""}" onclick="toggleTabHud()"></div>
          </div>
        </div>
        ${aug.enabled ? `
          <div class="mono" style="margin-top:4px;padding:5px 8px;border-radius:7px;background:rgba(1,10,19,0.5);font-size:11px;color:var(--dim);">
            状态 ${esc(aug.state || "-")} · 已抓 ${aug.frames || 0} 帧 · 命中 ${aug.hits || 0} 次
            ${aug.dpiScale && aug.dpiScale !== 1 ? ` · 缩放 ${aug.dpiScale}×` : ""}
            ${aug.detail ? ` · ${esc(aug.detail)}` : ""}
          </div>
        ` : ""}
        ${(aug.pickedAugments && aug.pickedAugments.length) ? `
          <div style="margin-top:4px;padding:5px 8px;border-radius:7px;background:rgba(1,10,19,0.45);font-size:11px;color:var(--gold);display:flex;align-items:center;justify-content:space-between;gap:8px;">
            <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">本局已选：${aug.pickedAugments.map((x) => esc(x)).join(" / ")}</span>
            <button class="btn" style="height:20px;padding:0 6px;font-size:10.5px;flex-shrink:0;" onclick="clearPickedAugments()">清空</button>
          </div>
        ` : ""}
      </div>

      <div class="card" style="display:flex;flex-direction:column;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <h3 class="card-title" style="margin:0;">备战席英雄优先级（${bench.length}/20 · 点击头像添加/取消）</h3>
          ${bench.length ? `<button class="btn" style="height:26px;padding:0 10px;font-size:12px;color:var(--bad);" onclick="clearBenchList()">清空</button>` : ""}
        </div>

        <div class="prio-chips">
          ${bench.length ? bench.map((b, i) => `
            <div class="prio-chip">
              <span class="mono" style="color:var(--gold);font-weight:800;">#${i + 1}</span>
              ${b.iconUrl ? `<img src="${b.iconUrl}" />` : ""}
              <span>${esc(b.name)}</span>
              <button class="chip-btn" title="前移" onclick="moveBench(${i}, -1)">←</button>
              <button class="chip-btn" title="后移" onclick="moveBench(${i}, 1)">→</button>
              <button class="chip-btn" title="移除" style="color:var(--bad);" onclick="removeBench(${i})">×</button>
            </div>
          `).join("") : `<div style="color:var(--mute);font-size:12.5px;padding:4px 0;">暂未选择目标英雄，在下方网格点击任意头像即可加入</div>`}
        </div>

        <div style="border-top:1px solid rgba(255,255,255,0.08);padding-top:10px;">
          <div class="toolbar" style="margin-bottom:8px;">
            <input id="auto-picker-q" class="input" value="${esc(state.autoPickerQuery)}" placeholder="搜索英雄名 / 拼音别名…" style="flex:1;height:34px;" oninput="state.autoPickerQuery=this.value;drawAutoPickerGrid()" />
          </div>
          <div class="filter-bar" style="margin-top:0;margin-bottom:10px;">
            ${roleOpts.map(([k, l]) => `<button class="filter-pill ${state.autoPickerRole === k ? "active" : ""}" onclick="state.autoPickerRole='${k}';renderTab()">${l}</button>`).join("")}
          </div>
          <div class="picker-grid" id="auto-picker-grid" style="max-height:460px;"></div>
        </div>
      </div>
    </div>

    <div class="card auto-log-drawer">
      <div style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;" onclick="state.autoLogOpen=!state.autoLogOpen;renderTab()">
        <div style="display:flex;align-items:center;gap:12px;min-width:0;">
          <span style="font-weight:700;color:var(--gold);font-size:13px;">执行日志</span>
          <span class="mono" style="font-size:11.5px;color:var(--dim);">接受${snap.counts?.accept || 0} · 换${snap.counts?.bench || 0} · 赞${snap.counts?.honor || 0} · 回房${snap.counts?.again || 0}</span>
          ${!state.autoLogOpen && lastLog ? `<span style="font-size:12px;color:var(--mute);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">最近：${esc(lastLog.t)} ${esc(lastLog.text)}</span>` : ""}
        </div>
        <button class="btn" style="height:26px;padding:0 10px;font-size:11.5px;">${state.autoLogOpen ? "收起 ▴" : "展开 ▾"}</button>
      </div>
      ${state.autoLogOpen ? `
        <div class="auto-log-list" style="margin-top:10px;">
          ${(snap.log && snap.log.length) ? snap.log.slice().reverse().map((lg) => `
            <div class="auto-log-item">
              <span class="mono" style="color:var(--mute);">${esc(lg.t)}</span>
              <span style="color:${lg.kind === "ok" ? "var(--ok)" : lg.kind === "bad" ? "var(--bad)" : "var(--dim)"};">${esc(lg.text)}</span>
            </div>
          `).join("") : `<div style="color:var(--mute);font-size:12px;">开启「总开关」后将记录自动接受/换英雄/点赞等事件</div>`}
        </div>
      ` : ""}
    </div>
  `;
  drawAutoPickerGrid();
}

async function loadLcuSkins(cid) {
  if (!cid || !api()) return;
  state.lcuSkinHeroId = Number(cid);
  const r = await api().lcu_get_hero_skins(Number(cid));
  if (r && r.ok) {
    state.lcuSkins = r.skins || [];
    const sel = document.getElementById("lcu-bg-skin");
    if (sel) {
      sel.innerHTML = state.lcuSkins.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
    }
  }
}

async function applyProfileBg() {
  const sel = document.getElementById("lcu-bg-skin");
  const sid = sel && sel.value;
  if (!sid) { showToast("请先选择皮肤"); return; }
  const r = await api().lcu_set_profile_bg(Number(sid));
  if (r && r.ok) showToast("个人主页背景已更换");
  else showToast((r && r.error) || "更换失败");
}

async function applyPresenceState() {
  const avail = (document.getElementById("lcu-avail") || {}).value || "chat";
  const tier = (document.getElementById("lcu-tier") || {}).value || "NONE";
  const msg = (document.getElementById("lcu-status-msg") || {}).value ?? null;
  const fakeHrs = Number((document.getElementById("lcu-fake-hours") || {}).value ?? state.lcuFakeHours ?? 0);
  state.lcuFakeHours = String(fakeHrs || 0);
  const r = await api().lcu_set_presence(msg, avail, tier, "I", "RANKED_SOLO_5x5", fakeHrs > 0 ? fakeHrs : 0);
  if (r && r.ok) showToast(fakeHrs > 0 ? `已应用在线状态与「游戏中 ${fakeHrs} 小时」整活` : "在线状态与段位伪装已应用");
  else showToast((r && r.error) || "应用失败");
}

function setSettingsLcuTab(tab) {
  state.settingsLcuTab = ["appearance", "fun", "keys"].includes(tab) ? tab : "appearance";
  renderTab();
  if (state.settingsLcuTab === "fun" && !state.lcuChallengesLoaded) {
    loadLcuChallenges(false);
  } else if (state.settingsLcuTab === "keys" && !state.lcuPresetsLoaded) {
    loadLcuSettingsPresets(false);
  }
}

async function loadLcuChallenges(force = false) {
  if (!api() || (!force && state.lcuChallengesLoaded)) return;
  const r = await api().lcu_get_challenges();
  if (r && r.ok) {
    state.lcuChallenges = r.tokens || [];
    state.lcuChallengesLoaded = true;
    if (!state.lcuSelectedChallengeId && state.lcuChallenges.length) {
      state.lcuSelectedChallengeId = String((r.equippedIds && r.equippedIds[0]) || state.lcuChallenges[0].id);
    }
    if (state.tab === "settings" && state.settingsLcuTab === "fun") renderTab();
  } else if (force) {
    showToast((r && r.error) || "读取成就勋章失败");
  }
}

async function applyTripleChallenge() {
  if (!api()) return;
  const cid = Number((document.getElementById("lcu-challenge-sel") || {}).value || state.lcuSelectedChallengeId);
  if (!cid || cid <= 0) { showToast("请先选择一个已解锁的成就勋章"); return; }
  state.lcuSelectedChallengeId = String(cid);
  const r = await api().lcu_set_challenge_tokens([cid, cid, cid]);
  if (r && r.ok) showToast("已三连佩戴同一枚成就勋章！");
  else showToast((r && r.error) || "设置三连勋章失败");
}

async function clearChallengeTokens() {
  if (!api()) return;
  const r = await api().lcu_set_challenge_tokens([]);
  if (r && r.ok) showToast("已清空全部展示勋章");
  else showToast((r && r.error) || "清空勋章失败");
}

async function applyProfileIcon(presetId) {
  if (!api()) return;
  const raw = presetId !== undefined ? presetId : ((document.getElementById("lcu-icon-id") || {}).value ?? state.lcuIconIdInput);
  const iid = Number(raw);
  if (!Number.isFinite(iid) || iid < 0) { showToast("请输入有效的非负整数头像 ID"); return; }
  state.lcuIconIdInput = String(iid);
  const r = await api().lcu_set_profile_icon(iid);
  if (r && r.ok) showToast(`已切换召唤师头像 ID: ${iid}`);
  else showToast((r && r.error) || "切换头像失败");
}

async function loadLcuSettingsPresets(force = false) {
  if (!api() || (!force && state.lcuPresetsLoaded)) return;
  const r = await api().lcu_list_settings_presets();
  if (r && r.ok) {
    state.lcuPresets = r.presets || [];
    state.lcuPresetsLoaded = true;
    if (state.tab === "settings" && state.settingsLcuTab === "keys") renderTab();
  }
}

async function saveLcuSettingsPreset() {
  if (!api()) return;
  const inp = document.getElementById("lcu-preset-name");
  const name = String((inp && inp.value) || state.lcuPresetName || "").trim();
  if (!name) { showToast("请先输入键位预设名称（如：大号主力键位）"); return; }
  const r = await api().lcu_save_settings_preset(name);
  if (r && r.ok) {
    state.lcuPresets = r.presets || [];
    state.lcuPresetsLoaded = true;
    state.lcuPresetName = "";
    showToast(`已保存当前账号键位与游戏设置：${name}`);
    if (state.tab === "settings") renderTab();
  } else {
    showToast((r && r.error) || "保存键位预设失败");
  }
}

async function applyLcuSettingsPreset(presetId) {
  if (!api() || !presetId) return;
  const r = await api().lcu_apply_settings_preset(presetId);
  if (r && r.ok) showToast(`已将预设「${r.name}」套用到当前客户端！`);
  else showToast((r && r.error) || "套用键位预设失败");
}

async function deleteLcuSettingsPreset(presetId) {
  if (!api() || !presetId) return;
  const r = await api().lcu_delete_settings_preset(presetId);
  if (r && r.ok) {
    state.lcuPresets = r.presets || [];
    showToast("已删除该键位预设");
    if (state.tab === "settings") renderTab();
  } else {
    showToast((r && r.error) || "删除预设失败");
  }
}

async function doRestartClientUx() {
  if (!api()) return;
  setStatus("正在热重启客户端界面…", "warn");
  const r = await api().lcu_restart_ux();
  if (r && r.ok) {
    showToast("已触发客户端 UX 热重启，界面将在数秒内恢复（不掉登录/不退房）");
    setStatus("已发送热重启指令", "ok");
  } else {
    showToast((r && r.error) || "热重启客户端 UX 失败");
    setStatus((r && r.error) || "热重启失败", "bad");
  }
}

let chatTemplatesRequest = null;

async function _ensureChatTemplates() {
  if (state.chatTemplates || !api()) return state.chatTemplates || [];
  if (!chatTemplatesRequest) {
    chatTemplatesRequest = api().get_chat_templates().then((r) => {
      if (r?.ok) {
        state.chatTemplates = r.templates || [];
        if (typeof r.activeIdx === "number") state.activeChatTplIdx = r.activeIdx;
      }
      return state.chatTemplates || [];
    }).finally(() => {
      chatTemplatesRequest = null;
    });
  }
  return chatTemplatesRequest;
}

function syncAutoTplDraft(i) {
  const tpls = state.chatTemplates || [];
  if (!tpls[i]) return;
  const nEl = document.querySelector(`.tpl-name[data-idx="${i}"]`);
  const tEl = document.getElementById(`auto-tpl-ta-${i}`);
  if (nEl) tpls[i].name = nEl.value;
  if (tEl) tpls[i].text = tEl.value;
  const pvEl = document.getElementById(`auto-tpl-pv-${i}`);
  if (pvEl) pvEl.textContent = "预览：" + _formatTpl(tpls[i].text, _samplePlayerForTpl());
}

function insertTplVar(tok) {
  const tpls = state.chatTemplates || [];
  const idx = (state.focusedTplIdx != null && tpls[state.focusedTplIdx]) ? state.focusedTplIdx : (state.activeChatTplIdx || 0);
  const ta = document.getElementById(`auto-tpl-ta-${idx}`);
  if (!ta) return;
  const start = ta.selectionStart ?? ta.value.length;
  const end = ta.selectionEnd ?? ta.value.length;
  ta.value = ta.value.slice(0, start) + tok + ta.value.slice(end);
  ta.focus();
  try { ta.setSelectionRange(start + tok.length, start + tok.length); } catch (_) {}
  syncAutoTplDraft(idx);
}

async function selectActiveTpl(i) {
  state.activeChatTplIdx = i;
  state.focusedTplIdx = i;
  if (api()) await api().set_active_chat_template(i);
  document.querySelectorAll("#auto-tpl-list .tpl-card").forEach((el, k) => el.classList.toggle("active", k === i));
  showToast("已切换默认播报模板");
}

async function openTemplateModal() {
  const tpls = await _ensureChatTemplates();
  const sampleP = _samplePlayerForTpl();
  const body = document.getElementById("drawer-body");
  if (!body) return;
  body.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:12px;">
      <span style="font-size:18px;font-weight:700;color:var(--gold-bright);">管理播报模板（${tpls.length}/12）</span>
      <div style="display:flex;gap:6px;">
        <button class="btn" style="height:30px;padding:0 10px;font-size:12px;" onclick="addAutoChatTemplate()">+ 新建</button>
        <button class="btn" style="height:30px;padding:0 10px;font-size:12px;" onclick="resetAutoChatTemplates()">恢复默认</button>
        <button class="btn btn-accent" style="height:30px;padding:0 12px;font-size:12px;" onclick="saveAutoChatTemplates()">保存</button>
        <button class="btn" style="height:30px;padding:0 10px;font-size:12px;" onclick="closeDrawer()">关闭</button>
      </div>
    </div>
    <div style="font-size:12px;color:var(--dim);margin-bottom:8px;">点击变量标签即可插入当前光标位置，支持实时预览：</div>
    <div class="tpl-chips">
      ${TPL_VARS.map(([tok, lbl]) => `<button type="button" class="tpl-chip" title="插入 ${lbl}" onclick="insertTplVar('${tok}')">${tok} ${lbl}</button>`).join("")}
    </div>
    <div id="auto-tpl-list" style="display:flex;flex-direction:column;gap:10px;">
      ${tpls.map((t, i) => `
        <div class="tpl-card ${i === (state.activeChatTplIdx || 0) ? "active" : ""}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
            <input class="input tpl-name" data-idx="${i}" value="${esc(t.name)}" style="height:30px;flex:1;font-size:13px;" oninput="syncAutoTplDraft(${i})" />
            <label style="font-size:12px;color:var(--gold);display:flex;align-items:center;gap:4px;cursor:pointer;white-space:nowrap;">
              <input type="radio" name="active-tpl" ${i === (state.activeChatTplIdx || 0) ? "checked" : ""} onchange="selectActiveTpl(${i})" />
              设为默认
            </label>
            ${tpls.length > 1 ? `<button class="btn" style="height:26px;padding:0 8px;font-size:12px;color:var(--bad);" onclick="deleteAutoChatTemplate(${i})">删除</button>` : ""}
          </div>
          <textarea id="auto-tpl-ta-${i}" class="input tpl-text" data-idx="${i}" style="width:100%;min-height:52px;padding:8px;font-size:13px;resize:vertical;" onfocus="state.focusedTplIdx=${i}" oninput="syncAutoTplDraft(${i})">${esc(t.text)}</textarea>
          <div id="auto-tpl-pv-${i}" class="tpl-preview">预览：${esc(_formatTpl(t.text, sampleP))}</div>
        </div>
      `).join("")}
    </div>
  `;
  document.getElementById("drawer-bg").classList.add("open");
}

function _refreshTemplateUi() {
  const bg = document.getElementById("drawer-bg");
  if (bg && bg.classList.contains("open")) openTemplateModal();
  if (state.tab === "match") renderTab();
}

function addAutoChatTemplate() {
  const tpls = state.chatTemplates || [];
  if (tpls.length >= 12) return showToast("最多支持 12 个自定义模板");
  const idx = tpls.length + 1;
  tpls.push({
    id: `tpl_${Date.now()}`,
    name: `自定义模板 ${idx}`,
    text: "【{side}】{name} ({hero}) | 胜率 {winRate}% | {tier}",
  });
  state.chatTemplates = tpls;
  state.focusedTplIdx = tpls.length - 1;
  _refreshTemplateUi();
}

function deleteAutoChatTemplate(i) {
  const tpls = state.chatTemplates || [];
  if (tpls.length <= 1) return showToast("至少保留 1 个模板");
  tpls.splice(i, 1);
  if ((state.activeChatTplIdx || 0) >= tpls.length) state.activeChatTplIdx = 0;
  state.focusedTplIdx = Math.min(state.focusedTplIdx || 0, tpls.length - 1);
  _refreshTemplateUi();
}

async function saveAutoChatTemplates() {
  const names = document.querySelectorAll("#auto-tpl-list .tpl-name");
  const texts = document.querySelectorAll("#auto-tpl-list .tpl-text");
  const out = [];
  names.forEach((nEl, i) => {
    const tEl = texts[i];
    if (tEl && tEl.value.trim()) {
      out.push({ id: (state.chatTemplates[i] && state.chatTemplates[i].id) || `tpl_${i + 1}`, name: nEl.value.trim() || `模板 ${i + 1}`, text: tEl.value.trim() });
    }
  });
  if (!out.length) return showToast("模板内容不能为空");
  const r = await api().save_chat_templates(out, state.activeChatTplIdx || 0);
  if (r && r.ok) {
    state.chatTemplates = r.templates;
    state.activeChatTplIdx = r.activeIdx || 0;
    showToast("自定义播报模板已保存");
    _refreshTemplateUi();
  } else {
    showToast((r && r.error) || "保存失败");
  }
}

async function resetAutoChatTemplates() {
  if (!api()) return;
  const r = await api().reset_chat_templates();
  if (r && r.ok) {
    state.chatTemplates = r.templates;
    state.activeChatTplIdx = r.activeIdx || 0;
    state.focusedTplIdx = 0;
    showToast("已恢复默认播报模板");
    _refreshTemplateUi();
  }
}

function _formatTpl(tplText, p) {
  return String(tplText || "")
    .replace(/\{name\}/g, `${p.name || ""}${p.tagLine ? "#" + p.tagLine : ""}`)
    .replace(/\{hero\}/g, p.heroName || "-")
    .replace(/\{winRate\}/g, p.winRate != null ? p.winRate.toFixed(1) : "-")
    .replace(/\{kda\}/g, p.kda != null ? String(p.kda) : "-")
    .replace(/\{score\}/g, p.score != null ? String(p.score) : "未查")
    .replace(/\{tier\}/g, p.tier || "未定级")
    .replace(/\{premade\}/g, p.premade || "单排")
    .replace(/\{side\}/g, p.side || "");
}

async function broadcastSinglePlayerBySide(sideKey, idx) {
  const m = state.match;
  if (!m || !api()) return;
  const list = sideKey === "my" ? m.myTeam : m.theirTeam;
  const raw = list && list[idx];
  if (!raw) return;
  const p = { ...raw, side: sideKey === "my" ? "我方" : "对方" };
  const tpls = await _ensureChatTemplates();
  const tpl = tpls[state.activeChatTplIdx || 0] || tpls[0];
  const text = tpl ? _formatTpl(tpl.text, p) : `【HaidouKit】${p.name} (${p.heroName}) 胜率 ${p.winRate ?? "-"}%`;
  const r = await api().lobby_send_chat(text);
  if (r && r.ok) showToast("已发送到选人聊天室");
  else showToast((r && r.error) || "发送失败");
}

async function broadcastSinglePlayer(rowIdx) {
  const m = state.match;
  if (!m || !api()) return;
  const rows = [
    ...m.myTeam.map((p) => ({ ...p, side: "我方" })),
    ...(m.myTeam.length && m.theirTeam.length ? [{ _sep: true }] : []),
    ...m.theirTeam.map((p) => ({ ...p, side: "对方" })),
  ];
  const p = rows[rowIdx];
  if (!p || p._sep) return;
  const tpls = await _ensureChatTemplates();
  const tpl = tpls[state.activeChatTplIdx || 0] || tpls[0];
  const text = tpl ? _formatTpl(tpl.text, p) : `【HaidouKit】${p.name} (${p.heroName}) 胜率 ${p.winRate ?? "-"}%`;
  const r = await api().lobby_send_chat(text);
  if (r && r.ok) showToast("已发送到选人聊天室");
  else showToast((r && r.error) || "发送失败");
}

async function broadcastTeamBrief() {
  const m = state.match;
  if (!m || !api()) return;
  const lines = [];
  const myPremades = [...new Set(m.myTeam.map((p) => p.premade).filter(Boolean))];
  const thPremades = [...new Set(m.theirTeam.map((p) => p.premade).filter(Boolean))];
  if (myPremades.length) lines.push(`我方组排: ${myPremades.join(" / ")}`);
  if (thPremades.length) lines.push(`对方组排: ${thPremades.join(" / ")}`);
  const topThreats = [...m.myTeam, ...m.theirTeam]
    .filter((p) => p.score != null)
    .sort((a, b) => (b.score || 0) - (a.score || 0))
    .slice(0, 3)
    .map((p) => `${p.name}(${p.heroName}:${p.score})`);
  if (topThreats.length) lines.push(`高分焦点: ${topThreats.join(" | ")}`);
  const msg = lines.length ? `【HaidouKit 对局速报】${lines.join(" ； ")}` : "【HaidouKit】全员数据已就绪，祝本局顺利！";
  const r = await api().lobby_send_chat(msg);
  if (r && r.ok) showToast("对局速报已发送");
  else showToast((r && r.error) || "发送失败");
}

function drawAutoPickerGrid() {
  const grid = document.getElementById("auto-picker-grid");
  if (!grid) return;
  const kw = (state.autoPickerQuery || "").trim().toLowerCase();
  const role = state.autoPickerRole || "all";
  const benchIds = ((state.auto && state.auto.benchList) || []).map((b) => b.id);
  const rankMap = {};
  benchIds.forEach((id, idx) => { rankMap[id] = idx + 1; });

  let list = state.codex || [];
  if (kw) list = list.filter((c) => _fuzzyMatchHero(kw, c.name, c.title, c.alias));
  if (role === "topwr") {
    list = [...list].sort((a, b) => (b.winRate || 0) - (a.winRate || 0));
  } else if (role !== "all") {
    list = list.filter((c) => (c.roles || []).includes(role));
  }

  grid.innerHTML = list.map((c) => {
    const rk = rankMap[c.id];
    return `
      <div class="picker-tile ${rk ? "picked" : ""}" onclick="toggleBenchHero(${c.id})" title="${esc(c.name)} · 胜率 ${c.winRate != null ? (c.winRate * 100).toFixed(1) + "%" : "—"}">
        ${rk ? `<span class="picker-rank">#${rk}</span>` : ""}
        <img loading="lazy" src="${c.iconUrl}" />
        <span>${esc(c.name)}</span>
      </div>
    `;
  }).join("");
}

async function toggleBenchHero(cid) {
  const cur = ((state.auto && state.auto.benchList) || []).map((b) => b.id);
  const idx = cur.indexOf(cid);
  if (idx >= 0) cur.splice(idx, 1);
  else {
    if (cur.length >= 20) return showToast("最多只能添加 20 个优先英雄");
    cur.push(cid);
  }
  const r = await api().set_bench_priority(cur);
  if (r && r.ok) { state.auto = r; renderTab(); }
}

async function clearBenchList() {
  const r = await api().set_bench_priority([]);
  if (r && r.ok) { state.auto = r; renderTab(); }
}

async function toggleAutoKey(key, val) {
  const r = await api().set_automation(key, val);
  if (r && r.ok) {
    state.auto = r;
    renderTab();
  }
}

async function moveBench(i, d) {
  const cur = (state.auto.benchList || []).map((b) => b.id);
  const j = i + d;
  if (j < 0 || j >= cur.length) return;
  [cur[i], cur[j]] = [cur[j], cur[i]];
  const r = await api().set_bench_priority(cur);
  if (r && r.ok) { state.auto = r; renderTab(); }
}

async function removeBench(i) {
  const cur = (state.auto.benchList || []).map((b) => b.id);
  cur.splice(i, 1);
  const r = await api().set_bench_priority(cur);
  if (r && r.ok) { state.auto = r; renderTab(); }
}

/* ------------------------------------------------ 3. LeagueAkari 风格离线战绩查询 */
function _ensureHistoryTab(puuid, label, isSelf = false) {
  if (!puuid) return;
  const hit = state.historyTabs.find((t) => t.puuid === puuid);
  if (!hit) {
    state.historyTabs.push({ puuid, label: label || puuid.slice(0, 10), isSelf });
  } else if (label && hit.label === puuid.slice(0, 10)) {
    hit.label = label;
  }
  state.activeHistoryPuuid = puuid;
}

function initHistoryWorkspace() {
  if (state.historyInitDone || !api()) return;
  if (state.historyInitPending) return state.historyInitPending;
  const epoch = state.historyEpoch;
  state.historyInitPending = Promise.resolve().then(async () => {
    const r = await api().history_init();
    if (epoch !== state.historyEpoch || !r?.ok) return;
    state.historyInitDone = true;
    state.historyStats = r.stats;
    if (r.selfPuuid && r.profile) {
      const s = r.profile.summoner || {};
      _ensureHistoryTab(r.selfPuuid, s.name || "我的战绩", true);
      state.historyProfiles[r.selfPuuid] = r.profile;
    }
  }).catch(() => {}).finally(() => {
    if (epoch === state.historyEpoch) state.historyInitPending = null;
  });
  return state.historyInitPending;
}

async function openPlayerHistory(puuid, label) {
  if (!puuid || !api()) return;
  const epoch = state.historyEpoch;
  await initHistoryWorkspace();
  if (epoch !== state.historyEpoch) return;
  _ensureHistoryTab(puuid, label || puuid.slice(0, 10), false);
  renderTab();
  // 先秒开本地缓存，不足 20 局时后台再拉齐并无感刷新
  const cached = await api().history_get_profile(puuid, false);
  if (epoch !== state.historyEpoch) return;
  if (cached && cached.ok && cached.profile) {
    state.historyStats = cached.stats;
    state.historyProfiles[puuid] = cached.profile;
    const cs = cached.profile.summoner || {};
    const ct = state.historyTabs.find((x) => x.puuid === puuid);
    if (ct && cs.name) ct.label = cs.name;
    if (state.tab === "history") renderTab();
    if ((cached.profile.matches || []).length >= 20) return;
  }
  const r = await api().history_get_profile(puuid, true);
  if (epoch !== state.historyEpoch) return;
  if (r && r.ok && r.profile) {
    state.historyStats = r.stats;
    state.historyProfiles[puuid] = r.profile;
    const s = r.profile.summoner || {};
    const t = state.historyTabs.find((x) => x.puuid === puuid);
    if (t && s.name) t.label = s.name;
    if (state.tab === "history") renderTab();
  }
}

function closeHistoryTab(puuid, ev) {
  if (ev) ev.stopPropagation();
  const idx = state.historyTabs.findIndex((t) => t.puuid === puuid);
  if (idx < 0) return;
  state.historyTabs.splice(idx, 1);
  if (state.activeHistoryPuuid === puuid) {
    state.activeHistoryPuuid = state.historyTabs[0] ? state.historyTabs[0].puuid : "";
  }
  renderTab();
}

async function changeRegion(code) {
  if (!api()) return;
  const r = await api().set_region(code);
  if (r && r.ok) {
    state.region = r.region;
    state.regionLabel = r.regionLabel;
    showToast(`大区已切换为 ${r.regionLabel}`);
    renderTab();
  }
}

async function refreshRankedStats(puuid) {
  if (!api()) return;
  setStatus("正在查询排位段位…", "warn");
  const r = await api().history_refresh_ranked(puuid);
  if (r && r.ok && r.profile) {
    state.historyProfiles[puuid] = r.profile;
    showToast("排位段位已更新");
    setStatus("排位段位已更新", "ok");
    renderTab();
  } else {
    showToast((r && r.error) || "查询段位失败");
    setStatus("段位查询未完成", "dim");
  }
}

async function renderQuery(box, seq) {
  await initHistoryWorkspace();
  if (seq !== state._renderSeq) return;
  const st = state.historyStats || { gamesCount: 0, summonersCount: 0 };
  const activePu = state.activeHistoryPuuid;
  const prof = activePu ? state.historyProfiles[activePu] : null;
  const regOpts = state.regionOptions || [];

  box.innerHTML = `
    <div class="page-head"><h2 class="page-title">战绩查询</h2></div>
    <div class="card history-query-controls" style="padding:10px 14px;margin-bottom:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <span style="font-size:12.5px;color:var(--dim);">本地缓存 <strong class="mono" style="color:var(--fg);">${st.gamesCount}</strong> 局 / <strong class="mono" style="color:var(--fg);">${st.summonersCount}</strong> 位玩家 · 离线随时可查</span>
        <div class="toolbar">
          <select id="hist-region-sel" class="select" style="height:32px;font-size:12.5px;" onchange="changeRegion(this.value)" title="当前查分大区">
            ${regOpts.length ? regOpts.map((o) => `<option value="${esc(o.code)}" ${o.code === state.region ? "selected" : ""}>${esc(o.label)}</option>`).join("") : `<option value="${esc(state.region)}">${esc(state.regionLabel)}</option>`}
          </select>
          <input id="hist-search-q" class="input" placeholder="搜已缓存玩家名 / 玩家#Tag…" style="width:185px;height:32px;font-size:12.5px;" onkeydown="if(event.key==='Enter') doHistorySearch()" />
          <button class="btn" style="height:32px;padding:0 12px;font-size:12.5px;" onclick="doHistorySearch()">搜索玩家</button>
          <div class="dd-wrap sync-split">
            <button class="btn btn-accent sync-main" style="height:32px;padding:0 12px;font-size:12.5px;" onclick="doSyncHistory(40)" ${analysisSyncing ? "disabled" : ""}>${analysisSyncing ? "同步中…" : "同步战绩"}</button>
            <button class="btn btn-accent sync-caret" style="height:32px;font-size:11px;" onclick="toggleMatchDropdown('dd-hist-sync', event)" ${analysisSyncing ? "disabled" : ""} title="更多模式与深度同步选项">▾</button>
            <div id="dd-hist-sync" class="dd-menu" style="min-width:190px;" onclick="event.stopPropagation()">
              <div class="dd-item" onclick="closeAllDropdowns();doSyncHistory(500)">深度同步 500 局（全模式）</div>
              <div class="dd-sep"></div>
              <div class="dd-item" onclick="closeAllDropdowns();doSyncHistory(200, 'q_2400')">仅同步海克斯大乱斗（200 局）</div>
              <div class="dd-item" onclick="closeAllDropdowns();doSyncHistory(200, 'arena')">仅同步斗魂竞技场（200 局）</div>
              <div class="dd-item" onclick="closeAllDropdowns();doSyncHistory(100, 'q_450')">仅同步极地大乱斗（100 局）</div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="player-tabs history-player-tabs">
      ${state.historyTabs.map((t) => `
        <div class="player-tab ${t.puuid === activePu ? "active" : ""}" onclick="switchHistoryTab('${esc(t.puuid)}')">
          <span style="display:inline-flex;align-items:center;gap:4px;">${t.isSelf ? uiIcon("star", 12) : ""}${esc(t.label)}</span>
          ${!t.isSelf ? `<span class="pt-close" onclick="closeHistoryTab('${esc(t.puuid)}', event)">×</span>` : ""}
        </div>
      `).join("")}
    </div>

    ${prof ? renderHistoryProfileHtml(prof) : `
      <div class="card" style="padding:46px 24px;text-align:center;">
        <div style="font-size:18px;font-weight:700;color:var(--gold-bright);margin-bottom:8px;">还没有本地战绩缓存</div>
        <div style="color:var(--dim);margin-bottom:18px;">打开游戏客户端并点击「同步客户端战绩」，即可自动识别大区与段位并建立离线战绩库，之后无需开客户端也能随时翻看自己与队友/对手的数据。</div>
        <button class="btn btn-accent" onclick="doSyncHistory()" ${analysisSyncing ? "disabled" : ""}>${analysisSyncing ? "同步中…" : "同步客户端战绩"}</button>
      </div>
    `}
  `;
}

function _classifyMatchQueue(m) {
  const qid = Number(m.queueId || 0);
  const qn = String(m.queueName || "");
  if ([400, 430, 480, 490].includes(qid)) return "normal5v5";
  if (qid === 1900) return "urf";
  if (qid === 2400 || qn.includes("海克斯")) return "hex_aram";
  if (qid === 1700 || qid === 1750 || qn.includes("竞技场") || qn.includes("斗魂")) return "arena";
  if (qid === 450 || qn.includes("极地") || qn.includes("大乱斗")) return "aram";
  if (qid === 420 || qn.includes("单双")) return "solo";
  if (qid === 440 || qn.includes("灵活")) return "flex";
  return "other";
}

function _fuzzyMatchHero(query, ...fields) {
  const q = String(query || "").trim().toLowerCase().replace(/\s+/g, "");
  if (!q) return true;
  for (const raw of fields) {
    const f = String(raw || "").toLowerCase().replace(/\s+/g, "");
    if (!f) continue;
    if (f.includes(q)) return true;
    let qi = 0;
    for (let i = 0; i < f.length && qi < q.length; i++) {
      if (f[i] === q[qi]) qi += 1;
    }
    if (qi === q.length) return true;
  }
  return false;
}

function setHistoryQueueFilter(k) {
  state.historyQueueFilter = k;
  state.historyPage = 1;
  renderTab();
}

function setHistoryResultFilter(k) {
  state.historyResultFilter = k;
  state.historyPage = 1;
  document.querySelectorAll("[data-hist-res]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.histRes === k);
  });
  updateHistoryMatchList();
}

let _histHeroTimer = null;
function onHistoryHeroInput(val) {
  state.historyHeroQuery = val;
  state.historyHeroId = null;
  state.historyPage = 1;
  clearTimeout(_histHeroTimer);
  _histHeroTimer = setTimeout(() => {
    updateHistoryMatchList();
  }, 80);
}

function clearHistoryHeroFilter() {
  state.historyHeroQuery = "";
  state.historyHeroId = null;
  state.historyPage = 1;
  const inp = document.getElementById("hist-hero-inp");
  if (inp) inp.value = "";
  document.querySelectorAll("[data-top-champ]").forEach((el) => {
    el.style.borderColor = "";
    el.style.background = "";
  });
  updateHistoryMatchList();
}

function toggleHistoryHeroFilter(cid, cname) {
  const numCid = Number(cid);
  if (state.historyHeroId === numCid) {
    clearHistoryHeroFilter();
    return;
  }
  state.historyHeroId = numCid;
  state.historyHeroQuery = cname || "";
  state.historyPage = 1;
  const inp = document.getElementById("hist-hero-inp");
  if (inp) inp.value = state.historyHeroQuery;
  document.querySelectorAll("[data-top-champ]").forEach((el) => {
    const on = Number(el.dataset.topChamp) === numCid;
    el.style.borderColor = on ? "var(--cyan)" : "";
    el.style.background = on ? "rgba(11, 198, 227, 0.14)" : "";
  });
  updateHistoryMatchList();
}

function setHistoryPage(page) {
  state.historyPage = Math.max(1, Number(page) || 1);
  updateHistoryMatchList();
  const main = document.getElementById("main-area");
  if (main) main.scrollTop = 0;
}

function _getFilteredHistoryMatches(prof) {
  const allMatches = (prof && prof.matches) || [];
  const byQueue = state.historyQueueFilter === "all"
    ? allMatches
    : allMatches.filter((m) => _classifyMatchQueue(m) === state.historyQueueFilter);
  const matches = byQueue.filter((m) => {
    if (state.historyResultFilter === "win" && !m.win) return false;
    if (state.historyResultFilter === "loss" && m.win) return false;
    if (state.historyHeroId != null) {
      if (Number(m.championId) !== Number(state.historyHeroId)) return false;
    } else if (state.historyHeroQuery) {
      if (!_fuzzyMatchHero(state.historyHeroQuery, m.championName, m.championTitle, m.championAlias)) return false;
    }
    return true;
  });
  return { byQueue, matches };
}

function updateHistoryMatchList() {
  const wrap = document.getElementById("hist-match-list-wrap");
  if (!wrap) return;
  const prof = state.activeHistoryPuuid ? state.historyProfiles[state.activeHistoryPuuid] : null;
  if (!prof) return;
  const { matches } = _getFilteredHistoryMatches(prof);
  const mWins = matches.filter((m) => m.win).length;
  const mWr = matches.length ? ((mWins * 100) / matches.length).toFixed(1) : "0.0";
  const sumEl = document.getElementById("hist-filter-summary");
  if (sumEl) sumEl.textContent = `当前筛选：${mWins}胜 ${matches.length - mWins}负 · ${mWr}%`;

  const clrBtn = document.getElementById("hist-hero-clear");
  if (clrBtn) clrBtn.style.display = (state.historyHeroQuery || state.historyHeroId != null) ? "inline-flex" : "none";

  const perPage = 15;
  const totalPages = Math.max(1, Math.ceil(matches.length / perPage));
  const curPage = Math.min(Math.max(1, state.historyPage || 1), totalPages);
  state.historyPage = curPage;
  const startIdx = (curPage - 1) * perPage;
  const visibleMatches = matches.slice(startIdx, startIdx + perPage);

  wrap.innerHTML = `
    ${visibleMatches.length ? visibleMatches.map((m) => renderMatchCardHtml(m)).join("") : `<div class="card" style="color:var(--mute);text-align:center;padding:30px;">该筛选条件下无战绩记录</div>`}
    ${_renderHistoryPager(curPage, totalPages, matches.length)}
  `;
}

function _renderHistoryPager(curPage, totalPages, totalItems) {
  if (totalPages <= 1) return "";
  const pages = [];
  const add = (p) => { if (!pages.includes(p)) pages.push(p); };
  add(1);
  for (let p = Math.max(2, curPage - 2); p <= Math.min(totalPages - 1, curPage + 2); p++) add(p);
  if (totalPages > 1) add(totalPages);

  let btns = `<button class="pager-btn" ${curPage <= 1 ? "disabled" : ""} onclick="setHistoryPage(${curPage - 1})">上一页</button>`;
  let prev = 0;
  for (const p of pages) {
    if (prev && p - prev > 1) btns += `<span style="color:var(--mute);padding:0 3px;">…</span>`;
    btns += `<button class="pager-btn ${p === curPage ? "active" : ""}" onclick="setHistoryPage(${p})">${p}</button>`;
    prev = p;
  }
  btns += `<button class="pager-btn" ${curPage >= totalPages ? "disabled" : ""} onclick="setHistoryPage(${curPage + 1})">下一页</button>`;

  return `
    <div class="pager-bar">
      <div class="pager-btns">${btns}</div>
      <span class="mono" style="font-size:12px;color:var(--dim);">第 ${curPage} / ${totalPages} 页 · 共 ${totalItems} 局</span>
    </div>
  `;
}

function renderHistoryProfileHtml(prof) {
  const s = prof.summoner || {};
  const sum = prof.summary || {};
  const sc = prof.score;
  const rk = s.ranked || {};
  const regTxt = s.regionLabel || state.regionLabel || state.region;
  const streakTxt = sum.streak >= 2 ? `${uiIcon("flame", 12)} ${sum.streak} 连胜` : sum.streak <= -2 ? `${uiIcon("snow", 12)} ${Math.abs(sum.streak)} 连败` : "";

  const allMatches = prof.matches || [];
  const qCounts = { all: allMatches.length, hex_aram: 0, arena: 0, aram: 0, solo: 0, flex: 0, normal5v5: 0, urf: 0, other: 0 };
  allMatches.forEach((m) => { qCounts[_classifyMatchQueue(m)] += 1; });

  const qTabs = [
    ["all", `全部 (${qCounts.all})`],
    ["hex_aram", `海克斯大乱斗 (${qCounts.hex_aram})`],
    ["arena", `斗魂竞技场 (${qCounts.arena})`],
    ["aram", `极地大乱斗 (${qCounts.aram})`],
    ["normal5v5", `5v5 匹配 (${qCounts.normal5v5})`],
    ["solo", `单双排 (${qCounts.solo})`],
    ["flex", `灵活组排 (${qCounts.flex})`],
    ["urf", `无限火力 (${qCounts.urf})`],
    ["other", `其他 (${qCounts.other})`],
  ].filter(([k]) => ["all", "normal5v5", "solo", "flex"].includes(k) || qCounts[k] > 0 || state.historyQueueFilter === k);

  const { byQueue, matches } = _getFilteredHistoryMatches(prof);
  const mWins = matches.filter((m) => m.win).length;
  const mWr = matches.length ? ((mWins * 100) / matches.length).toFixed(1) : "0.0";
  const qWins = byQueue.filter((m) => m.win).length;
  const qWr = byQueue.length ? ((qWins * 100) / byQueue.length).toFixed(1) : "0.0";

  // 左侧档案随当前所选模式动态聚合
  const activeSum = (() => {
    if (state.historyQueueFilter === "all" || !byQueue.length) return sum;
    const n = byQueue.length;
    const kSum = byQueue.reduce((acc, m) => acc + (m.kills || 0), 0);
    const dSum = byQueue.reduce((acc, m) => acc + (m.deaths || 0), 0);
    const aSum = byQueue.reduce((acc, m) => acc + (m.assists || 0), 0);
    const dmgSum = byQueue.reduce((acc, m) => acc + (m.damage || 0), 0);
    const takenSum = byQueue.reduce((acc, m) => acc + (m.damageTaken || 0), 0);
    const kpSum = byQueue.reduce((acc, m) => acc + (m.killParticipation || 0), 0);
    return {
      ...sum,
      games: n,
      winRate: Number(qWr),
      avgKda: Number(((kSum + aSum) / Math.max(1, dSum)).toFixed(2)),
      avgDamage: Math.round(dmgSum / n),
      avgDamageTaken: Math.round(takenSum / n),
      avgKp: Math.round(kpSum / n),
    };
  })();

  const activeTopChamps = (() => {
    if (state.historyQueueFilter === "all") return prof.topChamps || [];
    const cmap = {};
    byQueue.forEach((m) => {
      if (!m.championId) return;
      const it = cmap[m.championId] || (cmap[m.championId] = { id: m.championId, name: m.championName, iconUrl: m.iconUrl, games: 0, wins: 0 });
      it.games += 1;
      if (m.win) it.wins += 1;
    });
    return Object.values(cmap)
      .sort((a, b) => (b.games - a.games) || (b.wins - a.wins))
      .slice(0, 6)
      .map((c) => ({ ...c, winRate: Number(((c.wins * 100) / Math.max(1, c.games)).toFixed(1)) }));
  })();

  const perPage = 15;
  const totalPages = Math.max(1, Math.ceil(matches.length / perPage));
  const curPage = Math.min(Math.max(1, state.historyPage || 1), totalPages);
  state.historyPage = curPage;
  const startIdx = (curPage - 1) * perPage;
  const visibleMatches = matches.slice(startIdx, startIdx + perPage);

  return `
    <div class="history-layout">
      <!-- 左侧玩家档案 -->
      <div class="history-profile">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px;">
            <div style="display:flex;align-items:center;gap:12px;min-width:0;">
              ${s.iconUrl ? `<img class="summoner-avatar-lg" src="${esc(s.iconUrl)}" onerror="this.style.display='none'" />` : ""}
              <div style="min-width:0;">
                <div style="font-size:18px;font-weight:800;color:var(--gold-bright);word-break:break-all;">${esc(s.name || "召唤师")}${s.tagLine ? `<span style="color:var(--dim);font-weight:500;">#${esc(s.tagLine)}</span>` : ""}</div>
                <div style="font-size:12.5px;color:var(--dim);margin-top:2px;">${esc(regTxt)} ${s.level ? `· Lv.${s.level}` : ""} ${streakTxt ? `· <b style="color:${sum.streak > 0 ? "var(--ok)" : "var(--bad)"};">${streakTxt}</b>` : ""}</div>
              </div>
            </div>
            <div style="display:flex;gap:5px;flex-shrink:0;flex-direction:column;">
              <button class="btn" style="height:27px;padding:0 9px;font-size:12px;" onclick="refreshRankedStats('${esc(s.puuid)}')">查段位</button>
            </div>
          </div>

          ${(rk.solo || rk.flex) ? `
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">
              ${rk.solo ? `<span class="rank-badge" style="color:${rk.solo.color};border-color:${rk.solo.color}55;">单双排 · ${esc(rk.solo.label)}</span>` : ""}
              ${rk.flex ? `<span class="rank-badge" style="color:${rk.flex.color};border-color:${rk.flex.color}55;">灵活 · ${esc(rk.flex.label)}</span>` : ""}
            </div>
          ` : ""}

          <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:8px;margin-top:8px;">
            <div style="background:var(--surface-2);padding:8px 10px;border-radius:8px;">
              <div style="font-size:12px;color:var(--dim);">近 ${activeSum.games || 0} 局胜率</div>
              <div class="mono" style="font-size:17px;font-weight:700;color:${(activeSum.winRate || 0) >= 50 ? "var(--ok)" : "var(--bad)"};">${activeSum.winRate ?? 0}%</div>
            </div>
            <div style="background:var(--surface-2);padding:8px 10px;border-radius:8px;">
              <div style="font-size:12px;color:var(--dim);">场均 KDA</div>
              <div class="mono" style="font-size:17px;font-weight:700;">${activeSum.avgKda ?? 0}</div>
            </div>
            <div style="background:var(--surface-2);padding:8px 10px;border-radius:8px;">
              <div style="font-size:12px;color:var(--dim);">统计场次</div>
              <div class="mono" style="font-size:17px;font-weight:700;">${activeSum.games || 0} 局</div>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:8px;margin-top:6px;">
            <div style="background:var(--surface-2);padding:6px 10px;border-radius:8px;">
              <div style="font-size:11px;color:var(--dim);">场均伤害</div>
              <div class="mono" style="font-size:13.5px;font-weight:700;color:#ff9b4a;">${Number(activeSum.avgDamage || 0).toLocaleString()}</div>
            </div>
            <div style="background:var(--surface-2);padding:6px 10px;border-radius:8px;">
              <div style="font-size:11px;color:var(--dim);">场均承伤</div>
              <div class="mono" style="font-size:13.5px;font-weight:700;color:#5ea8ff;">${Number(activeSum.avgDamageTaken || 0).toLocaleString()}</div>
            </div>
            <div style="background:var(--surface-2);padding:6px 10px;border-radius:8px;">
              <div style="font-size:11px;color:var(--dim);">场均参团</div>
              <div class="mono" style="font-size:13.5px;font-weight:700;color:var(--ok);">${activeSum.avgKp ?? 0}%</div>
            </div>
          </div>
        </div>

        <div class="card">
          <h3 class="card-title">常用英雄与常遇玩家（点击筛选/跳转）</h3>
          <div class="chip-row" style="margin-bottom:10px;">
            ${activeTopChamps.map((c) => {
              const isSel = Number(state.historyHeroId) === Number(c.id);
              return `
              <div class="item-pill" data-top-champ="${c.id}" style="cursor:pointer;${isSel ? "border-color:var(--cyan);background:rgba(11, 198, 227, 0.14);" : ""}" onclick="toggleHistoryHeroFilter(${c.id}, '${esc(c.name)}')" title="点击仅看 ${esc(c.name)} 的战绩">
                ${c.iconUrl ? `<img loading="lazy" decoding="async" src="${c.iconUrl}" />` : ""}
                <span>${esc(c.name)}</span>
                <span class="mono" style="color:${c.winRate >= 50 ? "var(--ok)" : "var(--dim)"};">${c.winRate}%</span>
              </div>`;
            }).join("")}
          </div>
          ${(prof.coPlayers || []).slice(0, 6).map((co) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 6px;border-radius:6px;cursor:pointer;" class="data-row" onclick="openPlayerHistory('${esc(co.puuid)}', '${esc(co.name)}')">
              <span class="clickable-name">${esc(co.name)}${co.tagLine ? `#${esc(co.tagLine)}` : ""}</span>
              <span class="mono" style="font-size:12.5px;color:var(--dim);">${co.games}局 · 同队胜率 ${co.sameTeamWinRate}% ${co.score ? `· <b style="color:${co.tierColor};">${co.score}</b>` : ""}</span>
            </div>
          `).join("")}
        </div>
      </div>

      <!-- 右侧战绩流 -->
      <div style="min-width:0;">
        <div class="toolbar" style="margin-bottom:8px;justify-content:space-between;">
          <div class="filter-bar" style="margin-top:0;">
            ${qTabs.map(([k, lbl]) => `
              <button class="filter-pill ${state.historyQueueFilter === k ? "active" : ""}" onclick="setHistoryQueueFilter('${k}')">${lbl}</button>
            `).join("")}
          </div>
          <span id="hist-filter-summary" class="pill gold" style="font-size:12px;">当前筛选：${mWins}胜 ${matches.length - mWins}负 · ${mWr}%</span>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:12px;">
          <div class="filter-bar" style="margin:0;">
            ${[["all", "全部结果"], ["win", "仅看胜场"], ["loss", "仅看败场"]].map(([k, lbl]) => `
              <button class="filter-pill ${state.historyResultFilter === k ? "active" : ""}" data-hist-res="${k}" onclick="setHistoryResultFilter('${k}')">${lbl}</button>
            `).join("")}
          </div>
          <div style="display:flex;align-items:center;gap:5px;">
            <input id="hist-hero-inp" class="input" value="${esc(state.historyHeroQuery)}" placeholder="按英雄名/别名筛选（如 阿狸 / ahri）…" style="width:205px;height:30px;font-size:12px;" oninput="onHistoryHeroInput(this.value)" />
            <button id="hist-hero-clear" class="btn" style="height:30px;padding:0 8px;font-size:12px;display:${(state.historyHeroQuery || state.historyHeroId != null) ? "inline-flex" : "none"};" onclick="clearHistoryHeroFilter()" title="清除英雄筛选">×</button>
          </div>
        </div>
        <div id="hist-match-list-wrap">
          ${visibleMatches.length ? visibleMatches.map((m) => renderMatchCardHtml(m)).join("") : `<div class="card" style="color:var(--mute);text-align:center;padding:30px;">该筛选条件下无战绩记录</div>`}
          ${_renderHistoryPager(curPage, totalPages, matches.length)}
        </div>
      </div>
    </div>
  `;
}

function renderMatchCardHtml(m) {
  const exp = !!state.expandedGames[m.gameId];
  const detail = m._detail || (m.maxDamage != null ? m : null);
  const blue = (m.roster || []).filter((p) => p.teamId === 100);
  const red = (m.roster || []).filter((p) => p.teamId === 200);
  const mins = Math.floor((m.durationSeconds || 0) / 60);
  const secs = (m.durationSeconds || 0) % 60;
  const tm = fmtMatchTime(m.gameCreation);
  const isArena = (Number(m.queueId) === 1700 || Number(m.queueId) === 1750) && m.subteamPlacement;
  const outcomeTxt = isArena ? `第 ${m.subteamPlacement} 名` : (m.win ? "胜利" : "失败");
  const outcomeCol = isArena
    ? (m.subteamPlacement === 1 ? "var(--gold-bright)" : m.subteamPlacement <= 2 ? "var(--ok)" : "var(--bad)")
    : (m.win ? "var(--ok)" : "var(--bad)");
  const augs = (m.augments || []).filter((a) => a && (a.iconUrl || a.name));

  return `
    <div class="match-card ${m.win ? "win" : "loss"}">
      <div class="match-grid">
        <div>
          <div style="font-weight:800;font-size:15px;color:${outcomeCol};">${outcomeTxt}${m.hardCarryLoss && !isArena ? ` <span style="font-size:11.5px;color:var(--warn);">尽力</span>` : ""}</div>
          <div style="font-size:12px;color:var(--dim);">${esc(m.queueName)}</div>
          <div class="mono" style="font-size:11.5px;color:var(--mute);" title="${esc(tm.full)}">${mins}分${secs}秒${tm.short ? `<br/>${esc(tm.short)}` : ""}</div>
        </div>

        <div style="display:flex;align-items:center;gap:8px;">
          ${m.iconUrl ? `<img class="avatar-34" loading="lazy" decoding="async" style="width:48px;height:48px;" src="${m.iconUrl}" />` : ""}
          <div style="display:flex;flex-direction:column;gap:4px;">
            ${(m.spells || []).map((u) => u ? `<img loading="lazy" decoding="async" style="width:22px;height:22px;border-radius:4px;border:1px solid var(--gold-dim);" src="${u}" />` : "").join("")}
          </div>
          <div style="font-weight:700;font-size:13.5px;">${esc(m.championName)}</div>
        </div>

        <div>
          <div class="mono" style="font-size:15.5px;font-weight:700;">${m.kills} / <span style="color:var(--bad);">${m.deaths}</span> / ${m.assists}</div>
          <div style="font-size:12px;color:var(--dim);">KDA <b class="mono" style="color:var(--gold-bright);">${m.kda}</b> · 伤 ${m.damageShare}% · 团 ${m.killParticipation ?? 0}%</div>
          ${augs.length ? `<div class="match-aug-row">${augs.map((a) => a.iconUrl ? `<img class="match-aug-ic" loading="lazy" decoding="async" src="${a.iconUrl}" title="${esc(a.name)}" />` : `<span class="mini-tag" title="${esc(a.name)}">${esc(a.name)}</span>`).join("")}</div>` : ""}
        </div>

        <div class="items-3x2">
          ${[0, 1, 2, 3, 4, 5].map((idx) => {
            const it = (m.items || [])[idx];
            return it && it.iconUrl ? `<img loading="lazy" decoding="async" src="${it.iconUrl}" />` : `<div class="item-slot-empty"></div>`;
          }).join("")}
        </div>

        <div class="roster-cols">
          <div>
            ${blue.map((p) => `<div class="roster-link" onclick="openPlayerHistory('${esc(p.puuid)}', '${esc(p.name)}')"><img loading="lazy" decoding="async" src="${p.iconUrl}" /><span>${esc(p.name)}</span></div>`).join("")}
          </div>
          <div>
            ${red.map((p) => `<div class="roster-link" onclick="openPlayerHistory('${esc(p.puuid)}', '${esc(p.name)}')"><img loading="lazy" decoding="async" src="${p.iconUrl}" /><span>${esc(p.name)}</span></div>`).join("")}
          </div>
        </div>

        <div class="history-match-actions">
          <button class="btn btn-accent" data-game="${esc(m.gameId)}" onclick="deepReviewFromHistory(this.dataset.game, state.activeHistoryPuuid)">复盘</button>
          <button class="btn" aria-label="${exp ? "收起" : "展开"}战绩" onclick="toggleGameExpand('${esc(m.gameId)}')">${exp ? "▲" : "▼"}</button>
        </div>
      </div>

      ${exp && detail ? `
        <div class="history-match-expanded" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--gold-dim);">
          <div class="toolbar" style="margin-bottom:10px;justify-content:space-between;">
            <div class="dmg-legend">
              <span><i class="leg-dot" style="background:#ff9b4a;"></i>物理</span>
              <span><i class="leg-dot" style="background:#b784ff;"></i>魔法</span>
              <span><i class="leg-dot" style="background:#e8f1fa;"></i>真实</span>
              <span><i class="leg-dot" style="background:#5ea8ff;"></i>承伤</span>
              <span><i class="leg-dot" style="background:#2ee59d;"></i>治疗</span>
              <span><i class="leg-dot" style="background:#f0b941;"></i>控制</span>
              ${m.hasRichStats === false ? `<span style="color:var(--warn);font-size:11px;">(旧缓存缺细分，点「同步战绩」可补全)</span>` : ""}
            </div>
            <div style="display:flex;gap:8px;"></div>
          </div>
          <table class="hex-table" style="font-size:12px;">
            <thead><tr><th>方</th><th>英雄</th><th>玩家</th><th>评分</th><th>KDA / 参团</th><th>输出与构成</th><th>承伤</th><th>治疗/盾</th><th>控制</th></tr></thead>
            <tbody>
              ${(detail.roster || []).map((p) => {
                const maxD = detail.maxDamage || 1;
                const maxT = detail.maxTaken || 1;
                const maxH = detail.maxHeal || 1;
                const maxC = detail.maxCc || 1;
                const pd = p.physDamage || 0, md = p.magicDamage || 0, td = p.trueDamage || 0;
                const dSum = pd + md + td;
                const dmgW = Math.min(100, Math.round((p.damage || 0) * 100 / maxD));
                const takenW = Math.min(100, Math.round((p.damageTaken || 0) * 100 / maxT));
                const healW = Math.min(100, Math.round((p.heal || 0) * 100 / maxH));
                const ccW = Math.min(100, Math.round((p.ccTime || 0) * 100 / maxC));
                const perf = p.perfScore != null ? p.perfScore : "—";
                const perfCol = (p.perfScore || 0) >= 80 ? "#f0b941" : (p.perfScore || 0) >= 65 ? "var(--cyan)" : "var(--dim)";
                const dmgTip = dSum > 0
                  ? `物理 ${pd.toLocaleString()} (${p.physPct}%) · 魔法 ${md.toLocaleString()} (${p.magicPct}%) · 真实 ${td.toLocaleString()} (${p.truePct}%)`
                  : `总伤害 ${Number(p.damage || 0).toLocaleString()}`;
                const takenTip = `承受伤害 ${Number(p.damageTaken || 0).toLocaleString()} (${p.damageTakenShare || 0}%) · 自减伤 ${Number(p.damageMitigated || 0).toLocaleString()}`;
                const healTip = `总治疗 ${Number(p.heal || 0).toLocaleString()} · 治疗队友 ${Number(p.healTeam || 0).toLocaleString()} · 队友护盾 ${Number(p.shieldTeam || 0).toLocaleString()}`;
                const ccTip = `对英雄控制时长 ${p.ccTime || 0} 秒 · 总施加控制 ${p.ccTotal || 0} 秒`;
                const barInner = dSum > 0
                  ? `<div style="width:${dmgW}%;height:100%;display:flex;"><span class="sb-phys" style="width:${p.physPct || 0}%;"></span><span class="sb-magic" style="width:${p.magicPct || 0}%;"></span><span class="sb-true" style="width:${p.truePct || 0}%;"></span></div>`
                  : `<div class="sb-fallback" style="width:${dmgW}%;"></div>`;
                return `
                <tr>
                  <td style="color:${p.teamId === 100 ? "var(--blue)" : "var(--red)"};font-weight:700;">${p.teamId === 100 ? "蓝" : "红"}</td>
                  <td><img class="avatar-34" style="width:26px;height:26px;" src="${p.iconUrl}" /></td>
                  <td>
                    <div class="clickable-name" style="max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" onclick="openPlayerHistory('${esc(p.puuid)}', '${esc(p.name)}')">${esc(p.name)}</div>
                    ${p.score != null ? `<div class="mono" style="font-size:10.5px;color:${p.tierColor};">${p.score}</div>` : ""}
                  </td>
                  <td><span class="mono" style="font-weight:800;color:${perfCol};" title="综合 KDA / 参团 / 输出 / 承伤 / 治疗护盾 / 控制">${perf}</span></td>
                  <td class="mono">${p.kills}/${p.deaths}/${p.assists} <span style="color:var(--dim);font-size:10.5px;">(${p.killParticipation ?? 0}%)</span></td>
                  <td title="${esc(dmgTip)}">
                    <div class="mono" style="font-size:11.5px;">${Number(p.damage || 0).toLocaleString()} <span style="color:var(--dim);">(${p.damageShare}%)</span></div>
                    <div class="stat-bar-wrap" style="width:86px;">${barInner}</div>
                  </td>
                  <td title="${esc(takenTip)}">
                    <div class="mono" style="font-size:11.5px;">${Number(p.damageTaken || 0).toLocaleString()} <span style="color:var(--dim);">(${p.damageTakenShare || 0}%)</span></div>
                    <div class="stat-bar-wrap" style="width:64px;"><div class="sb-taken" style="width:${takenW}%;"></div></div>
                  </td>
                  <td title="${esc(healTip)}">
                    <div class="mono" style="font-size:11.5px;">${Number(p.heal || 0).toLocaleString()}${p.shieldTeam ? `<span style="color:var(--cyan);">+${Number(p.shieldTeam).toLocaleString()}</span>` : ""}</div>
                    <div class="stat-bar-wrap" style="width:60px;"><div class="sb-heal" style="width:${healW}%;"></div></div>
                  </td>
                  <td title="${esc(ccTip)}">
                    <div class="mono" style="font-size:11.5px;">${p.ccTime || 0}s</div>
                    <div class="stat-bar-wrap" style="width:52px;"><div class="sb-cc" style="width:${ccW}%;"></div></div>
                  </td>
                </tr>
              `;
              }).join("")}
            </tbody>
          </table>
        </div>
      ` : exp ? `<div class="history-match-expanded" style="padding:10px 0;color:var(--dim);">
        ${m._detailPending ? "正在读取本局详情…" :
          `<button class="btn" onclick="loadExpandedHistoryGame('${esc(m.gameId)}')">${m._detailFailed ? "读取失败，重试" : "加载本局详情"}</button>`}
      </div>` : ""}
    </div>
  `;
}

async function loadExpandedHistoryGame(gid) {
  const puuid = state.activeHistoryPuuid;
  const match = (state.historyProfiles[puuid]?.matches || []).find((m) => String(m.gameId) === String(gid));
  if (!match || match._detail || match.maxDamage != null || match._detailPending || !api()) return;
  match._detailPending = true;
  if (state.tab === "history") renderTab();
  try {
    const result = await api().history_get_match_detail(gid);
    if (!result?.ok || !Array.isArray(result.detail?.roster)) throw new Error("战绩详情不可用");
    match._detail = result.detail;
    match._detailFailed = false;
  } catch (_) {
    match._detailFailed = true;
  } finally {
    match._detailPending = false;
    if (state.tab === "history" && state.activeHistoryPuuid === puuid &&
        state.historyProfiles[puuid]?.matches?.includes(match) && state.expandedGames[gid]) renderTab();
  }
}

function toggleGameExpand(gid) {
  state.expandedGames[gid] = !state.expandedGames[gid];
  if (state.expandedGames[gid]) loadExpandedHistoryGame(gid);
  renderTab();
}
function switchHistoryTab(puuid) {
  state.activeHistoryPuuid = puuid;
  state.historyHeroId = null;
  state.historyHeroQuery = "";
  state.historyPage = 1;
  renderTab();
}
async function doSyncHistory(syncCount = 40, tag = null) {
  if (analysisSyncing) return;
  analysisSyncing = true;
  const reqCount = Math.max(20, Math.min(800, Number(syncCount) || 40));
  setStatus(`正在通过客户端同步近 ${reqCount} 局战绩…`, "warn");
  const activeTab = state.historyTabs.find((t) => t.puuid === state.activeHistoryPuuid);
  const syncingSelf = !activeTab || !!activeTab.isSelf;
  const puuid = syncingSelf ? null : state.activeHistoryPuuid;
  if (state.tab === "history") renderTab();
  try {
    const r = await api().history_sync(puuid, reqCount, tag || null);
    if (!r?.ok) throw new Error(r?.error || "同步失败");
    state.historyStats = r.stats;
    state.achData = {};
    invalidateAnalysisHistory();
    if (r.detectedRegion) state.region = r.detectedRegion;
    if (r.regionLabel) state.regionLabel = r.regionLabel;
    if (r.puuid && r.profile) {
      const s = r.profile.summoner || {};
      if (syncingSelf) {
        state.historyTabs = state.historyTabs.filter((t) => !t.isSelf);
        _ensureHistoryTab(r.puuid, s.name || "我的战绩", true);
        state.historyTabs.sort((a, b) => (a.isSelf ? -1 : b.isSelf ? 1 : 0));
      } else if (!state.activeHistoryPuuid || state.activeHistoryPuuid === puuid) {
        _ensureHistoryTab(r.puuid, s.name || "我的战绩", false);
      }
      state.historyProfiles[r.puuid] = r.profile;
    }
    const srcTag = r.source === "sgp" ? "SGP " : "";
    showToast(r.offline ? "客户端未连接，已展示本地缓存" : `${srcTag}同步完成，新增 ${r.added} 局到离线缓存`);
    setStatus(r.offline ? "已读取本地战绩缓存" : "战绩缓存已更新", r.offline ? "warn" : "ok");
  } catch (error) {
    setStatus("同步战绩失败", "bad");
    showToast(error.message);
  } finally {
    analysisSyncing = false;
    if (["history", "review", "elo"].includes(state.tab)) renderTab();
  }
}
async function doHistorySearch() {
  const kw = document.getElementById("hist-search-q")?.value || "";
  const r = await api().history_search_player(kw);
  if (r && r.ok && r.matches && r.matches.length) {
    const hit = r.matches[0];
    await openPlayerHistory(hit.puuid, hit.name);
  } else {
    showToast((r && r.error) || "未找到该召唤师（可先同步客户端或输入 玩家#Tag）");
  }
}
/* ------------------------------------------------ 4. 阵容胜率预测（已整合入「对局」页） */
async function doPredictCurrent() {
  state.matchPredOpen = true;
  if (state.tab === "match") renderTab();
  setStatus("正在用本地模型测算胜率…", "warn");
  const r = await api().predict_current();
  if (!r || !r.ok) {
    state.matchPrediction = null;
    showToast((r && r.error) || "预测失败");
    setStatus((r && r.error) || "预测失败", "bad");
    if (state.tab === "match") renderTab();
    return;
  }
  state.matchPrediction = r;
  if (state.tab === "match") renderTab();
  if (r.side) {
    r.side.forEach((m, idx) => animateSpringBar(document.getElementById(`lp-bar-${idx}`), m.adjusted));
  }
  setStatus("本地阵容预测完成", "ok");
}

/* ------------------------------------------------ 3. 资料库（英雄图鉴 + 排行榜手册） */
async function renderWiki(box, seq) {
  box.innerHTML = `
    <div class="page-head">
      <div style="display:flex;align-items:center;gap:14px;">
        <h2 class="page-title">资料库</h2>
        <div class="subtab-bar">
          <button class="subtab-btn ${state.wikiSubTab === "codex" ? "active" : ""}" onclick="state.wikiSubTab='codex';renderTab()">英雄图鉴</button>
          <button class="subtab-btn ${state.wikiSubTab === "manual" ? "active" : ""}" onclick="state.wikiSubTab='manual';renderTab()">排行榜手册</button>
          <button class="subtab-btn ${state.wikiSubTab === "achievements" ? "active" : ""}" onclick="state.wikiSubTab='achievements';renderTab()">成就墙</button>
        </div>
      </div>
    </div>
    <div id="wiki-sub-body"></div>
  `;
  const subBox = document.getElementById("wiki-sub-body");
  if (!subBox) return;
  if (state.wikiSubTab === "manual") await renderManual(subBox, seq);
  else if (state.wikiSubTab === "achievements") await renderAchievements(subBox, seq);
  else await renderCodex(subBox, seq);
}

/* ------------------------------------------------ 6. 英雄图鉴 */
async function renderCodex(box) {
  if (!state.codex.length) {
    const cr = await api().get_codex_list("");
    if (cr && cr.ok) state.codex = cr.champions;
  }
  box.innerHTML = `
    <div class="card" style="padding:10px 14px;margin-bottom:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <span style="font-size:12.5px;color:var(--dim);">${state.codex.length} 位英雄 · 3D 视差卡片 · 全套本地素材</span>
        <input id="codex-kw" class="input" placeholder="搜索英雄名 / 英文别名…" oninput="filterCodex(this.value)" style="width:240px;height:32px;font-size:12.5px;" />
      </div>
    </div>
    <div class="codex-layout">
      <div class="card" style="overflow-y:auto;">
        <div class="codex-grid" id="codex-grid"></div>
      </div>
      <div class="card" id="codex-detail" style="overflow-y:auto;">
        <div style="color:var(--mute);text-align:center;padding-top:60px;">点击左侧任意英雄<br/>查看等比原画、召唤师技能、实装出装与适配海克斯</div>
      </div>
    </div>
  `;
  drawCodexGrid(state.codex);
  if (state.selectedHeroId) selectCodexHero(state.selectedHeroId);
}

function filterCodex(kw) {
  const s = (kw || "").trim().toLowerCase();
  const list = s ? state.codex.filter((c) => c.name.toLowerCase().includes(s) || c.alias.toLowerCase().includes(s)) : state.codex;
  drawCodexGrid(list);
}

/* ------------------------------------------------ 6B. 多模式英雄成就墙 */
async function syncAchievementWall() {
  if (!api()) return;
  const r = await api().get_achievement_wall(state.achMode, true);
  if (r && r.ok) {
    state.achData[state.achMode] = r;
    showToast(r.summary && r.summary.lcuOnline ? "已从客户端同步最新成就进度" : "客户端未在线，已使用本地缓存");
    renderTab();
  } else {
    showToast((r && r.error) || "同步失败");
  }
}

function setAchFilter(key, val) {
  state[key] = val;
  if (key === "achMode") {
    renderTab();
    return;
  }
  document.querySelectorAll(`[data-ach-filter="${key}"]`).forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.achVal === val);
  });
  drawAchievementWall();
}

let _achSearchTimer = null;
function onAchSearchInput(val) {
  state.achQuery = val;
  clearTimeout(_achSearchTimer);
  _achSearchTimer = setTimeout(drawAchievementWall, 100);
}

function _achBadgeSvg(mode, status) {
  if (status === "silver") {
    return '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round"><polygon points="12 3 21 12 12 21 3 12"/></svg>';
  }
  if (mode === "arena") {
    return '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>';
  }
  if (mode === "aram") {
    return '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M16 6.5C14.8 5.2 13 4.8 11 5.2c-2.2.4-3.5 1.8-3.5 3.4 0 2 2 2.9 4.5 3.4s4.5 1.4 4.5 3.6c0 1.9-1.6 3.3-4.2 3.5-2 .2-3.8-.4-5-1.7"/><polygon points="12 1 14 3 12 5 10 3" fill="currentColor" stroke="none"/></svg>';
  }
  return '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>';
}

async function renderAchievements(box, seq) {
  const mode = state.achMode || "arena";
  if (!state.achData[mode] && api()) {
    if (!document.getElementById("ach-wall-card")) {
      box.innerHTML = `<div class="card no-anim" style="text-align:center;padding:40px;color:var(--dim);">正在读取个人成就进度与本地战绩…</div>`;
    }
    const r = await api().get_achievement_wall(mode, false);
    if (seq !== state._renderSeq) return;
    if (r && r.ok) state.achData[mode] = r;
  }
  const data = state.achData[mode];
  if (!data || !data.ok) {
    box.innerHTML = `<div class="card" style="text-align:center;padding:40px;color:var(--dim);">暂无成就数据，请确保英雄联盟客户端已登录后点击右上角同步</div>`;
    return;
  }

  const s = data.summary || {};
  const modes = [
    ["arena", '<svg class="ach-mode-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>斗魂竞技场（第一名 + SGP）'],
    ["hex_aram", '<svg class="ach-mode-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>海克斯大乱斗（纯 SGP 首胜）'],
    ["aram", '<svg class="ach-mode-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 19 8.5 19 15.5 12 22 5 15.5 5 8.5 12 2"/><polygon points="12 7 15 10 15 14 12 17 9 14 9 10 12 7"/></svg>极地大乱斗（纯 SGP 首胜）'],
  ];
  const goldLbl = mode === "arena" ? "已拿第一名" : "已拿首胜";
  const silverLbl = mode === "arena" ? "已玩未吃鸡" : "已玩未胜";
  const syncTxt = s.syncedAt ? `同步于 ${new Date(s.syncedAt * 1000).toLocaleTimeString()}` : "尚未从客户端同步";

  const insightRow = (it, isNemesis) => {
    const col = isNemesis ? (it.winRate < 45 ? "var(--bad)" : "var(--dim)") : (it.winRate >= 55 ? "var(--ok)" : "var(--gold-bright)");
    return `
      <div class="ach-insight-row" onclick="openHeroMatchDrawer(${it.id}, '${mode}', ${isNemesis})">
        <div style="display:flex;align-items:center;gap:8px;min-width:0;">
          ${it.iconUrl ? `<img class="avatar-34" width="28" height="28" loading="lazy" decoding="async" style="width:28px;height:28px;" src="${it.iconUrl}" />` : ""}
          <span style="font-weight:700;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(it.name)}</span>
        </div>
        <div class="mono" style="font-size:12px;white-space:nowrap;">
          <b style="color:${col};">${it.winRate}%</b>
          <span style="color:var(--mute);margin-left:4px;">(${it.wins}/${it.games})</span>
        </div>
      </div>`;
  };

  box.innerHTML = `
    <div class="card no-anim" style="padding:12px 16px;margin-bottom:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${modes.map(([k, lbl]) => `<button class="filter-pill ${mode === k ? "active" : ""}" onclick="setAchFilter('achMode','${k}')">${lbl}</button>`).join("")}
        </div>
        <div style="display:flex;align-items:center;gap:10px;">
          <span style="font-size:12px;color:var(--dim);">${esc(syncTxt)}</span>
          <button class="btn btn-accent" style="height:30px;padding:0 12px;font-size:12.5px;" onclick="syncAchievementWall()">从客户端同步</button>
        </div>
      </div>

      <div style="display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div>
          <span class="mono" style="font-size:22px;font-weight:800;color:var(--gold-bright);">${s.goldCount || 0}</span>
          <span class="mono" style="font-size:13px;color:var(--dim);"> / ${s.total || 0} (${s.pct || 0}%)</span>
          <span style="font-size:12.5px;color:var(--dim);margin-left:10px;">${goldLbl} ${s.goldCount || 0} · ${silverLbl} ${s.silverCount || 0} · 未解锁 ${s.noneCount || 0}</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${(s.milestones || []).map((m) => `<span class="pill" style="padding:3px 9px;font-size:12px;">${esc(m.label)} <b class="mono" style="color:var(--gold-bright);margin-left:4px;">${esc(String(m.value))}</b></span>`).join("")}
        </div>
      </div>
      <div class="ach-progress-track"><div class="ach-progress-fill" style="width:${Math.min(100, s.pct || 0)}%;"></div></div>
    </div>

    <div class="ach-insight-grid">
      <div class="card no-anim" style="padding:12px 14px;">
        <div class="card-title" style="color:var(--ok);margin-bottom:8px;">天命本命 Top 5 <span style="font-size:11px;color:var(--mute);font-weight:400;">本模式本地胜率</span></div>
        <div class="ach-insight-list">
          ${(data.bestChampions && data.bestChampions.length) ? data.bestChampions.map((it) => insightRow(it, false)).join("") : `<div style="color:var(--mute);font-size:12.5px;">该模式本地对局样本不足</div>`}
        </div>
      </div>
      <div class="card no-anim" style="padding:12px 14px;">
        <div class="card-title" style="color:var(--bad);margin-bottom:8px;">头号克星 Top 5 <span style="font-size:11px;color:var(--mute);font-weight:400;">对位我方最低胜率</span></div>
        <div class="ach-insight-list">
          ${(data.nemesisChampions && data.nemesisChampions.length) ? data.nemesisChampions.map((it) => insightRow(it, true)).join("") : `<div style="color:var(--mute);font-size:12.5px;">该模式同英雄对位样本不足（需 ≥2 局）</div>`}
        </div>
      </div>
    </div>

    <div class="card no-anim" id="ach-wall-card">
      <div id="ach-controls" style="margin-bottom:12px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
          <div class="filter-bar" style="margin:0;">
            ${[["all", "全部"], ["uncompleted", "未达成（刷成就）"], ["gold", "已达成"], ["silver", "已玩未达成"]].map(([k, l]) => `<button class="filter-pill ${state.achStatus === k ? "active" : ""}" data-ach-filter="achStatus" data-ach-val="${k}" onclick="setAchFilter('achStatus','${k}')">${l}</button>`).join("")}
          </div>
          <input id="ach-search-inp" class="input" value="${esc(state.achQuery)}" placeholder="搜索英雄名 / 别名…" style="width:210px;height:30px;font-size:12.5px;" oninput="onAchSearchInput(this.value)" />
        </div>
        <div class="filter-bar" style="margin:0;">
          ${[["all", "全部定位"], ["fighter", "战士"], ["mage", "法师"], ["assassin", "刺客"], ["marksman", "射手"], ["tank", "坦克"], ["support", "辅助"]].map(([k, l]) => `<button class="filter-pill ${state.achRole === k ? "active" : ""}" data-ach-filter="achRole" data-ach-val="${k}" onclick="setAchFilter('achRole','${k}')">${l}</button>`).join("")}
          <span id="ach-shown-count" style="margin-left:auto;font-size:12px;color:var(--dim);"></span>
        </div>
      </div>
      <div id="ach-grid-wrap"></div>
    </div>
  `;
  drawAchievementWall();
}

function drawAchievementWall() {
  const host = document.getElementById("ach-grid-wrap");
  if (!host) return;
  const mode = state.achMode || "arena";
  const data = state.achData[mode];
  if (!data) return;

  const kw = (state.achQuery || "").trim().toLowerCase();
  let list = data.champions || [];
  if (state.achStatus === "uncompleted") list = list.filter((c) => c.status !== "gold");
  else if (state.achStatus !== "all") list = list.filter((c) => c.status === state.achStatus);
  if (state.achRole !== "all") list = list.filter((c) => (c.roles || []).includes(state.achRole));
  if (kw) list = list.filter((c) => _fuzzyMatchHero(kw, c.name, c.title, c.alias));

  const cntEl = document.getElementById("ach-shown-count");
  if (cntEl) cntEl.textContent = `当前显示 ${list.length} 位`;

  const goldTip = mode === "arena" ? "已夺得第一名" : "已拿首胜";
  const silverTip = mode === "arena" ? "已玩过未夺第一" : "已玩过未获胜";

  host.innerHTML = `
    <div class="ach-grid">
      ${list.map((c) => {
        const corner = c.status === "gold"
          ? `<span class="ach-corner gold" title="${goldTip}">${_achBadgeSvg(mode, "gold")}</span>`
          : c.status === "silver"
            ? `<span class="ach-corner silver" title="${silverTip}">${_achBadgeSvg(mode, "silver")}</span>`
            : "";
        const sub = c.localGames > 0 ? `${c.localWins}/${c.localGames}胜` : "";
        const statusDesc = c.status === "gold" ? goldTip : c.status === "silver" ? silverTip : "未解锁";
        return `
          <div class="ach-tile ${c.status}" onclick="openHeroMatchDrawer(${c.id}, '${mode}', false)" title="${esc(c.name)} ${esc(c.title)} · ${statusDesc}${sub ? ` · 本地 ${sub}` : ""}">
            ${corner}
            ${c.iconUrl ? `<img width="48" height="48" loading="lazy" decoding="async" src="${c.iconUrl}" />` : ""}
            <div class="ach-name">${esc(c.name)}</div>
            ${sub ? `<div class="ach-sub">${sub}</div>` : ""}
          </div>`;
      }).join("")}
    </div>
  `;
}

function drawCodexGrid(list) {
  const grid = document.getElementById("codex-grid");
  if (!grid) return;
  grid.innerHTML = list.map((c) => `
    <div class="hero-tile ${state.selectedHeroId === c.id ? "selected" : ""}" onclick="selectCodexHero(${c.id})">
      <img loading="lazy" decoding="async" src="${c.iconUrl}" />
      <span>${esc(c.name)}</span>
    </div>
  `).join("");
  grid.querySelectorAll(".hero-tile").forEach(attachTilt);
}

async function selectCodexHero(cid) {
  state.selectedHeroId = cid;
  const box = document.getElementById("codex-detail");
  if (!box) return;
  const d = await api().get_hero_detail(cid, null);
  if (!d || !d.ok) return;
  box.innerHTML = renderHeroDetailHtml(d, false);
}

function renderHeroDetailHtml(d, withPlayer) {
  const buildLabels = [["starter", "出门装"], ["core", "核心出装"], ["boots", "鞋子"], ["optional", "备选装备"]];
  const roleCn = { fighter: "战士", mage: "法师", assassin: "刺客", marksman: "射手", tank: "坦克", support: "辅助" };
  return `
    ${d.splashUrl ? `
      <div class="hero-spotlight">
        <div class="hero-spotlight-bg" style="background-image:url('${d.splashUrl}');"></div>
        <img class="hero-portrait" src="${d.splashUrl}" />
        <div class="hero-spotlight-info">
          <div style="font-size:21px;font-weight:800;color:var(--gold-bright);">${esc(d.name)}</div>
          <div style="font-size:13.5px;color:var(--gold);margin-bottom:8px;">${esc(d.title)}${(d.roles && d.roles.length) ? ` · ${d.roles.map((r) => roleCn[r] || r).join(" / ")}` : ""}</div>
          <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12.5px;color:var(--dim);margin-bottom:10px;">
            ${d.winRate != null ? `<span>胜率 <b class="mono" style="color:var(--ok);">${(d.winRate * 100).toFixed(2)}%</b></span>` : ""}
            ${d.pickRate != null ? `<span>选取 <b class="mono">${(d.pickRate * 100).toFixed(2)}%</b></span>` : ""}
            ${d.games ? `<span>场次 <b class="mono">${Number(d.games).toLocaleString()}</b></span>` : ""}
          </div>
          ${d.spells && d.spells.length ? `
            <div class="chip-row">
              ${d.spells.map((s) => `<div class="item-pill" style="padding:3px 8px;">${s.iconUrl ? `<img style="width:22px;height:22px;" src="${s.iconUrl}" />` : ""}${s.name ? `<span style="font-size:12px;">${esc(s.name)}</span>` : ""}</div>`).join("")}
            </div>
          ` : ""}
        </div>
      </div>
    ` : `<h3 style="color:var(--gold-bright);margin-top:0;">${esc(d.name)} ${esc(d.title)}</h3>`}

    ${(d.balanceBuffs && d.balanceBuffs.items && d.balanceBuffs.items.length) ? `
      <div style="margin-bottom:14px;">
        <div class="card-title" style="display:flex;align-items:center;gap:8px;">
          <span>大乱斗平衡特调</span>
          ${d.balanceBuffs.patch ? `<span style="font-size:11px;color:var(--mute);font-weight:400;">Patch v${esc(d.balanceBuffs.patch)}</span>` : ""}
        </div>
        ${_renderBalancePills(d.balanceBuffs, false)}
      </div>
    ` : ""}

    ${d.damage ? `
      <div style="margin-bottom:14px;">
        <div class="card-title">伤害构成（物理 ${d.damage.physical}% / 魔法 ${d.damage.magic}%）</div>
        <div class="win-track"><div class="win-fill" style="width:${d.damage.physical}%;background:${d.damage.physical >= d.damage.magic ? "#ff9b4a" : "#c586ff"};"></div><div class="win-mid"></div></div>
      </div>
    ` : ""}

    ${Object.keys(d.build || {}).length ? `
      <div style="margin-bottom:14px;">
        <div class="card-title">推荐出装（实装图标）</div>
        ${buildLabels.map(([k, lbl]) => (d.build[k] && d.build[k].length) ? `
          <div style="font-size:12.5px;color:var(--dim);margin:6px 0 4px;">${lbl}</div>
          <div class="chip-row">
            ${d.build[k].map((it) => `<div class="item-pill">${it.iconUrl ? `<img src="${it.iconUrl}" />` : ""}<span>${esc(it.name)}</span>${it.price ? `<span class="mono" style="color:var(--gold);font-size:12px;">${it.price}</span>` : ""}</div>`).join("")}
          </div>
        ` : "").join("")}
      </div>
    ` : ""}

    ${(d.coreBuilds && d.coreBuilds.length) ? `
      <div style="margin-bottom:14px;">
        <div class="card-title" style="color:var(--gold-bright);">国服热门三件套 <span style="font-size:11.5px;color:var(--mute);font-weight:400;">AramHex 实测胜率</span></div>
        <div class="core-build-grid">
          ${d.coreBuilds.map((cb) => {
            const wr = ((cb.winRate || 0) * 100).toFixed(1);
            const pr = ((cb.pickRate || 0) * 100).toFixed(1);
            return `
            <div class="core-build-row" title="${cb.games || 0} 局 · 选取率 ${pr}%">
              <div class="core-build-icons">
                ${(cb.items || []).map((it) => it.iconUrl ? `<img src="${it.iconUrl}" title="${esc(it.name)}" />` : `<span class="item-pill">${esc(it.name)}</span>`).join("")}
              </div>
              <div style="text-align:right;white-space:nowrap;">
                <span class="mono" style="color:${Number(wr) >= 52 ? "var(--ok)" : "var(--gold-bright)"};font-weight:700;font-size:12.5px;">${wr}%</span>
                <span class="mono" style="color:var(--mute);font-size:11px;margin-left:4px;">${pr}%选</span>
              </div>
            </div>`;
          }).join("")}
        </div>
      </div>
    ` : ""}

    ${(d.recommendedAugments && Object.keys(d.recommendedAugments).length) ? (() => {
      const hasMayhem = Object.values(d.recommendedAugments).some((rows) => (rows || []).some((a) => a.source === "mayhem"));
      return `
      <div style="margin-bottom:14px;">
        <div class="card-title" style="color:var(--cyan);">${hasMayhem ? "单英雄海克斯胜率推荐" : "官方统计推荐"} <span style="font-size:11.5px;color:var(--mute);font-weight:400;">${hasMayhem ? "MayhemMeta 实测胜率 · 按相对基准增益排序" : "腾讯 101 每日数据 · 按品级分组"}</span></div>
        ${["棱彩", "黄金", "白银"].map((tier) => {
          const rows = d.recommendedAugments[tier];
          if (!rows || !rows.length) return "";
          return `
            <div style="margin:8px 0 4px;font-size:12.5px;color:var(--dim);">${tier}</div>
            <div class="chip-row">
              ${rows.map((a) => {
                if (a.source === "mayhem" && a.winRate != null) {
                  const wr = (a.winRate * 100).toFixed(1);
                  const dlt = (a.deltaWinRate || 0) * 100;
                  const dCol = dlt >= 0 ? "var(--ok)" : "var(--bad)";
                  const syn = (a.synergyItems || []).filter((si) => si.iconUrl);
                  const synTip = syn.length ? ` · 联动出装：${syn.map((si) => `${si.name} ${(si.winRate * 100).toFixed(1)}%`).join(" / ")}` : "";
                  return `
                  <div class="item-pill" style="border-color:${a.rarityColor}77;" title="${a.games || 0} 局 · 选取率 ${((a.pickRate || 0) * 100).toFixed(1)}%${esc(synTip)}">
                    ${a.iconUrl ? `<img src="${a.iconUrl}" style="border-color:${a.rarityColor};" />` : ""}
                    ${a.grade ? `<span style="color:var(--gold);font-weight:700;font-size:11.5px;">${esc(a.grade)}</span>` : ""}
                    <span>${esc(a.name)}</span>
                    <span class="mono" style="color:${dCol};font-weight:700;">${wr}%</span>
                    <span class="mono" style="font-size:11px;color:var(--dim);">(${dlt >= 0 ? "+" : ""}${dlt.toFixed(1)}%)</span>
                    ${syn.length ? `<span class="aug-syn-items">${syn.slice(0, 2).map((si) => `<img src="${si.iconUrl}" title="联动出装：${esc(si.name)} ${(si.winRate * 100).toFixed(1)}% (${si.deltaWinRate >= 0 ? "+" : ""}${(si.deltaWinRate * 100).toFixed(1)}%)" />`).join("")}</span>` : ""}
                  </div>`;
                }
                return `
                <div class="item-pill" style="border-color:${a.rarityColor}77;">
                  ${a.iconUrl ? `<img src="${a.iconUrl}" style="border-color:${a.rarityColor};" />` : ""}
                  <span>${esc(a.name)}</span>
                  <span class="mono" style="color:var(--cyan);font-weight:700;">${((a.pickRate || 0) * 100).toFixed(1)}%</span>
                </div>`;
              }).join("")}
            </div>
          `;
        }).join("")}
      </div>
    `; })() : ""}

    ${(d.goodAugments && d.goodAugments.length) ? `
      <div style="margin-bottom:14px;">
        <div class="card-title" style="color:var(--ok);">适合的海克斯 <span style="font-size:11.5px;color:var(--mute);font-weight:400;">本地对位系数</span></div>
        <div class="chip-row">
          ${d.goodAugments.slice(0, 6).map((a) => `
            <div class="item-pill" style="border-color:${a.rarityColor}55;">
              ${a.iconUrl ? `<img src="${a.iconUrl}" style="border-color:${a.rarityColor};" />` : ""}
              <span>${esc(a.name)}</span>
              <span class="mono" style="color:var(--ok);font-weight:700;">+${Number(a.coef).toFixed(3)}</span>
            </div>
          `).join("")}
        </div>
      </div>
    ` : ""}

    ${(d.badAugments && d.badAugments.length) ? `
      <div style="margin-bottom:14px;">
        <div class="card-title" style="color:var(--bad);">慎选海克斯</div>
        <div class="chip-row">
          ${d.badAugments.slice(0, 4).map((a) => `
            <div class="item-pill">
              ${a.iconUrl ? `<img src="${a.iconUrl}" />` : ""}
              <span>${esc(a.name)}</span>
              ${a.source === "mayhem" && a.winRate != null
                ? `<span class="mono" style="color:var(--bad);">${(a.winRate * 100).toFixed(1)}% (${((a.deltaWinRate || 0) * 100).toFixed(1)}%)</span>`
                : `<span class="mono" style="color:var(--bad);">${Number(a.coef).toFixed(3)}</span>`}
            </div>
          `).join("")}
        </div>
      </div>
    ` : ""}

    ${withPlayer && d.player ? `
      <div class="card" style="margin-top:12px;background:var(--surface-2);">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <span class="card-title" style="margin:0;">玩家档案：${esc(d.player.name)}${d.player.tagLine ? `#${esc(d.player.tagLine)}` : ""}</span>
          <button class="btn" style="height:30px;" onclick="editPlayerTag('${esc(d.player.puuid)}', '${esc(d.player.name)}', '${esc(d.player.tag)}', '${esc(d.player.note)}')">编辑标记</button>
        </div>
        <div style="font-size:13px;color:var(--dim);">标记：${esc(d.player.tag) || "无"} · 备注：${esc(d.player.note) || "无"} · 遇到 ${d.player.seen} 次</div>
      </div>
    ` : ""}
  `;
}

function _getMatchPlayer(sideKey, idx) {
  const m = state.match;
  if (!m) return null;
  const arr = sideKey === "my" ? (m.myTeam || []) : (m.theirTeam || []);
  return arr[Number(idx)] || null;
}

function jumpToPlayerHistory(puuid, label) {
  if (!puuid) return;
  closeDrawer();
  switchTab("history");
  openPlayerHistory(puuid, label || puuid.slice(0, 10));
}

function renderDrawerPlayerHistoryBody(r, prof, syncing) {
  const puuid = (r && r.puuid) || (prof && prof.summoner && prof.summoner.puuid) || state.matchDrawer.puuid || "";
  const s = (prof && prof.summoner) || {};
  const sum = (prof && prof.summary) || {};
  const sc = (prof && prof.score) || null;
  const rk = s.ranked || {};
  const displayName = s.name || (r && r.name) || "召唤师";
  const displayTag = s.tagLine || (r && r.tagLine) || "";
  const regTxt = s.regionLabel || state.regionLabel || state.region;
  const avatarUrl = s.iconUrl || (r && r.summonerIconUrl) || (r && r.iconUrl) || "";
  const streakTxt = sum.streak >= 2 ? `${uiIcon("flame", 12)} ${sum.streak} 连胜` : sum.streak <= -2 ? `${uiIcon("snow", 12)} ${Math.abs(sum.streak)} 连败` : "";

  const scoreVal = (sc && sc.score) ? sc.score : (r && r.score ? r.score : null);
  const scoreColor = (sc && sc.tierColor) ? sc.tierColor : ((r && r.tierColor) || "var(--mute)");
  const scoreTier = (sc && sc.tier) ? sc.tier : ((r && r.tier) || "未查");

  const allMatches = (prof && prof.matches) || [];
  const qCounts = { all: allMatches.length, hex_aram: 0, aram: 0, solo: 0, flex: 0 };
  allMatches.forEach((m) => {
    const k = _classifyMatchQueue(m);
    if (qCounts[k] != null) qCounts[k] += 1;
  });
  const qf = state.matchDrawer.queueFilter || "all";
  const qTabs = [
    ["all", `全部 (${qCounts.all})`],
    ["hex_aram", `海克斯 (${qCounts.hex_aram})`],
    ["aram", `大乱斗 (${qCounts.aram})`],
    ["solo", `单双排 (${qCounts.solo})`],
    ["flex", `灵活 (${qCounts.flex})`],
  ].filter(([k]) => k === "all" || qCounts[k] > 0 || qf === k);

  const filteredMatches = qf === "all"
    ? allMatches
    : allMatches.filter((m) => _classifyMatchQueue(m) === qf);

  const matchTagText = (r && r.tag) || "无";
  const matchNoteText = (r && r.note) || "无";
  const seenCount = (r && r.seen) || 0;

  return `
    <div class="card" style="padding:12px 14px;margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
        <div style="display:flex;align-items:center;gap:12px;min-width:0;">
          ${avatarUrl ? `<img class="summoner-avatar-lg" style="width:48px;height:48px;" src="${esc(avatarUrl)}" onerror="this.style.display='none'" />` : ""}
          <div style="min-width:0;">
            <div style="font-size:17px;font-weight:800;color:var(--gold-bright);word-break:break-all;">
              ${esc(displayName)}${displayTag ? `<span style="color:var(--dim);font-weight:500;">#${esc(displayTag)}</span>` : ""}
            </div>
            <div style="font-size:12px;color:var(--dim);margin-top:2px;">
              ${esc(regTxt)}${s.level ? ` · Lv.${s.level}` : ""}${r && r.heroName ? ` · 本局：${esc(r.heroName)}` : ""}${streakTxt ? ` · <b style="color:${sum.streak > 0 ? "var(--ok)" : "var(--bad)"};">${streakTxt}</b>` : ""}
            </div>
            ${syncing ? `<div style="font-size:11.5px;color:var(--cyan);margin-top:3px;">正在同步最新战绩…</div>` : ""}
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0;">
          ${puuid ? `<button class="btn" style="height:28px;padding:0 10px;font-size:12px;" onclick="refreshRankedInDrawer('${esc(puuid)}')">查段位</button>` : ""}
          ${puuid ? `<button class="btn" style="height:28px;padding:0 10px;font-size:12px;" onclick="editPlayerTag('${esc(puuid)}', '${esc(displayName)}', '${esc(r && r.tag || "")}', '${esc(r && r.note || "")}')">编辑标记</button>` : ""}
        </div>
      </div>

      ${(rk.solo || rk.flex) ? `
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;">
          ${rk.solo ? `<span class="rank-badge" style="color:${rk.solo.color};border-color:${rk.solo.color}55;">单双排 · ${esc(rk.solo.label)}</span>` : ""}
          ${rk.flex ? `<span class="rank-badge" style="color:${rk.flex.color};border-color:${rk.flex.color}55;">灵活 · ${esc(rk.flex.label)}</span>` : ""}
        </div>
      ` : ""}

      <div style="font-size:12px;color:var(--dim);margin-top:8px;">
        标记：${esc(matchTagText)} · 备注：${esc(matchNoteText)}${seenCount ? ` · 历史相遇 ${seenCount} 次` : ""}
      </div>
    </div>

    <div class="drawer-kpi-grid">
      <div class="drawer-kpi-box">
        <div style="font-size:11px;color:var(--dim);">近 ${sum.games || 0} 局胜率</div>
        <div class="mono" style="font-size:16px;font-weight:800;color:${(sum.winRate || 0) >= 50 ? "var(--ok)" : "var(--bad)"};">${sum.games ? `${sum.winRate ?? 0}%` : "—"}</div>
      </div>
      <div class="drawer-kpi-box">
        <div style="font-size:11px;color:var(--dim);">场均 KDA</div>
        <div class="mono" style="font-size:16px;font-weight:800;">${sum.games ? (sum.avgKda ?? 0) : "—"}</div>
      </div>
      <div class="drawer-kpi-box">
        <div style="font-size:11px;color:var(--dim);">近 10 局战绩</div>
        <div class="mono" style="font-size:16px;font-weight:800;">${sum.games ? `${sum.wins ?? 0}胜 ${sum.losses ?? 0}负` : "—"}</div>
      </div>
      <div class="drawer-kpi-box">
        <div style="font-size:11px;color:var(--dim);">场均伤害 / 参团</div>
        <div class="mono" style="font-size:13px;font-weight:700;color:#ff9b4a;">${sum.games ? `${Number(sum.avgDamage || 0).toLocaleString()} · <span style="color:var(--ok);">${sum.avgKp ?? 0}%</span>` : "—"}</div>
      </div>
    </div>

    ${(prof && prof.topChamps && prof.topChamps.length) ? `
      <div style="margin-bottom:12px;">
        <div style="font-size:12px;font-weight:700;color:var(--gold);margin-bottom:6px;">常用英雄（点击切至英雄攻略）</div>
        <div class="chip-row">
          ${prof.topChamps.slice(0, 6).map((c) => `
            <div class="item-pill" style="cursor:pointer;padding:4px 8px;" onclick="state.matchDrawer.cid=${Number(c.id)};switchMatchDrawerMode('hero')">
              ${c.iconUrl ? `<img style="width:24px;height:24px;" src="${c.iconUrl}" />` : ""}
              <span style="font-size:12px;">${esc(c.name)}</span>
              <span class="mono" style="font-size:11.5px;color:${c.winRate >= 50 ? "var(--ok)" : "var(--dim)"};">${c.winRate}%</span>
            </div>
          `).join("")}
        </div>
      </div>
    ` : ""}

    ${allMatches.length ? `
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
          <span style="font-size:12.5px;font-weight:700;color:var(--gold);">近期战绩（最近 ${Math.min(15, filteredMatches.length)} 局）</span>
          <div class="filter-bar" style="margin-top:0;">
            ${qTabs.map(([k, lbl]) => `
              <button class="filter-pill ${qf === k ? "active" : ""}" style="padding:3px 9px;font-size:11.5px;" onclick="state.matchDrawer.queueFilter='${k}';renderMatchPlayerDrawerShell()">${lbl}</button>
            `).join("")}
          </div>
        </div>
        ${filteredMatches.slice(0, 15).map((m) => {
          const mins = Math.floor((m.durationSeconds || 0) / 60);
          const secs = (m.durationSeconds || 0) % 60;
          const tm = fmtMatchTime(m.gameCreation);
          return `
            <div class="drawer-match-row ${m.win ? "win" : "loss"}">
              <div style="min-width:0;">
                <div style="font-weight:800;font-size:12.5px;color:${m.win ? "var(--ok)" : "var(--bad)"};">${m.win ? "胜利" : "失败"}${m.hardCarryLoss ? ` <span style="font-size:10.5px;color:var(--warn);">尽力</span>` : ""}</div>
                <div style="font-size:11px;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(m.queueName)}</div>
                <div class="mono" style="font-size:10.5px;color:var(--mute);" title="${esc(tm.full)}">${mins}分${secs}秒${tm.short ? ` · ${esc(tm.short)}` : ""}</div>
              </div>
              <div style="display:flex;align-items:center;gap:7px;min-width:0;">
                ${m.iconUrl ? `<img class="avatar-34" style="width:32px;height:32px;" src="${m.iconUrl}" />` : ""}
                <div style="min-width:0;">
                  <div style="font-size:12px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(m.championName)}</div>
                  <div class="mono" style="font-size:11.5px;font-weight:700;">${m.kills}/<span style="color:var(--bad);">${m.deaths}</span>/${m.assists} <span style="color:var(--dim);font-weight:400;">(${m.kda})</span></div>
                </div>
              </div>
              <div style="display:flex;flex-direction:column;gap:4px;min-width:0;">
                <div class="drawer-items-mini">
                  ${[0, 1, 2, 3, 4, 5].map((idx) => {
                    const it = (m.items || [])[idx];
                    return it && it.iconUrl ? `<img src="${it.iconUrl}" title="${esc(it.name || "")}" />` : `<div class="item-slot-empty"></div>`;
                  }).join("")}
                </div>
                <div style="font-size:11px;color:var(--dim);">伤 ${m.damageShare ?? 0}% · 团 ${m.killParticipation ?? 0}%</div>
              </div>
              <button class="btn" style="height:26px;padding:0 8px;font-size:11.5px;" onclick="closeDrawer();deepReviewFromHistory('${esc(m.gameId)}', '${esc(puuid)}')">复盘</button>
            </div>
          `;
        }).join("")}
      </div>
    ` : `
      <div class="card" style="text-align:center;padding:28px 16px;">
        <div style="font-size:14px;font-weight:700;color:var(--gold-bright);margin-bottom:6px;">
          ${syncing ? "正在向客户端拉取近期战绩…" : "暂无该玩家的本地战绩缓存"}
        </div>
        <div style="font-size:12px;color:var(--dim);margin-bottom:14px;">
          ${syncing ? "请稍候，拉取完成后将自动刷新列表。" : "连接英雄联盟客户端后，点击下方按钮即可拉取该玩家近 20 局战绩与常用英雄。"}
        </div>
        ${(!syncing && puuid) ? `<button class="btn btn-accent" style="height:32px;padding:0 14px;font-size:12.5px;" onclick="syncDrawerPlayerHistory('${esc(puuid)}')">同步最新战绩</button>` : ""}
      </div>
    `}
  `;
}

function renderMatchPlayerDrawerShell(heroDetailData = null) {
  const body = document.getElementById("drawer-body");
  if (!body) return;
  const md = state.matchDrawer;
  const r = _getMatchPlayer(md.sideKey, md.idx);
  const puuid = md.puuid || (r && r.puuid) || "";
  const prof = puuid ? state.historyProfiles[puuid] : null;
  const label = (prof && prof.summoner && prof.summoner.name) || (r && r.name) || "召唤师";

  const bodyHtml = md.mode === "history"
    ? renderDrawerPlayerHistoryBody(r, prof, md.syncing)
    : (heroDetailData
      ? renderHeroDetailHtml(heroDetailData, true)
      : `<div style="padding:36px;text-align:center;color:var(--dim);">正在加载英雄攻略与海克斯推荐…</div>`);

  body.innerHTML = `
    <div class="drawer-header-bar">
      <div class="seg-pills">
        <button class="seg-pill ${md.mode === "history" ? "active" : ""}" onclick="switchMatchDrawerMode('history')">玩家战绩</button>
        <button class="seg-pill ${md.mode === "hero" ? "active" : ""}" onclick="switchMatchDrawerMode('hero')">英雄攻略</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        ${(md.mode === "history" && puuid) ? `<button class="btn" style="height:30px;padding:0 10px;font-size:12px;" onclick="syncDrawerPlayerHistory('${esc(puuid)}')" ${md.syncing ? "disabled" : ""}>${md.syncing ? "同步中…" : "同步战绩"}</button>` : ""}
        ${puuid ? `<button class="btn btn-accent" style="height:30px;padding:0 10px;font-size:12px;" onclick="jumpToPlayerHistory('${esc(puuid)}', '${esc(label)}')">完整战绩页 ↗</button>` : ""}
        <button class="btn" style="height:30px;padding:0 10px;font-size:12px;" onclick="closeDrawer()">关闭</button>
      </div>
    </div>
    ${bodyHtml}
  `;
}

async function _loadDrawerHistory(puuid, seq) {
  if (!puuid || !api()) return;
  try {
    const cached = await api().history_get_profile(puuid, false);
    if (seq !== state.matchDrawer.seq || !document.getElementById("drawer-bg").classList.contains("open")) return;
    if (cached && cached.ok && cached.profile) {
      state.historyStats = cached.stats || state.historyStats;
      state.historyProfiles[puuid] = cached.profile;
      const cs = cached.profile.summoner || {};
      const r = _getMatchPlayer(state.matchDrawer.sideKey, state.matchDrawer.idx);
      if (r && cs.name) { r.name = cs.name; if (cs.tagLine) r.tagLine = cs.tagLine; }
      if (state.matchDrawer.mode === "history") renderMatchPlayerDrawerShell();
      if ((cached.profile.matches || []).length >= 20) return;
    }
    if (!state.lcu.connected && cached && cached.profile && (cached.profile.matches || []).length > 0) return;

    state.matchDrawer.syncing = true;
    if (state.matchDrawer.mode === "history") renderMatchPlayerDrawerShell();
    const live = await api().history_get_profile(puuid, true);
    if (seq !== state.matchDrawer.seq) return;
    state.matchDrawer.syncing = false;
    if (live && live.ok && live.profile) {
      state.historyStats = live.stats || state.historyStats;
      state.historyProfiles[puuid] = live.profile;
      const ls = live.profile.summoner || {};
      const r = _getMatchPlayer(state.matchDrawer.sideKey, state.matchDrawer.idx);
      if (r && ls.name) { r.name = ls.name; if (ls.tagLine) r.tagLine = ls.tagLine; }
    }
    if (document.getElementById("drawer-bg").classList.contains("open") && state.matchDrawer.mode === "history") {
      renderMatchPlayerDrawerShell();
    }
  } catch (_) {
    if (seq === state.matchDrawer.seq) {
      state.matchDrawer.syncing = false;
      if (document.getElementById("drawer-bg").classList.contains("open") && state.matchDrawer.mode === "history") {
        renderMatchPlayerDrawerShell();
      }
    }
  }
}

async function _loadDrawerHero(cid, puuid, seq) {
  if (!cid || !api()) return;
  try {
    const d = await api().get_hero_detail(cid, puuid || null);
    if (seq !== state.matchDrawer.seq || !document.getElementById("drawer-bg").classList.contains("open")) return;
    if (d && d.ok && state.matchDrawer.mode === "hero") {
      renderMatchPlayerDrawerShell(d);
    }
  } catch (_) {}
}

async function openMatchPlayerDrawer(sideKey, idx, modeOverride) {
  const r = _getMatchPlayer(sideKey, idx);
  if (!r) return;
  const mode = modeOverride || (r.isMe ? "hero" : "history");
  const seq = ++state.matchDrawer.seq;
  state.matchDrawer = {
    seq,
    sideKey,
    idx: Number(idx),
    mode,
    puuid: r.puuid || "",
    cid: Number(r.championId || 0),
    queueFilter: "all",
    syncing: false,
  };
  document.getElementById("drawer-bg").classList.add("open");
  renderMatchPlayerDrawerShell();
  if (mode === "history") {
    await _loadDrawerHistory(r.puuid, seq);
  } else {
    await _loadDrawerHero(r.championId, r.puuid, seq);
  }
}

async function switchMatchDrawerMode(mode) {
  const md = state.matchDrawer;
  if (!md || md.mode === mode) return;
  const seq = ++md.seq;
  md.mode = mode;
  md.syncing = false;
  renderMatchPlayerDrawerShell();
  if (mode === "history") {
    await _loadDrawerHistory(md.puuid, seq);
  } else {
    await _loadDrawerHero(md.cid, md.puuid, seq);
  }
}

async function syncDrawerPlayerHistory(puuid) {
  if (!puuid || !api()) return;
  const md = state.matchDrawer;
  const seq = md.seq;
  md.syncing = true;
  renderMatchPlayerDrawerShell();
  try {
    const r = await api().history_sync(puuid, 20);
    if (seq !== state.matchDrawer.seq) return;
    md.syncing = false;
    if (r && r.ok && r.profile) {
      state.historyStats = r.stats || state.historyStats;
      state.historyProfiles[puuid] = r.profile;
      const s = r.profile.summoner || {};
      const pl = _getMatchPlayer(md.sideKey, md.idx);
      if (pl && s.name) { pl.name = s.name; if (s.tagLine) pl.tagLine = s.tagLine; }
      showToast(`已同步 ${s.name || "该玩家"} 近 ${r.added != null ? r.added : 20} 局战绩`);
    } else {
      showToast((r && r.error) || "同步失败（请确认客户端已连接）");
    }
  } catch (_) {
    md.syncing = false;
    showToast("同步失败");
  }
  if (document.getElementById("drawer-bg").classList.contains("open") && md.mode === "history") {
    renderMatchPlayerDrawerShell();
  }
}

async function refreshRankedInDrawer(puuid) {
  if (!puuid || !api()) return;
  setStatus("正在查询排位段位…", "warn");
  const r = await api().history_refresh_ranked(puuid);
  if (r && r.ok && r.profile) {
    state.historyProfiles[puuid] = r.profile;
    showToast("排位段位已更新");
    setStatus("排位段位已更新", "ok");
    if (document.getElementById("drawer-bg").classList.contains("open") && state.matchDrawer.mode === "history") {
      renderMatchPlayerDrawerShell();
    }
  } else {
    showToast((r && r.error) || "查询段位失败");
    setStatus("段位查询未完成", "dim");
  }
}

async function openHeroMatchDrawer(cid, mode = "arena", asEnemy = false) {
  if (!api()) return;
  const body = document.getElementById("drawer-body");
  body.innerHTML = `<div style="padding:40px;text-align:center;color:var(--dim);">正在读取该英雄的对局记录…</div>`;
  document.getElementById("drawer-bg").classList.add("open");

  const d = await api().get_hero_mode_matches(cid, mode, !!asEnemy);
  if (!d || !d.ok) {
    body.innerHTML = `<div style="padding:30px;text-align:center;color:var(--bad);">${esc((d && d.error) || "读取失败")}</div>`;
    return;
  }
  const h = d.hero || {};
  const s = d.summary || {};
  const ms = d.matches || [];
  const modeLbl = mode === "arena" ? "斗魂竞技场" : mode === "hex_aram" ? "海克斯大乱斗" : mode === "aram" ? "极地大乱斗" : "全部模式";
  const subLbl = d.asEnemy ? "对位该敌方英雄记录" : "我的使用记录";

  body.innerHTML = `
    <div class="drawer-header-bar">
      <div style="display:flex;align-items:center;gap:10px;min-width:0;">
        ${h.iconUrl ? `<img class="avatar-34" style="width:40px;height:40px;" src="${esc(h.iconUrl)}" />` : ""}
        <div>
          <div style="font-size:17px;font-weight:800;color:var(--gold-bright);">${esc(h.name)}${h.title ? ` <span style="font-size:13px;color:var(--gold);font-weight:600;">· ${esc(h.title)}</span>` : ""}</div>
          <div style="font-size:12px;color:var(--dim);">${esc(modeLbl)} · ${esc(subLbl)}</div>
        </div>
      </div>
      <div style="display:flex;gap:8px;">
        <button class="btn" style="height:30px;font-size:12px;" onclick="openHeroDetail(${h.id})">英雄资料 →</button>
        <button class="btn" style="height:30px;font-size:12px;" onclick="closeDrawer()">关闭</button>
      </div>
    </div>

    <div class="drawer-kpi-grid">
      <div class="drawer-kpi-box">
        <div style="font-size:11.5px;color:var(--dim);">对局数</div>
        <div class="mono" style="font-size:17px;font-weight:700;">${s.games || 0} 场</div>
      </div>
      <div class="drawer-kpi-box">
        <div style="font-size:11.5px;color:var(--dim);">${mode === "arena" && !d.asEnemy ? "第一名 / 胜率" : "胜率"}</div>
        <div class="mono" style="font-size:17px;font-weight:700;color:${(s.winRate || 0) >= 50 ? "var(--ok)" : "var(--bad)"};">${mode === "arena" && !d.asEnemy ? `${s.firstPlaces || 0}吃鸡 · ${s.winRate || 0}%` : `${s.winRate || 0}%`}</div>
      </div>
      <div class="drawer-kpi-box">
        <div style="font-size:11.5px;color:var(--dim);">场均 KDA</div>
        <div class="mono" style="font-size:17px;font-weight:700;color:var(--gold-bright);">${s.avgKda ?? 0}</div>
      </div>
      <div class="drawer-kpi-box">
        <div style="font-size:11.5px;color:var(--dim);">场均伤害</div>
        <div class="mono" style="font-size:17px;font-weight:700;color:#ff9b4a;">${Number(s.avgDamage || 0).toLocaleString()}</div>
      </div>
    </div>

    ${ms.length ? ms.map((m) => {
      const isArena = (Number(m.queueId) === 1700 || Number(m.queueId) === 1750) && m.subteamPlacement;
      const outTxt = isArena ? `第 ${m.subteamPlacement} 名` : (m.win ? "胜利" : "失败");
      const outCol = isArena ? (m.subteamPlacement === 1 ? "var(--gold-bright)" : m.subteamPlacement <= 2 ? "var(--ok)" : "var(--bad)") : (m.win ? "var(--ok)" : "var(--bad)");
      const tm = fmtMatchTime(m.gameCreation);
      const mins = Math.floor((m.durationSeconds || 0) / 60);
      const secs = (m.durationSeconds || 0) % 60;
      const augs = (m.augments || []).filter((a) => a && (a.iconUrl || a.name));
      return `
        <div class="drawer-match-row ${m.win ? "win" : "loss"}">
          <div>
            <div style="font-weight:800;font-size:13.5px;color:${outCol};">${outTxt}</div>
            <div class="mono" style="font-size:11px;color:var(--mute);" title="${esc(tm.full)}">${tm.short || ""} · ${mins}m${secs}s</div>
          </div>
          <div style="display:flex;align-items:center;gap:6px;min-width:0;">
            ${d.asEnemy && m.myChampIconUrl ? `<img class="avatar-34" style="width:28px;height:28px;" src="${esc(m.myChampIconUrl)}" title="我方使用：${esc(m.myChampName)}" />` : ""}
            <div style="min-width:0;">
              <div class="mono" style="font-size:13px;font-weight:700;">${m.kills}/${m.deaths}/${m.assists}</div>
              <div class="mono" style="font-size:11px;color:var(--dim);">KDA ${m.kda} · ${(m.damage || 0).toLocaleString()} 伤</div>
            </div>
          </div>
          <div style="min-width:0;">
            <div class="drawer-items-mini">
              ${[0, 1, 2, 3, 4, 5].map((i) => {
                const it = (m.items || [])[i];
                return it && it.iconUrl ? `<img loading="lazy" decoding="async" src="${esc(it.iconUrl)}" />` : `<div class="item-slot-empty"></div>`;
              }).join("")}
            </div>
            ${augs.length ? `<div class="match-aug-row">${augs.map((a) => a.iconUrl ? `<img class="match-aug-ic" loading="lazy" decoding="async" src="${esc(a.iconUrl)}" title="${esc(a.name)}" />` : "").join("")}</div>` : ""}
          </div>
          <button class="btn btn-accent" style="height:28px;padding:0 10px;font-size:12px;" data-game="${esc(m.gameId)}" onclick="deepReviewFromHistory(this.dataset.game, '${esc(d.puuid || "")}')">复盘</button>
        </div>
      `;
    }).join("") : `
      <div style="text-align:center;padding:34px 16px;color:var(--dim);background:var(--surface-2);border-radius:10px;">
        本模式本地暂无该英雄的对局记录<br/>
        <span style="font-size:12px;color:var(--mute);">可在战绩查询或本页点击同步按钮，通过 SGP 网关拉取更多历史对局</span>
      </div>
    `}
  `;
}

async function openHeroDetail(cid, puuid) {
  const d = await api().get_hero_detail(cid, puuid || null);
  if (!d || !d.ok) return;
  const body = document.getElementById("drawer-body");
  const pName = (d.player && d.player.name) ? d.player.name : "";
  body.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
      <span style="font-size:16px;font-weight:700;color:var(--gold);">战术详情</span>
      <div style="display:flex;gap:6px;">
        ${puuid ? `<button class="btn btn-accent" style="height:30px;padding:0 10px;font-size:12px;" onclick="jumpToPlayerHistory('${esc(puuid)}', '${esc(pName)}')">查战绩 ↗</button>` : ""}
        <button class="btn" style="height:30px;padding:0 10px;font-size:12px;" onclick="closeDrawer()">关闭</button>
      </div>
    </div>
    ${renderHeroDetailHtml(d, true)}
  `;
  document.getElementById("drawer-bg").classList.add("open");
}
function closeDrawer() { document.getElementById("drawer-bg").classList.remove("open"); }

async function editPlayerTag(puuid, name, curTag, curNote) {
  const tag = prompt("输入标记（大腿 / 熟人 / 坑 / 演员 / 挂机，留空清除）：", curTag || "");
  if (tag === null) return;
  const note = tag ? (prompt("输入备注：", curNote || "") ?? "") : "";
  const r = tag.trim() ? await api().save_tag(puuid, name, tag.trim(), note) : await api().clear_tag(puuid);
  if (r && r.ok) {
    if (r.match) state.match = r.match;
    showToast("玩家标记已更新");
    closeDrawer();
    renderTab();
  }
}

/* ------------------------------------------------ 8. 手册页（全量目录 + 全部/分类筛选器） */
async function ensureManualCatalog() {
  if (!state.manualCatalog && api()) {
    const r = await api().get_manual_catalog();
    if (r && r.ok) state.manualCatalog = r;
  }
  return state.manualCatalog;
}

function setManualTab(t) { state.manualTab = t; renderTab(); }
function setManualFilter(key, val) { state[key] = val; renderTab(); }

let _manualInputTimer = null;
function onManualInput(val) {
  state.manualQuery = val;
  clearTimeout(_manualInputTimer);
  _manualInputTimer = setTimeout(() => {
    const resEl = document.getElementById("manual-result");
    if (resEl) resEl.innerHTML = renderManualCatalogBody();
  }, 120);
}

async function openAugmentDetail(name) {
  if (!api()) return;
  const r = await api().manual_search(name);
  if (!r || !r.ok || r.mode !== "augment") return;
  const a = r.augment;
  const body = document.getElementById("drawer-body");
  body.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <span style="font-size:16px;font-weight:700;color:var(--gold);">海克斯详情</span>
      <button class="btn" onclick="closeDrawer()">关闭</button>
    </div>
    <div style="display:flex;align-items:center;gap:14px;margin-bottom:16px;">
      ${a.iconUrl ? `<img class="avatar-34" style="width:52px;height:52px;border-color:${a.rarityColor};" src="${a.iconUrl}" />` : ""}
      <div>
        <div style="font-size:20px;font-weight:800;color:var(--gold-bright);">${esc(a.name)}</div>
        <div style="color:${a.rarityColor};font-weight:600;">品级：${esc(a.rarity)} ${a.tier != null ? `· Tier ${a.tier}` : ""}</div>
      </div>
    </div>
    <div class="card-title">各阶段胜率增益</div>
    ${a.stages && a.stages.length ? `<div class="chip-row">${a.stages.map((s) => `<div class="item-pill"><span>阶段 ${s.stage}</span><span class="mono" style="color:${(s.shift || 0) > 0 ? "var(--ok)" : "var(--bad)"};">${s.shift != null ? `${s.shift >= 0 ? "+" : ""}${(s.shift * 100).toFixed(2)}%` : "—"}</span></div>`).join("")}</div>` : `<div style="color:var(--mute);">暂无分阶段统计数据</div>`}
  `;
  document.getElementById("drawer-bg").classList.add("open");
}

async function renderManual(box, seq) {
  const cat = await ensureManualCatalog();
  if (seq !== state._renderSeq) return;
  const st = (cat && cat.stats) || { patch: "?", heroes: 0, augments: 0, items: 0 };
  const lvMeta = (cat && cat.liveMeta) || {};
  const mhSum = (cat && cat.mayhemSummary) || {};
  const tab = state.manualTab;

  const roleOpts = [["all", "全部定位"], ["fighter", "战士"], ["mage", "法师"], ["assassin", "刺客"], ["marksman", "射手"], ["tank", "坦克"], ["support", "辅助"]];
  const buffOpts = [["all", "全部特调"], ["buff", "纯加强"], ["nerf", "纯削弱"], ["mixed", "有增有减"]];
  const heroSorts = [["winRate", "胜率↓"], ["pickRate", "选取↓"], ["games", "场次↓"]];
  const rarOpts = [["all", "全部品级"], ["棱彩", "棱彩"], ["黄金", "黄金"], ["白银", "白银"]];
  const tierOpts = [["all", "全部 Tier"], ["1", "T1"], ["2", "T2"], ["3", "T3"], ["4", "T4"], ["5", "T5"]];
  const priceOpts = [["all", "全部价格"], ["low", "≤1000"], ["mid", "1000~2600"], ["high", "≥2600"]];
  const itemSorts = [["desc", "价格↓"], ["asc", "价格↑"]];

  let secFilters = "";
  if (tab === "heroes") {
    secFilters = `
      <div class="filter-bar">
        ${roleOpts.map(([k, l]) => `<button class="filter-pill ${state.manualRole === k ? "active" : ""}" onclick="setManualFilter('manualRole','${k}')">${l}</button>`).join("")}
        <span style="margin-left:auto;display:flex;gap:6px;">
          ${heroSorts.map(([k, l]) => `<button class="filter-pill ${state.manualHeroSort === k ? "active" : ""}" onclick="setManualFilter('manualHeroSort','${k}')">${l}</button>`).join("")}
        </span>
      </div>
      <div class="filter-bar" style="margin-top:6px;">
        ${buffOpts.map(([k, l]) => `<button class="filter-pill ${state.manualBuffFilter === k ? "active" : ""}" onclick="setManualFilter('manualBuffFilter','${k}')">${l}</button>`).join("")}
      </div>`;
  } else if (tab === "augments") {
    secFilters = `
      <div class="filter-bar">
        ${rarOpts.map(([k, l]) => `<button class="filter-pill ${state.manualRarity === k ? "active" : ""}" onclick="setManualFilter('manualRarity','${k}')">${l}</button>`).join("")}
        <span style="width:12px;"></span>
        ${tierOpts.map(([k, l]) => `<button class="filter-pill ${state.manualTier === k ? "active" : ""}" onclick="setManualFilter('manualTier','${k}')">${l}</button>`).join("")}
      </div>`;
  } else if (tab === "items") {
    secFilters = `
      <div class="filter-bar">
        ${priceOpts.map(([k, l]) => `<button class="filter-pill ${state.manualPriceRange === k ? "active" : ""}" onclick="setManualFilter('manualPriceRange','${k}')">${l}</button>`).join("")}
        <span style="margin-left:auto;display:flex;gap:6px;">
          ${itemSorts.map(([k, l]) => `<button class="filter-pill ${state.manualItemSort === k ? "active" : ""}" onclick="setManualFilter('manualItemSort','${k}')">${l}</button>`).join("")}
        </span>
      </div>`;
  }

  box.innerHTML = `
    <div class="card no-anim" style="padding:12px 16px;margin-bottom:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
        <span style="font-size:12.5px;color:var(--dim);">Patch ${esc(lvMeta.patch || st.patch)}${st.balancePatch ? ` · 平衡补丁 v${esc(st.balancePatch)}` : ""} · ${st.heroes} 英雄 · ${st.augments} 海克斯 · ${st.items} 装备${mhSum.mayhemCached ? ` · 单英雄胜率库 ${mhSum.mayhemCached}/${mhSum.mayhemTotal || 173}` : ""}${lvMeta.reportDate ? ` · 总览 ${esc(lvMeta.reportDate)}` : ""}</span>
        <button class="btn" style="height:28px;padding:0 10px;font-size:12px;" onclick="switchTab('settings')">数据同步 →</button>
      </div>
      <div class="toolbar">
        <input id="manual-q" class="input" value="${esc(state.manualQuery)}" placeholder="实时搜索英雄名 / 海克斯 / 装备（支持拼音别名与 OCR 错字纠错）…" style="flex:1;height:34px;" oninput="onManualInput(this.value)" onkeydown="if(event.key==='Enter') doManualSearch()" />
        <button class="btn btn-accent" style="height:34px;" onclick="doManualSearch()">纠错搜索</button>
      </div>
      <div class="filter-bar">
        ${[
          ["all", `全部 (${(cat?.heroes.length || 0) + (cat?.augments.length || 0) + (cat?.items.length || 0)})`],
          ["heroes", `英雄 (${cat?.heroes.length || 0})`],
          ["augments", `海克斯 (${cat?.augments.length || 0})`],
          ["items", `装备 (${cat?.items.length || 0})`],
        ].map(([k, lbl]) => `<button class="filter-pill ${tab === k ? "active" : ""}" onclick="setManualTab('${k}')">${lbl}</button>`).join("")}
      </div>
      ${secFilters}
    </div>

    <div class="card no-anim" id="manual-result">
      ${renderManualCatalogBody()}
    </div>
  `;
}

function renderManualCatalogBody() {
  const cat = state.manualCatalog;
  if (!cat) return `<div style="color:var(--mute);">加载目录中…</div>`;
  const kw = (state.manualQuery || "").trim().toLowerCase();
  const tab = state.manualTab;

  let heroes = cat.heroes || [];
  if (kw) heroes = heroes.filter((h) => h.name.toLowerCase().includes(kw) || (h.alias || "").toLowerCase().includes(kw) || (h.title || "").toLowerCase().includes(kw));
  if (tab === "heroes" && state.manualRole !== "all") {
    heroes = heroes.filter((h) => (h.roles || []).includes(state.manualRole));
  }
  if (tab === "heroes" && state.manualBuffFilter !== "all") {
    heroes = heroes.filter((h) => (h.balanceBuffs && h.balanceBuffs.bias) === state.manualBuffFilter);
  }
  if (tab === "heroes") {
    const sk = state.manualHeroSort;
    heroes = [...heroes].sort((a, b) => (b[sk] || 0) - (a[sk] || 0));
  }

  let augments = cat.augments || [];
  if (kw) augments = augments.filter((a) => a.name.toLowerCase().includes(kw));
  if (tab === "augments") {
    if (state.manualRarity !== "all") augments = augments.filter((a) => a.rarity === state.manualRarity);
    if (state.manualTier !== "all") augments = augments.filter((a) => String(a.tier) === state.manualTier);
  }

  let items = cat.items || [];
  if (kw) items = items.filter((it) => it.name.toLowerCase().includes(kw));
  if (tab === "items") {
    if (state.manualPriceRange === "low") items = items.filter((it) => it.price > 0 && it.price <= 1000);
    else if (state.manualPriceRange === "mid") items = items.filter((it) => it.price > 1000 && it.price < 2600);
    else if (state.manualPriceRange === "high") items = items.filter((it) => it.price >= 2600);
    items = [...items].sort((a, b) => state.manualItemSort === "asc" ? a.price - b.price : b.price - a.price);
  }

  const roleCn = { fighter: "战士", mage: "法师", assassin: "刺客", marksman: "射手", tank: "坦克", support: "辅助" };
  const hexSvg = (col) => `<span style="width:26px;height:26px;border-radius:5px;border:1px solid ${col};background:rgba(11,198,227,0.08);display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="${col}" stroke-width="2"><polygon points="12 2 20 8.5 20 15.5 12 22 4 15.5 4 8.5 12 2"/></svg></span>`;

  const renderHeroTable = (list) => `
    <table class="hex-table">
      <thead><tr><th>#</th><th>梯队</th><th>英雄</th><th>胜率</th><th>选取率</th><th>场次</th><th>平衡特调</th><th>核心出装（悬停看名）</th><th>适配海克斯</th></tr></thead>
      <tbody>
        ${list.map((h, idx) => {
          const wr = (h.winRate || 0) * 100;
          const wrCol = wr >= 52 ? "var(--ok)" : wr <= 48 ? "var(--bad)" : "var(--gold-bright)";
          const buffHtml = _renderBalancePills(h.balanceBuffs, true) || `<span style="color:var(--mute);">—</span>`;
          return `
            <tr class="data-row" onclick="openHeroDetail(${h.id})">
              <td class="mono" style="color:var(--gold);font-weight:700;">#${h.rank || idx + 1}</td>
              <td><span class="tier-badge tier-${h.tier || 3}">T${h.tier || 3}</span></td>
              <td>
                <div style="display:flex;align-items:center;gap:10px;">
                  ${h.iconUrl ? `<img class="avatar-34" loading="lazy" decoding="async" src="${h.iconUrl}" />` : ""}
                  <div>
                    <div style="font-weight:700;">${esc(h.name)}</div>
                    <div style="font-size:11.5px;color:var(--dim);">${(h.roles || []).map((r) => roleCn[r] || r).join(" / ")}</div>
                  </div>
                </div>
              </td>
              <td>
                <div class="mono" style="font-weight:700;color:${wrCol};">${h.winRate != null ? wr.toFixed(1) + "%" : "—"}</div>
                <div class="wr-mini-bar"><div style="width:${Math.min(100, Math.max(0, wr))}%;background:${wrCol};"></div></div>
              </td>
              <td class="mono">${h.pickRate != null ? (h.pickRate * 100).toFixed(1) + "%" : "—"}</td>
              <td class="mono" style="color:var(--dim);">${Number(h.games || 0).toLocaleString()}</td>
              <td>${buffHtml}</td>
              <td><div class="mini-icons">${(h.topItems || []).map((it) => it.iconUrl ? `<img loading="lazy" decoding="async" title="${esc(it.name)}" src="${it.iconUrl}" />` : "").join("")}</div></td>
              <td>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  ${(h.topAugments || []).map((ag) => {
                    const wrTxt = ag.winRate != null ? ` ${(ag.winRate * 100).toFixed(0)}%` : "";
                    const dlt = ag.deltaWinRate != null ? ` (${ag.deltaWinRate >= 0 ? "+" : ""}${(ag.deltaWinRate * 100).toFixed(1)}%)` : "";
                    const tip = ag.winRate != null ? `${ag.name} · 胜率 ${(ag.winRate * 100).toFixed(1)}%${dlt}` : ag.name;
                    return `<span class="item-pill" style="padding:2px 7px;font-size:12px;border-color:${ag.rarityColor}55;" title="${esc(tip)}">${ag.iconUrl ? `<img loading="lazy" decoding="async" style="width:18px;height:18px;" src="${ag.iconUrl}" />` : ""}${esc(ag.name)}${wrTxt ? `<span class="mono" style="color:var(--ok);font-size:11px;margin-left:3px;">${wrTxt}</span>` : ""}</span>`;
                  }).join("")}
                </div>
              </td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>`;

  const renderAugTable = (list) => `
    <table class="hex-table">
      <thead><tr><th>#</th><th>品级</th><th>海克斯名称</th><th>Tier</th><th>全服胜率</th><th>Δ胜率</th><th>各阶段胜率增益（S1 ~ S4）</th></tr></thead>
      <tbody>
        ${list.map((a, idx) => `
          <tr class="data-row" onclick="openAugmentDetail('${esc(a.name)}')">
            <td class="mono" style="color:var(--gold);">#${idx + 1}</td>
            <td style="color:${a.rarityColor};font-weight:700;">${esc(a.rarity)}</td>
            <td>
              <div style="display:flex;align-items:center;gap:10px;">
                ${a.iconUrl ? `<img class="avatar-34" loading="lazy" decoding="async" style="border-color:${a.rarityColor};" src="${a.iconUrl}" />` : hexSvg(a.rarityColor)}
                <b>${esc(a.name)}</b>
              </div>
            </td>
            <td class="mono">${a.tier != null ? `T${a.tier}` : "—"}</td>
            <td class="mono" style="color:${a.winRate != null && a.winRate >= 0.51 ? "var(--ok)" : "var(--fg)"};">${a.winRate != null ? (a.winRate * 100).toFixed(1) + "%" : "—"}</td>
            <td class="mono" style="color:${a.delta != null ? (a.delta >= 0 ? "var(--ok)" : "var(--bad)") : "var(--mute)"};">${a.delta != null ? `${a.delta >= 0 ? "+" : ""}${(a.delta * 100).toFixed(2)}%` : "—"}</td>
            <td>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                ${(a.stages || []).map((s) => `<span class="pill" style="padding:2px 8px;font-size:12px;color:${(s.shift || 0) >= 0 ? "var(--ok)" : "var(--bad)"};">S${s.stage} ${s.shift != null ? `${s.shift >= 0 ? "+" : ""}${(s.shift * 100).toFixed(2)}%` : "—"}</span>`).join("") || `<span style="color:var(--mute);">暂无阶段数据</span>`}
              </div>
            </td>
          </tr>
        `).join("")}
      </tbody>
    </table>`;

  const renderItemTable = (list) => `
    <table class="hex-table">
      <thead><tr><th>#</th><th>装备</th><th>价格</th><th>定位分类</th></tr></thead>
      <tbody>
        ${list.map((it, idx) => {
          const catLbl = it.price >= 2600 ? "核心成装" : it.price > 1000 ? "过渡中件" : it.price > 0 ? "出门/散件" : "特殊装备";
          return `
            <tr>
              <td class="mono" style="color:var(--gold);">#${idx + 1}</td>
              <td><div style="display:flex;align-items:center;gap:10px;">${it.iconUrl ? `<img class="avatar-34" src="${it.iconUrl}" />` : ""}<b>${esc(it.name)}</b></div></td>
              <td class="mono" style="color:var(--gold);font-weight:700;">${it.price ? `${it.price} 金币` : "—"}</td>
              <td style="color:var(--dim);">${catLbl}</td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>`;

  if (tab === "heroes") return heroes.length ? renderHeroTable(heroes) : `<div style="color:var(--mute);padding:24px;text-align:center;">无匹配英雄</div>`;
  if (tab === "augments") return augments.length ? renderAugTable(augments) : `<div style="color:var(--mute);padding:24px;text-align:center;">无匹配海克斯</div>`;
  if (tab === "items") return items.length ? renderItemTable(items) : `<div style="color:var(--mute);padding:24px;text-align:center;">无匹配装备</div>`;

  // tab === "all"
  if (!heroes.length && !augments.length && !items.length) {
    return `<div style="color:var(--mute);padding:26px;text-align:center;">未直接匹配「${esc(state.manualQuery)}」，可点击右侧「纠错搜索」尝试 OCR 错字修正</div>`;
  }
  const cap = kw ? 25 : 12;
  return `
    ${heroes.length ? `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3 class="card-title" style="margin:0;">英雄胜率榜（${heroes.length}）</h3>${heroes.length > cap ? `<button class="filter-pill" onclick="setManualTab('heroes')">查看全部 ${heroes.length} 位 →</button>` : ""}</div>${renderHeroTable(heroes.slice(0, cap))}` : ""}
    ${augments.length ? `<div style="display:flex;justify-content:space-between;align-items:center;margin:18px 0 8px;"><h3 class="card-title" style="margin:0;">海克斯强度榜（${augments.length}）</h3>${augments.length > cap ? `<button class="filter-pill" onclick="setManualTab('augments')">查看全部 ${augments.length} 个 →</button>` : ""}</div>${renderAugTable(augments.slice(0, cap))}` : ""}
    ${items.length ? `<div style="display:flex;justify-content:space-between;align-items:center;margin:18px 0 8px;"><h3 class="card-title" style="margin:0;">装备价格榜（${items.length}）</h3>${items.length > cap ? `<button class="filter-pill" onclick="setManualTab('items')">查看全部 ${items.length} 件 →</button>` : ""}</div>${renderItemTable(items.slice(0, cap))}` : ""}
  `;
}

async function doManualSearch() {
  const inp = document.getElementById("manual-q");
  const q = (inp ? inp.value : state.manualQuery) || "";
  state.manualQuery = q;
  const r = await api().manual_search(q);
  if (!r || !r.ok) return showToast((r && r.error) || "未找到");
  if (r.mode === "hero" && r.hero?.id) return openHeroDetail(r.hero.id);
  if (r.mode === "augment" && r.augment?.name) return openAugmentDetail(r.augment.name);
  if (r.mode === "corrected" && r.to) {
    state.manualQuery = r.to;
    if (inp) inp.value = r.to;
    showToast(`已自动纠错：${r.from} → ${r.to}`);
  }
  const resEl = document.getElementById("manual-result");
  if (resEl) resEl.innerHTML = renderManualCatalogBody();
}

async function doSyncAugments() {
  setStatus("正在同步 GTimg 海克斯…", "warn");
  const r = await api().sync_augments();
  if (r && r.ok) { showToast("海克斯同步完成"); setStatus("同步完成", "ok"); }
  else showToast((r && r.error) || "同步失败");
}

/* ------------------------------------------------ 局内海克斯识别 */
async function refreshAugStatus() {
  const r = await api().get_augment_status();
  if (r && r.ok) state.augStatus = r;
  return r;
}

async function toggleAugOcr() {
  const cur = !!(state.augStatus && state.augStatus.enabled);
  const r = await api().set_augment_ocr(!cur, state.augStatus ? !!state.augStatus.overlay : false);
  if (r && r.ok) {
    showToast(cur ? "已关闭局内识别" : "已开启局内识别（游戏请用无边框）");
    await refreshAugStatus();
    renderTab();
  } else {
    showToast((r && r.error) || "操作失败");
  }
}

async function toggleAugOverlay() {
  const cur = !!(state.augStatus && state.augStatus.overlay);
  const enabled = !!(state.augStatus && state.augStatus.enabled);
  const r = await api().set_augment_ocr(enabled, !cur);
  if (r && r.ok) {
    showToast(cur ? "已关闭卡下叠加" : "已开启卡下叠加");
    await refreshAugStatus();
    renderTab();
  } else {
    showToast((r && r.error) || "操作失败");
  }
}

async function toggleTabHud() {
  const cur = !!(state.augStatus && state.augStatus.tabHud);
  const r = await api().set_tab_hud(!cur);
  if (r && r.ok) {
    showToast(cur ? "已关闭按住 Tab 胜率与连携出装" : "已开启按住 Tab 胜率与连携出装（游戏前台生效）");
    await refreshAugStatus();
    renderTab();
  } else {
    showToast((r && r.error) || "操作失败");
  }
}

async function previewTabHud() {
  const r = await api().preview_tab_hud(4);
  if (r && r.ok) {
    showToast("已弹出 4 秒 Hextech Tab 扩展条预览");
  } else {
    showToast((r && r.error) || "预览失败");
  }
}

async function clearPickedAugments() {
  const r = await api().set_picked_augments([]);
  if (r && r.ok) {
    await refreshAugStatus();
    renderTab();
    showToast("已清空本局已选海克斯记录");
  }
}

async function doSyncSynergyData() {
  if (state.synergySyncing) return;
  state.synergySyncing = true;
  renderTab();
  setStatus("正在拉取并构建海克斯协同与装备联动库…", "warn");
  showToast("开始更新海克斯协同与装备联动库");
  try {
    const r = await api().sync_synergy_data();
    if (r && r.ok) {
      state.synergySummary = r;
      showToast(`协同库已更新：Patch ${r.patch || "?"} · ${r.heroCount || 0} 英雄`);
      setStatus(`协同库更新完成（v${r.seq || "?"}）`, "ok");
    } else {
      showToast((r && r.error) || "更新失败");
      setStatus("协同库更新失败", "bad");
    }
  } finally {
    state.synergySyncing = false;
    renderTab();
  }
}

async function doSyncMayhemStats() {
  setStatus("正在拉取 AramHex / HexMayhem 173 英雄海克斯胜率…", "warn");
  showToast("开始更新 173 英雄海克斯胜率库");
  const r = await api().sync_mayhem_stats(true);
  if (r && r.ok) {
    const x = r.result || {};
    showToast(`海克斯胜率库已更新：${x.ok || 0}/${x.total || 0} 英雄`);
    setStatus(`胜率库更新完成（${x.ok || 0}/${x.total || 0}）`, "ok");
    state.codex = [];
    state.manualCatalog = null;
    renderTab();
  } else {
    showToast((r && r.error) || "拉取失败");
    setStatus("胜率库更新失败", "bad");
  }
}

/* ------------------------------------------------ 弹窗：最近遇到 */
async function openEncountersModal() {
  const r = await api().get_encounters("");
  if (!r || !r.ok) return;
  const body = document.getElementById("drawer-body");
  body.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <span style="font-size:18px;font-weight:700;color:var(--gold-bright);">最近遇到（${r.rows.length} 人）</span>
      <button class="btn" onclick="closeDrawer()">关闭</button>
    </div>
    <table class="hex-table">
      <thead><tr><th>玩家</th><th>标记</th><th>遇到</th><th>常用英雄</th><th>备注</th></tr></thead>
      <tbody>
        ${r.rows.slice(0, 60).map((x) => `
          <tr>
            <td>${esc(x.name)}</td>
            <td>${x.tag ? `<span class="pill gold">${esc(x.tag)}</span>` : "—"}</td>
            <td class="mono">${x.times} 次</td>
            <td><div class="chip-row">${x.champions.map((c) => `${c.iconUrl ? `<img class="avatar-34" style="width:24px;height:24px;" title="${esc(c.name)}×${c.games}" src="${c.iconUrl}" />` : ""}`).join("")}</div></td>
            <td style="color:var(--dim);">${esc(x.note)}</td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;
  document.getElementById("drawer-bg").classList.add("open");
}

/* ------------------------------------------------ 5. 设置与数据中心 */
async function renderSettings(box, seq) {
  if (!state.codex.length && api()) {
    api().get_codex_list("").then((cr) => {
      if (cr && cr.ok) {
        state.codex = cr.champions;
        const sel = document.getElementById("lcu-bg-hero");
        if (sel && !sel.options.length) {
          sel.innerHTML = state.codex.map((c) => `<option value="${c.id}" ${Number(c.id) === Number(state.lcuSkinHeroId) ? "selected" : ""}>${esc(c.name)}</option>`).join("");
        }
      }
    }).catch(() => {});
  }
  if (!state.manualCatalog && api()) {
    ensureManualCatalog().then((cat) => {
      if (!cat) return;
      const el = document.getElementById("settings-cat-meta");
      const st2 = cat.stats || {};
      const lv2 = cat.liveMeta || {};
      if (el) el.textContent = `Patch ${lv2.patch || st2.patch || "?"} · ${st2.heroes || 0} 英雄 / ${st2.augments || 0} 海克斯 / ${st2.items || 0} 装备`;
    }).catch(() => {});
  }
  if (!state.synergySummary && api() && api().get_synergy_summary) {
    api().get_synergy_summary().then((sr) => {
      if (sr && sr.ok) {
        state.synergySummary = sr;
        const el = document.getElementById("settings-synergy-meta");
        if (el) {
          el.textContent = sr.exists
            ? `Patch ${sr.patch || "?"} (v${sr.seq || "?"}) · ${sr.heroCount || 0} 英雄 / ${sr.augmentItemLinks || 0} 联动装`
            : "尚未生成本地协同库（用于 Tab 连携出装与商店分组）";
        }
      }
    }).catch(() => {});
  }
  const synSum = state.synergySummary || {};
  const cat = state.manualCatalog || {};
  const st = cat.stats || { patch: "?", heroes: 0, augments: 0, items: 0 };
  const lvMeta = cat.liveMeta || {};
  const mhSum = cat.mayhemSummary || {};
  const regOpts = state.regionOptions || [];

  box.innerHTML = `
    <div class="page-head">
      <div style="display:flex;align-items:baseline;">
        <h2 class="page-title">设置与数据中心</h2>
        <span class="page-sub">悬浮窗 · 公开数据源同步 · LCU 外观</span>
      </div>
    </div>

    <div class="settings-grid">
      <!-- 1. 界面与悬浮窗 -->
      <div class="card">
        <h3 class="card-title">界面与悬浮窗</h3>
        <div class="ctrl-row"><span>粒子特效</span><div id="sw-fx" class="switch ${state.fxEnabled ? "on" : ""}" onclick="toggleFx()"></div></div>
        <div class="ctrl-row"><span>悬浮窗随启动/选人自动弹出</span><div id="sw-ov-auto" class="switch ${state.ovAutoStart ? "on" : ""}" onclick="toggleOvAuto()"></div></div>
        <div class="ctrl-row"><span>进入游戏对局后自动隐藏</span><div id="sw-ov-hide" class="switch ${state.ovHideInGame ? "on" : ""}" onclick="toggleOvHide()"></div></div>
        <div class="ctrl-row"><span>悬浮窗鼠标穿透 (Alt+F9)</span><div id="sw-ov-ct" class="switch ${state.ovClickThrough ? "on" : ""}" onclick="toggleOverlayCtFromMain()"></div></div>
        <div class="ctrl-row"><span>进局自动切到「对局」页</span><div id="sw-auto-jump" class="switch ${state.autoJumpMatch ? "on" : ""}" onclick="toggleAutoJump()"></div></div>
        <div class="ctrl-row"><span>连败降血压 / 胜利庆贺 HUD（客户端穿透）</span><div id="sw-mood-hud" class="switch ${state.moodHudEnabled ? "on" : ""}" onclick="toggleMoodHud()"></div></div>
        <div class="ctrl-row"><span>每赢一局即弹出鼓励横幅（连胜自动升级金光特效）</span><div id="sw-mood-every-win" class="switch ${state.moodHudEveryWin ? "on" : ""}" onclick="toggleMoodEveryWin()"></div></div>
        <div class="ctrl-row"><span>选人阶段原生绘制总开关（备战席 / 队友画像 / 双招胜率）</span><div id="sw-cs-ov" class="switch ${state.csOverlayEnabled ? "on" : ""}" onclick="toggleCsOverlay('main')"></div></div>
        <div class="ctrl-row" style="padding-left:14px;"><span>顶部备战席英雄胜率</span><div id="sw-cs-bench" class="switch ${state.csOverlayBench ? "on" : ""}" onclick="toggleCsOverlay('bench')"></div></div>
        <div class="ctrl-row" style="padding-left:14px;"><span>左侧队友胜率与坑货画像</span><div id="sw-cs-team" class="switch ${state.csOverlayTeam ? "on" : ""}" onclick="toggleCsOverlay('team')"></div></div>
        <div class="ctrl-row" style="padding-left:14px;"><span>底部召唤师技能推荐与胜率</span><div id="sw-cs-spells" class="switch ${state.csOverlaySpells ? "on" : ""}" onclick="toggleCsOverlay('spells')"></div></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;">
          <button class="btn btn-gold" style="height:28px;padding:0 10px;font-size:12px;" onclick="previewCsOverlay('aram')">预览大乱斗</button>
          <button class="btn btn-accent" style="height:28px;padding:0 10px;font-size:12px;" onclick="previewCsOverlay('sr')">预览峡谷</button>
          <button class="btn" style="height:28px;padding:0 10px;font-size:12px;" onclick="syncSpellStatsNow()">同步双招胜率</button>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:8px;">
          <select class="select" style="height:28px;font-size:12px;" onchange="changeMoodHudPos(this.value)">
            <option value="client_center" ${state.moodHudPos === "client_center" ? "selected" : ""}>HUD 位置：LOL 客户端正中偏上（推荐）</option>
            <option value="client_top" ${state.moodHudPos === "client_top" ? "selected" : ""}>HUD 位置：LOL 客户端顶部居中</option>
            <option value="top_center" ${state.moodHudPos === "top_center" ? "selected" : ""}>HUD 位置：屏幕顶部居中</option>
            <option value="top_right" ${state.moodHudPos === "top_right" ? "selected" : ""}>HUD 位置：屏幕右上角</option>
            <option value="bottom_right" ${state.moodHudPos === "bottom_right" ? "selected" : ""}>HUD 位置：屏幕右下角</option>
          </select>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn btn-accent" style="height:28px;padding:0 10px;font-size:12px;" onclick="previewMoodHud('win')">预览胜利</button>
            <button class="btn btn-gold" style="height:28px;padding:0 10px;font-size:12px;" onclick="previewMoodHud('hot')">预览连胜</button>
            <button class="btn" style="height:28px;padding:0 10px;font-size:12px;" onclick="previewMoodHud('tilt')">预览降血压</button>
          </div>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:10px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.06);">
          <div style="display:flex;align-items:center;gap:8px;">
            <span style="font-size:12.5px;color:var(--dim);">默认大区</span>
            <select class="select" style="height:30px;font-size:12.5px;" onchange="changeRegion(this.value)">
              ${regOpts.length ? regOpts.map((o) => `<option value="${esc(o.code)}" ${o.code === state.region ? "selected" : ""}>${esc(o.label)}</option>`).join("") : `<option value="${esc(state.region)}">${esc(state.regionLabel)}</option>`}
            </select>
          </div>
          <button class="btn" style="height:30px;padding:0 12px;font-size:12.5px;" onclick="resetOverlayPos()">悬浮窗归位</button>
        </div>
      </div>

      <!-- 2. 数据同步中心 -->
      <div class="card">
        <h3 class="card-title">公开数据同步中心</h3>
        <div class="sync-row">
          <div>
            <div style="font-weight:700;font-size:13px;">一键同步全部公开数据</div>
            <div id="settings-cat-meta" style="font-size:11.5px;color:var(--dim);">Patch ${esc(lvMeta.patch || st.patch)} · ${st.heroes} 英雄 / ${st.augments} 海克斯 / ${st.items} 装备</div>
          </div>
          <button class="btn" style="height:30px;padding:0 12px;font-size:12px;" onclick="syncAll()">全量同步</button>
        </div>
        <div class="sync-row">
          <div>
            <div style="font-weight:700;font-size:13px;">客户端近 100 局战绩</div>
            <div style="font-size:11.5px;color:var(--dim);">拉取当前登录账号战绩至本地离线库（用于复盘与状态分析）</div>
          </div>
          <button class="btn btn-accent" style="height:30px;padding:0 12px;font-size:12px;" onclick="syncReview100()">同步战绩</button>
        </div>
        <div class="sync-row">
          <div>
            <div style="font-weight:700;font-size:13px;">GTimg 海克斯图标库</div>
            <div style="font-size:11.5px;color:var(--dim);">补齐国服最新海克斯中文名与缺失图标</div>
          </div>
          <button class="btn" style="height:30px;padding:0 12px;font-size:12px;" onclick="doSyncAugments()">同步图标</button>
        </div>
        <div class="sync-row">
          <div>
            <div style="font-weight:700;font-size:13px;">AramHex / HexMayhem 胜率库</div>
            <div style="font-size:11.5px;color:var(--dim);">${mhSum.mayhemCached ? `已缓存 ${mhSum.mayhemCached}/${mhSum.mayhemTotal || 173} 英雄` : "更新 173 英雄海克斯真实胜率"}</div>
          </div>
          <button class="btn btn-gold" style="height:30px;padding:0 12px;font-size:12px;" onclick="doSyncMayhemStats()">更新胜率库</button>
        </div>
        <div class="sync-row">
          <div>
            <div style="font-weight:700;font-size:13px;">海克斯协同与装备联动库</div>
            <div id="settings-synergy-meta" style="font-size:11.5px;color:var(--dim);">${synSum.exists ? `Patch ${esc(synSum.patch || "?")} (v${esc(synSum.seq || "?")}) · ${synSum.heroCount || 0} 英雄 / ${synSum.augmentItemLinks || 0} 联动装` : "尚未生成本地协同库（用于 Tab 连携出装与商店分组）"}</div>
          </div>
          <button class="btn btn-accent" style="height:30px;padding:0 12px;font-size:12px;" ${state.synergySyncing ? "disabled" : ""} onclick="doSyncSynergyData()">${state.synergySyncing ? "更新中…" : "更新协同库"}</button>
        </div>
        <div class="sync-row">
          <div>
            <div style="font-weight:700;font-size:13px;">GitHub 版本更新</div>
            <div id="settings-update-meta" style="font-size:11.5px;color:var(--dim);">${state.updateInfo && state.updateInfo.hasUpdate ? `发现新版本 ${esc(state.updateInfo.latestVersion)}（当前 v${esc(state.updateInfo.currentVersion || "1.1.0")}）` : `当前版本 v${esc((state.updateInfo && state.updateInfo.currentVersion) || "1.1.0")}`}</div>
          </div>
          <div style="display:flex;gap:6px;">
            ${state.updateInfo && state.updateInfo.hasUpdate ? `<button class="btn btn-gold" style="height:30px;padding:0 12px;font-size:12px;" onclick="openUpdateRelease()">前往下载</button>` : ""}
            <button class="btn" style="height:30px;padding:0 12px;font-size:12px;" onclick="checkAppUpdate(true)">检查更新</button>
          </div>
        </div>
      </div>

      <!-- 5. LCU 整活与客户端工具箱 -->
      <div class="card" style="grid-column:1 / -1;">
        <div class="lcu-toolbox-head">
          <h3 class="card-title" style="margin:0;">LCU 整活与客户端工具箱</h3>
          <div class="subtab-bar">
            <button type="button" class="subtab-btn ${state.settingsLcuTab === "appearance" ? "active" : ""}" onclick="setSettingsLcuTab('appearance')">外观与状态</button>
            <button type="button" class="subtab-btn ${state.settingsLcuTab === "fun" ? "active" : ""}" onclick="setSettingsLcuTab('fun')">勋章与头像整活</button>
            <button type="button" class="subtab-btn ${state.settingsLcuTab === "keys" ? "active" : ""}" onclick="setSettingsLcuTab('keys')">多号键位同步</button>
          </div>
        </div>

        ${state.settingsLcuTab === "appearance" ? `
          <div class="settings-lcu-grid">
            <div style="display:flex;flex-direction:column;gap:8px;">
              <div style="font-size:12.5px;color:var(--dim);">个人主页背景皮肤（任意皮肤原画，无需拥有）</div>
              <div style="display:flex;gap:8px;">
                <select id="lcu-bg-hero" class="input" style="flex:1;height:34px;" onchange="loadLcuSkins(this.value)">
                  ${(state.codex || []).map((c) => `<option value="${c.id}" ${Number(c.id) === Number(state.lcuSkinHeroId) ? "selected" : ""}>${esc(c.name)}</option>`).join("")}
                </select>
                <select id="lcu-bg-skin" class="input" style="flex:1.4;height:34px;">
                  ${(state.lcuSkins || []).length ? state.lcuSkins.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("") : `<option value="">点击加载皮肤…</option>`}
                </select>
                <button class="btn btn-gold" style="height:34px;" onclick="applyProfileBg()">应用背景</button>
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">
              <div style="font-size:12.5px;color:var(--dim);">在线状态 · 伪装段位 · 游戏中超长挂机整活</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <select id="lcu-avail" class="input" style="flex:1;min-width:110px;height:34px;">
                  <option value="chat">在线（绿点）</option>
                  <option value="away">离开（黄点）</option>
                  <option value="dnd">游戏中（红点）</option>
                  <option value="offline">隐身离线</option>
                </select>
                <select id="lcu-tier" class="input" style="flex:1;min-width:110px;height:34px;">
                  <option value="NONE">段位：不修改</option>
                  <option value="CHALLENGER">最强王者</option>
                  <option value="GRANDMASTER">傲世宗师</option>
                  <option value="MASTER">超凡大师</option>
                  <option value="DIAMOND">璀璨钻石</option>
                  <option value="EMERALD">流光翡翠</option>
                </select>
                <select id="lcu-fake-hours" class="input" style="flex:1;min-width:120px;height:34px;" onchange="state.lcuFakeHours=this.value">
                  <option value="0" ${String(state.lcuFakeHours) === "0" ? "selected" : ""}>挂机整活：关闭</option>
                  <option value="12" ${String(state.lcuFakeHours) === "12" ? "selected" : ""}>游戏中 12 小时</option>
                  <option value="99" ${String(state.lcuFakeHours) === "99" ? "selected" : ""}>游戏中 99 小时</option>
                  <option value="999" ${String(state.lcuFakeHours) === "999" ? "selected" : ""}>游戏中 999 小时</option>
                </select>
                <input id="lcu-status-msg" class="input" style="flex:1.2;min-width:130px;height:34px;" placeholder="自定义签名（可留空）" />
                <button class="btn btn-accent" style="height:34px;" onclick="applyPresenceState()">应用</button>
              </div>
            </div>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:12px;padding-top:12px;border-top:1px solid rgba(255,255,255,0.06);">
            <div>
              <div style="font-size:13px;font-weight:700;color:var(--gold-bright);">客户端急救 · 热重启 UX</div>
              <div style="font-size:11.5px;color:var(--dim);">客户端白屏、商城加载不出或房间卡死时一键重启界面（不掉登录、不退房间）</div>
            </div>
            <button class="btn btn-gold btn-sm" onclick="doRestartClientUx()">热重启客户端 UX</button>
          </div>
        ` : (state.settingsLcuTab === "fun" ? `
          <div class="settings-lcu-grid">
            <div style="display:flex;flex-direction:column;gap:8px;">
              <div style="display:flex;align-items:center;justify-content:space-between;">
                <span style="font-size:12.5px;color:var(--dim);">三连相同成就勋章（突破客户端不可重复限制）</span>
                <button class="btn btn-xs" onclick="loadLcuChallenges(true)">刷新勋章</button>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <select id="lcu-challenge-sel" class="input" style="flex:1.4;min-width:160px;height:34px;" onchange="state.lcuSelectedChallengeId=this.value">
                  ${(state.lcuChallenges || []).length
                    ? state.lcuChallenges.map((t) => `<option value="${t.id}" ${String(state.lcuSelectedChallengeId) === String(t.id) ? "selected" : ""}>[${esc(t.level)}] ${esc(t.name)} (${t.id})</option>`).join("")
                    : `<option value="">点击「刷新勋章」读取已解锁勋章…</option>`}
                </select>
                <button class="btn btn-gold btn-sm" style="height:34px;" onclick="applyTripleChallenge()">三连佩戴</button>
                <button class="btn btn-sm" style="height:34px;color:var(--bad);" onclick="clearChallengeTokens()">清空勋章</button>
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">
              <div style="font-size:12.5px;color:var(--dim);">经典 / 隐藏头像 ID 切换（0~28 为全账号可用经典老头像）</div>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                <div class="seg-pills">
                  ${[[0, "0 经典"], [1, "1 树苗"], [7, "7 老版"], [10, "10"], [23, "23"], [29, "29"]].map(([id, lbl]) =>
                    `<button type="button" class="seg-pill ${Number(state.lcuIconIdInput) === id ? "active" : ""}" onclick="applyProfileIcon(${id})">${lbl}</button>`
                  ).join("")}
                </div>
                <input id="lcu-icon-id" type="number" min="0" class="input" style="width:108px;height:34px;" value="${esc(state.lcuIconIdInput)}" placeholder="头像 ID" oninput="state.lcuIconIdInput=this.value" />
                <button class="btn btn-accent btn-sm" style="height:34px;" onclick="applyProfileIcon()">应用头像</button>
              </div>
            </div>
          </div>
        ` : `
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <input id="lcu-preset-name" class="input" style="flex:1;min-width:200px;max-width:340px;height:34px;" value="${esc(state.lcuPresetName)}" placeholder="输入预设名（如：大号主力键位）" oninput="state.lcuPresetName=this.value" />
              <button class="btn btn-accent btn-sm" style="height:34px;" onclick="saveLcuSettingsPreset()">保存当前号键位与设置</button>
              <button class="btn btn-sm" style="height:34px;" onclick="loadLcuSettingsPresets(true)">刷新列表</button>
            </div>
            <div class="lcu-preset-list">
              ${(state.lcuPresets || []).length ? state.lcuPresets.map((p) => {
                const t = p.savedAt ? new Date(p.savedAt * 1000).toLocaleString("zh-CN", { hour12: false }) : "";
                return `
                  <div class="lcu-preset-row">
                    <div>
                      <div style="font-size:13px;font-weight:700;color:var(--gold-bright);">${esc(p.name)}</div>
                      <div style="font-size:11px;color:var(--dim);">${esc(t)}${p.hasGame ? " · 游戏设置" : ""}${p.hasInput ? " · 按键设置" : ""}</div>
                    </div>
                    <div class="toolbar">
                      <button class="btn btn-gold btn-xs" onclick="applyLcuSettingsPreset(decodeURIComponent('${encodeURIComponent(p.id)}'))">一键套用到当前号</button>
                      <button class="btn btn-xs" style="color:var(--bad);" onclick="deleteLcuSettingsPreset(decodeURIComponent('${encodeURIComponent(p.id)}'))">删除</button>
                    </div>
                  </div>
                `;
              }).join("") : `<div style="font-size:12px;color:var(--dim);padding:10px 0;">暂无已保存的键位预设。登录你的大号后点击「保存当前号键位与设置」，切换小号即可一键还原。</div>`}
            </div>
          </div>
        `)}
      </div>
    </div>
  `;
  syncCtrlSwitches();
  if (!(state.lcuSkins || []).length && state.lcuSkinHeroId) {
    loadLcuSkins(state.lcuSkinHeroId);
  }
}

/* ================================================================ 5. 创建对局与房间工具 */
const LOBBY_SPECIAL_PRESETS = [
  {
    key: "pt5v5",
    title: "5v5 训练模式",
    sub: "训练营 · 峡谷 5v5 · 可拉友/加AI",
    featured: true,
    cfg: { name: "HaidouKit 5v5 训练模式", password: "", gameMode: "PRACTICETOOL", mapId: 11, teamSize: 5, mutatorId: 1, spectatorPolicy: "AllAllowed" },
  },
  {
    key: "sr_blind",
    title: "5v5 峡谷自选",
    sub: "经典自定义 · 召唤师峡谷 · 盲选",
    featured: false,
    cfg: { name: "HaidouKit 5v5 自选", password: "", gameMode: "CLASSIC", mapId: 11, teamSize: 5, mutatorId: 1, spectatorPolicy: "AllAllowed" },
  },
  {
    key: "sr_tourney",
    title: "5v5 竞技征召",
    sub: "经典自定义 · 5 Ban 征召 · 峡谷",
    featured: false,
    cfg: { name: "HaidouKit 5v5 竞技征召", password: "", gameMode: "CLASSIC", mapId: 11, teamSize: 5, mutatorId: 6, spectatorPolicy: "AllAllowed" },
  },
  {
    key: "aram5v5",
    title: "5v5 大乱斗自定义",
    sub: "嚎哭深渊 · 全随机 · 5v5",
    featured: false,
    cfg: { name: "HaidouKit 5v5 大乱斗", password: "", gameMode: "ARAM", mapId: 12, teamSize: 5, mutatorId: 4, spectatorPolicy: "AllAllowed" },
  },
  {
    key: "solo1v1",
    title: "1v1 嚎哭深渊 Solo",
    sub: "嚎哭深渊 · 自选 · 1v1",
    featured: false,
    cfg: { name: "HaidouKit 1v1 Solo", password: "", gameMode: "ARAM", mapId: 12, teamSize: 1, mutatorId: 1, spectatorPolicy: "AllAllowed" },
  },
];

const LOBBY_QUEUE_PRESETS = [
  { id: 2400, name: "海克斯大乱斗" },
  { id: 450, name: "极地大乱斗" },
  { id: 420, name: "单双排位" },
  { id: 440, name: "灵活组排" },
  { id: 430, name: "匹配模式" },
  { id: 480, name: "快速模式" },
  { id: 1700, name: "斗魂竞技场" },
  { id: 900, name: "无限乱斗" },
  { id: 1900, name: "无限火力" },
  { id: 1090, name: "云顶匹配" },
  { id: 1100, name: "云顶排位" },
  { id: 1160, name: "云顶双人" },
  { id: 870, name: "人机·入门" },
  { id: 880, name: "人机·新手" },
  { id: 890, name: "人机·一般" },
];

const LOBBY_PHASE_CN = {
  None: "大厅空闲",
  Lobby: "房间中",
  Matchmaking: "正在匹配",
  ReadyCheck: "等待确认对局",
  ChampSelect: "英雄选择中",
  GameStart: "正在启动游戏",
  InProgress: "对局进行中",
  Reconnect: "等待重连",
  WaitingForStats: "等待结算数据",
  PreEndOfGame: "结算界面",
  EndOfGame: "对局已结束",
};

const LOBBY_GROUP_STYLES = {
  aram: { label: "大乱斗", icon: "snow" },
  sr: { label: "召唤师峡谷", icon: "swords" },
  fun: { label: "娱乐轮换", icon: "flame" },
  tft: { label: "云顶之弈", icon: "star" },
  bot: { label: "人机对抗", icon: "bot" },
  other: { label: "其他模式", icon: "bolt" },
};

const LOBBY_POSITIONS = [
  { key: "TOP", label: "上单" },
  { key: "JUNGLE", label: "打野" },
  { key: "MIDDLE", label: "中路" },
  { key: "BOTTOM", label: "下路" },
  { key: "UTILITY", label: "辅助" },
  { key: "FILL", label: "补位" },
];

function _queueNameById(qid) {
  if (!qid) return "";
  const all = [...(state.lobbyQueues?.available || []), ...(state.lobbyQueues?.unavailable || [])];
  const hit = all.find((x) => Number(x.id) === Number(qid));
  if (hit && hit.name) return hit.name;
  const p = LOBBY_QUEUE_PRESETS.find((x) => Number(x.id) === Number(qid));
  return p ? p.name : `队列 ${qid}`;
}

function _mapNameById(mid) {
  const n = Number(mid);
  if (!n) return "未知地图";
  if (state.lobbyMaps && state.lobbyMaps[n]) return state.lobbyMaps[n];
  if (n === 11) return "召唤师峡谷";
  if (n === 12) return "嚎哭深渊";
  if (n === 21) return "极限闪击";
  if (n === 22) return "云顶之弈";
  if (n === 30) return "斗魂竞技场";
  if (n === 33) return "无尽狂潮";
  return `地图 ${n}`;
}

function _posLabel(pos) {
  const k = String(pos || "").toUpperCase();
  const hit = LOBBY_POSITIONS.find((x) => x.key === k);
  return hit ? hit.label : "";
}

function resetLobbyState(clearState = false) {
  state.lobbyFetchEpoch += 1;
  state.lobbyQueues = { available: [], unavailable: [], availableIds: [], groups: [], maps: {} };
  state.lobbyQueuesLoaded = false;
  state.lobbyQueuesLoading = false;
  state.lobbyQueuesFetchedAt = 0;
  state.lobbyQueuesError = "";
  state.lobbyBusyKey = "";
  state.lobbyMaps = {};
  state.lobbyBots = [];
  state.lobbyBotsFromLcu = false;
  state.lobbyFriends = [];
  state.lobbyFriendsLoaded = false;
  state.lobbyFriendsLoading = false;
  state.lobbyFriendsError = "";
  state.lobbySelectedFriends = [];
  if (clearState) state.lobbyState = null;
}

function _syncLobbyView() {
  if (state.tab !== "lobby") return;
  const liveCard = document.getElementById("lobby-live-card");
  if (liveCard) liveCard.innerHTML = renderLobbyLiveHtml(state.lobbyState);
  const syncPill = document.getElementById("lobby-sync-pill");
  if (syncPill) syncPill.outerHTML = renderLobbySyncPillHtml();
  const catBar = document.getElementById("lobby-category-bar");
  if (catBar) catBar.innerHTML = renderLobbyCategoryBarHtml();
  const modesBox = document.getElementById("lobby-modes-container");
  if (modesBox) modesBox.innerHTML = renderLobbyModesHtml();
  const mapSel = document.getElementById("lobby-custom-map");
  if (mapSel) {
    const curVal = Number(state.lobbyCustom.mapId);
    mapSel.innerHTML = _renderCustomMapOptionsHtml(curVal);
  }
  const botSel = document.getElementById("lobby-bot-champ");
  if (botSel && (state.lobbyBots || []).length) {
    botSel.innerHTML = state.lobbyBots.map((b) => `<option value="${b.id}" ${Number(state.lobbyBotChampId) === Number(b.id) ? "selected" : ""}>${esc(b.name)} (${b.id})</option>`).join("");
  }
  const botHint = document.getElementById("lobby-bot-count");
  if (botHint) {
    botHint.textContent = state.lobbyBotsFromLcu ? `LCU 可用 ${state.lobbyBots.length} 位` : "基础人机列表";
  }
}

function renderLobbySyncPillHtml() {
  const connected = !!(state.lobbyState ? state.lobbyState.connected : state.lcu.connected);
  if (state.lobbyQueuesLoading) {
    return `<span id="lobby-sync-pill" class="lobby-sync-pill is-loading"><span class="sync-dot"></span><span>正在实时拉取大区队列…</span></span>`;
  }
  if (!connected) {
    return `<span id="lobby-sync-pill" class="lobby-sync-pill is-offline"><span class="sync-dot"></span><span>客户端未连接</span></span>`;
  }
  if (state.lobbyQueuesError && !state.lobbyQueuesLoaded) {
    return `<span id="lobby-sync-pill" class="lobby-sync-pill is-err"><span class="sync-dot"></span><span>拉取失败</span></span>`;
  }
  if (state.lobbyQueuesLoaded) {
    const av = (state.lobbyQueues?.available || []).length;
    const tot = Number(state.lobbyQueues?.totalCount || (av + (state.lobbyQueues?.unavailable || []).length));
    const ts = state.lobbyQueuesFetchedAt ? new Date(state.lobbyQueuesFetchedAt) : null;
    const hhmm = ts ? `${String(ts.getHours()).padStart(2, "0")}:${String(ts.getMinutes()).padStart(2, "0")}:${String(ts.getSeconds()).padStart(2, "0")}` : "";
    return `<span id="lobby-sync-pill" class="lobby-sync-pill is-live" title="上次实时同步：${hhmm}"><span class="sync-dot"></span><span>实时同步 · ${av}/${tot} 可用${hhmm ? ` · ${hhmm}` : ""}</span></span>`;
  }
  return `<span id="lobby-sync-pill" class="lobby-sync-pill"><span class="sync-dot"></span><span>等待同步队列</span></span>`;
}

function renderLobbyLiveHtml(st) {
  if (!st || !st.connected) {
    return `
      <div class="lobby-hero-idle is-offline">
        <div class="lobby-hero-left">
          <div class="lobby-hero-emblem is-warn">${uiIcon("warn", 18)}</div>
          <div>
            <div class="lobby-hero-title">客户端未连接</div>
            <div class="lobby-hero-sub">请先启动英雄联盟客户端并登录，工具将自动实时拉取当前大区开放模式与房间状态。</div>
          </div>
        </div>
        <button class="btn btn-sm btn-gold" onclick="reconnectGlobalLcu()">${uiIcon("refresh", 13)} 检测客户端</button>
      </div>
    `;
  }

  const phase = st.phase || "None";
  const phaseLabel = LOBBY_PHASE_CN[phase] || phase;
  const inEndgame = ["WaitingForStats", "PreEndOfGame", "EndOfGame"].includes(phase);

  if (!st.inLobby || !st.lobby) {
    return `
      <div class="lobby-hero-idle">
        <div class="lobby-hero-left">
          <div class="lobby-hero-emblem">${uiIcon("shield", 18)}</div>
          <div>
            <div class="lobby-hero-title">当前未在房间中 <span class="pill" style="margin-left:6px;padding:1px 9px;font-size:11px;">${esc(phaseLabel)}</span></div>
            <div class="lobby-hero-sub">从下方实时开放的队列卡片中点击即可一键建房，或切换「自定义与训练」配置 5v5 训练营。</div>
          </div>
        </div>
        <div class="toolbar">
          ${inEndgame ? `<button class="btn btn-sm btn-accent" onclick="doLobbyAction('play_again')">${uiIcon("play", 12)} 一键再来一局</button>` : ""}
          <button class="btn btn-sm" onclick="refreshLobbyData(false)">${uiIcon("refresh", 12)} 刷新状态</button>
        </div>
      </div>
    `;
  }

  const lb = st.lobby;
  const mapText = _mapNameById(lb.mapId);
  const title = lb.isCustom
    ? `${lb.lobbyName || "自定义房间"}`
    : `${_queueNameById(lb.queueId) || lb.gameMode || "匹配房间"}`;
  const isLeader = !!(lb.localMember && lb.localMember.isLeader);
  const partyOpen = String(lb.partyType || "").toLowerCase() === "open";
  const maxSlots = Math.min(8, Math.max(1, Number(lb.maxLobbySize || (lb.isCustom ? (lb.maxTeamSize || 5) * 2 : 5))));
  const members = lb.members || [];
  const isSearching = phase === "Matchmaking";

  const renderMemberChip = (m, allowDel) => `
    <span class="lobby-member-chip ${m.isBot ? "bot" : ""}">
      <span style="display:inline-flex;align-items:center;gap:4px;">${m.isLeader ? uiIcon("crown", 12) : ""}${m.isBot ? uiIcon("bot", 12) : ""}${esc(m.summonerName || m.summonerInternalName || "玩家")}</span>
      ${allowDel && m.isBot && m.summonerInternalName ? `<button class="chip-del" title="移除人机" onclick="removeBotFromLobby(decodeURIComponent('${encodeURIComponent(m.summonerInternalName)}'))">×</button>` : ""}
    </span>
  `;

  const renderPositionBar = () => {
    if (lb.isCustom || !lb.showPositionSelector) return "";
    const cur1 = String((lb.localMember && lb.localMember.firstPositionPreference) || "FILL").toUpperCase();
    const cur2 = String((lb.localMember && lb.localMember.secondPositionPreference) || "FILL").toUpperCase();
    return `
      <div class="lobby-pos-bar">
        <div class="lobby-pos-group">
          <span class="lobby-pos-lbl">主选分路</span>
          <div class="seg-pills">
            ${LOBBY_POSITIONS.map((p) => `<button type="button" class="seg-pill ${cur1 === p.key ? "active" : ""}" onclick="setLobbyPosition('first','${p.key}')">${p.label}</button>`).join("")}
          </div>
        </div>
        <div class="lobby-pos-group">
          <span class="lobby-pos-lbl">次选分路</span>
          <div class="seg-pills">
            ${LOBBY_POSITIONS.map((p) => `<button type="button" class="seg-pill ${cur2 === p.key ? "active" : ""}" onclick="setLobbyPosition('second','${p.key}')">${p.label}</button>`).join("")}
          </div>
        </div>
      </div>
    `;
  };

  const renderMatchmakingSlots = () => {
    const emptyCount = Math.max(0, maxSlots - members.length);
    return `
      <div class="lobby-slot-grid">
        ${members.map((m) => {
          const p1 = _posLabel(m.firstPositionPreference);
          const p2 = _posLabel(m.secondPositionPreference);
          return `
            <div class="lobby-slot-card ${m.isLeader ? "is-leader" : ""}">
              <div class="slot-head">
                <span class="slot-name">${m.isLeader ? uiIcon("crown", 12) : uiIcon("users", 12)} <span>${esc(m.summonerName || m.summonerInternalName || "玩家")}</span></span>
                <span class="slot-badge ${m.ready ? "is-ready" : ""}">${m.isLeader ? "房主" : (m.ready ? "已准备" : "等待中")}</span>
              </div>
              ${(p1 || p2) ? `<div class="slot-pos">${esc([p1, p2].filter(Boolean).join(" / "))}</div>` : `<div class="slot-pos">${esc(mapText)}</div>`}
            </div>
          `;
        }).join("")}
        ${Array.from({ length: emptyCount }, (_, idx) => `
          <div class="lobby-slot-empty">
            <span>空位 ${members.length + idx + 1}</span>
          </div>
        `).join("")}
      </div>
    `;
  };

  const renderCustomTeams = () => {
    const t100 = lb.team100 || [];
    const t200 = lb.team200 || [];
    const maxT = Math.max(1, Number(lb.maxTeamSize || 5));
    const hasBots = [...t100, ...t200].some((m) => m.isBot);
    return `
      <div class="lobby-teams">
        <div class="lobby-team blue">
          <div class="lobby-team-head">
            <span style="color:var(--blue);">蓝队 (${t100.length}/${maxT})</span>
            <button class="btn btn-xs" onclick="fillBotsSide('100')">补满蓝队</button>
          </div>
          <div class="lobby-member-list">
            ${t100.length ? t100.map((m) => renderMemberChip(m, true)).join("") : `<span style="font-size:12px;color:var(--mute);">暂无成员</span>`}
          </div>
        </div>
        <div class="lobby-team red">
          <div class="lobby-team-head">
            <span style="color:var(--red);">红队 (${t200.length}/${maxT})</span>
            <button class="btn btn-xs" onclick="fillBotsSide('200')">补满红队</button>
          </div>
          <div class="lobby-member-list">
            ${t200.length ? t200.map((m) => renderMemberChip(m, true)).join("") : `<span style="font-size:12px;color:var(--mute);">暂无成员</span>`}
          </div>
        </div>
      </div>
      <div class="lobby-team-foot">
        <span class="lobby-team-tip">人机陪练仅支持召唤师峡谷 (Map 11) 自定义与 5v5 训练模式</span>
        <div class="toolbar">
          <button class="btn btn-xs btn-gold" onclick="fillBotsSide('both')">一键补满 5v5</button>
          ${hasBots ? `<button class="btn btn-xs" style="color:var(--bad);" onclick="clearBotsSide('both')">${uiIcon("trash", 11)} 清空人机</button>` : ""}
        </div>
      </div>
    `;
  };

  return `
    <div class="lobby-hero-active ${isSearching ? "is-searching" : ""}">
      <div class="lobby-hero-top">
        <div class="lobby-hero-left">
          <div class="lobby-hero-emblem is-active">${uiIcon(lb.isCustom ? "swords" : "play", 18)}</div>
          <div style="min-width:0;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="lobby-hero-title">${esc(title)}</span>
              <span class="pill ${isSearching ? "warn" : "ok"}" style="padding:1px 9px;font-size:11px;">${isSearching ? `<span class="pulse-dot"></span>` : ""}${esc(phaseLabel)}</span>
            </div>
            <div class="lobby-meta-row">
              <span class="lobby-meta-chip">${esc(lb.isCustom ? `自定义 · ${lb.gameMode || "CLASSIC"}` : `队列 ${lb.queueId || "-"}`)}</span>
              <span class="lobby-meta-chip">${esc(mapText)}</span>
              <span class="lobby-meta-chip">${lb.isCustom ? `${(lb.team100 || []).length}v${(lb.team200 || []).length} (上限 ${lb.maxTeamSize || 5}v${lb.maxTeamSize || 5})` : `${members.length}/${maxSlots} 人`}</span>
              ${!lb.isCustom && lb.partyType ? `
                <button type="button" class="lobby-meta-chip is-btn" ${isLeader ? `onclick="toggleLobbyPartyType()"` : "disabled"} title="${isLeader ? "点击切换房间公开/仅限邀请" : "仅房主可切换"}">
                  ${uiIcon(partyOpen ? "unlock" : "lock", 11)}
                  <span>${partyOpen ? "公开房间" : "仅限邀请"}</span>
                </button>
              ` : ""}
            </div>
          </div>
        </div>
        <div class="toolbar">
          <button class="btn btn-sm" onclick="setLobbySubTab('friends')">${uiIcon("users", 12)} 拉好友</button>
          ${lb.isCustom ? `
            <button class="btn btn-sm" onclick="doLobbyAction('switch_teams')">切换阵营</button>
            <button class="btn btn-sm btn-accent" onclick="doLobbyAction('start_champ_select')">${uiIcon("play", 12)} 开始选人</button>
          ` : (isSearching
            ? `<button class="btn btn-sm" style="color:var(--warn);border-color:rgba(232,184,75,0.45);" onclick="doLobbyAction('cancel_search')">取消匹配</button>`
            : `<button class="btn btn-sm btn-accent" onclick="doLobbyAction('search')">${uiIcon("play", 12)} 开始匹配</button>`
          )}
          <button class="btn btn-sm" style="color:var(--bad);" onclick="doLeaveLobby()">退出房间</button>
        </div>
      </div>
      ${(lb.restrictions && lb.restrictions.length) ? `
        <div class="lobby-restrict-bar">
          ${uiIcon("warn", 13)}
          <span>当前房间限制：${esc(lb.restrictions.join(" · "))}</span>
        </div>
      ` : ""}
      ${renderPositionBar()}
      ${lb.isCustom ? renderCustomTeams() : renderMatchmakingSlots()}
    </div>
  `;
}

async function refreshLobbyLiveOnly() {
  if (!api() || state.tab !== "lobby") return;
  try {
    const r = await api().lcu_get_lobby_state();
    if (r && r.ok) {
      state.lobbyState = r;
      const card = document.getElementById("lobby-live-card");
      if (card) card.innerHTML = renderLobbyLiveHtml(r);
      const modesBox = document.getElementById("lobby-modes-container");
      if (modesBox && state.lobbySubTab === "matchmaking") {
        modesBox.innerHTML = renderLobbyModesHtml();
      }
    }
  } catch (_) {}
}

async function fetchLobbyQueues(force = false) {
  if (!api()) return;
  if (state.lobbyQueuesLoading && !force) return;
  const epoch = state.lobbyFetchEpoch;
  state.lobbyQueuesLoading = true;
  state.lobbyQueuesError = "";
  _syncLobbyView();
  try {
    const qRes = await api().lcu_get_queues();
    if (epoch !== state.lobbyFetchEpoch) return;
    if (qRes && qRes.ok) {
      state.lobbyQueues = qRes;
      state.lobbyQueuesLoaded = true;
      state.lobbyQueuesFetchedAt = Date.now();
      state.lobbyQueuesError = "";
      state.lobbyMaps = qRes.maps || {};
    } else {
      state.lobbyQueuesError = (qRes && qRes.error) || "获取大区队列失败";
    }
  } catch (e) {
    if (epoch !== state.lobbyFetchEpoch) return;
    state.lobbyQueuesError = (e && e.message) || "获取大区队列失败";
  } finally {
    if (epoch === state.lobbyFetchEpoch) {
      state.lobbyQueuesLoading = false;
      _syncLobbyView();
    }
  }
}

async function ensureLobbyFresh(forceQueues = false) {
  if (!api()) return;
  const age = Date.now() - (state.lobbyQueuesFetchedAt || 0);
  const needQueues = forceQueues || !state.lobbyQueuesLoaded || age > 30000;
  await refreshLobbyData(needQueues);
}

async function refreshLobbyData(forceQueues = false) {
  if (!api()) return;
  const epoch = state.lobbyFetchEpoch;
  try {
    const tasks = [
      api().lcu_get_lobby_state(),
      api().lcu_get_available_bots(),
    ];
    if (forceQueues || !state.lobbyQueuesLoaded) {
      state.lobbyQueuesLoading = true;
      state.lobbyQueuesError = "";
      _syncLobbyView();
      tasks.push(api().lcu_get_queues());
    }
    const [stRes, botsRes, qRes] = await Promise.all(tasks);
    if (epoch !== state.lobbyFetchEpoch) return;

    if (stRes && stRes.ok) state.lobbyState = stRes;
    if (botsRes && botsRes.ok) {
      state.lobbyBots = botsRes.bots || [];
      state.lobbyBotsFromLcu = !!botsRes.fromLcu;
      if (state.lobbyBots.length && !state.lobbyBots.some((b) => Number(b.id) === Number(state.lobbyBotChampId))) {
        state.lobbyBotChampId = Number(state.lobbyBots[0].id);
      }
    }
    if (qRes !== undefined) {
      state.lobbyQueuesLoading = false;
      if (qRes && qRes.ok) {
        state.lobbyQueues = qRes;
        state.lobbyQueuesLoaded = true;
        state.lobbyQueuesFetchedAt = Date.now();
        state.lobbyQueuesError = "";
        state.lobbyMaps = qRes.maps || {};
      } else {
        state.lobbyQueuesError = (qRes && qRes.error) || "获取大区队列失败";
      }
    }
  } catch (_) {
    state.lobbyQueuesLoading = false;
  }
  if (state.tab === "lobby") _syncLobbyView();
}

function setLobbySubTab(sub) {
  state.lobbySubTab = ["matchmaking", "custom", "friends"].includes(sub) ? sub : "matchmaking";
  renderTab();
  if (state.lobbySubTab === "friends" && !state.lobbyFriendsLoaded && !state.lobbyFriendsLoading) {
    loadLobbyFriends(false);
  }
}

async function loadLobbyFriends(force = false) {
  if (!api()) return;
  if (state.lobbyFriendsLoading || (!force && state.lobbyFriendsLoaded)) return;
  state.lobbyFriendsLoading = true;
  state.lobbyFriendsError = "";
  if (state.tab === "lobby" && state.lobbySubTab === "friends") renderTab();
  try {
    const r = await api().lcu_get_friends();
    if (r && r.ok) {
      state.lobbyFriends = r.friends || [];
      state.lobbyFriendsLoaded = true;
      state.lobbyFriendsError = "";
    } else {
      state.lobbyFriendsError = (r && r.error) || "读取好友列表失败";
    }
  } catch (e) {
    state.lobbyFriendsError = (e && e.message) || "读取好友列表失败";
  } finally {
    state.lobbyFriendsLoading = false;
    if (state.tab === "lobby" && state.lobbySubTab === "friends") renderTab();
  }
}

function setLobbyFriendFilter(f) {
  state.lobbyFriendFilter = f || "online";
  if (state.tab === "lobby" && state.lobbySubTab === "friends") renderTab();
}

function onLobbyFriendSearch(val) {
  state.lobbyFriendSearch = val || "";
  const wrap = document.getElementById("lobby-friend-list-wrap");
  if (wrap) wrap.innerHTML = _renderLobbyFriendCardsHtml();
}

function toggleFriendSelect(sid) {
  const id = Number(sid);
  if (!id) return;
  const arr = state.lobbySelectedFriends || [];
  const idx = arr.indexOf(id);
  if (idx >= 0) arr.splice(idx, 1);
  else arr.push(id);
  state.lobbySelectedFriends = arr;
  if (state.tab === "lobby" && state.lobbySubTab === "friends") renderTab();
}

async function inviteSingleFriend(sid, name) {
  if (!api() || !sid) return;
  const r = await api().lcu_invite_friends([Number(sid)]);
  if (r && r.ok) showToast(`已向 ${name || sid} 发送房间邀请`);
  else showToast((r && r.error) || "发送邀请失败（请先创建房间）");
}

async function inviteSelectedFriends() {
  if (!api()) return;
  const ids = (state.lobbySelectedFriends || []).filter((x) => Number(x) > 0);
  if (!ids.length) { showToast("请先勾选要邀请的在线好友"); return; }
  const r = await api().lcu_invite_friends(ids);
  if (r && r.ok) {
    showToast(`已向 ${r.invitedCount || ids.length} 位好友批量发送房间邀请`);
    state.lobbySelectedFriends = [];
    if (state.tab === "lobby" && state.lobbySubTab === "friends") renderTab();
  } else {
    showToast((r && r.error) || "批量邀请失败（请先创建房间）");
  }
}

async function spectateFriend(puuid, qtype, name) {
  if (!api() || !puuid) return;
  const r = await api().lcu_spectate_player(puuid, qtype || "");
  if (r && r.ok) showToast(`已拉起观战：${name || "好友"}`);
  else showToast((r && r.error) || "拉起观战失败");
}

function _renderLobbyFriendCardsHtml() {
  if (state.lobbyFriendsLoading && !state.lobbyFriendsLoaded) {
    return `<div class="lobby-empty-state"><div class="empty-title">正在读取好友列表…</div></div>`;
  }
  if (state.lobbyFriendsError && !state.lobbyFriendsLoaded) {
    return `<div class="lobby-empty-state"><div class="empty-title">无法读取好友列表</div><div class="empty-sub">${esc(state.lobbyFriendsError)}</div><button class="btn btn-accent btn-sm" onclick="loadLobbyFriends(true)">重试</button></div>`;
  }
  const kw = String(state.lobbyFriendSearch || "").trim().toLowerCase();
  const mode = state.lobbyFriendFilter || "online";
  const all = state.lobbyFriends || [];
  const list = all.filter((f) => {
    if (mode === "online" && !f.isOnline) return false;
    if (mode === "ingame" && !f.canSpectate) return false;
    if (kw && !String(f.name || "").toLowerCase().includes(kw) && !String(f.statusMessage || "").toLowerCase().includes(kw)) return false;
    return true;
  });

  if (!list.length) {
    return `<div class="lobby-empty-state"><div class="empty-title">暂无符合条件的好友</div><div class="empty-sub">可切换筛选条件或点击「刷新好友」重新获取在线状态。</div></div>`;
  }

  const inLobby = !!(state.lobbyState && state.lobbyState.inLobby);
  const selected = new Set((state.lobbySelectedFriends || []).map(Number));
  const availLabel = { chat: "在线空闲", dnd: "对局 / 房间中", away: "离开", mobile: "掌盟在线", offline: "离线" };

  return `
    <div class="lobby-friend-grid">
      ${list.map((f) => {
        const sid = Number(f.summonerId || 0);
        const isSel = sid > 0 && selected.has(sid);
        const stText = f.canSpectate ? "游戏中（可观战）" : (availLabel[f.availability] || f.availability || "离线");
        const encName = encodeURIComponent(f.name || "");
        const encPuuid = encodeURIComponent(f.puuid || "");
        const encQtype = encodeURIComponent(f.gameQueueType || "");
        return `
          <div class="lobby-friend-card ${isSel ? "is-selected" : ""} ${!f.isOnline ? "is-offline" : ""}" onclick="${sid > 0 && f.isOnline ? `toggleFriendSelect(${sid})` : ""}">
            <div class="friend-left">
              <span class="friend-dot av-${esc(f.availability || "offline")}"></span>
              <div style="min-width:0;">
                <div class="friend-name">${esc(f.name || "未知好友")}</div>
                <div class="friend-sub">${esc(stText)}${f.statusMessage ? ` · ${esc(f.statusMessage)}` : ""}</div>
              </div>
            </div>
            <div class="toolbar" onclick="event.stopPropagation()">
              ${f.canSpectate ? `<button type="button" class="btn btn-xs btn-gold" onclick="spectateFriend(decodeURIComponent('${encPuuid}'),decodeURIComponent('${encQtype}'),decodeURIComponent('${encName}'))">${uiIcon("eye", 11)} 观战</button>` : ""}
              ${sid > 0 && f.isOnline ? `<button type="button" class="btn btn-xs ${inLobby ? "btn-accent" : ""}" onclick="inviteSingleFriend(${sid},decodeURIComponent('${encName}'))" title="${inLobby ? "邀请加入当前房间" : "请先创建房间"}">邀请</button>` : ""}
            </div>
          </div>
        `;
      }).join("")}
    </div>
  `;
}

function renderLobbyFriendsHtml() {
  const all = state.lobbyFriends || [];
  const onlineCnt = all.filter((f) => f.isOnline).length;
  const ingameCnt = all.filter((f) => f.canSpectate).length;
  const selCnt = (state.lobbySelectedFriends || []).length;
  const inLobby = !!(state.lobbyState && state.lobbyState.inLobby);

  return `
    <div class="card lobby-toolbar-card">
      <div class="lobby-toolbar">
        <div class="lobby-filter-pills">
          <button type="button" class="filter-pill ${state.lobbyFriendFilter === "online" ? "active" : ""}" onclick="setLobbyFriendFilter('online')">在线好友 <span class="cat-cnt">${onlineCnt}</span></button>
          <button type="button" class="filter-pill ${state.lobbyFriendFilter === "ingame" ? "active" : ""}" onclick="setLobbyFriendFilter('ingame')">游戏中可观战 <span class="cat-cnt">${ingameCnt}</span></button>
          <button type="button" class="filter-pill ${state.lobbyFriendFilter === "all" ? "active" : ""}" onclick="setLobbyFriendFilter('all')">全部好友 <span class="cat-cnt">${all.length}</span></button>
        </div>
        <div class="lobby-search-wrap">
          <div class="lobby-search-box">
            ${uiIcon("search", 13)}
            <input id="lobby-friend-search" class="lobby-search-input" value="${esc(state.lobbyFriendSearch)}" placeholder="搜索好友昵称或签名…" oninput="onLobbyFriendSearch(this.value)" />
          </div>
          <button class="btn btn-sm" onclick="loadLobbyFriends(true)">${uiIcon("refresh", 12)} 刷新好友</button>
          <button class="btn btn-accent btn-sm" onclick="inviteSelectedFriends()" ${selCnt <= 0 || !inLobby ? "disabled" : ""} title="${inLobby ? "向选中的在线好友发送房间邀请" : "请先创建一个房间"}">批量邀请进房 (${selCnt})</button>
        </div>
      </div>
      <div id="lobby-friend-list-wrap" style="margin-top:12px;">
        ${_renderLobbyFriendCardsHtml()}
      </div>
    </div>
  `;
}

function setLobbyCategory(cat) {
  state.lobbyCategory = cat || "all";
  const catBar = document.getElementById("lobby-category-bar");
  if (catBar) catBar.innerHTML = renderLobbyCategoryBarHtml();
  const modesBox = document.getElementById("lobby-modes-container");
  if (modesBox) modesBox.innerHTML = renderLobbyModesHtml();
}

function toggleLobbyUnavailable() {
  state.lobbyShowUnavailable = !state.lobbyShowUnavailable;
  const btn = document.getElementById("lobby-unavail-toggle");
  if (btn) btn.classList.toggle("active", state.lobbyShowUnavailable);
  const modesBox = document.getElementById("lobby-modes-container");
  if (modesBox) modesBox.innerHTML = renderLobbyModesHtml();
}

function onLobbyModeSearch(val) {
  state.lobbyQueueSearch = val || "";
  const modesBox = document.getElementById("lobby-modes-container");
  if (modesBox) modesBox.innerHTML = renderLobbyModesHtml();
}

function renderLobbyCategoryBarHtml() {
  const avail = state.lobbyQueues?.available || [];
  const unavail = state.lobbyQueues?.unavailable || [];
  const counts = {};
  for (const q of avail) {
    const g = q.group || "other";
    counts[g] = (counts[g] || 0) + 1;
  }
  const totalAvail = avail.length;
  const cats = [{ key: "all", label: "全部开放", count: totalAvail }];
  for (const [k, meta] of Object.entries(LOBBY_GROUP_STYLES)) {
    const c = counts[k] || 0;
    const hasAny = c > 0 || unavail.some((x) => (x.group || "other") === k);
    if (hasAny) {
      cats.push({ key: k, label: meta.label, count: c });
    }
  }
  return cats.map((c) => `
    <button type="button" class="filter-pill ${state.lobbyCategory === c.key ? "active" : ""}" onclick="setLobbyCategory('${c.key}')">
      <span>${esc(c.label)}</span>
      ${state.lobbyQueuesLoaded ? `<span class="cat-cnt">${c.count}</span>` : ""}
    </button>
  `).join("");
}

function renderLobbyModesHtml() {
  const connected = !!(state.lobbyState ? state.lobbyState.connected : state.lcu.connected);
  const avail = state.lobbyQueues?.available || [];
  const unavail = state.lobbyQueues?.unavailable || [];

  if (state.lobbyQueuesLoading && !state.lobbyQueuesLoaded) {
    return `
      <div class="lobby-mode-grid">
        ${Array.from({ length: 6 }, () => `
          <div class="lobby-mode-skeleton">
            <div class="sk-line w40"></div>
            <div class="sk-line w75"></div>
            <div class="sk-line w55"></div>
          </div>
        `).join("")}
      </div>
    `;
  }

  if (!connected && !state.lobbyQueuesLoaded) {
    return `
      <div class="lobby-empty-state">
        <div class="empty-ic">${uiIcon("warn", 22)}</div>
        <div class="empty-title">客户端未连接，无法拉取实时模式</div>
        <div class="empty-sub">启动并登录英雄联盟客户端后，点击下方按钮即可实时同步当前大区所有可用模式与排位状态。</div>
        <button class="btn btn-gold btn-sm" onclick="reconnectGlobalLcu()">${uiIcon("refresh", 13)} 检测客户端连接</button>
      </div>
    `;
  }

  if (state.lobbyQueuesError && !state.lobbyQueuesLoaded) {
    return `
      <div class="lobby-empty-state">
        <div class="empty-ic">${uiIcon("warn", 22)}</div>
        <div class="empty-title">实时模式拉取失败</div>
        <div class="empty-sub">${esc(state.lobbyQueuesError)}</div>
        <button class="btn btn-accent btn-sm" onclick="refreshLobbyData(true)">${uiIcon("refresh", 13)} 重试拉取</button>
      </div>
    `;
  }

  const kw = String(state.lobbyQueueSearch || "").trim().toLowerCase();
  const cat = state.lobbyCategory || "all";
  const includeUnavail = state.lobbyShowUnavailable || kw.length > 0;
  const pool = includeUnavail ? [...avail, ...unavail] : avail;

  const filtered = pool.filter((q) => {
    if (cat !== "all" && (q.group || "other") !== cat) return false;
    if (!kw) return true;
    return (
      String(q.id).includes(kw) ||
      String(q.name || "").toLowerCase().includes(kw) ||
      String(q.mapName || "").toLowerCase().includes(kw) ||
      String(q.gameMode || "").toLowerCase().includes(kw)
    );
  });

  if (!filtered.length) {
    return `
      <div class="lobby-empty-state">
        <div class="empty-ic">${uiIcon("search", 20)}</div>
        <div class="empty-title">未找到匹配的对局模式</div>
        <div class="empty-sub">${kw ? `没有与「${esc(kw)}」匹配的队列，可尝试清空搜索词或直接输入队列 ID 创建。` : "当前分类下暂无开放模式，可点击右上角切换显示未开放队列或刷新同步。"}</div>
      </div>
    `;
  }

  const currentQid = Number(state.lobbyState?.inLobby && !state.lobbyState?.lobby?.isCustom ? state.lobbyState?.lobby?.queueId : 0);

  return `
    <div class="lobby-mode-grid">
      ${filtered.map((q) => {
        const grp = q.group || "other";
        const isCurrent = currentQid > 0 && currentQid === Number(q.id);
        const isBusy = state.lobbyBusyKey === `q:${q.id}`;
        const isUnavail = !q.eligible;
        const subText = q.description || `${q.mapName || _mapNameById(q.mapId)}${q.teamSize ? ` · ${q.teamSize}v${q.teamSize}` : ""}`;
        const ctaText = isBusy ? "创建中…" : isCurrent ? "当前房间" : (isUnavail ? (q.restrictionText || "暂不可用") : "一键建房 →");
        return `
          <button type="button"
            class="lobby-mode-card grp-${esc(grp)} ${q.isFeatured ? "is-featured" : ""} ${isCurrent ? "is-current" : ""} ${isUnavail ? "is-unavailable" : ""} ${isBusy ? "is-busy" : ""}"
            data-queue-id="${q.id}"
            onclick="createQuickQueue(${q.id})">
            <div class="mc-top">
              <div class="mc-badges">
                <span class="dot-avail ${isUnavail ? "off" : "on"}"></span>
                ${q.isFeatured ? `<span class="mc-tag is-feat">推荐</span>` : ""}
                ${q.isRanked ? `<span class="mc-tag is-rank">排位</span>` : ""}
                ${isCurrent ? `<span class="mc-tag is-cur">当前</span>` : ""}
                ${isUnavail ? `<span class="mc-tag is-lock">受限</span>` : ""}
              </div>
              <span class="mc-id mono">ID ${q.id}</span>
            </div>
            <div class="mc-title">${esc(q.name)}</div>
            <div class="mc-desc">${esc(subText)}</div>
            <div class="mc-foot">
              <span class="mc-meta">${esc(q.mapName || _mapNameById(q.mapId))}${q.maxPartySize > 1 ? ` · 最多${q.maxPartySize}人` : ""}</span>
              <span class="mc-cta">${esc(ctaText)}</span>
            </div>
          </button>
        `;
      }).join("")}
    </div>
  `;
}

function renderLobbyMatchmakingHtml() {
  const unavailCount = (state.lobbyQueues?.unavailable || []).length;
  return `
    <div class="card lobby-toolbar-card">
      <div class="lobby-toolbar">
        <div class="lobby-filter-pills" id="lobby-category-bar">
          ${renderLobbyCategoryBarHtml()}
        </div>
        <div class="lobby-search-wrap">
          <div class="lobby-search-box">
            ${uiIcon("search", 13)}
            <input id="lobby-mode-search" class="lobby-search-input" value="${esc(state.lobbyQueueSearch)}" placeholder="搜索模式名 / 地图 / 队列 ID…" oninput="onLobbyModeSearch(this.value)" />
          </div>
          <button id="lobby-unavail-toggle" type="button" class="filter-pill ${state.lobbyShowUnavailable ? "active" : ""}" onclick="toggleLobbyUnavailable()">
            显示未开放${state.lobbyQueuesLoaded ? ` (${unavailCount})` : ""}
          </button>
        </div>
      </div>

      <div id="lobby-modes-container" style="margin-top:12px;">
        ${renderLobbyModesHtml()}
      </div>

      <div class="lobby-raw-bar">
        <span class="lobby-raw-lbl">极客直连 · 按队列 ID 创建</span>
        <input id="lobby-raw-qid" type="number" min="1" class="input" style="max-width:220px;height:32px;" value="${esc(state.lobbyRawQueueId)}" placeholder="输入任意队列 ID（如 2400）" oninput="state.lobbyRawQueueId=this.value" onkeydown="if(event.key==='Enter')createRawQueueLobby()" />
        <button class="btn btn-sm" onclick="createRawQueueLobby()">按 ID 建房</button>
      </div>
    </div>
  `;
}

function _renderCustomMapOptionsHtml(selectedMapId) {
  const baseMaps = new Map([
    [11, _mapNameById(11)],
    [12, _mapNameById(12)],
  ]);
  if (state.lobbyMaps) {
    for (const [k, v] of Object.entries(state.lobbyMaps)) {
      const id = Number(k);
      if (id > 0 && v && [11, 12, 21, 30].includes(id)) baseMaps.set(id, v);
    }
  }
  return Array.from(baseMaps.entries()).map(([id, name]) =>
    `<option value="${id}" ${Number(selectedMapId) === id ? "selected" : ""}>${esc(name)} (Map ${id})</option>`
  ).join("");
}

function renderLobbyCustomStudioHtml() {
  const c = state.lobbyCustom;
  const inCustom11 = !!(state.lobbyState?.inLobby && state.lobbyState?.lobby?.isCustom && Number(state.lobbyState?.lobby?.mapId) === 11);
  return `
    <div class="card">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">
        <h3 class="card-title" style="margin:0;">快捷自定义模板</h3>
        <span style="font-size:12px;color:var(--dim);">点击模板立即创建对应自定义房间</span>
      </div>
      <div class="lobby-tpl-grid">
        ${LOBBY_SPECIAL_PRESETS.map((p) => {
          const isBusy = state.lobbyBusyKey === `p:${p.key}`;
          return `
            <button type="button" class="lobby-tpl-card ${p.featured ? "is-featured" : ""} ${isBusy ? "is-busy" : ""}" onclick="createPresetCustom('${p.key}')">
              <div class="tpl-title">${uiIcon(p.featured ? "bolt" : "swords", 13)} <span>${esc(p.title)}</span></div>
              <div class="tpl-sub">${esc(isBusy ? "正在创建房间…" : p.sub)}</div>
            </button>
          `;
        }).join("")}
      </div>
    </div>

    <div class="lobby-studio-grid">
      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px;">
          <h3 class="card-title" style="margin:0;">自定义房间配置</h3>
          <span style="font-size:11.5px;color:var(--dim);">支持 5v5 训练模式</span>
        </div>
        <div class="lobby-form-2col">
          <label class="lobby-field">
            <span class="lobby-field-lbl">房间名称</span>
            <input class="input" style="height:34px;" value="${esc(c.name)}" placeholder="输入自定义房间名" oninput="state.lobbyCustom.name=this.value" />
          </label>
          <label class="lobby-field">
            <span class="lobby-field-lbl">房间密码</span>
            <input class="input" style="height:34px;" value="${esc(c.password)}" placeholder="留空表示无密码" oninput="state.lobbyCustom.password=this.value" />
          </label>
          <label class="lobby-field">
            <span class="lobby-field-lbl">游戏模式</span>
            <select class="select" style="height:34px;" onchange="onLobbyCustomModeChange(this.value)">
              <option value="PRACTICETOOL" ${c.gameMode === "PRACTICETOOL" ? "selected" : ""}>训练模式 (PRACTICETOOL · 5v5)</option>
              <option value="CLASSIC" ${c.gameMode === "CLASSIC" ? "selected" : ""}>经典模式 (CLASSIC)</option>
              <option value="ARAM" ${c.gameMode === "ARAM" ? "selected" : ""}>极地大乱斗 (ARAM)</option>
              <option value="URF" ${c.gameMode === "URF" ? "selected" : ""}>无限火力 (URF)</option>
            </select>
          </label>
          <label class="lobby-field">
            <span class="lobby-field-lbl">地图选择</span>
            <select id="lobby-custom-map" class="select" style="height:34px;" onchange="state.lobbyCustom.mapId=Number(this.value)">
              ${_renderCustomMapOptionsHtml(c.mapId)}
            </select>
          </label>
          <label class="lobby-field">
            <span class="lobby-field-lbl">选人规则</span>
            <select class="select" style="height:34px;" onchange="state.lobbyCustom.mutatorId=Number(this.value)">
              <option value="1" ${Number(c.mutatorId) === 1 ? "selected" : ""}>自选模式 (Blind Pick)</option>
              <option value="2" ${Number(c.mutatorId) === 2 ? "selected" : ""}>征召模式 (Draft Mode)</option>
              <option value="4" ${Number(c.mutatorId) === 4 ? "selected" : ""}>全随机 (All Random)</option>
              <option value="6" ${Number(c.mutatorId) === 6 ? "selected" : ""}>竞技征召 (5 Ban)</option>
            </select>
          </label>
          <label class="lobby-field">
            <span class="lobby-field-lbl">观战策略</span>
            <select class="select" style="height:34px;" onchange="state.lobbyCustom.spectatorPolicy=this.value">
              <option value="AllAllowed" ${c.spectatorPolicy === "AllAllowed" ? "selected" : ""}>允许所有人观战</option>
              <option value="LobbyAllowed" ${c.spectatorPolicy === "LobbyAllowed" ? "selected" : ""}>仅允许房间内成员</option>
              <option value="DropInOnly" ${c.spectatorPolicy === "DropInOnly" ? "selected" : ""}>仅允许中途加入</option>
              <option value="NotAllowed" ${c.spectatorPolicy === "NotAllowed" ? "selected" : ""}>禁止观战</option>
            </select>
          </label>
        </div>
        <div class="lobby-field" style="margin-top:12px;">
          <span class="lobby-field-lbl">每队人数</span>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
            <div class="seg-pills">
              ${[1, 2, 3, 4, 5].map((n) => `<button type="button" class="seg-pill ${Number(c.teamSize) === n ? "active" : ""}" onclick="state.lobbyCustom.teamSize=${n};renderTab()">${n}v${n}</button>`).join("")}
            </div>
            <button class="btn btn-accent btn-sm" onclick="createCustomFromForm()">${uiIcon("plus", 13)} 创建自定义房间</button>
          </div>
        </div>
      </div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
          <h3 class="card-title" style="margin:0;">人机陪练工作台</h3>
          <span id="lobby-bot-count" style="font-size:11.5px;color:var(--dim);">${state.lobbyBotsFromLcu ? `LCU 可用 ${state.lobbyBots.length} 位` : "基础人机列表"}</span>
        </div>

        <div class="lobby-field" style="margin-bottom:10px;">
          <span class="lobby-field-lbl">选择人机英雄</span>
          <select id="lobby-bot-champ" class="select" style="height:34px;width:100%;" onchange="state.lobbyBotChampId=Number(this.value)">
            ${(state.lobbyBots || []).map((b) => `<option value="${b.id}" ${Number(state.lobbyBotChampId) === Number(b.id) ? "selected" : ""}>${esc(b.name)} (${b.id})</option>`).join("")}
          </select>
        </div>

        <div class="lobby-form-2col" style="margin-bottom:12px;">
          <div class="lobby-field">
            <span class="lobby-field-lbl">目标阵营</span>
            <div class="seg-pills">
              <button type="button" class="seg-pill ${state.lobbyBotTeam === "200" ? "active" : ""}" onclick="state.lobbyBotTeam='200';renderTab()">红队 (200)</button>
              <button type="button" class="seg-pill ${state.lobbyBotTeam === "100" ? "active" : ""}" onclick="state.lobbyBotTeam='100';renderTab()">蓝队 (100)</button>
            </div>
          </div>
          <div class="lobby-field">
            <span class="lobby-field-lbl">人机难度</span>
            <div class="seg-pills">
              <button type="button" class="seg-pill ${state.lobbyBotDiff === "INTRO" ? "active" : ""}" onclick="state.lobbyBotDiff='INTRO';renderTab()">入门</button>
              <button type="button" class="seg-pill ${state.lobbyBotDiff === "EASY" ? "active" : ""}" onclick="state.lobbyBotDiff='EASY';renderTab()">新手</button>
              <button type="button" class="seg-pill ${state.lobbyBotDiff === "MEDIUM" ? "active" : ""}" onclick="state.lobbyBotDiff='MEDIUM';renderTab()">一般</button>
            </div>
          </div>
        </div>

        <div class="toolbar">
          <button class="btn btn-accent btn-sm" onclick="addBotToLobby()">${uiIcon("plus", 12)} 添加人机</button>
          <button class="btn btn-sm" onclick="fillBotsSide('200')">补满红队</button>
          <button class="btn btn-sm" onclick="fillBotsSide('100')">补满蓝队</button>
          <button class="btn btn-gold btn-sm" onclick="fillBotsSide('both')">一键 5v5</button>
          <button class="btn btn-sm" style="color:var(--bad);" onclick="clearBotsSide('both')">${uiIcon("trash", 12)} 清空</button>
        </div>

        <div class="lobby-bot-hint">
          <span>${inCustom11 ? "当前已处于召唤师峡谷自定义房间，可直接添加或补满人机。" : "提示：仅召唤师峡谷 (Map 11) 自定义 / 5v5 训练模式支持添加人机。"}</span>
          ${!inCustom11 ? `<button type="button" class="btn btn-xs btn-accent" onclick="createPresetCustom('pt5v5')">快速创建 5v5 训练房</button>` : ""}
        </div>
      </div>
    </div>
  `;
}

function onLobbyCustomModeChange(mode) {
  const c = state.lobbyCustom;
  const prevDefault = c.gameMode === "PRACTICETOOL" ? "HaidouKit 5v5 训练模式" : "HaidouKit 自定义房";
  c.gameMode = mode;
  if (mode === "ARAM") {
    c.mapId = 12;
    c.mutatorId = 4;
  } else {
    c.mapId = 11;
    if (c.mutatorId === 4) c.mutatorId = 1;
  }
  if (!c.name || c.name === prevDefault) {
    c.name = mode === "PRACTICETOOL" ? "HaidouKit 5v5 训练模式" : "HaidouKit 自定义房";
  }
  renderTab();
}

async function createPresetCustom(key) {
  const item = LOBBY_SPECIAL_PRESETS.find((x) => x.key === key);
  if (!item || !api() || state.lobbyBusyKey) return;
  const c = item.cfg;
  state.lobbyBusyKey = `p:${key}`;
  _syncLobbyView();
  setStatus(`正在创建：${item.title}…`, "cyan");
  try {
    const r = await api().lcu_create_custom_lobby(c.name, c.password, c.gameMode, c.mapId, c.teamSize, c.mutatorId, c.spectatorPolicy);
    if (r && r.ok) {
      if (r.lobby) {
        state.lobbyState = { ok: true, connected: true, phase: "Lobby", inLobby: true, lobby: r.lobby };
      }
      showToast(`已创建：${item.title}`);
      setStatus("房间已创建", "ok");
      await refreshLobbyLiveOnly();
    } else {
      showToast((r && r.error) || "创建失败");
      setStatus((r && r.error) || "创建失败", "bad");
    }
  } finally {
    state.lobbyBusyKey = "";
    if (state.tab === "lobby") renderTab();
  }
}

async function createQuickQueue(qid, label) {
  if (!api() || state.lobbyBusyKey) return;
  const numId = Number(qid);
  if (!numId || numId <= 0) return;
  state.lobbyBusyKey = `q:${numId}`;
  const modesBox = document.getElementById("lobby-modes-container");
  if (modesBox && state.lobbySubTab === "matchmaking") modesBox.innerHTML = renderLobbyModesHtml();
  const displayName = label || _queueNameById(numId);
  setStatus(`正在创建：${displayName}…`, "cyan");
  try {
    const r = await api().lcu_create_queue_lobby(numId);
    if (r && r.ok) {
      if (r.lobby) {
        state.lobbyState = { ok: true, connected: true, phase: r.phase || "Lobby", inLobby: true, lobby: r.lobby };
      }
      showToast(`已进入房间：${displayName}`);
      setStatus("已进入房间", "ok");
      await refreshLobbyLiveOnly();
    } else {
      showToast((r && r.error) || "创建队列失败");
      setStatus((r && r.error) || "创建队列失败", "bad");
    }
  } finally {
    state.lobbyBusyKey = "";
    _syncLobbyView();
  }
}

async function createRawQueueLobby() {
  const inp = document.getElementById("lobby-raw-qid");
  const qid = Number(inp && inp.value);
  if (!qid || qid <= 0) { showToast("请输入有效的正整数队列 ID"); return; }
  state.lobbyRawQueueId = String(qid);
  await createQuickQueue(qid, _queueNameById(qid));
}

async function createCustomFromForm() {
  if (!api() || state.lobbyBusyKey) return;
  const c = state.lobbyCustom;
  state.lobbyBusyKey = "custom_form";
  setStatus("正在创建自定义房间…", "cyan");
  try {
    const r = await api().lcu_create_custom_lobby(c.name, c.password, c.gameMode, Number(c.mapId), Number(c.teamSize), Number(c.mutatorId), c.spectatorPolicy);
    if (r && r.ok) {
      if (r.lobby) {
        state.lobbyState = { ok: true, connected: true, phase: "Lobby", inLobby: true, lobby: r.lobby };
      }
      showToast("自定义房间创建成功");
      setStatus("自定义房间已创建", "ok");
      await refreshLobbyLiveOnly();
    } else {
      showToast((r && r.error) || "创建自定义房间失败");
      setStatus((r && r.error) || "创建失败", "bad");
    }
  } finally {
    state.lobbyBusyKey = "";
    _syncLobbyView();
  }
}

async function doLeaveLobby() {
  if (!api()) return;
  const r = await api().lcu_leave_lobby();
  if (r && r.ok) {
    showToast("已退出当前房间");
    await refreshLobbyLiveOnly();
  } else {
    showToast((r && r.error) || "退出房间失败");
  }
}

async function doLobbyAction(act) {
  if (!api()) return;
  const r = await api().lcu_lobby_action(act);
  if (r && r.ok) {
    const msgMap = {
      search: "已开始寻找对局",
      cancel_search: "已取消匹配",
      switch_teams: "已切换阵营",
      start_champ_select: "已开始选人",
      play_again: "已回到房间",
    };
    showToast(msgMap[act] || "操作成功");
    await refreshLobbyLiveOnly();
  } else {
    showToast((r && r.error) || "操作失败");
  }
}

async function toggleLobbyPartyType() {
  if (!api() || !state.lobbyState?.lobby) return;
  const cur = String(state.lobbyState.lobby.partyType || "").toLowerCase();
  const next = cur === "open" ? "closed" : "open";
  const r = await api().lcu_set_party_type(next);
  if (r && r.ok) {
    showToast(next === "open" ? "已设为公开房间" : "已设为仅限邀请");
    await refreshLobbyLiveOnly();
  } else {
    showToast((r && r.error) || "切换房间状态失败");
  }
}

async function setLobbyPosition(slot, pos) {
  if (!api() || !state.lobbyState?.lobby) return;
  const lm = state.lobbyState.lobby.localMember || {};
  const cur1 = String(lm.firstPositionPreference || "FILL").toUpperCase();
  const cur2 = String(lm.secondPositionPreference || "FILL").toUpperCase();
  const next1 = slot === "first" ? pos : cur1;
  const next2 = slot === "second" ? pos : cur2;
  const r = await api().lcu_set_position_preferences(next1, next2);
  if (r && r.ok) {
    showToast(`分路已更新：${_posLabel(next1)} / ${_posLabel(next2)}`);
    await refreshLobbyLiveOnly();
  } else {
    showToast((r && r.error) || "设置分路失败");
  }
}

async function addBotToLobby() {
  if (!api()) return;
  const cid = Number((document.getElementById("lobby-bot-champ") || {}).value || state.lobbyBotChampId);
  const tid = state.lobbyBotTeam || "200";
  const diff = state.lobbyBotDiff || "MEDIUM";
  state.lobbyBotChampId = cid;
  const r = await api().lcu_add_custom_bot(cid, tid, diff);
  if (r && r.ok) {
    showToast(`已添加人机到${tid === "100" ? "蓝队" : "红队"}`);
    await refreshLobbyLiveOnly();
  } else {
    showToast((r && r.error) || "添加人机失败");
  }
}

async function removeBotFromLobby(internalName) {
  if (!api() || !internalName) return;
  const r = await api().lcu_remove_custom_bot(internalName);
  if (r && r.ok) {
    showToast("已移除人机");
    await refreshLobbyLiveOnly();
  } else {
    showToast((r && r.error) || "移除人机失败");
  }
}

async function fillBotsSide(side) {
  if (!api()) return;
  const diff = state.lobbyBotDiff || "MEDIUM";
  setStatus("正在填充人机…", "cyan");
  const r = await api().lcu_fill_custom_bots(side, diff);
  if (r && r.ok) {
    showToast(`人机补位完成：成功 ${r.added || 0} 个${r.failed ? `，跳过 ${r.failed} 个` : ""}`);
    setStatus("人机已补满", "ok");
    if (r.lobby && state.lobbyState) {
      state.lobbyState.lobby = r.lobby;
      _syncLobbyView();
    } else {
      await refreshLobbyLiveOnly();
    }
  } else {
    showToast((r && r.error) || "补满人机失败");
    setStatus((r && r.error) || "补满失败", "bad");
  }
}

async function clearBotsSide(side = "both") {
  if (!api()) return;
  const r = await api().lcu_clear_custom_bots(side);
  if (r && r.ok) {
    showToast(`已清理 ${r.removed || 0} 个自定义人机`);
    if (r.lobby && state.lobbyState) {
      state.lobbyState.lobby = r.lobby;
      _syncLobbyView();
    } else {
      await refreshLobbyLiveOnly();
    }
  } else {
    showToast((r && r.error) || "清理人机失败");
  }
}

function renderLobby(box, seq) {
  if (!state.lobbyState || (!!state.lobbyState.connected !== !!state.lcu.connected)) {
    state.lobbyState = {
      ok: true,
      connected: !!state.lcu.connected,
      phase: state.lcu.phase,
      inLobby: !!(state.lobbyState && state.lobbyState.inLobby && state.lcu.connected),
      lobby: (state.lobbyState && state.lcu.connected) ? state.lobbyState.lobby : null,
    };
  }

  box.innerHTML = `
    <div class="lobby-shell">
      <div class="page-head">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <h2 class="page-title">创建对局与房间工具</h2>
          ${renderLobbySyncPillHtml()}
        </div>
        <div class="toolbar">
          <div class="subtab-bar">
            <button type="button" class="subtab-btn ${state.lobbySubTab === "matchmaking" ? "active" : ""}" onclick="setLobbySubTab('matchmaking')">匹配对局</button>
            <button type="button" class="subtab-btn ${state.lobbySubTab === "custom" ? "active" : ""}" onclick="setLobbySubTab('custom')">自定义与训练</button>
            <button type="button" class="subtab-btn ${state.lobbySubTab === "friends" ? "active" : ""}" onclick="setLobbySubTab('friends')">好友与观战</button>
          </div>
          <button class="btn btn-gold btn-sm" onclick="refreshLobbyData(true)">${uiIcon("refresh", 13)} 同步队列</button>
        </div>
      </div>

      <div class="card" id="lobby-live-card" style="padding:0;overflow:hidden;">
        ${renderLobbyLiveHtml(state.lobbyState)}
      </div>

      ${state.lobbySubTab === "custom" ? renderLobbyCustomStudioHtml() : (state.lobbySubTab === "friends" ? renderLobbyFriendsHtml() : renderLobbyMatchmakingHtml())}
    </div>
  `;

  if (api() && !state.lobbyQueuesLoaded && !state.lobbyQueuesLoading && state.lcu.connected) {
    ensureLobbyFresh(false);
  }
}

/* ================================================================ 启动与轮询 */
async function bootApp() {
  if (!api()) return;
  const b = await api().boot();
  if (!b || !b.ok) return;
  state.boot = b;

  applyGlobalLcu(b.lcu, b.me);

  const fram = document.getElementById("foot-ram");
  if (fram) fram.textContent = `${b.ramMb}M`;

  if (b.region) state.region = b.region;
  if (b.regionLabel) state.regionLabel = b.regionLabel;
  if (b.regionOptions) state.regionOptions = b.regionOptions;
  state.autoJumpMatch = b.autoJumpMatch !== false;
  if (b.overlay) syncOverlayCtBtn(b.overlay.clickThrough);
  if (b.cfg) {
    state.ovAutoStart = b.cfg.overlay_auto_start !== false;
    state.ovHideInGame = b.cfg.overlay_hide_ingame !== false;
    state.moodHudEnabled = b.cfg.mood_hud_enabled !== false;
    state.moodHudPos = b.cfg.mood_hud_pos || "client_center";
    state.moodHudEveryWin = b.cfg.mood_hud_every_win !== false;
    state.csOverlayEnabled = b.cfg.champ_select_overlay_enabled !== false;
    state.csOverlayBench = b.cfg.champ_select_overlay_bench !== false;
    state.csOverlayTeam = b.cfg.champ_select_overlay_team !== false;
    state.csOverlaySpells = b.cfg.champ_select_overlay_spells !== false;
  }
  syncCtrlSwitches();
  // 局内识别状态（默认关，只有开了才显示详情）
  try { await refreshAugStatus(); } catch (_) {}
  renderTab();
  setTimeout(() => { checkAppUpdate(false); }, 1800);
}

async function checkAppUpdate(force = false) {
  if (!api() || typeof api().check_update !== "function") return;
  if (force) setStatus("正在检查 GitHub 新版本…", "warn");
  try {
    const r = await api().check_update(!!force);
    state.updateInfo = r || null;
    const meta = document.getElementById("settings-update-meta");
    if (meta && r) {
      meta.textContent = r.hasUpdate
        ? `发现新版本 ${r.latestVersion}（当前 v${r.currentVersion || "1.1.0"}）`
        : (r.ok ? `已是最新版本 v${r.currentVersion || "1.1.0"}` : `检查失败：${r.error || "网络异常"}`);
    }
    if (r && r.hasUpdate) {
      renderUpdateBanner(r);
      if (force) {
        showToast(`发现新版本 ${r.latestVersion}`);
        setStatus(`发现新版本 ${r.latestVersion}`, "ok");
      }
    } else if (force) {
      if (r && r.ok) {
        showToast(`当前已是最新版本 v${r.currentVersion || "1.1.0"}`);
        setStatus("已是最新版本", "ok");
      } else {
        showToast((r && r.error) || "检查更新失败，请稍后重试");
        setStatus("检查更新失败", "warn");
      }
    }
    if (force && state.tab === "settings") renderTab();
  } catch (e) {
    if (force) {
      showToast("检查更新失败");
      setStatus("检查更新失败", "warn");
    }
  }
}

function renderUpdateBanner(info) {
  if (!info || !info.hasUpdate) return;
  let bar = document.getElementById("hk-update-banner");
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "hk-update-banner";
    bar.style.cssText = "position:fixed;right:18px;bottom:34px;z-index:999;max-width:340px;background:rgba(12,24,44,0.96);border:1px solid rgba(200,170,110,0.6);border-radius:10px;padding:10px 14px;box-shadow:0 8px 28px rgba(0,0,0,0.5);color:#f0e6d2;font-size:12px;display:flex;flex-direction:column;gap:8px;";
    document.body.appendChild(bar);
  }
  bar.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
      <strong style="color:var(--gold-bright);">发现新版本 ${esc(info.latestVersion)}</strong>
      <button type="button" style="background:none;border:none;color:var(--dim);cursor:pointer;font-size:14px;line-height:1;" onclick="this.closest('#hk-update-banner').remove()">×</button>
    </div>
    <div style="color:var(--dim);line-height:1.4;max-height:72px;overflow:auto;">当前 v${esc(info.currentVersion || "1.1.0")}${info.notes ? " · " + esc(info.notes.slice(0, 140)) : ""}</div>
    <div style="display:flex;gap:8px;justify-content:flex-end;">
      <button class="btn" style="height:26px;padding:0 10px;font-size:11.5px;" onclick="this.closest('#hk-update-banner').remove()">稍后</button>
      <button class="btn btn-gold" style="height:26px;padding:0 10px;font-size:11.5px;" onclick="openUpdateRelease()">前往下载</button>
    </div>
  `;
}

async function openUpdateRelease() {
  if (!api() || typeof api().open_release_url !== "function") return;
  const url = (state.updateInfo && state.updateInfo.releaseUrl) || "";
  await api().open_release_url(url);
}

async function pollLoop() {
  if (api()) {
    try {
      const p = await api().poll_state();
      if (p && p.ok) {
        const prevPuuid = state.lcu && state.lcu.me ? state.lcu.me.puuid : null;
        applyGlobalLcu(p.lcu, p.me);
        if (p.region) state.region = p.region;
        if (p.regionLabel) state.regionLabel = p.regionLabel;
        const curPuuid = state.lcu && state.lcu.me ? state.lcu.me.puuid : null;
        if (curPuuid && curPuuid !== prevPuuid) {
          handleAccountSwitch(curPuuid);
        }
        if (p.auto && state.tab === "auto" && state.auto) {
          state.auto.snapshot = { ...(state.auto.snapshot || {}), ...p.auto };
        }
        const fram = document.getElementById("foot-ram");
        if (fram) fram.textContent = `${p.ramMb}M`;
        if (p.matchChanged && p.match) {
          state.match = p.match;
          if (state.tab === "match") renderTab();
        }
        if (p.phaseChanged && ["ChampSelect", "GameStart", "InProgress"].includes(p.phase) && state.autoJumpMatch && state.tab !== "match") {
          switchTab("match");
          showToast("检测到对局，已自动切换至实时对局");
        }
        if (p.phaseChanged && ["WaitingForStats", "PreEndOfGame", "EndOfGame"].includes(p.phase)) {
          invalidateAnalysisHistory();
        }
        if (p.overlay) {
          const sp = document.querySelector("#btn-overlay span");
          if (sp) sp.textContent = p.overlay.open ? "收起悬浮窗" : "悬浮窗";
          syncOverlayCtBtn(p.overlay.clickThrough);
        }
      }
    } catch (_) {}
  }
  setTimeout(pollLoop, document.hidden ? 5000 : 2400);
}

/* ================================================================ 全局统一海克斯下拉框 */
let _hxMenuEl = null;
let _hxActiveSel = null;
let _hxActiveBtn = null;

function _closeHxSelectMenu() {
  if (_hxMenuEl) _hxMenuEl.classList.remove("open");
  if (_hxActiveBtn) _hxActiveBtn.classList.remove("open");
  _hxActiveSel = null;
  _hxActiveBtn = null;
}

function _ensureHxMenu() {
  if (_hxMenuEl) return _hxMenuEl;
  const menu = document.createElement("div");
  menu.className = "hx-sel-menu";
  document.body.appendChild(menu);
  _hxMenuEl = menu;
  document.addEventListener("click", (e) => {
    if (_hxActiveBtn && (_hxActiveBtn.contains(e.target) || menu.contains(e.target))) return;
    _closeHxSelectMenu();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") _closeHxSelectMenu();
  });
  window.addEventListener("resize", _closeHxSelectMenu);
  return menu;
}

function _syncSelectBtnText(sel, btn) {
  const lbl = btn.querySelector(".hx-sel-label");
  if (!lbl) return;
  const opt = sel.options[sel.selectedIndex] || sel.options[0];
  lbl.textContent = opt ? opt.textContent : "";
  if (sel.title) btn.title = sel.title;
}

function _openHxSelectMenu(sel, btn) {
  const menu = _ensureHxMenu();
  if (_hxActiveSel === sel && menu.classList.contains("open")) {
    _closeHxSelectMenu();
    return;
  }
  _closeHxSelectMenu();
  _hxActiveSel = sel;
  _hxActiveBtn = btn;
  btn.classList.add("open");

  const opts = Array.from(sel.options || []);
  menu.innerHTML = opts.map((o, idx) => {
    const selected = idx === sel.selectedIndex;
    const disabled = !!o.disabled;
    return `<div class="hx-sel-opt${selected ? " selected" : ""}${disabled ? " disabled" : ""}" data-idx="${idx}"><span>${esc(o.textContent)}</span>${selected ? `<span class="hx-sel-check">✓</span>` : ""}</div>`;
  }).join("");

  menu.querySelectorAll(".hx-sel-opt:not(.disabled)").forEach((row) => {
    row.addEventListener("click", (e) => {
      e.stopPropagation();
      const idx = Number(row.dataset.idx);
      if (sel.selectedIndex !== idx) {
        sel.selectedIndex = idx;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
      }
      _syncSelectBtnText(sel, btn);
      _closeHxSelectMenu();
    });
  });

  const rect = btn.getBoundingClientRect();
  menu.style.minWidth = `${Math.max(rect.width, 130)}px`;
  menu.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - Math.max(rect.width, 150) - 8))}px`;
  menu.classList.add("open");

  const mh = Math.min(280, menu.scrollHeight + 10);
  const spaceBelow = window.innerHeight - rect.bottom - 10;
  if (spaceBelow < mh && rect.top > spaceBelow) {
    menu.style.top = `${Math.max(8, rect.top - mh - 4)}px`;
  } else {
    menu.style.top = `${rect.bottom + 4}px`;
  }
  const selItem = menu.querySelector(".hx-sel-opt.selected");
  if (selItem) selItem.scrollIntoView({ block: "nearest" });
}

function enhanceSelects(root = document) {
  const selects = root.querySelectorAll ? root.querySelectorAll("select:not([data-hx-enhanced])") : [];
  selects.forEach((sel) => {
    sel.setAttribute("data-hx-enhanced", "1");
    const wrap = document.createElement("span");
    wrap.className = "hx-sel-wrap";
    if (sel.style.flex) wrap.style.flex = sel.style.flex;
    if (sel.style.width) wrap.style.width = sel.style.width;
    if (sel.style.minWidth) wrap.style.minWidth = sel.style.minWidth;
    wrap.style.height = sel.style.height || "34px";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "hx-sel-btn";
    if (sel.style.fontSize) btn.style.fontSize = sel.style.fontSize;
    btn.innerHTML = `<span class="hx-sel-label"></span><svg class="hx-sel-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>`;

    sel.parentNode.insertBefore(wrap, sel);
    sel.classList.add("hx-native-select");
    wrap.appendChild(sel);
    wrap.appendChild(btn);

    _syncSelectBtnText(sel, btn);
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      _openHxSelectMenu(sel, btn);
    });
    sel.addEventListener("change", () => _syncSelectBtnText(sel, btn));

    const obs = new MutationObserver(() => _syncSelectBtnText(sel, btn));
    obs.observe(sel, { childList: true, subtree: true, attributes: true });
  });
}

window.addEventListener("DOMContentLoaded", () => {
  window._fx = new FxEngine();
  enhanceSelects(document);
  const bodyObs = new MutationObserver((muts) => {
    for (const m of muts) {
      for (const n of m.addedNodes) {
        if (n.nodeType === 1 && (n.tagName === "SELECT" || n.querySelector?.("select:not([data-hx-enhanced])"))) {
          enhanceSelects(n.tagName === "SELECT" ? n.parentNode : n);
        }
      }
    }
  });
  bodyObs.observe(document.body, { childList: true, subtree: true });
  document.getElementById("nav-bar").addEventListener("click", (e) => {
    const btn = e.target.closest(".nav-tab");
    if (btn && btn.dataset.tab) switchTab(btn.dataset.tab);
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".dd-wrap")) closeAllDropdowns();
  });
  if (api()) {
    bootApp().finally(() => setTimeout(pollLoop, 2400));
  } else {
    window.addEventListener("pywebviewready", () => {
      bootApp().finally(() => setTimeout(pollLoop, 2400));
    });
  }
});
