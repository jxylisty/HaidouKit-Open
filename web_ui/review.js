/* 单局复盘与多局 ELO 页面 */
const matchReview = {
  list: null, detail: null, gameId: "", perspective: "", playerIndex: null,
  compareIndex: null, view: "bars",
  team: null, query: "", metric: "damage", fetchingScores: false,
};
const eloAnalysis = { window: 50, mode: "all", diffMode: "valid", data: null, fetching: false };
let analysisSyncing = false;

const reviewMetrics = {
  damage: ["对英雄伤害", "var(--cyan)"],
  damageTaken: ["承受伤害", "var(--blue)"],
  healShield: ["治疗与护盾", "var(--ok)"],
  ccTime: ["控制敌人（秒）", "var(--gold)"],
  gold: ["获得金币", "var(--gold)"],
  damagePer1kGold: ["每千金伤害", "var(--gold-bright)"],
  physDamage: ["物理伤害", "#ff9b4a"],
  magicDamage: ["魔法伤害", "#b784ff"],
  trueDamage: ["真实伤害", "#e8f1fa"],
  allDamage: ["全目标总伤害", "var(--gold)"],
  damageMitigated: ["自身减伤", "#7b93ff"],
  heal: ["总治疗", "var(--ok)"],
  healTeam: ["队友治疗", "var(--ok)"],
  shieldTeam: ["队友护盾", "var(--cyan)"],
  ccTotal: ["累计控制（秒）", "var(--gold)"],
  cs: ["补刀", "var(--dim)"],
};

const reviewQuickMetricKeys = ["damage", "damageTaken", "healShield", "ccTime", "gold", "damagePer1kGold"];
const reviewExtraMetricKeys = Object.keys(reviewMetrics).filter((k) => !reviewQuickMetricKeys.includes(k));

const analysisNumber = (value) => Number.isFinite(value) ? value.toLocaleString("zh-CN") : "—";
const analysisCompact = (value) => {
  if (!Number.isFinite(value)) return "—";
  if (Math.abs(value) >= 10000) return `${(value / 1000).toFixed(1)}k`;
  return value.toLocaleString("zh-CN");
};
const analysisPercent = (value) => Number.isFinite(value) ? `${value.toFixed(1)}%` : "—";
const analysisSigned = (value) => Number.isFinite(value) ? `${value > 0 ? "+" : ""}${value.toFixed(1)}` : "—";
const reviewSide = (team) => team === 100 ? "蓝方" : team === 200 ? "红方" : "";
const reviewOutcome = (win) => win === true ? "胜利" : win === false ? "失败" : "结果缺失";

function reviewRowMetricValue(row, key) {
  if (!row) return null;
  if (key === "healShield") return row.healShield ?? null;
  if (key === "damagePer1kGold") return row.damagePer1kGold ?? null;
  return row.stats?.[key] ?? null;
}

function analysisAvatar(url, cls = "avatar-34") {
  return url ? `<img class="${cls}" src="${esc(url)}" alt="" onerror="this.hidden=true">` : "";
}

function invalidateAnalysisHistory() {
  matchReview.list = null;
  matchReview.detail = null;
  eloAnalysis.data = null;
  if (typeof invalidateRecapCache === "function") invalidateRecapCache();
}

async function refreshAnalysisHistory(count) {
  if (analysisSyncing) return;
  analysisSyncing = true;
  renderTab();
  setStatus("正在同步客户端战绩…", "warn");
  try {
    const result = await api().review_sync_deep(count);
    if (!result?.ok) throw new Error(result?.error || "同步失败");
    state.historyStats = result.stats;
    invalidateAnalysisHistory();
    state.historyInitDone = false;
    const message = result.offline ? "客户端未连接，已读取本地缓存" : `同步完成，写入 ${result.added} 局`;
    setStatus(message, result.offline ? "warn" : "ok");
    showToast(message);
  } catch (error) {
    setStatus("战绩同步失败", "bad");
    showToast(error.message);
  } finally {
    analysisSyncing = false;
    if (state.tab === "review" || state.tab === "elo" || state.tab === "history") renderTab();
  }
}

function deepReviewFromHistory(gameId, perspective = "") {
  matchReview.gameId = String(gameId);
  matchReview.perspective = perspective;
  matchReview.playerIndex = null;
  matchReview.compareIndex = null;
  matchReview.team = null;
  matchReview.query = "";
  matchReview.metric = "damage";
  switchTab("review");
}

function stepReviewMatch(delta) {
  const matches = matchReview.list?.matches || [];
  if (!matches.length) return;
  const currentId = String(matchReview.gameId || matches[0]?.gameId || "");
  const idx = matches.findIndex((m) => String(m.gameId) === currentId);
  const nextIdx = idx < 0 ? 0 : idx + delta;
  if (nextIdx >= 0 && nextIdx < matches.length) {
    deepReviewFromHistory(matches[nextIdx].gameId, matchReview.perspective);
  }
}

function ensureReviewKeyboard() {
  if (typeof window === "undefined" || window._reviewKeybound) return;
  window._reviewKeybound = true;
  window.addEventListener("keydown", (event) => {
    if (state.tab !== "review" || !matchReview.detail?.rows?.length) return;
    const tag = document.activeElement?.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const total = matchReview.detail.rows.length;
    const cur = matchReview.playerIndex ?? 0;
    const next = event.key === "ArrowRight" ? (cur + 1) % total : (cur - 1 + total) % total;
    event.preventDefault();
    selectReviewPlayer(next, false);
  });
}

function reviewMatchLabel(match) {
  const date = fmtMatchTime(match.gameCreation).short;
  return [date, match.championName, reviewOutcome(match.win), match.queueName].filter(Boolean).join(" · ");
}

async function renderMatchReview(box, seq) {
  ensureReviewKeyboard();
  const matches = matchReview.list?.matches || [];
  const currentId = matchReview.gameId || String(matches[0]?.gameId ?? "");
  const curIdx = matches.findIndex((m) => String(m.gameId) === String(currentId));
  const hasPrev = curIdx >= 0 && curIdx + 1 < matches.length;
  const hasNext = curIdx > 0;
  const missingCount = matchReview.detail?.missingScorePuuids?.length || 0;

  box.innerHTML = `
    <div class="page-head review-head">
      <div class="review-head-left">
        <h2 class="page-title">单局复盘</h2>
        <div id="match-review-picker" class="review-match-nav">
          ${matches.length ? `
            <button class="btn review-step-btn" title="上一局（更早）" onclick="stepReviewMatch(1)" ${hasPrev ? "" : "disabled"}>&lsaquo;</button>
            <select id="match-review-game" class="select review-match-select" aria-label="选择复盘对局" onchange="deepReviewFromHistory(this.value)">
              ${!matches.some((m) => String(m.gameId) === String(currentId)) && currentId ? `<option selected value="${esc(currentId)}">选中场次 · ${esc(currentId)}</option>` : ""}
              ${matches.map((m) => `<option value="${esc(m.gameId)}" ${String(m.gameId) === String(currentId) ? "selected" : ""}>${esc(reviewMatchLabel(m))}</option>`).join("")}
            </select>
            <button class="btn review-step-btn" title="下一局（更新）" onclick="stepReviewMatch(-1)" ${hasNext ? "" : "disabled"}>&rsaquo;</button>
          ` : ""}
        </div>
      </div>
      <div class="toolbar">
        <button class="btn" onclick="switchTab('history')">战绩查询</button>
        <button class="btn btn-accent" onclick="refreshAnalysisHistory(30)" ${analysisSyncing ? "disabled" : ""}>${analysisSyncing ? "同步中…" : "同步近期战绩"}</button>
      </div>
    </div>
    <div id="match-review-body" class="analysis-stack" aria-live="polite"></div>
  `;
  const body = box.querySelector("#match-review-body");
  try {
    if (!matchReview.list) {
      body.innerHTML = '<div class="card analysis-empty">正在读取缓存战绩…</div>';
      const list = await api().review_recent_games();
      if (seq !== state._renderSeq) return;
      if (!list?.ok) throw new Error(list?.error || "读取缓存失败");
      matchReview.list = list;
      const loadedMatches = list.matches || [];
      const firstId = matchReview.gameId || String(loadedMatches[0]?.gameId ?? "");
      if (loadedMatches.length) {
        const idx = loadedMatches.findIndex((m) => String(m.gameId) === String(firstId));
        const picker = box.querySelector("#match-review-picker");
        if (picker) {
          picker.innerHTML = `
            <button class="btn review-step-btn" title="上一局（更早）" onclick="stepReviewMatch(1)" ${idx >= 0 && idx + 1 < loadedMatches.length ? "" : "disabled"}>&lsaquo;</button>
            <select id="match-review-game" class="select review-match-select" aria-label="选择复盘对局" onchange="deepReviewFromHistory(this.value)">
              ${!loadedMatches.some((m) => String(m.gameId) === String(firstId)) && firstId ? `<option selected value="${esc(firstId)}">选中场次 · ${esc(firstId)}</option>` : ""}
              ${loadedMatches.map((m) => `<option value="${esc(m.gameId)}" ${String(m.gameId) === String(firstId) ? "selected" : ""}>${esc(reviewMatchLabel(m))}</option>`).join("")}
            </select>
            <button class="btn review-step-btn" title="下一局（更新）" onclick="stepReviewMatch(-1)" ${idx > 0 ? "" : "disabled"}>&rsaquo;</button>
          `;
          if (typeof enhanceSelects === "function") enhanceSelects(picker);
        }
      }
    }
    const latestMatches = matchReview.list.matches || [];
    const gameId = matchReview.gameId || String(latestMatches[0]?.gameId ?? "");
    if (!gameId) {
      body.innerHTML = '<div class="card analysis-empty">暂无可复盘对局。连接客户端后同步近期战绩。</div>';
      return;
    }
    if (String(matchReview.detail?.match.matchId) !== gameId) {
      body.innerHTML = '<div class="card analysis-empty">正在读取本局结算…</div>';
      const detail = await api().review_from_game(gameId);
      if (seq !== state._renderSeq) return;
      if (!detail?.ok) throw new Error(detail?.error || "读取本局结算失败");
      if (!matchReview.gameId) matchReview.playerIndex = null;
      matchReview.detail = detail;
    }
    renderMatchReviewDetail(body, matchReview.detail);
  } catch (error) {
    if (seq !== state._renderSeq) return;
    body.innerHTML = `<div class="card analysis-empty">${esc(error.message)} <button class="btn" onclick="renderTab()">重试</button></div>`;
  }
}

function reviewRosterTileHtml(row, index, isActive, isArena) {
  const badge = row.eloTag?.startsWith("MVP") ? "MVP" : row.eloTag?.startsWith("SVP") ? "SVP"
    : (isArena && row.subteamPlacement ? `#${row.subteamPlacement}` : "");
  const badgeCls = badge === "MVP" ? "is-mvp" : badge === "SVP" ? "is-svp" : badge === "#1" ? "is-mvp" : "";
  const kda = [row.stats.kills, row.stats.deaths, row.stats.assists].map(analysisNumber).join("/");
  const tip = `${row.championName} · ${row.name} · ${kda}${row.perfScore != null ? ` · 评分 ${row.perfScore}` : ""}`;
  return `
    <button type="button" class="review-roster-tile ${isActive ? "active" : ""}" data-side="${row.teamId ?? ""}"
      title="${esc(tip)}" aria-pressed="${isActive}" onclick="selectReviewPlayer(${index}, false)">
      ${row.iconUrl ? `<img src="${esc(row.iconUrl)}" alt="${esc(row.championName)}" onerror="this.hidden=true">` : `<span class="review-tile-fallback">${esc((row.championName || "?").slice(0, 2))}</span>`}
      ${badge ? `<span class="review-tile-badge ${badgeCls}">${esc(badge)}</span>` : ""}
      <span class="review-tile-name">${esc(row.championName)}</span>
      <span class="review-tile-tier" style="background:${esc(row.tierColor || "transparent")}"></span>
    </button>`;
}

function renderMatchBanner(detail) {
  const { match, rows, teams, elo } = detail;
  const date = fmtMatchTime(match.gameCreation).full;
  const seconds = match.durationSeconds;
  const duration = seconds > 0 ? `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒` : "时长缺失";

  if (teams.length === 2) {
    const blue = teams.find((t) => t.teamId === 100) || teams[0];
    const red = teams.find((t) => t.teamId === 200) || teams[1];
    const blueRows = rows.map((r, i) => ({ r, i })).filter(({ r }) => r.teamId === 100);
    const redRows = rows.map((r, i) => ({ r, i })).filter(({ r }) => r.teamId === 200);
    const blueExp = elo?.blueExpectedWin;
    return `
      <section class="card review-banner" id="review-banner">
        <div class="review-banner-team is-blue">
          <div class="review-banner-side">
            <span class="review-side-badge" data-side="100">蓝方 ${reviewOutcome(blue?.win)}</span>
            ${blue?.totals?.avgScore != null ? `<span class="analysis-note mono">均分 ${blue.totals.avgScore}</span>` : ""}
          </div>
          <div class="review-roster-strip">
            ${blueRows.map(({ r, i }) => reviewRosterTileHtml(r, i, i === matchReview.playerIndex, false)).join("")}
          </div>
        </div>
        <div class="review-banner-center">
          <div class="review-score-vs mono">
            <span style="color:var(--blue)">${analysisNumber(blue?.totals?.kills)}</span>
            <small>:</small>
            <span style="color:var(--red)">${analysisNumber(red?.totals?.kills)}</span>
          </div>
          <div class="review-banner-mode">${esc(match.gameMode)}</div>
          <div class="analysis-note">${esc([duration, date].filter(Boolean).join(" · "))}</div>
          ${blueExp != null ? `
            <div class="review-exp-wrap" title="赛前模型预期胜率：蓝方 ${blueExp.toFixed(1)}% vs 红方 ${(100 - blueExp).toFixed(1)}%">
              <div class="split-bar-track"><div class="split-bar-blue" style="width:${blueExp}%"></div><span class="split-bar-mid"></span></div>
              <div class="review-exp-labels mono"><span style="color:var(--blue)">${blueExp.toFixed(1)}%</span><span>赛前预期</span><span style="color:var(--red)">${(100 - blueExp).toFixed(1)}%</span></div>
            </div>` : ""}
        </div>
        <div class="review-banner-team is-red">
          <div class="review-banner-side">
            <span class="review-side-badge" data-side="200">红方 ${reviewOutcome(red?.win)}</span>
            ${red?.totals?.avgScore != null ? `<span class="analysis-note mono">均分 ${red.totals.avgScore}</span>` : ""}
          </div>
          <div class="review-roster-strip">
            ${redRows.map(({ r, i }) => reviewRosterTileHtml(r, i, i === matchReview.playerIndex, false)).join("")}
          </div>
        </div>
      </section>`;
  }

  const ordered = rows.map((r, i) => ({ r, i }))
    .sort((a, b) => (a.r.subteamPlacement ?? 99) - (b.r.subteamPlacement ?? 99));
  return `
    <section class="card review-banner review-banner-arena" id="review-banner">
      <div class="review-arena-head">
        <div>
          <h3 class="analysis-match-title">${esc(match.gameMode)}</h3>
          <div class="analysis-note">${esc([duration, date, `${rows.length} 名玩家`, `对局 ${match.matchId}`].filter(Boolean).join(" · "))}</div>
        </div>
        <div class="analysis-note">点击下方英雄头像切换复盘视角</div>
      </div>
      <div class="review-roster-strip is-arena">
        ${ordered.map(({ r, i }) => reviewRosterTileHtml(r, i, i === matchReview.playerIndex, true)).join("")}
      </div>
    </section>`;
}

function awardEmblemSvg(key) {
  const icons = {
    damage: '<path d="M14.5 17.5L3 6V3h3l11.5 11.5"/><path d="M13 19l6-6"/><path d="M16 16l4 4"/>',
    tank: '<path d="M12 3l7 3v5c0 5-3.5 8.5-7 10-3.5-1.5-7-5-7-10V6l7-3z"/>',
    cc: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    support: '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
    efficiency: '<circle cx="12" cy="12" r="8"/><path d="M12 8v8M9.5 10.5h4a1.5 1.5 0 0 1 0 3h-3a1.5 1.5 0 0 0 0 3h4"/>',
  };
  return `<svg class="review-award-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[key] || icons.damage}</svg>`;
}

function renderTeamClashAndInsights(detail) {
  const { teams, elo, awards } = detail;
  const hasTeams = teams.length === 2;
  const blue = hasTeams ? (teams.find((t) => t.teamId === 100) || teams[0])?.totals || {} : {};
  const red = hasTeams ? (teams.find((t) => t.teamId === 200) || teams[1])?.totals || {} : {};

  const clashRows = [
    ["总击杀", blue.kills, red.kills, analysisNumber],
    ["对英雄伤害", blue.damage, red.damage, analysisCompact],
    ["承受伤害", blue.damageTaken, red.damageTaken, analysisCompact],
    ["治疗与护盾", blue.healShield, red.healShield, analysisCompact],
    ["控制时长(秒)", blue.ccTime, red.ccTime, analysisNumber],
    ["获得金币", blue.gold, red.gold, analysisCompact],
  ];

  const clashCard = hasTeams ? `
    <section class="card">
      <div class="analysis-section-head">
        <h3 class="card-title">蓝红阵营对抗</h3>
        <span class="analysis-note">左蓝右红 · 高亮为占优方</span>
      </div>
      <div class="review-butterfly-list">
        ${clashRows.map(([label, bv, rv, fmt]) => {
          const bOk = Number.isFinite(bv), rOk = Number.isFinite(rv);
          const max = Math.max(1, bOk ? bv : 0, rOk ? rv : 0);
          const bPct = bOk ? Math.max(4, (bv * 100) / max) : 0;
          const rPct = rOk ? Math.max(4, (rv * 100) / max) : 0;
          const bLead = bOk && rOk && bv > rv;
          const rLead = bOk && rOk && rv > bv;
          return `
            <div class="review-butterfly-row">
              <div class="review-bf-side is-blue">
                <span class="mono ${bLead ? "is-lead" : ""}">${fmt(bv)}</span>
                <div class="review-bf-track"><span style="width:${bPct}%"></span></div>
              </div>
              <div class="review-bf-label">${label}</div>
              <div class="review-bf-side is-red">
                <div class="review-bf-track"><span style="width:${rPct}%"></span></div>
                <span class="mono ${rLead ? "is-lead" : ""}">${fmt(rv)}</span>
              </div>
            </div>`;
        }).join("")}
      </div>
    </section>` : "";

  const sevCls = elo?.fairnessSeverity || "dim";
  const insightsCard = `
    <section class="card">
      <div class="analysis-section-head">
        <h3 class="card-title">本局看点与高光</h3>
        ${elo ? `<span class="mini-tag ${sevCls === "ok" ? "ok" : sevCls === "bad" ? "danger" : sevCls === "warn" ? "warn" : "mute"}">${esc(elo.fairnessLabel)}</span>` : ""}
      </div>
      ${elo ? `<div class="review-elo-note">${esc(elo.fairnessDesc)}</div>` : ""}
      ${elo?.smurfAlert ? `<div class="review-smurf-alert">${esc(elo.smurfAlert)}</div>` : ""}
      ${awards?.length ? `
        <div class="review-awards-grid">
          ${awards.map((a) => `
            <button type="button" class="review-award-card ${a.playerIndex === matchReview.playerIndex ? "active" : ""}"
              onclick="selectReviewPlayer(${a.playerIndex}, true)">
              <div class="review-award-top">
                ${awardEmblemSvg(a.key)}
                <span>${esc(a.label)}</span>
              </div>
              <div class="review-award-body">
                ${analysisAvatar(a.iconUrl, "avatar-28")}
                <div class="review-award-meta">
                  <b>${esc(a.championName)}</b>
                  <span class="mono">${esc(a.valueText)}</span>
                </div>
              </div>
            </button>`).join("")}
        </div>` : '<div class="analysis-empty">本局暂无高光统计</div>'}
    </section>`;

  return `<div class="${hasTeams ? "review-overview-grid" : ""}">${clashCard}${insightsCard}</div>`;
}

function renderPerfGaugeSvg(score) {
  const val = Number.isFinite(score) ? Math.max(0, Math.min(100, score)) : 0;
  const r = 24;
  const c = 2 * Math.PI * r;
  const dash = (val / 100) * c;
  const color = val >= 80 ? "#f0b941" : val >= 65 ? "var(--cyan)" : "var(--dim)";
  return `
    <div class="review-perf-ring" title="综合表现分：融合 KDA、参团、输出、承伤、治疗护盾与控制">
      <svg viewBox="0 0 60 60" width="60" height="60" aria-label="综合评分 ${val}">
        <circle cx="30" cy="30" r="${r}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="5"/>
        <circle cx="30" cy="30" r="${r}" fill="none" stroke="${color}" stroke-width="5" stroke-linecap="round"
          stroke-dasharray="${dash.toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 30 30)"/>
        <text x="30" y="31" text-anchor="middle" dominant-baseline="central" fill="${color}" font-size="14" font-weight="800" class="mono">${Number.isFinite(score) ? score.toFixed(0) : "—"}</text>
      </svg>
      <span>综合评分</span>
    </div>`;
}

function renderReviewRadarSvg(row, rows, compareRow) {
  const dims = [
    ["输出", (r) => r.stats.damage ?? 0],
    ["承伤", (r) => r.effectiveTank ?? r.stats.damageTaken ?? 0],
    ["参团", (r) => r.contribution?.killParticipation ?? 0],
    ["生存", (r) => r.kda ?? 0],
    ["控制", (r) => r.stats.ccTime ?? 0],
    ["辅助", (r) => r.healShield ?? 0],
  ];
  const maxes = dims.map(([, fn]) => Math.max(1, ...rows.map(fn)));
  const avgNorms = dims.map(([, fn], i) => {
    const sum = rows.reduce((s, r) => s + fn(r), 0);
    return Math.min(100, Math.round((sum / Math.max(1, rows.length)) * 100 / maxes[i]));
  });
  const norm = (target) => dims.map(([, fn], i) => Math.max(8, Math.min(100, Math.round(fn(target) * 100 / maxes[i]))));
  const playerNorms = norm(row);
  const baseNorms = compareRow ? norm(compareRow) : avgNorms;

  const cx = 132, cy = 104, radius = 72;
  const pt = (idx, pct) => {
    const ang = -Math.PI / 2 + (idx * Math.PI * 2) / 6;
    const rad = (radius * pct) / 100;
    return [cx + rad * Math.cos(ang), cy + rad * Math.sin(ang)];
  };
  const poly = (vals) => vals.map((v, i) => pt(i, v).map((n) => n.toFixed(1)).join(",")).join(" ");
  const rings = [33, 66, 100].map((lvl) => `<polygon points="${poly(Array(6).fill(lvl))}" class="review-radar-grid"/>`).join("");
  const spokes = dims.map(([label], i) => {
    const [x2, y2] = pt(i, 100);
    const [lx, ly] = pt(i, 121);
    return `<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" class="review-radar-spoke"/>
      <text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle" dominant-baseline="central">${label}</text>`;
  }).join("");
  const dots = playerNorms.map((v, i) => {
    const [dx, dy] = pt(i, v);
    return `<circle cx="${dx.toFixed(1)}" cy="${dy.toFixed(1)}" r="3.5" fill="var(--cyan)"><title>${dims[i][0]}：分位 ${v}%</title></circle>`;
  }).join("");

  return `
    <svg class="review-radar-svg" viewBox="0 0 264 208" aria-label="六维能力雷达图">
      ${rings}${spokes}
      <polygon points="${poly(baseNorms)}" class="${compareRow ? "review-radar-cmp" : "review-radar-avg"}"/>
      <polygon points="${poly(playerNorms)}" class="review-radar-me"/>
      ${dots}
    </svg>`;
}

function renderDamageDonutSvg(damagePieces, totalDamage, sharePct) {
  const r = 42, c = 2 * Math.PI * r;
  const sum = damagePieces.reduce((s, p) => s + (p.value ?? 0), 0);
  let offset = 0;
  const arcs = sum > 0 ? damagePieces.map((p) => {
    const val = p.value ?? 0;
    const seg = (val / sum) * c;
    const el = `<circle cx="56" cy="56" r="${r}" fill="none" stroke="${p.color}" stroke-width="11"
      stroke-dasharray="${seg.toFixed(2)} ${(c - seg).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 56 56)"/>`;
    offset += seg;
    return el;
  }).join("") : "";
  return `
    <svg class="review-donut-svg" viewBox="0 0 112 112" width="112" height="112" aria-label="对英雄伤害构成环形图">
      <circle cx="56" cy="56" r="${r}" fill="none" stroke="rgba(255,255,255,0.07)" stroke-width="11"/>
      ${arcs}
      <text x="56" y="51" text-anchor="middle" fill="var(--gold-bright)" font-size="14" font-weight="800" class="mono">${analysisCompact(totalDamage)}</text>
      <text x="56" y="67" text-anchor="middle" fill="var(--dim)" font-size="10.5">占队 ${analysisPercent(sharePct)}</text>
    </svg>`;
}

function renderMatchReviewDetail(body, detail) {
  const { rows } = detail;
  const perspective = matchReview.perspective || matchReview.list.puuid;
  const perspectiveIndex = perspective ? rows.findIndex((p) => p.puuid === perspective) : -1;
  matchReview.playerIndex ??= perspectiveIndex < 0 ? 0 : perspectiveIndex;
  if (matchReview.playerIndex >= rows.length) matchReview.playerIndex = 0;
  if (matchReview.compareIndex === matchReview.playerIndex) matchReview.compareIndex = null;

  body.innerHTML = `
    <div id="review-banner-wrap">${renderMatchBanner(detail)}</div>
    <div id="review-overview-wrap">${renderTeamClashAndInsights(detail)}</div>
    <section class="card" id="review-player-detail"></section>
    <section class="card" id="review-comparison-card"></section>
  `;
  renderReviewPlayer();
  renderReviewComparison();
}

function renderReviewPlayer() {
  const { detail, playerIndex, compareIndex } = matchReview;
  const { match, rows } = detail;
  const row = rows[playerIndex];
  const compareRow = compareIndex != null && compareIndex !== playerIndex ? rows[compareIndex] : null;
  const { stats, contribution } = row;

  const damagePieces = ["physDamage", "magicDamage", "trueDamage"].map((key) => ({
    label: reviewMetrics[key][0], color: reviewMetrics[key][1], value: stats[key],
  }));
  const typedTotal = damagePieces.reduce((sum, piece) => sum + (piece.value ?? 0), 0);

  const taken = stats.damageTaken ?? 0;
  const mitigated = stats.damageMitigated ?? 0;
  const effTank = taken + mitigated;
  const mitRatio = effTank > 0 ? (mitigated * 100) / effTank : null;

  const totalHeal = stats.heal ?? 0;
  const allyHeal = stats.healTeam ?? 0;
  const selfHeal = Math.max(0, totalHeal - allyHeal);
  const allyShield = stats.shieldTeam ?? 0;
  const hsTotal = selfHeal + allyHeal + allyShield;

  const maxCc = Math.max(1, ...rows.map((r) => r.stats.ccTime ?? 0));
  const ccPct = stats.ccTime != null ? Math.min(100, (stats.ccTime * 100) / maxCc) : 0;

  const placementTxt = match.isArena && row.subteamPlacement ? `第 ${row.subteamPlacement} 名` : reviewSide(row.teamId);
  const canOpenHistory = Boolean(row.puuid);

  const augHtml = match.supportsAugments ? `
    <div class="review-build-group">
      <span class="review-build-label">海克斯</span>
      <div class="review-aug-list">
        ${row.augments.length ? row.augments.map((aug) => `
          <div class="review-aug-chip" style="border-color:${esc(aug.rarityColor || "var(--gold-dim)")}"
            title="${esc([aug.rarity, aug.name, aug.desc].filter(Boolean).join(" · "))}">
            ${aug.iconUrl ? `<img src="${esc(aug.iconUrl)}" alt="${esc(aug.name)}" onerror="this.hidden=true">` : ""}
            <span>${esc(aug.name)}</span>
          </div>`).join("") : '<span class="analysis-note">本局未记录海克斯</span>'}
      </div>
    </div>` : "";

  document.getElementById("review-player-detail").innerHTML = `
    <div class="review-spotlight-grid">
      <div class="review-spotlight-left">
        <div class="review-id-hero" data-side="${row.teamId ?? ""}">
          ${row.splashUrl ? `<div class="review-id-bg" style="background-image:url('${esc(row.splashUrl)}')"></div>` : ""}
          <div class="review-id-fg">
            <div class="review-id-main">
              ${analysisAvatar(row.iconUrl, "avatar-52")}
              ${row.spells?.length ? `<div class="review-spells">${row.spells.map((u) => `<img src="${esc(u)}" alt="">`).join("")}</div>` : ""}
              <div class="review-id-text">
                <div class="review-id-title">
                  <b>${esc(row.championName)}</b>
                  ${row.eloTag ? `<span class="mini-tag" style="color:${esc(row.eloTagColor)};border-color:${esc(row.eloTagColor)}66">${esc(row.eloTag)}</span>` : ""}
                  ${row.score != null ? `<span class="mini-tag mute mono" style="color:${esc(row.tierColor)}">${esc(row.tier)} ${row.score}</span>` : ""}
                </div>
                <div class="review-id-sub">
                  ${canOpenHistory ? `<button type="button" class="btn-link review-player-link" onclick="openPlayerHistory('${esc(row.puuid)}', '${esc(row.name)}')">${esc(row.name)}</button>` : `<span>${esc(row.name)}</span>`}
                  <span>· ${esc(placementTxt || "玩家")}</span>
                </div>
                <div class="review-id-kda mono">
                  <span>${reviewKda(stats)}</span>
                  <small>KDA ${row.kda != null ? row.kda.toFixed(2) : "—"} · 参团 ${analysisPercent(contribution.killParticipation)}</small>
                </div>
              </div>
            </div>
            ${renderPerfGaugeSvg(row.perfScore)}
          </div>
        </div>

        <div class="review-build-panel">
          <div class="review-build-group">
            <span class="review-build-label">装备</span>
            <div class="review-items-strip">
              ${[0, 1, 2, 3, 4, 5].map((idx) => {
                const it = row.items[idx];
                return it?.iconUrl
                  ? `<img src="${esc(it.iconUrl)}" alt="装备 #${it.id}" title="装备 #${it.id}">`
                  : `<span class="review-item-empty"></span>`;
              }).join("")}
            </div>
          </div>
          ${augHtml}
        </div>

        <div class="review-radar-card">
          <div class="review-radar-head">
            <h4>六维战力雷达</h4>
            <label class="review-cmp-label">对比
              <select class="select" aria-label="雷达对比对象" onchange="matchReview.compareIndex=this.value===''?null:Number(this.value);renderReviewPlayer()">
                <option value="" ${compareIndex == null ? "selected" : ""}>本场均值</option>
                ${rows.map((r, i) => i === playerIndex ? "" : `<option value="${i}" ${compareIndex === i ? "selected" : ""}>${esc([reviewSide(r.teamId), r.championName].filter(Boolean).join(" · "))}</option>`).join("")}
              </select>
            </label>
          </div>
          <div class="review-radar-body">
            ${renderReviewRadarSvg(row, rows, compareRow)}
            <div class="review-radar-legend">
              <span><i style="background:var(--cyan)"></i>${esc(row.championName)}</span>
              <span><i style="background:${compareRow ? "var(--gold)" : "var(--dim)"}"></i>${compareRow ? esc(compareRow.championName) : "本场均值"}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="review-spotlight-right">
        <div class="review-sub-card">
          <div class="review-sub-head">
            <h4>对英雄伤害构成</h4>
            <span class="analysis-note mono">总计 ${analysisNumber(stats.damage)}</span>
          </div>
          <div class="review-donut-wrap">
            ${renderDamageDonutSvg(damagePieces, stats.damage, contribution.damage)}
            <div class="review-eff-grid">
              <div class="review-eff-cell"><span>分均输出 (DPM)</span><b class="mono">${analysisNumber(row.damagePerMinute)}</b></div>
              <div class="review-eff-cell"><span>每千金伤害</span><b class="mono">${analysisNumber(row.damagePer1kGold)}</b></div>
              <div class="review-eff-cell"><span>分均经济 (GPM)</span><b class="mono">${analysisNumber(row.goldPerMinute)}</b></div>
              <div class="review-eff-cell"><span>全目标总伤害</span><b class="mono">${analysisCompact(stats.allDamage)}</b></div>
            </div>
          </div>
          <div class="review-stat-line">
            ${damagePieces.map(({ label, color, value }) => {
              const pct = typedTotal > 0 && value != null ? ` (${((value * 100) / typedTotal).toFixed(1)}%)` : "";
              return `<span><i style="background:${color}"></i>${label} <b class="mono">${analysisNumber(value)}</b>${pct}</span>`;
            }).join("")}
          </div>
        </div>

        <div class="review-sub-card">
          <div class="review-sub-head">
            <h4>承伤与减伤效率</h4>
            <span class="analysis-note">承伤占队 ${analysisPercent(contribution.damageTaken)} · 减伤率 ${analysisPercent(mitRatio)}</span>
          </div>
          ${effTank > 0 ? `
            <div class="review-stacked-bar" aria-hidden="true">
              <span style="width:${(taken * 100) / effTank}%;background:var(--blue)"></span>
              <span style="width:${(mitigated * 100) / effTank}%;background:#7b93ff"></span>
            </div>` : ""}
          <div class="review-stat-line">
            <span><i style="background:var(--blue)"></i>实际承伤 <b class="mono">${analysisNumber(stats.damageTaken)}</b></span>
            <span><i style="background:#7b93ff"></i>自身减伤 <b class="mono">${analysisNumber(stats.damageMitigated)}</b></span>
            <span>承伤合计 <b class="mono">${stats.damageTaken != null ? analysisNumber(effTank) : "—"}</b></span>
          </div>
        </div>

        <div class="review-sub-split">
          <div class="review-sub-card">
            <div class="review-sub-head">
              <h4>治疗与护盾</h4>
              <span class="analysis-note">占队 ${analysisPercent(contribution.healShield)}</span>
            </div>
            ${hsTotal > 0 ? `
              <div class="review-stacked-bar" aria-hidden="true">
                <span style="width:${(selfHeal * 100) / hsTotal}%;background:#2ee59d"></span>
                <span style="width:${(allyHeal * 100) / hsTotal}%;background:#12a874"></span>
                <span style="width:${(allyShield * 100) / hsTotal}%;background:var(--cyan)"></span>
              </div>` : ""}
            <div class="review-stat-line">
              <span><i style="background:#2ee59d"></i>总治疗 <b class="mono">${analysisNumber(stats.heal)}</b></span>
              <span><i style="background:#12a874"></i>队友治疗 <b class="mono">${analysisNumber(stats.healTeam)}</b> (${analysisPercent(contribution.healTeam)})</span>
              <span><i style="background:var(--cyan)"></i>队友护盾 <b class="mono">${analysisNumber(stats.shieldTeam)}</b> (${analysisPercent(contribution.shieldTeam)})</span>
            </div>
          </div>

          <div class="review-sub-card">
            <div class="review-sub-head">
              <h4>控制贡献</h4>
              <span class="analysis-note">占队 ${analysisPercent(contribution.ccTime)}</span>
            </div>
            <div class="review-stacked-bar" aria-hidden="true">
              <span style="width:${ccPct}%;background:var(--gold)"></span>
            </div>
            <div class="review-stat-line">
              <span><i style="background:var(--gold)"></i>控制敌人 <b class="mono">${stats.ccTime == null ? "—" : `${analysisNumber(stats.ccTime)} 秒`}</b></span>
              <span>累计控制 <b class="mono">${stats.ccTotal == null ? "—" : `${analysisNumber(stats.ccTotal)} 秒`}</b></span>
            </div>
          </div>
        </div>
      </div>
    </div>`;
  const detailBox = document.getElementById("review-player-detail");
  if (typeof enhanceSelects === "function" && detailBox) enhanceSelects(detailBox);
}

function analysisKpi(title, value, help) {
  return `<div class="kpi-card">
    <div class="kpi-label">${title}</div><div class="kpi-val mono">${value}</div><div class="kpi-sub">${help}</div>
  </div>`;
}

function reviewKda(stats) {
  return [stats.kills, stats.deaths, stats.assists].map(analysisNumber).join(" / ");
}

function renderReviewStackedBar(row, metric, value, max) {
  const [, color] = reviewMetrics[metric];
  if (metric === "damage" && value != null) {
    const pd = row.stats.physDamage ?? 0, md = row.stats.magicDamage ?? 0, td = row.stats.trueDamage ?? 0;
    const sum = pd + md + td;
    const totalW = Math.min(100, (value * 100) / max);
    if (sum > 0) {
      return `<div class="review-metric-rail"><div class="review-rail-stack" style="width:${totalW.toFixed(1)}%">
        <span style="width:${(pd * 100 / sum).toFixed(1)}%;background:#ff9b4a"></span>
        <span style="width:${(md * 100 / sum).toFixed(1)}%;background:#b784ff"></span>
        <span style="width:${(td * 100 / sum).toFixed(1)}%;background:#e8f1fa"></span>
      </div></div>`;
    }
  }
  if (metric === "damageTaken" && value != null) {
    const mit = row.stats.damageMitigated ?? 0;
    const tot = value + mit;
    const totalW = Math.min(100, (tot * 100) / max);
    return `<div class="review-metric-rail"><div class="review-rail-stack" style="width:${totalW.toFixed(1)}%">
      <span style="width:${tot > 0 ? (value * 100 / tot).toFixed(1) : 100}%;background:var(--blue)"></span>
      <span style="width:${tot > 0 ? (mit * 100 / tot).toFixed(1) : 0}%;background:#7b93ff"></span>
    </div></div>`;
  }
  if (metric === "healShield" && value != null) {
    const ah = row.stats.healTeam ?? 0, as = row.stats.shieldTeam ?? 0, sh = Math.max(0, (row.stats.heal ?? 0) - ah);
    const tot = sh + ah + as;
    const totalW = Math.min(100, (value * 100) / max);
    if (tot > 0) {
      return `<div class="review-metric-rail"><div class="review-rail-stack" style="width:${totalW.toFixed(1)}%">
        <span style="width:${(sh * 100 / tot).toFixed(1)}%;background:#2ee59d"></span>
        <span style="width:${(ah * 100 / tot).toFixed(1)}%;background:#12a874"></span>
        <span style="width:${(as * 100 / tot).toFixed(1)}%;background:var(--cyan)"></span>
      </div></div>`;
    }
  }
  const w = value != null ? Math.min(100, (value * 100) / max) : 0;
  return `<div class="review-metric-rail" aria-hidden="true"><span style="width:${w.toFixed(1)}%;background:${color}"></span></div>`;
}

function renderScatterChartSvg(rows, playerIndex) {
  const valid = rows.map((r, i) => ({ r, i })).filter(({ r }) => Number.isFinite(r.stats.gold) && Number.isFinite(r.stats.damage));
  if (valid.length < 2) {
    return '<div class="analysis-empty">本局缺少金币或伤害数据，无法绘制经济×输出象限图</div>';
  }
  const W = 760, H = 310, L = 60, R = 28, T = 26, B = 38;
  const pw = W - L - R, ph = H - T - B;
  const golds = valid.map(({ r }) => r.stats.gold);
  const dmgs = valid.map(({ r }) => r.stats.damage);
  const minG = Math.min(...golds) * 0.9, maxG = Math.max(1, Math.max(...golds) * 1.06);
  const minD = 0, maxD = Math.max(1, Math.max(...dmgs) * 1.1);
  const avgG = golds.reduce((s, v) => s + v, 0) / golds.length;
  const avgD = dmgs.reduce((s, v) => s + v, 0) / dmgs.length;
  const sx = (g) => L + ((g - minG) * pw) / Math.max(1, maxG - minG);
  const sy = (d) => T + ((maxD - d) * ph) / Math.max(1, maxD - minD);
  const mx = sx(avgG), my = sy(avgD);

  const clips = valid.map(({ r, i }) => `<clipPath id="rev-clip-${i}"><circle cx="${sx(r.stats.gold).toFixed(1)}" cy="${sy(r.stats.damage).toFixed(1)}" r="14"/></clipPath>`).join("");
  const points = valid.map(({ r, i }) => {
    const cx = sx(r.stats.gold), cy = sy(r.stats.damage);
    const active = i === playerIndex;
    const stroke = active ? "#f0b941" : r.teamId === 100 ? "var(--blue)" : r.teamId === 200 ? "var(--red)" : "var(--cyan)";
    const tip = `${r.championName} (${r.name}) · 金币 ${analysisNumber(r.stats.gold)} · 伤害 ${analysisNumber(r.stats.damage)} · 伤转 ${analysisNumber(r.damagePer1kGold)}/千金`;
    return `
      <g class="review-scatter-pt ${active ? "active" : ""}" onclick="selectReviewPlayer(${i}, true)" style="cursor:pointer">
        <title>${esc(tip)}</title>
        <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${active ? 17 : 15}" fill="var(--surface-2)" stroke="${stroke}" stroke-width="${active ? 3 : 2}"/>
        ${r.iconUrl ? `<image href="${esc(r.iconUrl)}" x="${(cx - 14).toFixed(1)}" y="${(cy - 14).toFixed(1)}" width="28" height="28" clip-path="url(#rev-clip-${i})"/>` : ""}
      </g>`;
  }).join("");

  return `
    <div class="review-scatter-wrap">
      <svg class="review-scatter-svg" viewBox="0 0 ${W} ${H}" aria-label="经济与输出四象限图">
        <defs>${clips}</defs>
        <rect x="${L}" y="${T}" width="${pw}" height="${ph}" fill="rgba(5,16,32,0.45)" stroke="rgba(200,170,110,0.2)"/>
        <line x1="${mx.toFixed(1)}" y1="${T}" x2="${mx.toFixed(1)}" y2="${H - B}" class="analysis-chart-grid"/>
        <line x1="${L}" y1="${my.toFixed(1)}" x2="${W - R}" y2="${my.toFixed(1)}" class="analysis-chart-grid"/>
        <text x="${L + 8}" y="${T + 16}" class="review-quad-label">吃草挤奶 (低经济高输出)</text>
        <text x="${W - R - 8}" y="${T + 16}" text-anchor="end" class="review-quad-label">核心大C (高经济高输出)</text>
        <text x="${L + 8}" y="${H - B - 8}" class="review-quad-label">功能前排</text>
        <text x="${W - R - 8}" y="${H - B - 8}" text-anchor="end" class="review-quad-label">高吃低吐</text>
        <text x="${L - 6}" y="${T + 6}" text-anchor="end" class="review-axis-txt">${analysisCompact(Math.round(maxD))}</text>
        <text x="${L - 6}" y="${my.toFixed(1)}" text-anchor="end" class="review-axis-txt">${analysisCompact(Math.round(avgD))}</text>
        <text x="${L - 6}" y="${H - B}" text-anchor="end" class="review-axis-txt">0</text>
        <text x="${L}" y="${H - 14}" class="review-axis-txt">${analysisCompact(Math.round(minG))} 金</text>
        <text x="${mx.toFixed(1)}" y="${H - 14}" text-anchor="middle" class="review-axis-txt">均值 ${analysisCompact(Math.round(avgG))}</text>
        <text x="${W - R}" y="${H - 14}" text-anchor="end" class="review-axis-txt">${analysisCompact(Math.round(maxG))} 金</text>
        ${points}
      </svg>
      <div class="analysis-note">横轴为获得金币，纵轴为对英雄伤害，虚线为本场平均值。点击头像可切换焦点玩家。</div>
    </div>`;
}

function renderScoreboardHtml(detail, { playerIndex = matchReview.playerIndex, readOnly = false } = {}) {
  const { match, rows, teams } = detail;
  const maxDmg = Math.max(1, ...rows.map((r) => r.stats.damage ?? 0));
  const augCol = match.supportsAugments ? '<th scope="col">海克斯</th>' : "";

  const renderGroup = (groupRows, title, sideId) => `
    <div class="review-sb-group" data-side="${sideId ?? ""}">
      ${title ? `<div class="review-sb-head"><b>${title}</b></div>` : ""}
      <div class="analysis-table-wrap">
        <table class="hex-table review-scoreboard">
          <thead>
            <tr>
              <th scope="col">英雄 / 玩家</th>
              <th scope="col">评分</th>
              <th scope="col">KDA / 参团</th>
              <th scope="col">对英雄伤害</th>
              <th scope="col">承伤</th>
              <th scope="col">治疗 / 盾</th>
              <th scope="col">控制</th>
              <th scope="col">经济</th>
              <th scope="col">装备</th>
              ${augCol}
            </tr>
          </thead>
          <tbody>
            ${groupRows.map(({ r, idx }) => {
              const active = idx === playerIndex;
              const action = readOnly ? "" : `onclick="selectReviewPlayer(${idx}, true)" style="cursor:pointer"`;
              const hs = r.healShield;
              const augCell = match.supportsAugments ? `<td><div class="review-sb-augs">${r.augments.length
                ? r.augments.map((a) => a.iconUrl
                  ? `<img src="${esc(a.iconUrl)}" style="border-color:${esc(a.rarityColor)}" title="${esc([a.rarity, a.name, a.desc].filter(Boolean).join(" · "))}" alt="${esc(a.name)}">`
                  : `<span class="mini-tag" style="border-color:${esc(a.rarityColor)}">${esc(a.name)}</span>`).join("")
                : '<span class="analysis-note">—</span>'}</div></td>` : "";
              return `
                <tr class="${active ? "review-player-active" : ""}" ${action}>
                  <td>
                    <div class="review-sb-player">
                      ${analysisAvatar(r.iconUrl, "avatar-28")}
                      <div>
                        <div class="review-sb-champ">${esc(r.championName)}${r.score != null ? ` <small class="mono" style="color:${esc(r.tierColor)}">${r.score}</small>` : ""}</div>
                        <div class="review-sb-name">
                          ${!readOnly && r.puuid ? `<button type="button" class="btn-link" onclick="event.stopPropagation();openPlayerHistory('${esc(r.puuid)}', '${esc(r.name)}')">${esc(r.name)}</button>` : esc(r.name)}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div class="mono" style="font-weight:700;color:${(r.perfScore ?? 0) >= 80 ? "#f0b941" : (r.perfScore ?? 0) >= 65 ? "var(--cyan)" : "var(--dim)"}">${r.perfScore != null ? r.perfScore.toFixed(1) : "—"}</div>
                    ${r.eloTag ? `<div class="review-sb-tag" style="color:${esc(r.eloTagColor)}">${esc(r.eloTag)}</div>` : ""}
                  </td>
                  <td class="mono">
                    <div>${reviewKda(r.stats)}</div>
                    <small class="analysis-note">团 ${analysisPercent(r.contribution.killParticipation)}</small>
                  </td>
                  <td>
                    <div class="mono">${analysisNumber(r.stats.damage)} <small class="analysis-note">(${analysisPercent(r.contribution.damage)})</small></div>
                    ${renderReviewStackedBar(r, "damage", r.stats.damage, maxDmg)}
                  </td>
                  <td class="mono">${analysisCompact(r.stats.damageTaken)}</td>
                  <td class="mono">${analysisCompact(hs)}</td>
                  <td class="mono">${r.stats.ccTime != null ? `${r.stats.ccTime}s` : "—"}</td>
                  <td class="mono">${analysisCompact(r.stats.gold)}</td>
                  <td><div class="review-sb-items">${r.items.slice(0, 6).map((it) => it.iconUrl ? `<img src="${esc(it.iconUrl)}" alt="">` : "").join("")}</div></td>
                  ${augCell}
                </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
    </div>`;

  if (teams.length === 2) {
    const blue = teams.find((t) => t.teamId === 100);
    const red = teams.find((t) => t.teamId === 200);
    const bRows = rows.map((r, idx) => ({ r, idx })).filter(({ r }) => r.teamId === 100);
    const rRows = rows.map((r, idx) => ({ r, idx })).filter(({ r }) => r.teamId === 200);
    return renderGroup(bRows, `蓝方 · ${reviewOutcome(blue?.win)}`, 100)
      + renderGroup(rRows, `红方 · ${reviewOutcome(red?.win)}`, 200);
  }
  const arenaRows = rows.map((r, idx) => ({ r, idx }))
    .sort((a, b) => (a.r.subteamPlacement ?? 99) - (b.r.subteamPlacement ?? 99));
  return renderGroup(arenaRows, "", null);
}

function renderReviewComparison() {
  const { team, query, metric, detail, playerIndex, view } = matchReview;
  const card = document.getElementById("review-comparison-card");
  if (!card || !detail) return;
  const views = [["bars", "多维堆叠对比"], ["scatter", "经济×输出象限"], ["table", "全景计分板"]];

  let bodyHtml = "";
  if (view === "scatter") {
    bodyHtml = renderScatterChartSvg(detail.rows, playerIndex);
  } else if (view === "table") {
    bodyHtml = renderScoreboardHtml(detail);
  } else {
    const term = query.trim().toLowerCase();
    const maxMetric = metric === "damageTaken"
      ? Math.max(1, ...detail.rows.map((r) => (r.stats.damageTaken ?? 0) + (r.stats.damageMitigated ?? 0)))
      : Math.max(1, ...detail.rows.map((r) => reviewRowMetricValue(r, metric) ?? 0));
    const rows = detail.rows.map((row, index) => ({ row, index, value: reviewRowMetricValue(row, metric) }))
      .filter(({ row }) => (team == null || row.teamId === team) && `${row.championName} ${row.name}`.toLowerCase().includes(term))
      .sort((a, b) => (b.value ?? -1) - (a.value ?? -1));

    const legendNote = metric === "damage"
      ? "橙=物理 · 紫=魔法 · 白=真实"
      : metric === "damageTaken"
        ? "蓝=实际承伤 · 靛=自身减伤"
        : metric === "healShield"
          ? "浅绿=自疗 · 深绿=队友治疗 · 青=队友护盾"
          : "按所选指标降序排列";

    bodyHtml = `
      <div class="review-bars-toolbar">
        <div class="filter-bar">
          ${reviewQuickMetricKeys.map((k) => `<button type="button" class="filter-pill ${metric === k ? "active" : ""}" onclick="matchReview.metric='${k}';renderReviewComparison()">${reviewMetrics[k][0]}</button>`).join("")}
          <select aria-label="更多比较指标" class="select" onchange="if(this.value){matchReview.metric=this.value;renderReviewComparison();}">
            <option value="">更多指标…</option>
            ${reviewExtraMetricKeys.map((k) => `<option value="${k}" ${metric === k ? "selected" : ""}>${reviewMetrics[k][0]}</option>`).join("")}
          </select>
        </div>
        <div class="toolbar">
          ${detail.teams.length ? `<div class="filter-bar">${[[null, "全场"], [100, "蓝方"], [200, "红方"]].map(([id, text]) =>
            `<button type="button" class="filter-pill ${team === id ? "active" : ""}" onclick="matchReview.team=${id};renderReviewComparison()">${text}</button>`).join("")}</div>` : ""}
          <input class="input" aria-label="搜索英雄或玩家" placeholder="搜索英雄或玩家" value="${esc(query)}"
            oninput="matchReview.query=this.value;renderReviewComparison()">
        </div>
      </div>
      ${rows.length ? `<div class="review-bar-list">
        ${rows.map(({ row, index, value }, rank) => `
          <button type="button" class="review-bar-row ${index === playerIndex ? "active" : ""}" data-side="${row.teamId ?? ""}" onclick="selectReviewPlayer(${index}, true)">
            <span class="review-bar-rank mono">#${rank + 1}</span>
            <div class="review-bar-player">
              ${analysisAvatar(row.iconUrl, "avatar-28")}
              <div>
                <b>${esc(row.championName)}</b>
                <small>${esc(row.name)}</small>
              </div>
            </div>
            <span class="review-bar-kda mono">${reviewKda(row.stats)}</span>
            ${renderReviewStackedBar(row, metric, value, maxMetric)}
            <span class="review-bar-val mono">${analysisNumber(value)}</span>
          </button>`).join("")}
      </div>` : '<div class="analysis-empty">没有符合筛选条件的玩家</div>'}
      <p class="analysis-note">${legendNote}，点击任意行切换上方焦点画像。「—」表示数据缺失。</p>`;
  }

  card.innerHTML = `
    <div class="analysis-section-head">
      <h3 class="card-title">全场数据对比</h3>
      <div class="subtab-bar" role="tablist">
        ${views.map(([id, label]) => `<button type="button" role="tab" aria-selected="${view === id}" class="subtab-btn ${view === id ? "active" : ""}" onclick="matchReview.view='${id}';renderReviewComparison()">${label}</button>`).join("")}
      </div>
    </div>
    ${bodyHtml}`;
  if (typeof enhanceSelects === "function") enhanceSelects(card);
}

function selectReviewPlayer(index, scrollToDetail = true) {
  matchReview.playerIndex = index;
  const bannerWrap = document.getElementById("review-banner-wrap");
  if (bannerWrap && matchReview.detail) bannerWrap.innerHTML = renderMatchBanner(matchReview.detail);
  renderReviewPlayer();
  renderReviewComparison();
  if (scrollToDetail) document.getElementById("review-player-detail")?.scrollIntoView({ block: "nearest" });
}

function changeEloFilters(windowSize, mode) {
  eloAnalysis.window = windowSize;
  eloAnalysis.mode = mode;
  eloAnalysis.data = null;
  renderTab();
}

async function renderEloAnalysis(box, seq) {
  const { window: windowSize, mode } = eloAnalysis;
  const windows = [[10, "近 10 局"], [20, "近 20 局"], [50, "近 50 局"], [100, "近 100 局"], [0, "全部缓存"]];
  const modes = [["all", "全部模式"], ["hex_aram", "海克斯大乱斗"], ["aram", "极地大乱斗"]];
  box.innerHTML = `
    <div class="page-head">
      <h2 class="page-title">近期状态与表现分析</h2>
      <div class="toolbar">
        <button class="btn btn-accent" onclick="refreshAnalysisHistory(100)" ${analysisSyncing ? "disabled" : ""}>${analysisSyncing ? "同步中…" : "同步近 100 局"}</button>
      </div>
    </div>
    <div class="card analysis-toolbar">
      <div class="filter-bar" aria-label="统计场次">${windows.map(([size, label]) =>
        `<button class="filter-pill ${windowSize === size ? "active" : ""}" aria-pressed="${windowSize === size}" onclick="changeEloFilters(${size}, eloAnalysis.mode)">${label}</button>`).join("")}</div>
      <label class="analysis-mode">模式
        <select class="select" onchange="changeEloFilters(eloAnalysis.window, this.value)">${modes.map(([id, label]) =>
          `<option value="${id}" ${mode === id ? "selected" : ""}>${label}</option>`).join("")}</select>
      </label>
    </div>
    <div id="elo-analysis-body" class="analysis-stack" aria-live="polite"></div>
  `;
  const body = box.querySelector("#elo-analysis-body");
  try {
    if (!eloAnalysis.data) {
      body.innerHTML = '<div class="card analysis-empty">正在读取近期状态统计…</div>';
      const result = await api().review_self_summary(windowSize, mode);
      if (seq !== state._renderSeq) return;
      if (!result?.ok) throw new Error(result?.error || "读取多局统计失败");
      eloAnalysis.data = result;
    }
    body.innerHTML = eloAnalysis.data.empty
      ? '<div class="card analysis-empty">当前筛选范围内暂无战绩。切换模式，或连接客户端同步战绩。</div>'
      : renderEloBody(eloAnalysis.data);
  } catch (error) {
    if (seq !== state._renderSeq) return;
    body.innerHTML = `<div class="card analysis-empty">${esc(error.message)} <button class="btn" onclick="renderTab()">重试</button></div>`;
  }
}

function renderEloBody(data) {
  const { metrics, series } = data;
  const streak = metrics.currentStreak || 0;
  const streakNote = streak >= 2
    ? `${metrics.wins} 胜 · ${metrics.losses} 负 · 当前 ${streak} 连胜`
    : streak <= -2
      ? `${metrics.wins} 胜 · ${metrics.losses} 负 · 当前 ${Math.abs(streak)} 连败`
      : `${metrics.wins} 胜 · ${metrics.losses} 负`;
  const perfNote = metrics.avgPerfDelta != null
    ? `相对队友均值 ${analysisSigned(metrics.avgPerfDelta)} 分`
    : "基于 KDA / 参团 / 输出 / 承伤 / 控制";
  const mvpTotal = (metrics.mvpCount || 0) + (metrics.svpCount || 0);
  const kdaVal = metrics.avgKda != null ? metrics.avgKda.toFixed(2) : "—";
  const kpNote = [
    metrics.avgKp != null ? `参团 ${metrics.avgKp}%` : "",
    metrics.avgDmgShare != null ? `输出占比 ${metrics.avgDmgShare}%` : "",
  ].filter(Boolean).join(" · ") || "暂无明细";
  const validPerfCount = series.filter((s) => s.perfDelta != null).length;
  return `
    <div class="analysis-note elo-window-note">${esc(data.summoner?.name || "当前账号")} · 本窗口 ${data.gamesCount} 局 · 所选模式已缓存 ${data.totalCachedGames} 局</div>
    <div class="kpi-grid analysis-kpis">
      ${analysisKpi("窗口胜率", analysisPercent(metrics.winRate), streakNote)}
      ${analysisKpi("场均表现分", metrics.avgPerfScore != null ? `${metrics.avgPerfScore}` : "—", perfNote)}
      ${analysisKpi("MVP / SVP", `${metrics.mvpCount || 0} / ${metrics.svpCount || 0}`, `合计 ${mvpTotal} 局高光 · 胜局 MVP 率 ${metrics.mvpRate ?? 0}%`)}
      ${analysisKpi("场均 KDA", kdaVal, kpNote)}
    </div>
    <section class="card">
      <h3 class="card-title">滚动胜率</h3>
      ${renderEloChart(series)}
      <div class="analysis-section-head elo-chart-footer">
        <span class="analysis-note">从旧到新 · 最近 10 局滚动胜率，点击圆点可进入单局复盘</span>
        <label class="analysis-mode">查看单局
          <select class="select" onchange="if(this.value) deepReviewFromHistory(this.value)">
            <option value="">选择场次</option>
            ${series.slice().reverse().map((m) => `<option value="${esc(m.gameId)}">${esc(reviewMatchLabel(m))}</option>`).join("")}
          </select>
        </label>
      </div>
    </section>
    <section class="card">
      <div class="analysis-section-head">
        <h3 class="card-title">单局表现分差值（vs 队友均值）</h3>
        <span class="analysis-note">基于本地战绩计算 · 正值代表超出同队平均表现</span>
      </div>
      ${validPerfCount ? renderEloChart(series, true, { avgDiff: metrics.avgPerfDelta }) : '<div class="analysis-empty">当前窗口暂无完整队伍表现数据</div>'}
      <div class="elo-diff-legend">
        <span><i style="background:var(--blue)"></i>高于队友均值</span>
        <span><i style="background:var(--red)"></i>低于队友均值</span>
        <span>· 点击柱子可进入单局复盘</span>
      </div>
    </section>
    <div class="elo-tables">
      <section class="card">
        <h3 class="card-title">英雄胜率</h3>
        <p class="analysis-note">按出场数排列 · 少于 5 场标记为小样本</p>
        ${renderEloRateTable(data.champStats, "英雄")}
      </section>
      <section class="card">
        <h3 class="card-title">海克斯胜率</h3>
        <p class="analysis-note">已记录海克斯 ${data.augmentRecordedGamesCount} / ${data.hexGamesCount} 局 · 按选取场次计，每局同一强化只计一次</p>
        ${renderEloRateTable(data.topAugments, "强化")}
      </section>
    </div>`;
}

function renderEloChart(series, isDiff = false, opts = {}) {
  const plotSeries = isDiff
    ? series.filter((s) => s.perfDelta != null)
    : series;
  if (!plotSeries.length) return '<div class="analysis-empty">当前窗口暂无有效样本</div>';

  const naturalWidth = Math.max(680, plotSeries.length * 18 + 92);
  const needScroll = plotSeries.length > 42;
  const width = needScroll ? naturalWidth : 760;
  const height = 160;
  const left = 48, right = 36, top = 14, bottom = 28;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const step = plotWidth / plotSeries.length;
  const diffMax = isDiff ? Math.max(15, ...plotSeries.map((s) => Math.abs(s.perfDelta ?? 0))) : 100;
  const limit = isDiff ? Math.ceil(diffMax / 5) * 5 : 100;
  const min = isDiff ? -limit : 0;
  const y = (value) => top + ((limit - value) * plotHeight) / (limit - min);
  const x = (i) => left + (i + 0.5) * step;

  const axis = [limit, isDiff ? 0 : 50, min].map((value) => `
    <line x1="${left}" y1="${y(value)}" x2="${width - right}" y2="${y(value)}" class="${isDiff && value === 0 ? "elo-diff-zero" : "analysis-chart-grid"}"/>
    <text x="${left - 7}" y="${y(value) + 4}" text-anchor="end">${isDiff ? value : `${value}%`}</text>`).join("");

  const avgLine = isDiff && Number.isFinite(opts.avgDiff) ? `
    <line x1="${left}" y1="${y(opts.avgDiff).toFixed(1)}" x2="${width - right}" y2="${y(opts.avgDiff).toFixed(1)}" class="elo-diff-avg-line"/>
    <text x="${width - right - 2}" y="${(y(opts.avgDiff) - 4).toFixed(1)}" text-anchor="end" class="elo-diff-avg-txt">均值 ${analysisSigned(opts.avgDiff)}</text>` : "";

  const points = isDiff ? "" : `<polyline class="analysis-chart-line" points="${plotSeries.map((s, i) =>
    `${x(i)},${y(s.rollingWinRate)}`).join(" ")}" />`;

  const marks = plotSeries.map((s, i) => {
    const color = s.win ? "var(--ok)" : "var(--bad)";
    const val = isDiff ? s.perfDelta : null;
    const badge = s.isMvp ? " [MVP]" : (s.isSvp ? " [SVP]" : "");
    const title = `第 ${s.idx} 局 · ${s.championName}${badge} · ${reviewOutcome(s.win)} · ${isDiff
      ? `表现分 ${s.perfScore ?? "—"} (${analysisSigned(val)})` : `${s.rollingGames} 局滚动胜率 ${analysisPercent(s.rollingWinRate)}`}`;
    const link = `data-game="${esc(s.gameId)}" onclick="deepReviewFromHistory(this.dataset.game)"`;
    if (isDiff) {
      if (val == null) return "";
      const barWidth = Math.max(4, Math.min(22, step * 0.6));
      const barColor = val === 0 ? "var(--gold)" : val > 0 ? "var(--blue)" : "var(--red)";
      return `<rect ${link} x="${(x(i) - barWidth / 2).toFixed(1)}" y="${Math.min(y(0), y(val)).toFixed(1)}"
        width="${barWidth.toFixed(1)}" height="${Math.max(2, Math.abs(y(0) - y(val))).toFixed(1)}" rx="2" fill="${barColor}"><title>${esc(title)}</title></rect>`;
    }
    return `<circle ${link} cx="${x(i).toFixed(1)}" cy="${y(s.rollingWinRate).toFixed(1)}" r="4" fill="${color}"><title>${esc(title)}</title></circle>`;
  }).join("");

  const labelStep = Math.max(1, Math.ceil(plotSeries.length / 9));
  const labels = plotSeries.map((s, i) => {
    const isLast = i === plotSeries.length - 1;
    const show = i === 0 || isLast || (i % labelStep === 0 && (plotSeries.length - 1 - i) >= Math.max(1, Math.floor(labelStep / 2)));
    return show ? `<text x="${x(i).toFixed(1)}" y="${height - 6}" text-anchor="middle">#${s.idx}</text>` : "";
  }).join("");

  return `<div class="elo-chart-wrap">
    <svg class="analysis-chart" viewBox="0 0 ${width} ${height}" ${needScroll ? `style="min-width:${width}px"` : ""} aria-label="${isDiff ? "表现分差值柱状图" : "滚动胜率折线图"}">
      ${axis}${avgLine}${points}${marks}${labels}
    </svg></div>`;
}

function renderEloRateTable(rows, label) {
  if (!rows.length) return '<div class="analysis-empty">当前窗口暂无可统计记录</div>';
  return `<div class="analysis-table-wrap"><table class="hex-table elo-rate-table">
    <thead><tr><th scope="col">${label}</th><th scope="col">场次</th><th scope="col">胜场</th><th scope="col">胜率</th></tr></thead>
    <tbody>${rows.map((row) => `<tr>
      <td><div class="elo-rate-name">${analysisAvatar(row.iconUrl)} <b>${esc(row.name)}</b></div></td>
      <td class="mono">${row.games}</td><td class="mono">${row.wins}</td>
      <td class="mono">${analysisPercent(row.winRate)}
        ${row.games < 5 ? '<span class="elo-small-sample">小样本</span>' : ""}
      </td></tr>`).join("")}</tbody>
  </table></div>`;
}
