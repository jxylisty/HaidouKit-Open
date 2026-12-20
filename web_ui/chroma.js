/* HaidouKit v5 —— 蓝色精粹炫彩商店前端模块 */
const CHROMA_COLOR_FILTERS = [
  { key: "all", label: "全部色系", swatch: "conic-gradient(#f472b6,#f59e0b,#22c55e,#38bdf8,#a855f7,#f472b6)" },
  { key: "black", label: "黑曜", swatch: "#1f232b" },
  { key: "white", label: "珍珠白", swatch: "#eef2f7" },
  { key: "pink", label: "粉红", swatch: "#f472b6" },
  { key: "red", label: "绯红", swatch: "#ef4444" },
  { key: "gold", label: "流金", swatch: "#f59e0b" },
  { key: "green", label: "翡翠", swatch: "#22c55e" },
  { key: "blue", label: "苍蓝", swatch: "#38bdf8" },
  { key: "purple", label: "魅紫", swatch: "#a855f7" },
];

const CHROMA_PAGE_SIZE = 24;

function _chromaIcon(name, size = 14) {
  const s = Number(size) || 14;
  if (name === "bolt") {
    return `<svg class="ui-ic" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`;
  }
  if (name === "palette") {
    return `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01-.23-.26-.38-.61-.38-.99 0-.83.67-1.5 1.5-1.5H16c3.31 0 6-2.69 6-6 0-4.96-4.49-9-10-9z"/></svg>`;
  }
  return "";
}

const chromaState = {
  data: null,
  loading: false,
  error: "",
  subTab: "chromas", // "chromas" | "loot" | "disenchant"
  page: 1,
  disenchant: {
    data: null,
    loading: false,
    error: "",
    onlyOwned: true,
    keepCount: 1,
    search: "",
    busy: false,
    confirmOpen: false,
    lastResult: null,
  },
  scanEpoch: 0,
  forceNextScan: false,
  jobStatusRequested: false,
  confirmedBought: new Set(),
  needsOrderRefresh: false,
  query: "",
  onlyOwnedBase: true,
  hideOwnedChromas: true,
  includeTenK: false,
  colorFilter: "all",
  sortBy: "mastery", // "mastery" | "buyable" | "newest" | "name"
  cart: new Map(), // chromaId -> item
  pinnedPreview: new Map(), // baseSkinId -> chromaId
  strategyOpen: false,
  strategy: {
    colors: new Set(),
    roundRobin: true,
    includeTenK: false,
    limit: 0,
    budget: 0,
  },
  confirmOpen: false,
  historyOpen: false,
  historyLoading: false,
  historyList: [],
  job: null,
  lastReceipt: null,
  pollTimer: null,
  _searchTimer: null,
  _skinIndex: new Map(), // baseSkinId -> skinDto
  _chromaIndex: new Map(), // chromaId -> {skin, chroma}
};

function lcuAssetUrl(path) {
  if (!path) return "";
  return `/__lcu_asset?path=${encodeURIComponent(path)}`;
}

function fmtBe(n) {
  const v = Number(n || 0);
  return Number.isFinite(v) ? v.toLocaleString("zh-CN") : "0";
}

function fmtMastery(pts) {
  const v = Number(pts || 0);
  if (v <= 0) return "0";
  if (v >= 10000) return `${(v / 10000).toFixed(1)}万`;
  return v.toLocaleString("zh-CN");
}

function resetChromaStoreState() {
  if (chromaState.pollTimer) {
    clearTimeout(chromaState.pollTimer);
    chromaState.pollTimer = null;
  }
  if (chromaState._searchTimer) clearTimeout(chromaState._searchTimer);
  chromaState._searchTimer = null;
  chromaState.scanEpoch += 1;
  chromaState.loading = false;
  chromaState.forceNextScan = true;
  chromaState.jobStatusRequested = false;
  chromaState.confirmedBought.clear();
  chromaState.needsOrderRefresh = false;
  chromaState.page = 1;
  chromaState.data = null;
  chromaState.error = "";
  chromaState.cart.clear();
  chromaState.pinnedPreview.clear();
  chromaState.confirmOpen = false;
  chromaState.job = null;
  chromaState.lastReceipt = null;
  chromaState._skinIndex.clear();
  chromaState._chromaIndex.clear();
  chromaState.disenchant = {
    data: null,
    loading: false,
    error: "",
    onlyOwned: true,
    keepCount: 1,
    search: "",
    busy: false,
    confirmOpen: false,
    lastResult: null,
  };
}

function onChromaLcuConnected() {
  // Let the same connection update finish any account switch first.
  Promise.resolve().then(() => {
    if (state.tab === "chroma" && !chromaState.loading && (!chromaState.data || chromaState.error)) {
      loadChromaStore(false);
    }
  });
}

function _rebuildChromaIndexes(data) {
  chromaState._skinIndex.clear();
  chromaState._chromaIndex.clear();
  const skins = (data && Array.isArray(data.skins)) ? data.skins : [];
  for (const sk of skins) {
    chromaState._skinIndex.set(sk.baseSkinId, sk);
    for (const ch of (sk.chromas || [])) {
      chromaState._chromaIndex.set(ch.id, { skin: sk, chroma: ch });
    }
  }
  // 清理已拥有或不再可买的购物车项
  for (const [cid] of Array.from(chromaState.cart.entries())) {
    const ref = chromaState._chromaIndex.get(cid);
    if (!ref || !ref.chroma.buyable) {
      chromaState.cart.delete(cid);
    }
  }
}

// The transaction receipt can arrive before inventory catches up. Keep confirmed
// successes out of the cart and flag snapshots that still disagree with it.
function _reconcileChromaInventory(data) {
  let pending = false;
  if (!data || !chromaState.confirmedBought.size) return pending;
  const sum = data.summary || {};
  for (const skin of (data.skins || [])) {
    const hadBuyable = (skin.buyable2kCount || 0) + (skin.buyable10kCount || 0) > 0;
    for (const ch of (skin.chromas || [])) {
      if (ch.owned || !chromaState.confirmedBought.has(Number(ch.id))) continue;
      pending = true;
      if (ch.buyable) {
        const key = ch.isTenK ? "buyable10kCount" : "buyable2kCount";
        skin[key] = Math.max(0, (skin[key] || 0) - 1);
        sum[key] = Math.max(0, (sum[key] || 0) - 1);
        sum.buyableTotalCount = Math.max(0, (sum.buyableTotalCount || 0) - 1);
      }
      if (ch.ipPrice > 0) sum.alreadyOwnedIpCount = (sum.alreadyOwnedIpCount || 0) + 1;
      skin.ownedCount = (skin.ownedCount || 0) + 1;
      ch.owned = true;
      ch.buyable = false;
      ch.status = "owned";
    }
    if (hadBuyable && !((skin.buyable2kCount || 0) + (skin.buyable10kCount || 0))) {
      sum.ownedBaseSkinCount = Math.max(0, (sum.ownedBaseSkinCount || 0) - 1);
    }
  }
  return pending;
}

async function loadChromaStore(force = false) {
  if (chromaState.loading || chromaState.job?.running) return;
  const epoch = chromaState.scanEpoch;
  const fresh = !!force || chromaState.forceNextScan;
  chromaState.loading = true;
  chromaState.error = "";
  const hasExisting = !!chromaState.data;
  if (state.tab === "chroma" && !hasExisting) renderTab();
  try {
    const r = await _chromaReadWithDeadline(api().chroma_scan(fresh), 25000, "目录读取超时，已保留原数据，请稍后手动刷新");
    if (epoch !== chromaState.scanEpoch) return;
    if (!r || !r.ok) {
      const msg = (r && r.error) || "读取炫彩商店失败";
      if (hasExisting) {
        showToast(msg);
      } else {
        chromaState.data = null;
        chromaState.error = msg;
      }
    } else {
      chromaState.forceNextScan = false;
      chromaState.needsOrderRefresh = _reconcileChromaInventory(r);
      if (chromaState.needsOrderRefresh && r.wallet && typeof chromaState.lastReceipt?.estimatedBalance === "number") {
        r.wallet.blueEssence = chromaState.lastReceipt.estimatedBalance;
      }
      chromaState.data = r;
      chromaState.error = "";
      _rebuildChromaIndexes(r);
    }
  } catch (e) {
    if (epoch !== chromaState.scanEpoch) return;
    const msg = (e && e.message) || "读取炫彩商店失败";
    if (hasExisting) {
      showToast(msg);
    } else {
      chromaState.data = null;
      chromaState.error = msg;
    }
  } finally {
    if (epoch === chromaState.scanEpoch) {
      chromaState.loading = false;
      if (state.tab === "chroma") renderTab();
    }
  }
}

async function _chromaReadWithDeadline(read, ms, msg) {
  let timeout;
  try {
    return await Promise.race([read, new Promise((_, reject) => {
      timeout = setTimeout(() => reject(new Error(msg)), ms);
    })]);
  } finally {
    clearTimeout(timeout);
  }
}

async function _restoreChromaJobOnce() {
  if (chromaState.job || chromaState.jobStatusRequested) return;
  chromaState.jobStatusRequested = true;
  const epoch = chromaState.scanEpoch;
  try {
    const job = await api().chroma_purchase_status();
    if (epoch === chromaState.scanEpoch && !chromaState.job && job?.running) {
      chromaState.job = job;
      if (state.tab === "chroma") _refreshCartPanelOnly();
      _ensureChromaJobPolling();
    }
  } catch (_) {}
}

function renderChromaStore(box, seq) {
  if (!chromaState.data && !chromaState.loading && !chromaState.error) {
    loadChromaStore(false);
  }
  if (seq !== state._renderSeq || state.tab !== "chroma") return;
  _restoreChromaJobOnce();

  if (chromaState.loading && !chromaState.data) {
    box.innerHTML = `
      <div class="chroma-shell">
        <div class="chroma-empty-card">
          <div class="chroma-spinner"></div>
          <div class="chroma-empty-title">正在同步本地客户端商店与皮肤库…</div>
          <div class="chroma-empty-sub">直接从 LCU 本地接口读取目录、已拥有原皮与 3D 炫彩预览资源</div>
        </div>
      </div>`;
    return;
  }

  if (chromaState.error && !chromaState.data) {
    box.innerHTML = `
      <div class="chroma-shell">
        <div class="chroma-empty-card">
          <div class="chroma-empty-title">无法加载精粹炫彩商店</div>
          <div class="chroma-empty-sub">${esc(chromaState.error)}</div>
          <div style="display:flex;gap:10px;justify-content:center;margin-top:14px;">
            <button class="btn btn-accent" onclick="reconnectGlobalLcu();loadChromaStore(true)">重新检测客户端</button>
          </div>
        </div>
      </div>`;
    return;
  }

  const d = chromaState.data;
  if (!d) return;

  const w = d.wallet || {};
  const sum = d.summary || {};
  const lootCount = (d.lootOpportunities || []).length;

  box.innerHTML = `
    <div class="chroma-shell">
      <div class="chroma-header">
        <div class="chroma-wallet-row">
          <div class="chroma-be-badge" title="当前可用蓝色精粹">
            <span class="chroma-be-dot"></span>
            <div>
              <div class="chroma-be-label">蓝色精粹${chromaState.needsOrderRefresh ? "（待核对）" : ""}</div>
              <div class="chroma-be-val mono">${fmtBe(w.blueEssence)}</div>
            </div>
          </div>
          <div class="chroma-mini-wallets">
            <span class="chroma-w-pill">点券 <b class="mono">${fmtBe(w.rp)}</b></span>
            <span class="chroma-w-pill">橙精粹 <b class="mono">${fmtBe(w.orangeEssence)}</b></span>
            <span class="chroma-w-pill">神话精粹 <b class="mono">${fmtBe(w.mythicEssence)}</b></span>
          </div>
          <div class="chroma-sum-pills">
            <span class="pill ok">可买 2k：${sum.buyable2kCount || 0}</span>
            <span class="pill">涉及原皮：${sum.ownedBaseSkinCount || 0}</span>
            ${(sum.buyable10kCount || 0) > 0 ? `<span class="pill warn">1万绿炫彩：${sum.buyable10kCount}</span>` : ""}
          </div>
        </div>
        <div class="chroma-head-actions">
          <div class="seg-group">
            <button class="seg-pill ${chromaState.subTab === "chromas" ? "active" : ""}" onclick="setChromaSubTab('chromas')">精粹炫彩</button>
            <button class="seg-pill ${chromaState.subTab === "loot" ? "active" : ""}" onclick="setChromaSubTab('loot')">碎片联动 (${lootCount})</button>
            <button class="seg-pill ${chromaState.subTab === "disenchant" ? "active" : ""}" onclick="setChromaSubTab('disenchant')">蓝精粹分解</button>
          </div>
          <button class="btn ${chromaState.strategyOpen ? "btn-accent" : ""}" onclick="toggleChromaStrategy()">${_chromaIcon("bolt", 13)}<span>智能选货</span></button>
          <button class="btn" onclick="openChromaHistory()">购买记录</button>
          <button class="btn" onclick="loadChromaStore(true)" ${(chromaState.loading || chromaState.job?.running) ? "disabled" : ""}>${chromaState.loading ? "刷新中…" : "刷新目录"}</button>
        </div>
      </div>

      ${!d.emporiumOpen ? `
        <div class="chroma-banner warn">
          当前非蓝色精粹商店开放期，目录中暂未检测到以蓝色精粹标价的炫彩。开放后点击「刷新目录」即可立即浏览与选购。
        </div>` : ""}

      ${chromaState.strategyOpen && chromaState.subTab === "chromas" ? _renderStrategyBarHtml(w.blueEssence || 0) : ""}

      ${chromaState.subTab === "chromas" ? _renderChromaControlsHtml() : ""}

      <div class="chroma-workspace ${chromaState.subTab !== "chromas" ? "is-loot" : ""}">
        <div class="chroma-main-col" id="chroma-grid-wrap">
          ${chromaState.subTab === "chromas" ? _renderChromaGridHtml() : (chromaState.subTab === "loot" ? _renderLootGridHtml() : _renderDisenchantViewHtml())}
        </div>
        ${chromaState.subTab === "chromas" ? `<aside class="chroma-cart-panel" id="chroma-cart-panel">${_renderCartPanelHtml()}</aside>` : ""}
      </div>
    </div>
    ${chromaState.confirmOpen ? _renderConfirmModalHtml() : ""}
    ${chromaState.historyOpen ? _renderHistoryModalHtml() : ""}
    ${chromaState.disenchant?.confirmOpen ? _renderDisenchantConfirmHtml() : ""}
  `;
}

function _renderStrategyBarHtml(balance) {
  const st = chromaState.strategy;
  const chips = CHROMA_COLOR_FILTERS.filter((c) => c.key !== "all").map((c) => {
    const active = st.colors.has(c.key);
    return `
      <button class="chroma-chip ${active ? "active" : ""}" onclick="toggleStrategyColor('${c.key}')">
        <span class="chroma-chip-dot" style="background:${c.swatch}"></span>
        <span>${c.label}</span>
      </button>`;
  }).join("");

  return `
    <div class="chroma-strategy-bar">
      <div class="chroma-strategy-row">
        <span class="chroma-strategy-title">优先色系（可多选，留空则全色系轮换）：</span>
        <div class="chroma-chip-group">${chips}</div>
      </div>
      <div class="chroma-strategy-row">
        <label class="chroma-chk"><input type="checkbox" ${st.roundRobin ? "checked" : ""} onchange="chromaState.strategy.roundRobin=this.checked" /> 每皮肤先选 1 款轮换（雨露均沾）</label>
        <label class="chroma-chk"><input type="checkbox" ${st.includeTenK ? "checked" : ""} onchange="chromaState.strategy.includeTenK=this.checked" /> 包含 10,000 精粹绿炫彩</label>
        <label class="chroma-num-lbl">最多选 <input type="number" min="0" max="999" value="${st.limit || 0}" onchange="chromaState.strategy.limit=Math.max(0,parseInt(this.value||0,10))" /> 件 <span class="mute">(0=不限)</span></label>
        <label class="chroma-num-lbl">预算上限 <input type="number" min="0" step="2000" value="${st.budget || 0}" onchange="chromaState.strategy.budget=Math.max(0,parseInt(this.value||0,10))" /> <span class="mute">(0=全部 ${fmtBe(balance)})</span></label>
        <button class="btn btn-accent" style="margin-left:auto;" onclick="applyChromaStrategy()">一键加入待购清单</button>
      </div>
    </div>`;
}

function _renderChromaControlsHtml() {
  const colorBtns = CHROMA_COLOR_FILTERS.map((c) => `
    <button class="chroma-color-pill ${chromaState.colorFilter === c.key ? "active" : ""}" title="${c.label}" onclick="setChromaColorFilter('${c.key}')">
      <span class="chroma-color-dot" style="background:${c.swatch}"></span>
      ${c.key === "all" ? `<span>全部</span>` : `<span class="chroma-color-lbl">${c.label}</span>`}
    </button>`).join("");

  return `
    <div class="chroma-toolbar">
      <div class="chroma-toolbar-top">
        <input id="chroma-search-input" class="input chroma-search" type="text" placeholder="搜索英雄、原皮、系列（如星守/源计划）或炫彩名…" value="${esc(chromaState.query)}" oninput="onChromaSearchInput(this.value)" />
        <label class="chroma-toggle ${chromaState.onlyOwnedBase ? "active" : ""}" onclick="toggleChromaFlag('onlyOwnedBase')" title="炫彩必须先拥有对应原皮肤才能购买">
          <span>仅看已有原皮</span>
        </label>
        <label class="chroma-toggle ${chromaState.hideOwnedChromas ? "active" : ""}" onclick="toggleChromaFlag('hideOwnedChromas')">
          <span>隐藏已拥有</span>
        </label>
        <label class="chroma-toggle ${chromaState.includeTenK ? "active" : ""}" onclick="toggleChromaFlag('includeTenK')" title="10,000 蓝色精粹神话/绿炫彩默认隔离防误触">
          <span>包含 1万精粹</span>
        </label>
        <select class="select chroma-sort" onchange="setChromaSort(this.value)">
          <option value="mastery" ${chromaState.sortBy === "mastery" ? "selected" : ""}>按英雄熟练度</option>
          <option value="buyable" ${chromaState.sortBy === "buyable" ? "selected" : ""}>按可买炫彩数</option>
          <option value="newest" ${chromaState.sortBy === "newest" ? "selected" : ""}>按最新上线</option>
          <option value="name" ${chromaState.sortBy === "name" ? "selected" : ""}>按英雄名称</option>
        </select>
      </div>
      <div class="chroma-color-row">${colorBtns}</div>
    </div>`;
}

function _getFilteredSkins() {
  const skins = (chromaState.data && chromaState.data.skins) ? chromaState.data.skins : [];
  const q = chromaState.query.trim().toLowerCase();
  const cFilter = chromaState.colorFilter;
  const out = [];

  for (const sk of skins) {
    if (chromaState.onlyOwnedBase && (!sk.ownedBaseSkin || !sk.ownedChampion)) continue;

    // 过滤出当前条件下可见的炫彩（但保留完整色卡上下文逻辑）
    const visChromas = (sk.chromas || []).filter((ch) => {
      if (chromaState.hideOwnedChromas && ch.owned) return false;
      if (!chromaState.includeTenK && ch.isTenK) return false;
      if (cFilter !== "all" && ch.colorGroup !== cFilter) return false;
      return true;
    });

    // 在「仅看已有原皮」下，必须至少有1个符合筛选的可买炫彩（或如果关闭隐藏已拥有，至少有1个可见炫彩）
    if (chromaState.onlyOwnedBase) {
      const hasBuyableMatch = visChromas.some((ch) => ch.buyable);
      if (chromaState.hideOwnedChromas ? !hasBuyableMatch : visChromas.length === 0) continue;
    } else if (visChromas.length === 0) {
      continue;
    }

    if (q) {
      const hay = [
        sk.championName,
        sk.championAlias,
        sk.baseSkinName,
        ...(sk.skinlineNames || []),
        ...visChromas.map((c) => c.name),
      ].join(" ").toLowerCase();
      if (!hay.includes(q)) continue;
    }

    out.push({ skin: sk, visChromas });
  }

  out.sort((a, b) => {
    const sa = a.skin, sb = b.skin;
    if (chromaState.sortBy === "buyable") {
      const ca = (sa.buyable2kCount || 0) + (chromaState.includeTenK ? (sa.buyable10kCount || 0) : 0);
      const cb = (sb.buyable2kCount || 0) + (chromaState.includeTenK ? (sb.buyable10kCount || 0) : 0);
      if (cb !== ca) return cb - ca;
      return (sb.masteryPoints || 0) - (sa.masteryPoints || 0);
    }
    if (chromaState.sortBy === "newest") {
      if (sb.latestRelease !== sa.latestRelease) return sb.latestRelease > sa.latestRelease ? 1 : -1;
      return (sb.masteryPoints || 0) - (sa.masteryPoints || 0);
    }
    if (chromaState.sortBy === "name") {
      return String(sa.championName).localeCompare(String(sb.championName), "zh-CN");
    }
    // mastery
    if ((sb.masteryPoints || 0) !== (sa.masteryPoints || 0)) {
      return (sb.masteryPoints || 0) - (sa.masteryPoints || 0);
    }
    return (sa.championId || 0) - (sb.championId || 0);
  });

  return out;
}

function _chromaCaptionInfo(ch) {
  if (!ch) return { text: "悬停下方色块预览 3D 模型", badge: "", badgeCls: "" };
  let badge = "";
  let badgeCls = "";
  if (ch.owned) {
    badge = "已拥有";
    badgeCls = "is-owned";
  } else if (ch.buyable) {
    const inCart = chromaState.cart.has(ch.id);
    badge = `${fmtBe(ch.ipPrice)} 精粹 · ${inCart ? "已在清单" : "点击加入"}`;
    badgeCls = ch.isTenK ? "is-tenk" : "is-buyable";
  } else if (ch.status === "missing_base") {
    badge = `${fmtBe(ch.ipPrice)} 精粹（需先拥有原皮）`;
    badgeCls = "is-locked";
  } else if (ch.status === "rp_only") {
    badge = `${fmtBe(ch.rpPrice)} 点券`;
    badgeCls = "is-locked";
  } else {
    badge = ch.description ? "限定 / 不可直购" : "暂未在售";
    badgeCls = "is-locked";
  }
  return { text: ch.shortName || ch.name, badge, badgeCls };
}

function _renderChromaCardHtml(sk, visChromas) {
  const pinnedId = chromaState.pinnedPreview.get(sk.baseSkinId);
  const pinnedChroma = pinnedId ? (sk.chromas || []).find((c) => c.id === pinnedId) : null;
  const cap = _chromaCaptionInfo(pinnedChroma);
  const splashSrc = lcuAssetUrl(sk.tilePath || sk.splashPath);
  const heroIconSrc = lcuAssetUrl(sk.championIconPath);
  const modelSrc = pinnedChroma && pinnedChroma.chromaPath ? lcuAssetUrl(pinnedChroma.chromaPath) : "";

  const buyablePool = (sk.chromas || []).filter((c) => c.buyable && (chromaState.includeTenK || !c.isTenK));
  const selectedInSkin = buyablePool.filter((c) => chromaState.cart.has(c.id)).length;
  const allSkinSelected = buyablePool.length > 0 && selectedInSkin === buyablePool.length;

  const swatchesHtml = visChromas.map((ch) => {
    const inCart = chromaState.cart.has(ch.id);
    const cls = [
      "chroma-swatch",
      ch.owned ? "is-owned" : "",
      ch.buyable ? "is-buyable" : "is-locked",
      ch.isTenK ? "is-tenk" : "",
      inCart ? "is-in-cart" : "",
      pinnedId === ch.id ? "is-pinned" : "",
    ].filter(Boolean).join(" ");
    const title = `${ch.name}${ch.ipPrice ? ` (${fmtBe(ch.ipPrice)} 精粹)` : ""}${ch.description ? ` - ${ch.description}` : ""}`;
    return `
      <button type="button"
        class="${cls}"
        data-chroma-id="${ch.id}"
        style="background:${esc(ch.primaryColor)};"
        title="${esc(title)}"
        onmouseenter="previewCardChroma(${sk.baseSkinId}, ${ch.id})"
        onmouseleave="restoreCardPreview(${sk.baseSkinId})"
        onclick="onSwatchClick(${sk.baseSkinId}, ${ch.id})">
        ${ch.owned ? `<span class="chroma-sw-mark">✓</span>` : ""}
        ${ch.isTenK && !ch.owned ? `<span class="chroma-sw-10k">1w</span>` : ""}
      </button>`;
  }).join("");

  const skinlineTag = (sk.skinlineNames && sk.skinlineNames.length)
    ? `<span class="chroma-skinline">${esc(sk.skinlineNames[0])}</span>`
    : "";

  const buyableCnt = (sk.buyable2kCount || 0) + (chromaState.includeTenK ? (sk.buyable10kCount || 0) : 0);

  return `
    <article class="chroma-card ${sk.ownedBaseSkin ? "" : "is-unowned-base"}" data-chroma-card="${sk.baseSkinId}">
      <div class="chroma-stage">
        ${splashSrc ? `<img class="chroma-stage-splash" loading="lazy" decoding="async" src="${esc(splashSrc)}" alt="" />` : ""}
        <div class="chroma-stage-glow"></div>
        <img class="chroma-stage-model" decoding="async" ${modelSrc ? `onload="settlePinnedChromaImage(this, true)" onerror="settlePinnedChromaImage(this, false)" src="${esc(modelSrc)}"` : ""} alt="" />
        <div class="chroma-stage-top">
          <div class="chroma-hero-pill">
            ${heroIconSrc ? `<img src="${esc(heroIconSrc)}" alt="" loading="lazy" decoding="async" />` : ""}
            <span>${esc(sk.championName)}</span>
            ${sk.masteryPoints > 0 ? `<span class="chroma-mastery">· ${fmtMastery(sk.masteryPoints)}</span>` : ""}
          </div>
          <div class="chroma-count-pill ${sk.ownedBaseSkin ? "" : "warn"}">
            ${sk.ownedBaseSkin ? `可买 ${buyableCnt} · 已有 ${sk.ownedCount}/${sk.totalChromas}` : "未拥有原皮"}
          </div>
        </div>
        <div class="chroma-stage-caption">
          <span class="chroma-cap-name">${esc(cap.text)}</span>
          ${cap.badge ? `<span class="chroma-cap-badge ${cap.badgeCls}">${esc(cap.badge)}</span>` : ""}
        </div>
      </div>

      <div class="chroma-card-body">
        <div class="chroma-card-title-row">
          <div class="chroma-card-title" title="${esc(sk.baseSkinName)}">${esc(sk.baseSkinName)}</div>
          ${skinlineTag}
        </div>
        <div class="chroma-swatch-strip">${swatchesHtml}</div>
        <div class="chroma-card-foot">
          ${sk.ownedBaseSkin && buyablePool.length > 0 ? `
            <button type="button" class="btn chroma-skin-btn ${allSkinSelected ? "btn-accent" : ""}" onclick="toggleSkinBuyableAll(${sk.baseSkinId})">
              ${allSkinSelected ? `取消全选 (${selectedInSkin})` : `全选可买 (${buyablePool.length})`}
            </button>` : `<span class="chroma-foot-hint">${sk.ownedBaseSkin ? "暂无可选炫彩" : "需先在客户端解锁原皮"}</span>`}
        </div>
      </div>
    </article>`;
}

function _paginateChroma(entries) {
  const pageCount = Math.max(1, Math.ceil(entries.length / CHROMA_PAGE_SIZE));
  chromaState.page = Math.max(1, Math.min(pageCount, chromaState.page));
  const start = (chromaState.page - 1) * CHROMA_PAGE_SIZE;
  const end = Math.min(start + CHROMA_PAGE_SIZE, entries.length);
  const pager = pageCount > 1 ? `
    <nav class="toolbar" aria-label="炫彩分页" style="justify-content:center;margin:12px 0;gap:8px;">
      <button type="button" class="btn" onclick="setChromaPage(${chromaState.page - 1})" ${chromaState.page <= 1 ? "disabled" : ""}>上一页</button>
      <span class="mono" style="font-size:12px;color:var(--dim);">第 ${chromaState.page} / ${pageCount} 页 · ${start + 1}–${end} / ${entries.length} 款原皮</span>
      <button type="button" class="btn" onclick="setChromaPage(${chromaState.page + 1})" ${chromaState.page >= pageCount ? "disabled" : ""}>下一页</button>
    </nav>` : "";
  return {entries: entries.slice(start, end), pager};
}

function setChromaPage(page) {
  chromaState.page = Math.max(1, Math.trunc(Number(page)) || 1);
  updateChromaGridOnly();
  const main = document.getElementById("main-area");
  if (main) main.scrollTop = 0;
}

function _renderChromaGridHtml() {
  const list = _getFilteredSkins();
  if (!list.length) {
    return `
      <div class="chroma-empty-card">
        <div class="chroma-empty-title">没有符合当前筛选条件的炫彩</div>
        <div class="chroma-empty-sub">可以尝试清空搜索词、切换「全部色系」，或关闭「仅看已有原皮 / 隐藏已拥有」查看全部商店炫彩。</div>
      </div>`;
  }
  const page = _paginateChroma(list);
  return `<div class="chroma-grid">${page.entries.map(({ skin, visChromas }) => _renderChromaCardHtml(skin, visChromas)).join("")}</div>${page.pager}`;
}

function _renderLootGridHtml() {
  const opps = (chromaState.data && chromaState.data.lootOpportunities) || [];
  if (!opps.length) {
    return `
      <div class="chroma-empty-card">
        <div class="chroma-empty-title">战利品库中暂无可蹭精粹炫彩的皮肤碎片</div>
        <div class="chroma-empty-sub">当你拥有某款皮肤碎片、尚未合成为永久皮肤，且该皮肤当前在蓝色精粹商店有炫彩在售时，会自动在此高亮提示。</div>
      </div>`;
  }
  const page = _paginateChroma(opps);
  const cards = page.entries.map((sk) => {
    const splashSrc = lcuAssetUrl(sk.tilePath || sk.splashPath);
    const shard = sk.lootShard || {};
    const ipChromas = (sk.chromas || []).filter((c) => c.ipPrice && c.ipPrice > 0 && !c.owned);
    const dots = ipChromas.map((c) => `
      <span class="chroma-swatch is-locked" style="background:${esc(c.primaryColor)}" title="${esc(c.name)} (${fmtBe(c.ipPrice)} 精粹)"
        onmouseenter="previewCardChroma(${sk.baseSkinId}, ${c.id})"
        onmouseleave="restoreCardPreview(${sk.baseSkinId})"></span>`).join("");

    return `
      <article class="chroma-card" data-chroma-card="${sk.baseSkinId}">
        <div class="chroma-stage">
          ${splashSrc ? `<img class="chroma-stage-splash" loading="lazy" decoding="async" src="${esc(splashSrc)}" alt="" />` : ""}
          <div class="chroma-stage-glow"></div>
          <img class="chroma-stage-model" alt="" />
          <div class="chroma-stage-top">
            <div class="chroma-hero-pill"><span>${esc(sk.championName)}</span></div>
            <div class="chroma-count-pill ok">碎片 ×${shard.count || 1}</div>
          </div>
          <div class="chroma-stage-caption">
            <span class="chroma-cap-name">悬停色块预览合成后可买炫彩</span>
            <span class="chroma-cap-badge is-buyable">可蹭 ${ipChromas.length} 款</span>
          </div>
        </div>
        <div class="chroma-card-body">
          <div class="chroma-card-title-row">
            <div class="chroma-card-title">${esc(sk.baseSkinName)}</div>
            ${shard.upgradeEssenceValue ? `<span class="chroma-skinline">升级需 ${shard.upgradeEssenceValue} 橙精粹</span>` : ""}
          </div>
          <div class="chroma-swatch-strip">${dots}</div>
          <div class="chroma-card-foot">
            <span class="chroma-foot-hint">在游戏客户端战利品中合成后，点击右上角「刷新目录」即可购买</span>
          </div>
        </div>
      </article>`;
  }).join("");
  return `<div class="chroma-grid">${cards}</div>${page.pager}`;
}

function _renderReceiptBannerHtml() {
  const rec = chromaState.lastReceipt;
  if (!rec) return "";
  const isErr = !!rec.error || rec.failed > 0 || rec.stopped;
  const title = rec.error
    ? `购买中断：${rec.error}`
    : (rec.stopped
      ? `已停止：成功 ${rec.succeeded}，失败 ${rec.failed}`
      : `购买完成：成功 ${rec.succeeded}${rec.failed ? `，失败 ${rec.failed}` : ""}${rec.skipped ? `，跳过 ${rec.skipped}` : ""}`);
  return `
    <div class="chroma-receipt-banner ${isErr ? "is-err" : "is-ok"}">
      <div class="chroma-receipt-text">${esc(title)}</div>
      <div class="chroma-receipt-acts">
        <button type="button" class="btn-link" onclick="openChromaHistory()">流水</button>
        <button type="button" class="chroma-cart-del" title="关闭提示" onclick="dismissChromaReceipt()">×</button>
      </div>
    </div>
    ${rec.results?.some((r) => r.status !== "ok") ? `
      <details style="padding:6px 0;font-size:12px;">
        <summary>查看未完成项</summary>
        ${rec.results.filter((r) => r.status !== "ok").map((r) =>
          `<div>${esc(r.name)} · ${esc(r.detail || "未完成")}</div>`).join("")}
      </details>` : ""}`;
}

function _renderCartPanelHtml() {
  const job = chromaState.job;
  if (job && job.running) {
    const pct = job.total > 0 ? Math.min(100, Math.round((job.completed / job.total) * 100)) : 0;
    const rows = (job.results || []).slice().reverse().map((r) => {
      const icon = r.status === "ok" ? "✓" : r.status === "fail" ? "✗" : "⊘";
      return `
        <div class="chroma-job-row is-${r.status}">
          <span class="chroma-job-ic">${icon}</span>
          <div class="chroma-job-info">
            <div class="chroma-job-name">${esc(r.name)}</div>
            <div class="chroma-job-det">${esc(r.detail || "")}</div>
          </div>
        </div>`;
    }).join("");

    const titleText = job.statusPaused ? "暂时读不到订单状态" : (job.phase === "verifying" ? "正在校对目录与余额…" : "正在逐单购买…");
    return `
      <div class="chroma-cart-head">
        <div>
          <div class="chroma-cart-title">${titleText}</div>
          <div class="chroma-cart-sub">进度 ${job.completed} / ${job.total} · 成功 ${job.succeeded} · 失败 ${job.failed}</div>
        </div>
      </div>
      <div class="chroma-progress-wrap">
        <div class="chroma-progress-bar"><div class="chroma-progress-fill" style="width:${pct}%"></div></div>
        <div class="chroma-progress-meta"><span>${pct}%</span><span>剩余精粹 ≈ ${fmtBe(job.balance)}</span></div>
      </div>
      ${job.current ? `<div class="chroma-current-item">当前下单：${esc(job.current.name)} (${fmtBe(job.current.price)})</div>` : ""}
      <div class="chroma-job-list">${rows}</div>
      <div class="chroma-cart-foot">
        ${job.statusPaused ? '<p class="mute">请先核对库存和余额；恢复读取不会重新下单。</p><button class="btn" onclick="_ensureChromaJobPolling()">恢复读取状态</button>' : ""}
        <button class="btn btn-bad" style="width:100%" onclick="stopChromaPurchase()">停止购买</button>
      </div>`;
  }

  const refreshNote = chromaState.needsOrderRefresh
    ? '<div class="chroma-warn-txt">余额和库存尚未核对，刷新目录后再继续购买；如果客户端本身也卡住，先等商店恢复。</div>' : "";
  const receiptHtml = _renderReceiptBannerHtml() + refreshNote;
  const items = Array.from(chromaState.cart.values());
  const balance = (chromaState.data && chromaState.data.wallet && chromaState.data.wallet.blueEssence) || 0;
  const totalCost = items.reduce((s, it) => s + Number(it.price || 0), 0);
  const after = balance - totalCost;
  const insufficient = after < 0;

  if (!items.length) {
    return `
      ${receiptHtml}
      <div class="chroma-cart-head">
        <div class="chroma-cart-title">待购清单</div>
        <span class="pill">0 件</span>
      </div>
      <div class="chroma-cart-empty">
        <div class="chroma-empty-ic">${_chromaIcon("palette", 24)}</div>
        <div>悬停卡片色块查看 3D 模型</div>
        <div class="mute">点击高亮色块加入清单，或使用上方「智能选货」一键按熟练度挑选</div>
      </div>`;
  }

  const listHtml = items.map((it) => `
    <div class="chroma-cart-item">
      <span class="chroma-cart-dot" style="background:${esc(it.primaryColor)}"></span>
      <div class="chroma-cart-info">
        <div class="chroma-cart-name" title="${esc(it.name)}">${esc(it.shortName || it.name)}</div>
        <div class="chroma-cart-skin">${esc(it.championName)} · ${esc(it.baseSkinName)}</div>
      </div>
      <div class="chroma-cart-price mono ${it.isTenK ? "is-tenk" : ""}">${fmtBe(it.price)}</div>
      <button type="button" class="chroma-cart-del" title="移除" onclick="removeFromChromaCart(${it.id})">×</button>
    </div>`).join("");

  return `
    ${receiptHtml}
    <div class="chroma-cart-head">
      <div class="chroma-cart-title">待购清单</div>
      <button type="button" class="btn-link" onclick="clearChromaCart()">清空</button>
    </div>
    <div class="chroma-cart-list">${listHtml}</div>
    <div class="chroma-cart-foot">
      <div class="chroma-sum-line"><span>已选数量</span><b class="mono">${items.length} 件</b></div>
      <div class="chroma-sum-line"><span>合计消耗</span><b class="mono cyan">${fmtBe(totalCost)} 精粹</b></div>
      <div class="chroma-sum-line"><span>购后余额</span><b class="mono ${insufficient ? "bad" : "ok"}">${fmtBe(after)}</b></div>
      ${insufficient ? `<div class="chroma-warn-txt">蓝色精粹不足，请减少部分炫彩</div>` : ""}
      <button class="btn btn-gold" style="width:100%;margin-top:8px;" ${(insufficient || chromaState.loading || chromaState.needsOrderRefresh) ? "disabled" : ""} onclick="openChromaConfirm()">确认购买 (${items.length})</button>
    </div>`;
}

function _renderConfirmModalHtml() {
  const items = Array.from(chromaState.cart.values());
  const balance = (chromaState.data && chromaState.data.wallet && chromaState.data.wallet.blueEssence) || 0;
  const totalCost = items.reduce((s, it) => s + Number(it.price || 0), 0);
  const tenKCount = items.filter((it) => it.isTenK).length;
  return `
    <div class="chroma-modal-bg" onclick="if(event.target===this) closeChromaConfirm()">
      <div class="chroma-modal">
        <div class="chroma-modal-title">确认用蓝色精粹购买炫彩</div>
        <div class="chroma-modal-body">
          <div class="chroma-modal-stat"><span>购买数量</span><b>${items.length} 款炫彩</b></div>
          <div class="chroma-modal-stat"><span>消耗蓝色精粹</span><b class="cyan mono">${fmtBe(totalCost)}</b></div>
          <div class="chroma-modal-stat"><span>预计剩余余额</span><b class="ok mono">${fmtBe(balance - totalCost)}</b></div>
          ${tenKCount > 0 ? `<div class="chroma-banner warn" style="margin-top:10px;">注意：清单中包含 <b>${tenKCount}</b> 款 10,000 精粹绿/神话炫彩！</div>` : ""}
          <div class="mute" style="margin-top:10px;font-size:12px;">将通过本地 LCU 接口逐单安全下单（间隔 0.8~1.5s），绝不消耗点券 (RP)。过程中可随时停止。</div>
        </div>
        <div class="chroma-modal-actions">
          <button class="btn" onclick="closeChromaConfirm()">取消</button>
          <button class="btn btn-gold" onclick="confirmChromaPurchase()">立即购买</button>
        </div>
      </div>
    </div>`;
}

function _renderHistoryModalHtml() {
  const rows = chromaState.historyList || [];
  const body = chromaState.historyLoading
    ? `<div class="chroma-empty-sub" style="padding:24px;text-align:center;">正在读取购买流水…</div>`
    : (!rows.length
      ? `<div class="chroma-empty-sub" style="padding:24px;text-align:center;">暂无购买记录</div>`
      : `<div class="chroma-hist-list">${rows.map((r) => `
          <div class="chroma-hist-row">
            <span class="pill ${r.status === "ok" ? "ok" : "bad"}">${r.status === "ok" ? "成功" : "失败"}</span>
            <div class="chroma-hist-main">
              <div>${esc(r.name)}</div>
              <div class="mute" style="font-size:11px;">${esc(r.time || "")} · ${esc(r.detail || "")}</div>
            </div>
            <div class="mono" style="font-size:12px;">-${fmtBe(r.price)}</div>
          </div>`).join("")}</div>`);

  return `
    <div class="chroma-modal-bg" onclick="if(event.target===this) closeChromaHistory()">
      <div class="chroma-modal chroma-modal-wide">
        <div class="chroma-modal-title" style="display:flex;justify-content:space-between;align-items:center;">
          <span>精粹炫彩购买记录</span>
          <button class="btn" onclick="closeChromaHistory()">关闭</button>
        </div>
        ${body}
      </div>
    </div>`;
}

// ------------------------------------------------------------------ 高频交互（无整页重绘）
function settlePinnedChromaImage(img, ok) {
  const stage = img.closest(".chroma-stage");
  if (!stage) return;
  stage.classList.toggle("has-model", ok);
  if (!ok) {
    img.removeAttribute("src");
    const caption = stage.querySelector(".chroma-cap-name");
    if (caption) caption.textContent += " · 预览图暂不可用";
  }
}

function previewCardChroma(baseSkinId, chromaId) {
  const ref = chromaState._chromaIndex.get(chromaId);
  const card = document.querySelector(`[data-chroma-card="${baseSkinId}"]`);
  if (!ref || !card) return;
  const ch = ref.chroma;
  const stage = card.querySelector(".chroma-stage");
  const modelImg = card.querySelector(".chroma-stage-model");
  const capEl = card.querySelector(".chroma-stage-caption");
  if (!stage || !modelImg || !capEl) return;

  const cap = _chromaCaptionInfo(ch);
  const caption = (note = "") => {
    capEl.innerHTML = `<span class="chroma-cap-name">${esc(cap.text + note)}</span>${cap.badge ? `<span class="chroma-cap-badge ${cap.badgeCls}">${esc(cap.badge)}</span>` : ""}`;
  };
  const url = lcuAssetUrl(ch.chromaPath);
  const turn = (modelImg._previewTurn || 0) + 1;
  modelImg._previewTurn = turn;
  stage.classList.remove("has-model");
  modelImg.onload = null;
  modelImg.onerror = null;
  if (!url) {
    modelImg.removeAttribute("src");
    caption(" · 无预览图");
    return;
  }
  const settle = (loaded) => {
    if (modelImg._previewTurn !== turn || modelImg.getAttribute("src") !== url) return;
    stage.classList.toggle("has-model", loaded);
    if (!loaded) modelImg.removeAttribute("src");
    caption(loaded ? "" : " · 预览图暂不可用");
  };
  caption();
  modelImg.onload = () => settle(true);
  modelImg.onerror = () => settle(false);
  if (modelImg.getAttribute("src") !== url) modelImg.setAttribute("src", url);
  else if (modelImg.complete) settle(modelImg.naturalWidth > 0);
}

function restoreCardPreview(baseSkinId) {
  const card = document.querySelector(`[data-chroma-card="${baseSkinId}"]`);
  if (!card) return;
  const pinnedId = chromaState.pinnedPreview.get(baseSkinId);
  if (pinnedId) {
    previewCardChroma(baseSkinId, pinnedId);
    return;
  }
  const stage = card.querySelector(".chroma-stage");
  const capEl = card.querySelector(".chroma-stage-caption");
  const img = card.querySelector(".chroma-stage-model");
  if (img) {
    img._previewTurn = (img._previewTurn || 0) + 1;
    img.onload = null;
    img.onerror = null;
  }
  if (stage) stage.classList.remove("has-model");
  if (capEl) {
    capEl.innerHTML = `<span class="chroma-cap-name">悬停下方色块预览 3D 模型</span>`;
  }
}

function _refreshCartPanelOnly() {
  const panel = document.getElementById("chroma-cart-panel");
  if (panel) panel.innerHTML = _renderCartPanelHtml();
}

function _refreshCardSelectionState(baseSkinId) {
  const sk = chromaState._skinIndex.get(baseSkinId);
  const card = document.querySelector(`[data-chroma-card="${baseSkinId}"]`);
  if (!sk || !card) return;
  card.querySelectorAll(".chroma-swatch[data-chroma-id]").forEach((btn) => {
    const cid = Number(btn.getAttribute("data-chroma-id"));
    btn.classList.toggle("is-in-cart", chromaState.cart.has(cid));
  });
  const buyablePool = (sk.chromas || []).filter((c) => c.buyable && (chromaState.includeTenK || !c.isTenK));
  const selectedInSkin = buyablePool.filter((c) => chromaState.cart.has(c.id)).length;
  const allSkinSelected = buyablePool.length > 0 && selectedInSkin === buyablePool.length;
  const footBtn = card.querySelector(".chroma-skin-btn");
  if (footBtn) {
    footBtn.classList.toggle("btn-accent", allSkinSelected);
    footBtn.textContent = allSkinSelected ? `取消全选 (${selectedInSkin})` : `全选可买 (${buyablePool.length})`;
  }
}

function onSwatchClick(baseSkinId, chromaId) {
  const ref = chromaState._chromaIndex.get(chromaId);
  if (!ref) return;
  const { skin, chroma } = ref;
  if (!chroma.buyable) {
    // 不可购买时点击切换固定预览
    if (chromaState.pinnedPreview.get(baseSkinId) === chromaId) {
      chromaState.pinnedPreview.delete(baseSkinId);
      restoreCardPreview(baseSkinId);
    } else {
      chromaState.pinnedPreview.set(baseSkinId, chromaId);
      previewCardChroma(baseSkinId, chromaId);
    }
    return;
  }
  if (chromaState.cart.has(chromaId)) {
    chromaState.cart.delete(chromaId);
  } else {
    chromaState.cart.set(chromaId, {
      id: chroma.id,
      name: chroma.name,
      shortName: chroma.shortName,
      baseSkinId: skin.baseSkinId,
      baseSkinName: skin.baseSkinName,
      championName: skin.championName,
      price: chroma.ipPrice,
      primaryColor: chroma.primaryColor,
      isTenK: chroma.isTenK,
    });
  }
  _refreshCardSelectionState(baseSkinId);
  previewCardChroma(baseSkinId, chromaId);
  _refreshCartPanelOnly();
}

function toggleSkinBuyableAll(baseSkinId) {
  const sk = chromaState._skinIndex.get(baseSkinId);
  if (!sk) return;
  const pool = (sk.chromas || []).filter((c) => c.buyable && (chromaState.includeTenK || !c.isTenK));
  if (!pool.length) return;
  const allSelected = pool.every((c) => chromaState.cart.has(c.id));
  if (allSelected) {
    pool.forEach((c) => chromaState.cart.delete(c.id));
  } else {
    pool.forEach((c) => {
      chromaState.cart.set(c.id, {
        id: c.id,
        name: c.name,
        shortName: c.shortName,
        baseSkinId: sk.baseSkinId,
        baseSkinName: sk.baseSkinName,
        championName: sk.championName,
        price: c.ipPrice,
        primaryColor: c.primaryColor,
        isTenK: c.isTenK,
      });
    });
  }
  _refreshCardSelectionState(baseSkinId);
  _refreshCartPanelOnly();
}

function removeFromChromaCart(chromaId) {
  const item = chromaState.cart.get(chromaId);
  chromaState.cart.delete(chromaId);
  if (item) _refreshCardSelectionState(item.baseSkinId);
  _refreshCartPanelOnly();
}

function clearChromaCart() {
  const affected = new Set(Array.from(chromaState.cart.values()).map((it) => it.baseSkinId));
  chromaState.cart.clear();
  affected.forEach((sid) => _refreshCardSelectionState(sid));
  _refreshCartPanelOnly();
}

// ------------------------------------------------------------------ 筛选与标签切换
function updateChromaGridOnly() {
  const wrap = document.getElementById("chroma-grid-wrap");
  if (!wrap) return;
  wrap.innerHTML = chromaState.subTab === "chromas" ? _renderChromaGridHtml() : _renderLootGridHtml();
}

function onChromaSearchInput(val) {
  chromaState.query = val || "";
  chromaState.page = 1;
  if (chromaState._searchTimer) clearTimeout(chromaState._searchTimer);
  chromaState._searchTimer = setTimeout(() => {
    updateChromaGridOnly();
  }, 120);
}

function setChromaSubTab(tab) {
  chromaState.subTab = tab;
  chromaState.page = 1;
  renderTab();
  if (tab === "disenchant" && !chromaState.disenchant.data && !chromaState.disenchant.loading) {
    loadLootDisenchant(false);
  }
}

function toggleChromaFlag(key) {
  chromaState[key] = !chromaState[key];
  chromaState.page = 1;
  renderTab();
}

function setChromaColorFilter(key) {
  chromaState.colorFilter = key;
  chromaState.page = 1;
  renderTab();
}

function setChromaSort(val) {
  chromaState.sortBy = val || "mastery";
  chromaState.page = 1;
  updateChromaGridOnly();
}

function toggleChromaStrategy() {
  chromaState.strategyOpen = !chromaState.strategyOpen;
  renderTab();
}

function toggleStrategyColor(key) {
  if (chromaState.strategy.colors.has(key)) chromaState.strategy.colors.delete(key);
  else chromaState.strategy.colors.add(key);
  renderTab();
}

function applyChromaStrategy() {
  if (!chromaState.data) return;
  const skins = chromaState.data.skins || [];
  const balance = (chromaState.data.wallet && chromaState.data.wallet.blueEssence) || 0;
  const st = chromaState.strategy;
  const maxPrice = st.includeTenK ? 10000 : 2000;
  const effBudget = st.budget > 0 ? Math.min(balance, st.budget) : balance;

  const cands = [];
  for (const sk of skins) {
    if (!sk.ownedBaseSkin || !sk.ownedChampion) continue;
    for (const ch of (sk.chromas || [])) {
      if (!ch.buyable || !ch.ipPrice || ch.ipPrice > maxPrice) continue;
      cands.push({
        skin: sk,
        chroma: ch,
        masteryPoints: sk.masteryPoints || 0,
        championId: sk.championId || 0,
        baseSkinId: sk.baseSkinId || 0,
      });
    }
  }

  let phase1 = [];
  let rest = cands;
  if (st.colors.size > 0) {
    phase1 = cands.filter((c) => st.colors.has(c.chroma.colorGroup));
    phase1.sort((a, b) => (b.masteryPoints - a.masteryPoints) || (a.championId - b.championId) || (a.chroma.id - b.chroma.id));
    const p1Set = new Set(phase1.map((c) => c.chroma.id));
    rest = cands.filter((c) => !p1Set.has(c.chroma.id));
  }

  let phase2 = [];
  if (st.roundRobin) {
    const bySkin = new Map();
    rest.slice().sort((a, b) => a.chroma.id - b.chroma.id).forEach((c) => {
      if (!bySkin.has(c.baseSkinId)) bySkin.set(c.baseSkinId, []);
      bySkin.get(c.baseSkinId).push(c);
    });
    const skinOrder = Array.from(bySkin.keys()).sort((sa, sb) => {
      const a = bySkin.get(sa)[0], b = bySkin.get(sb)[0];
      return (b.masteryPoints - a.masteryPoints) || (a.championId - b.championId) || (sa - sb);
    });
    let added = true;
    while (added) {
      added = false;
      for (const sid of skinOrder) {
        const arr = bySkin.get(sid);
        if (arr && arr.length) {
          phase2.push(arr.shift());
          added = true;
        }
      }
    }
  } else {
    phase2 = rest.slice().sort((a, b) =>
      (b.masteryPoints - a.masteryPoints) || (a.championId - b.championId) || (a.baseSkinId - b.baseSkinId) || (a.chroma.id - b.chroma.id)
    );
  }

  const ordered = phase1.concat(phase2);
  chromaState.cart.clear();
  let cost = 0;
  for (const item of ordered) {
    if (st.limit > 0 && chromaState.cart.size >= st.limit) break;
    if (cost + item.chroma.ipPrice > effBudget) continue;
    cost += item.chroma.ipPrice;
    chromaState.cart.set(item.chroma.id, {
      id: item.chroma.id,
      name: item.chroma.name,
      shortName: item.chroma.shortName,
      baseSkinId: item.skin.baseSkinId,
      baseSkinName: item.skin.baseSkinName,
      championName: item.skin.championName,
      price: item.chroma.ipPrice,
      primaryColor: item.chroma.primaryColor,
      isTenK: item.chroma.isTenK,
    });
  }

  if (st.includeTenK && !chromaState.includeTenK) {
    chromaState.includeTenK = true;
  }
  renderTab();
  showToast(`已智能挑选 ${chromaState.cart.size} 款炫彩（共 ${fmtBe(cost)} 蓝精粹），请在右侧核对后下单`);
}

// ------------------------------------------------------------------ 下单与轮询
function openChromaConfirm() {
  if (!chromaState.cart.size || chromaState.job || chromaState.loading || chromaState.needsOrderRefresh) return;
  chromaState.confirmOpen = true;
  renderTab();
}

function closeChromaConfirm() {
  chromaState.confirmOpen = false;
  renderTab();
}

async function _finishChromaJob(st) {
  if (!chromaState.job) return;
  const results = Array.isArray(st.results) ? st.results : [];
  for (const result of results) {
    if (result.status !== "ok") continue;
    const id = Number(result.id);
    chromaState.cart.delete(id);
    chromaState.confirmedBought.add(id);
  }
  // Failed, skipped and not-yet-sent items stay selected if the refreshed
  // catalog still allows them. Nothing is sent automatically a second time.
  chromaState.job = null;
  chromaState.lastReceipt = {
    succeeded: st.succeeded || 0,
    failed: st.failed || 0,
    skipped: st.skipped || 0,
    stopped: !!st.stopped,
    error: st.error || "",
    estimatedBalance: st.succeeded > 0 && typeof st.balance === "number" ? st.balance : null,
    results,
  };
  chromaState.needsOrderRefresh = true;
  if (st.succeeded > 0 && typeof st.balance === "number" && chromaState.data?.wallet) {
    chromaState.data.wallet.blueEssence = st.balance;
  }
  if (chromaState.data) {
    _reconcileChromaInventory(chromaState.data);
    _rebuildChromaIndexes(chromaState.data);
  }
  if (state.tab === "chroma") renderTab();
  showToast(st.error || `购买结束：成功 ${st.succeeded || 0}，失败 ${st.failed || 0}，跳过 ${st.skipped || 0}`);
  // Unsuccessful orders shouldn't trap the page behind a full catalog read.
  // Checkout stays blocked until the user refreshes and can verify the result.
  if (st.succeeded > 0 && !st.error) await loadChromaStore(true);
}

function _ensureChromaJobPolling() {
  if (chromaState.pollTimer) return;
  const epoch = chromaState.scanEpoch;
  let misses = 0;
  const tick = async () => {
    if (epoch !== chromaState.scanEpoch || !chromaState.job) return;
    try {
      const st = await _chromaReadWithDeadline(api().chroma_purchase_status(), 5000, "订单状态读取超时");
      if (epoch !== chromaState.scanEpoch || !chromaState.job) return;
      if (st && typeof st.running === "boolean") {
        if (!st.running) {
          chromaState.pollTimer = null;
          await _finishChromaJob(st);
          return;
        }
        misses = 0;
        chromaState.job = st;
        if (state.tab === "chroma") _refreshCartPanelOnly();
      } else {
        misses += 1;
      }
    } catch (_) { misses += 1; }
    if (epoch !== chromaState.scanEpoch || !chromaState.job) return;
    if (misses >= 3) {
      chromaState.pollTimer = null;
      chromaState.job = {...chromaState.job, statusPaused: true};
      if (state.tab === "chroma") _refreshCartPanelOnly();
      return;
    }
    chromaState.pollTimer = setTimeout(tick, 450);
  };
  chromaState.pollTimer = setTimeout(tick, 450);
}

async function confirmChromaPurchase() {
  if (!chromaState.confirmOpen || chromaState.job || chromaState.loading || chromaState.needsOrderRefresh) return;
  const epoch = chromaState.scanEpoch;
  const items = Array.from(chromaState.cart.values());
  chromaState.confirmOpen = false;
  chromaState.lastReceipt = null;
  if (!items.length) {
    renderTab();
    return;
  }
  const balance = (chromaState.data && chromaState.data.wallet && chromaState.data.wallet.blueEssence) || 0;
  chromaState.job = {
    running: true,
    stopped: false,
    phase: "verifying",
    total: items.length,
    completed: 0,
    succeeded: 0,
    failed: 0,
    skipped: 0,
    balance,
    current: null,
    results: [],
    error: "",
  };
  renderTab();
  try {
    const r = await api().chroma_start_purchase(items);
    if (epoch !== chromaState.scanEpoch) return;
    if (!r?.ok || typeof r.status?.running !== "boolean") {
      chromaState.job = null;
      _refreshCartPanelOnly();
      showToast((r && r.error) || "启动购买任务失败");
      return;
    }
    if (!r.status.running) {
      await _finishChromaJob(r.status);
      return;
    }
    chromaState.job = r.status;
    _refreshCartPanelOnly();
    _ensureChromaJobPolling();
  } catch (e) {
    if (epoch !== chromaState.scanEpoch) return;
    chromaState.job = null;
    _refreshCartPanelOnly();
    showToast((e && e.message) || "启动购买任务失败");
  }
}

async function stopChromaPurchase() {
  const epoch = chromaState.scanEpoch;
  try {
    const st = await api().chroma_stop_purchase();
    if (epoch !== chromaState.scanEpoch || !chromaState.job) return;
    if (st && st.running) {
      chromaState.job = st;
      _refreshCartPanelOnly();
    }
    showToast("正在停止，将在当前这一单完成后结束");
  } catch (_) {}
}

function dismissChromaReceipt() {
  chromaState.lastReceipt = null;
  _refreshCartPanelOnly();
}

async function openChromaHistory() {
  chromaState.historyOpen = true;
  chromaState.historyLoading = true;
  renderTab();
  try {
    const r = await api().chroma_purchase_history(60);
    chromaState.historyList = (r && r.items) || [];
  } catch (_) {
    chromaState.historyList = [];
  } finally {
    chromaState.historyLoading = false;
    if (state.tab === "chroma") renderTab();
  }
}

function closeChromaHistory() {
  chromaState.historyOpen = false;
  renderTab();
}


/* ================================================================ 蓝精粹分解（英雄碎片批量分解 & 符石合成） */
async function loadLootDisenchant(force = false) {
  const ds = chromaState.disenchant;
  if (ds.loading || (!force && ds.data)) return;
  ds.loading = true;
  ds.error = "";
  if (state.tab === "chroma" && chromaState.subTab === "disenchant") renderTab();
  try {
    const r = await api().lcu_get_loot_disenchant();
    if (r && r.ok) {
      ds.data = r;
      ds.error = "";
      if (chromaState.data && chromaState.data.wallet && typeof r.walletBe === "number") {
        chromaState.data.wallet.blueEssence = r.walletBe;
      }
    } else {
      ds.error = (r && r.error) || "读取战利品背包失败";
    }
  } catch (e) {
    ds.error = (e && e.message) || "读取战利品背包失败";
  } finally {
    ds.loading = false;
    if (state.tab === "chroma" && chromaState.subTab === "disenchant") renderTab();
  }
}

function _getDisenchantCandidates() {
  const ds = chromaState.disenchant;
  const shards = (ds.data && ds.data.shards) ? ds.data.shards : [];
  const kw = String(ds.search || "").trim().toLowerCase();
  const keep = Math.max(0, Number(ds.keepCount || 0));
  const out = [];
  for (const s of shards) {
    if (ds.onlyOwned && !s.owned) continue;
    if (kw && !String(s.name || "").toLowerCase().includes(kw) && !String(s.championId || "").includes(kw)) continue;
    const sellCount = Math.max(0, Number(s.count || 0) - keep);
    out.push({
      ...s,
      sellCount,
      sellBe: sellCount * Number(s.disenchantValue || 0),
    });
  }
  return out;
}

function setDisenchantKeep(n) {
  chromaState.disenchant.keepCount = Math.max(0, Math.min(2, Number(n) || 0));
  if (state.tab === "chroma" && chromaState.subTab === "disenchant") renderTab();
}

function toggleDisenchantOnlyOwned() {
  chromaState.disenchant.onlyOwned = !chromaState.disenchant.onlyOwned;
  if (state.tab === "chroma" && chromaState.subTab === "disenchant") renderTab();
}

function onDisenchantSearch(val) {
  chromaState.disenchant.search = val || "";
  const wrap = document.getElementById("disenchant-grid-wrap");
  if (wrap) wrap.innerHTML = _renderDisenchantGridHtml();
}

function openDisenchantConfirm() {
  const cands = _getDisenchantCandidates().filter((x) => x.sellCount > 0);
  if (!cands.length) {
    showToast("当前筛选下没有可分解的多余英雄碎片");
    return;
  }
  chromaState.disenchant.confirmOpen = true;
  renderTab();
}

function closeDisenchantConfirm() {
  chromaState.disenchant.confirmOpen = false;
  renderTab();
}

async function confirmDisenchantShards() {
  const ds = chromaState.disenchant;
  if (ds.busy) return;
  const cands = _getDisenchantCandidates().filter((x) => x.sellCount > 0);
  if (!cands.length) {
    ds.confirmOpen = false;
    renderTab();
    return;
  }
  ds.busy = true;
  ds.confirmOpen = false;
  renderTab();
  try {
    const payload = cands.map((x) => ({
      lootName: x.lootName,
      count: x.sellCount,
      disenchantValue: x.disenchantValue,
    }));
    const r = await api().lcu_disenchant_shards(payload);
    if (r && r.ok) {
      ds.lastResult = r;
      if (chromaState.data && chromaState.data.wallet && typeof r.walletBe === "number") {
        chromaState.data.wallet.blueEssence = r.walletBe;
      }
      showToast(`分解完成：处理 ${r.totalShards || 0} 个碎片，预计获得 +${fmtBe(r.totalBeGained || 0)} 蓝色精粹`);
      ds.data = null;
      await loadLootDisenchant(true);
    } else {
      showToast((r && r.error) || "批量分解失败");
    }
  } catch (e) {
    showToast((e && e.message) || "批量分解失败");
  } finally {
    ds.busy = false;
    if (state.tab === "chroma" && chromaState.subTab === "disenchant") renderTab();
  }
}

async function doForgeKeyFragments() {
  const ds = chromaState.disenchant;
  if (ds.busy) return;
  ds.busy = true;
  renderTab();
  try {
    const r = await api().lcu_forge_key_fragments();
    if (r && r.ok) {
      showToast(`已合成 ${r.keysForged || 0} 把海克斯科技钥匙（剩余碎片 ${r.remainingFragments || 0}）`);
      ds.data = null;
      await loadLootDisenchant(true);
    } else {
      showToast((r && r.error) || "合成符石失败");
    }
  } catch (e) {
    showToast((e && e.message) || "合成符石失败");
  } finally {
    ds.busy = false;
    if (state.tab === "chroma" && chromaState.subTab === "disenchant") renderTab();
  }
}

function _renderDisenchantGridHtml() {
  const cands = _getDisenchantCandidates();
  if (!cands.length) {
    return `
      <div class="chroma-empty-card">
        <div class="chroma-empty-title">暂无符合条件的英雄碎片</div>
        <div class="chroma-empty-sub">可尝试取消「仅拆已拥有英雄」或清空搜索词，或点击「刷新碎片」重新扫描背包。</div>
      </div>`;
  }
  return `
    <div class="disenchant-grid">
      ${cands.map((s) => `
        <div class="disenchant-card ${s.sellCount > 0 ? "is-sellable" : ""}">
          ${s.tilePath ? `<img class="disenchant-av" src="${esc(lcuAssetUrl(s.tilePath))}" alt="" loading="lazy" />` : `<div class="disenchant-av placeholder"></div>`}
          <div class="disenchant-info">
            <div class="disenchant-name">
              <span>${esc(s.name)}</span>
              <span class="disenchant-tag ${s.owned ? "owned" : ""}">${s.owned ? "已拥有" : "未拥有"}</span>
            </div>
            <div class="disenchant-meta mono">持有 ${s.count} 个 · 单价 ${fmtBe(s.disenchantValue)} BE</div>
          </div>
          <div class="disenchant-right">
            ${s.sellCount > 0
              ? `<span class="disenchant-gain mono">拆 ${s.sellCount} → +${fmtBe(s.sellBe)}</span>`
              : `<span class="disenchant-keep">保留中</span>`}
          </div>
        </div>
      `).join("")}
    </div>`;
}

function _renderDisenchantViewHtml() {
  const ds = chromaState.disenchant;
  if (ds.loading && !ds.data) {
    return `
      <div class="chroma-empty-card">
        <div class="chroma-spinner"></div>
        <div class="chroma-empty-title">正在读取战利品背包…</div>
        <div class="chroma-empty-sub">统计可分解的英雄碎片与海克斯符石碎片</div>
      </div>`;
  }
  if (ds.error && !ds.data) {
    return `
      <div class="chroma-empty-card">
        <div class="chroma-empty-title">无法读取战利品背包</div>
        <div class="chroma-empty-sub">${esc(ds.error)}</div>
        <button class="btn btn-accent btn-sm" onclick="loadLootDisenchant(true)">重试</button>
      </div>`;
  }
  const d = ds.data || { shards: [], totalShardCount: 0, totalBeValue: 0, keyFragments: 0, craftableKeys: 0 };
  const cands = _getDisenchantCandidates().filter((x) => x.sellCount > 0);
  const sellTotalCount = cands.reduce((a, b) => a + b.sellCount, 0);
  const sellTotalBe = cands.reduce((a, b) => a + b.sellBe, 0);

  return `
    <div class="disenchant-bar">
      <div class="disenchant-summary">
        <span class="pill">英雄碎片 ${d.totalShardCount || 0} 个（总计 ${fmtBe(d.totalBeValue || 0)} BE）</span>
        <span class="pill ok">本次可拆 ${sellTotalCount} 个 → +${fmtBe(sellTotalBe)} BE</span>
        <span class="pill gold">符石碎片 ${d.keyFragments || 0}（可合 ${d.craftableKeys || 0} 把钥匙）</span>
      </div>
      <div class="disenchant-actions">
        <input class="input" style="height:32px;width:170px;" value="${esc(ds.search)}" placeholder="搜索英雄名…" oninput="onDisenchantSearch(this.value)" />
        <label class="chroma-toggle ${ds.onlyOwned ? "active" : ""}" onclick="toggleDisenchantOnlyOwned()">
          <span>仅拆已拥有英雄</span>
        </label>
        <div class="seg-group" title="每个英雄保留的碎片数量，防止误拆升熟练度">
          ${[0, 1, 2].map((n) => `<button type="button" class="seg-pill ${Number(ds.keepCount) === n ? "active" : ""}" onclick="setDisenchantKeep(${n})">留 ${n} 个</button>`).join("")}
        </div>
        ${(d.craftableKeys || 0) > 0 ? `<button class="btn btn-sm" onclick="doForgeKeyFragments()" ${ds.busy ? "disabled" : ""}>合成钥匙 (${d.craftableKeys})</button>` : ""}
        <button class="btn btn-sm" onclick="loadLootDisenchant(true)" ${ds.loading || ds.busy ? "disabled" : ""}>刷新碎片</button>
        <button class="btn btn-gold btn-sm" onclick="openDisenchantConfirm()" ${ds.busy || sellTotalCount <= 0 ? "disabled" : ""}>${ds.busy ? "分解中…" : `一键分解 (+${fmtBe(sellTotalBe)})`}</button>
      </div>
    </div>
    <div id="disenchant-grid-wrap">
      ${_renderDisenchantGridHtml()}
    </div>`;
}

function _renderDisenchantConfirmHtml() {
  const cands = _getDisenchantCandidates().filter((x) => x.sellCount > 0);
  const cnt = cands.reduce((a, b) => a + b.sellCount, 0);
  const be = cands.reduce((a, b) => a + b.sellBe, 0);
  return `
    <div class="chroma-modal-bg" onclick="if(event.target===this)closeDisenchantConfirm()">
      <div class="chroma-modal">
        <div class="chroma-modal-title">确认批量分解英雄碎片</div>
        <div class="chroma-modal-stat"><span>涉及英雄种类</span><b>${cands.length} 个</b></div>
        <div class="chroma-modal-stat"><span>分解碎片总数</span><b>${cnt} 个</b></div>
        <div class="chroma-modal-stat"><span>每英雄保留</span><b>${chromaState.disenchant.keepCount} 个</b></div>
        <div class="chroma-modal-stat"><span>预计获得蓝色精粹</span><b class="cyan">+${fmtBe(be)} BE</b></div>
        <div class="chroma-modal-actions">
          <button class="btn" onclick="closeDisenchantConfirm()">取消</button>
          <button class="btn btn-gold" onclick="confirmDisenchantShards()">确认分解</button>
        </div>
      </div>
    </div>`;
}
