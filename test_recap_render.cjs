const fs = require("node:fs");
const vm = require("node:vm");

const context = vm.createContext({
  Image: class { decode() { return Promise.reject(new Error("offline")); } },
  state: { tab: "recap", _renderSeq: 1 },
  document: {
    getElementById: () => null,
    addEventListener: () => {},
  },
  showToast: () => {},
  setStatus: () => {},
  renderTab: () => {},
  setTimeout,
  clearTimeout,
});

for (const file of ["review.js", "recap-world.js","recap-film.js", "recap-audio.js"]) {
  vm.runInContext(fs.readFileSync("web_ui/" + file, "utf8"), context, { filename: file });
}
const source = fs.readFileSync("web_ui/recap.js", "utf8");
if (/[\u{1F000}-\u{1FFFF}\u2600-\u27BF]/u.test(source)) {
  throw new Error("Unexpected emoji/pictograph found in web_ui/recap.js");
}
vm.runInContext(source, context);
const landscapes = vm.runInContext(
  '[...RecapWorld.places.keys(),"atlas","gate"].map(i => RecapWorld.asset({},i))', context);
if (new Set(landscapes).size !== 16) throw new Error("The 14 stops, map and arch require distinct artwork");
for (const src of landscapes) {
  if (!fs.statSync("web_ui" + src).size) throw new Error("Empty scene asset " + src);
}

(async () => {
  await vm.runInContext(`(async () => {
    const verify = (cond, msg) => { if (!cond) throw new Error(msg); };
    verify(RECAP_TEMPLATES.length === 6, "Expected 6 templates");
    verify(RECAP_FORMATS.length === 3, "Expected 3 export formats");

    const sampleData = {
      ok: true,
      empty: false,
      meta: {
        puuid: "p1", isSelf: true, name: "海斗测试员", tagLine: "12345",
        regionCode: "HN1", regionName: "艾欧尼亚",
        profileIconUrl: "/__profileicon/745",
        elo: { score: 1645, tier: "铂金 IV", tierColor: "#2EE59D" },
        period: "all", periodLabel: "全部生涯记录",
        mode: "all", modeLabel: "全部海斗模式",
        availableYears: [2026],
        availablePlayers: [{ puuid: "p1", name: "海斗测试员", games: 100, isSelf: true }],
        generatedAt: "2026.12.19",
      },
      overview: {
        games: 100, wins: 56, losses: 44, winRate: 56.0,
        totalHours: 34.5, kda: 3.45, maxWinStreak: 7,
        firstGameDate: "2026.03.01", lastGameDate: "2026.12.19",
        spanDays: 294, activeDays: 42, maxActiveDayStreak: 6,
        totalDamage: 3200000, busiestDay: { date: "2026-10-01", games: 12, wins: 8 },
        modeBreakdown: [{ queueId: 2400, name: "海克斯大乱斗", games: 60, wins: 34, winRate: 56.7, share: 60.0 }],
        roleBreakdown: [{ name: "战士", games: 65, share: 65 }, { name: "法师", games: 35, share: 35 }],
      },
      rhythm: {
        hours: Array.from({ length: 24 }, (_, h) => ({ hour: h, games: h === 23 ? 30 : 2, wins: 1, winRate: 50 })),
        peakHour: 23, peakHourLabel: "23:00 - 00:00", peakHourGames: 30,
        nightRatio: 64.0, weekendRatio: 38.0,
        monthly: [{ month: "2026-10", label: "10月", games: 40, wins: 22, winRate: 55.0 }, { month: "2026-11", label: "11月", games: 60, wins: 34, winRate: 56.7 }],
        heatmap: { startDate: "2026-06-01", endDate: "2026-12-19", cells: [{ date: "2026-12-19", games: 5, wins: 3, level: 3 }] },
        chronotype: { title: "午夜海斗原住民", enTitle: "MIDNIGHT ABYSS DWELLER", badge: "深夜战神", desc: "23:00 是你的主战场" },
      },
      wardrobe: {
        live: true, totalOwnedSkins: 172, ownedChampionCount: 117,
        featuredSkins: [{ id: 136001, championId: 136, championName: "铸星龙王", skinName: "圣龙 奥瑞利安 · 索尔", games: 11, winRate: 63.6, splashUrl: "/__lcu_asset?path=mock", portraitUrl: "/__lcu_asset?path=mock", tileUrl: "/__lcu_asset?path=mock" }],
      },
      persona: {
        title: "午夜刀锋行者", enTitle: "MIDNIGHT REAPER", rarity: "PRISMATIC",
        tagline: "霓虹熄灭之后，才是你的斩杀时刻。",
        bio: "累计征战 100 场",
        tags: ["深夜战神", "铁杆双排", "7连胜传说"],
        accentColor: "#E27CFF",
        radar: [
          { key: "offense", label: "输出火力", value: 82 },
          { key: "execution", label: "终结收割", value: 78 },
          { key: "teamplay", label: "团战协同", value: 72 },
          { key: "survival", label: "生存韧性", value: 65 },
          { key: "utility", label: "控制护疗", value: 60 },
          { key: "efficiency", label: "经济转化", value: 74 },
        ],
      },
      champions: {
        uniqueCount: 38,
        top5: [
          { id: 8, name: "猩红收割者", alias: "Vladimir", games: 16, winRate: 56.2, kda: 3.6, avgDamage: 42000, bestGame: "18/3/12", iconUrl: "/assets/heroes/8.png", splashUrl: "/assets/heroes/8_splash.jpg" },
        ],
        signature: { id: 8, name: "猩红收割者", alias: "Vladimir" },
      },
      augments: {
        totalPicked: 300, uniqueCount: 68, prismaticRate: 31.2, goldRate: 40.0, silverRate: 28.8,
        rarityCounts: { prismatic: 94, gold: 120, silver: 86 },
        topAugments: [{ id: 1, name: "珠光护手", rarity: "棱彩", rarityColor: "#E27CFF", games: 12, winRate: 66.7, iconUrl: "/assets/aug.png" }],
      },
      social: {
        bestDuo: { name: "鹤别空山", games: 88, wins: 50, winRate: 56.8, share: 88.0, synergyLabel: "生死之交 · 灵魂搭子", profileIconUrl: "/__profileicon/745",
          monthly: [{ month: "2026-10", games: 35, wins: 20 }, { month: "2026-11", games: 53, wins: 30 }] },
        topTeammates: [{ name: "鹤别空山", games: 88, wins: 50, winRate: 56.8, synergyLabel: "生死之交" }],
        topNemesis: { name: "宿敌一号", games: 4, winsAgainst: 3, lossesAgainst: 1, winRateAgainst: 75.0 },
        partyRatio: 88.0, soloRatio: 12.0,
      },
      records: [
        { key: "maxDamage", label: "单局最高输出", valueText: "191,528", championName: "双界灵兔", kdaText: "24/5/18", date: "12/10", championIconUrl: "/assets/heroes/893.png", durationText: "29:35", win: true,
          augments: [{name: "暗影疾奔", rarityColor: "#C4D0DC"}] },
        { key: "maxKills", label: "单局最高击杀", valueText: "39 杀", championName: "瘟疫之源", date: "11/07" },
      ],
    };

    recapState.data = sampleData;
    const box = { innerHTML: "" };

    // 1. Studio render across all 6 templates & 3 formats
    for (const tpl of RECAP_TEMPLATES) {
      recapState.template = tpl.id;
      for (const fmt of RECAP_FORMATS) {
        recapState.format = fmt.id;
        recapState.view = "studio";
        await renderRecap(box, 1);
        verify(box.innerHTML.includes("tpl-" + tpl.id), "Missing template class " + tpl.id);
        verify(box.innerHTML.includes("fmt-" + fmt.id), "Missing format class " + fmt.id);
        verify(box.innerHTML.includes("午夜刀锋行者"), "Missing persona title");
        verify(box.innerHTML.includes("鹤别空山"), "Missing duo partner");
        verify(box.innerHTML.includes('data-fallback="/assets/heroes/136.png"'), "Missing offline champion thumbnail fallback");
        verify(box.innerHTML.includes("皮肤缩略图") && box.innerHTML.includes("英雄头像占位"), "Missing thumbnail fallback guidance");
      }
    }

    // 2. Render all story scenes (minimal cinema chrome + zero emoji).
    const emojiRe = /[\u{1F000}-\u{1FFFF}\u2600-\u27BF]/u;
    recapState.view = "story";
    for (let s = 0; s < RECAP_STORY_LABELS.length; s++) {
      recapState.storyStep = s;
      await renderRecap(box, 1);
      verify(box.innerHTML.includes("rc-story-shell"), "Missing story shell at slide " + s);
      verify(box.innerHTML.includes("rc-cinema-hud") && box.innerHTML.includes("rc-cinema-footer"), "Missing minimal cinema HUD/footer at slide " + s);
      verify(!box.innerHTML.includes("rc-film-play") && !box.innerHTML.includes("rc-film-time"), "Manual recap must not show video controls");
      verify(box.innerHTML.includes("rc-film-next") && box.innerHTML.includes("rc-film-prev") && box.innerHTML.includes("rc-film-count"), "Missing manual navigation");
      verify(!box.innerHTML.includes("rc-story-shot-badge") && !box.innerHTML.includes("rc-story-nav"), "Legacy cluttered cinema bars should be removed at slide " + s);
      verify(!emojiRe.test(box.innerHTML), "Emoji found in rendered story HTML at slide " + s);
      if (s === 3) {
        verify(box.innerHTML.includes('data-fallback="/assets/heroes/136.png"'), "Missing story offline champion thumbnail fallback");
      }
    }

    // Render every scene deterministically without a browser or a live client.
    const labels = [];
    const noop = () => {};
    const ctx = new Proxy({
      fillText: v => labels.push(String(v)),
      createLinearGradient: () => ({ addColorStop: noop }),
      createRadialGradient: () => ({ addColorStop: noop }),
    }, { get: (o, k) => o[k] ?? noop });
    const canvas = { width: 1366, height: 768, getContext: () => ctx };
    verify(RecapFilm.durations.length === RECAP_STORY_LABELS.length, "Timeline and controls disagree");
    const film = RecapFilm.create(canvas, sampleData);
    await film.ready;
    verify(film.stops.filter(x => x.scene === 2).length === 2, "Calendar needs its own reading step");
    verify(film.stops.filter(x => x.scene === 6).length === 2, "Separate charging and record reveal");
    for (const [i,current] of film.stops.entries()) {
      const previous = film.stops[i - 1];
      film.draw(current.scene,current.time,{current,previous,progress:.42,now:2});
      labels.length = 0;
      film.draw(current.scene,current.time,{current,progress:1,now:3});
      const summary=labels.join("|");
      labels.length = 0;
      film.draw(current.scene,current.time,{current,progress:1,now:3600});
      verify(labels.join("|")===summary, "Idle time changed the data at " + current.label);
    }
    verify(film.inspect(1, 4, 252, -188) && film.control.role===0, "First role is not selectable");
    verify(film.inspect(1, 4, 78, -126) && film.control.role===1, "Second role label is not selectable");
    verify(!film.inspect(1, 4, -260, -126), "Mode chart should not affect role selection");
    verify(film.inspect(1, 11, -80, 0) && film.control.ledgerMonth===0, "Month ridge is not selectable");
    verify(film.inspect(1, 11, 80, 171) && film.control.ledgerMonth===1, "Month label is not selectable");
    verify(film.inspect(2, 4, 306, -219) && film.control.hour===0, "Clock cannot select midnight");
    film.control.hour = null;
    for (const [i, duration] of RecapFilm.durations.entries()) {
      for (const t of [0, .3, 2, 3.1, duration * .65, duration - .1]) film.draw(i, t);
    }
    verify(labels.includes("23:00") && labels.includes("鹤别空山"), "Missing player timeline");
    verify(labels.includes("珠光护手") && labels.includes("午夜刀锋行者"), "Missing augment or finale");
    verify(labels.includes("56 胜    /    44 负") && labels.includes("10月") && labels.includes("39 杀"), "Missing overview or records");
    verify(labels.includes("战士") && labels.includes("海克斯大乱斗"), "Missing role or queue distribution");
    verify(labels.includes("你的六维表现") && labels.includes("同队出场榜"), "Missing radar or ally chart");
    verify(film.inspect(2, 10, 0, 25) && !film.inspect(2, 10, 0, -117), "Only active days should be selectable");
    verify(film.inspect(5, 10, -336, 0) && film.control.month === 0, "Missing teammate month selection");
    verify(film.inspect(7, 4, 0, 0) && film.control.detail === 0, "Record selection failed");
    verify(film.inspect(7, 4, 0, 0) && film.control.detail == null, "Failed to leave record detail");
    labels.length = 0;
    film.draw(6, 2.65);
    verify(labels.includes("29:35") && labels.includes("24 / 5 / 18"), "Missing siege tower stats");
    verify(!labels.includes("0%") && !labels.includes("191,528"), "Idle siege must hide charge and damage");
    labels.length = 0;
    film.draw(6, 4.85);
    verify(!labels.includes("191,528") && !labels.includes("暗影疾奔"), "Leaked record before impact");
    film.draw(6, 9);
    verify(labels.includes("暗影疾奔") && !labels.includes("珠光护手") && labels.some(x => x.includes("29:35")), "Highlight must show that match's own build");
    verify(labels.includes("191,528") && labels.includes("双界灵兔"), "Missing record reveal");
    film.dispose();
    const sparse = RecapFilm.create(canvas, { ...sampleData, records: [], social: {}, champions: { top5: [], uniqueCount: 0 }, augments: {} }, true);
    await sparse.ready;
    RecapFilm.durations.forEach((d, i) => sparse.draw(i, d - .1));
    sparse.dispose();

    // Exercise the illustrated route independently of the missing-art fallback above.
    const drawn = new Set();
    ctx.canvas = canvas;
    ctx.drawImage = image => drawn.add(image.src);
    document.createElement = () => ({getContext: () => ctx});
    Image = class {
      async decode() {
        if (!this.src.startsWith("/recap-")) throw Error("offline");
        this.naturalWidth=1672;
        this.naturalHeight=941;
      }
    };
    const illustrated = RecapFilm.create(canvas, sampleData);
    await illustrated.ready;
    const route = illustrated.stops;
    const drawLeg = (start, end, progress) => {
      const current = route[end];
      illustrated.draw(current.scene,current.time,{
        current,previous:route[start],progress,now:1,startRoad:start
      });
    };
    for(const [i,stop] of route.entries()){
      drawn.clear();
      illustrated.draw(stop.scene,stop.time,{current:stop,progress:1,now:0});
      verify(drawn.has(RecapWorld.asset({},stop.zone)), "Missing art for " + stop.place);
      if (i>0) {drawLeg(i-1,i,.45);drawLeg(i,i-1,.55);}
    }
    drawn.clear();
    drawLeg(0,1,.4);
    verify(drawn.has(RecapWorld.asset({},"gate")), "Frostgate passage missing");
    drawn.clear();
    drawLeg(0,route.length-1,.5);
    verify(drawn.has(RecapWorld.asset({},"atlas")), "Long trip must follow the map");
    illustrated.dispose();

    // 3. Bento view render
    recapState.view = "bento";
    await renderRecap(box, 1);
    verify(box.innerHTML.includes("rc-bento") && box.innerHTML.includes("本命英雄殿堂"), "Missing bento view");
    verify(box.innerHTML.includes("每月胜负") && box.innerHTML.includes("对局模式"), "Missing detailed charts");
    const hero = { ...sampleData.champions.top5[0], wins: 9, mvp: 4, scoredGames: 10 };
    Object.assign(sampleData.champions, { winLeaders:[hero], mvpLeaders:[hero], minGames:4 });
    const teammate = {name:"<test>", championName:"魂锁典狱长", date:"2026.11.01", kda:"1/8/3", win:false};
    const result = {games:4,wins:3,winRate:75,perMinute:230};
    sampleData.awards = {
      scoredGames:10, hexGames:8, lowest:{ ...teammate, score:13 },
      unusual:{ ...teammate, referenceGames:12, rareItems:[{name:"影焰",count:0}] },
      conversions:{toMagic:2}, utility:[{ id:6695, name:"巨蛇之牙", personal:result, withItem:result, withoutItem:{games:0} }]
    };
    await renderRecap(box, 1);
    for (const s of ["MVP 榜","40.0%","9 胜 7 负","峡谷迷路奖","商店整活奖","影焰","0/12","巨蛇之牙","物转法 2 人次","暂无样本","&lt;test&gt;"])
      verify(box.innerHTML.includes(s), "Missing annual award detail: " + s);
    verify(!box.innerHTML.includes("<test>") && !box.innerHTML.includes("NaN"), "Unsafe or missing award data");
    verify(box.innerHTML.includes("rc-ridge-win") && !_rcMonthlyChart(sampleData.rhythm.monthly.slice(0,1)).includes("NaN"), "Missing monthly curve");
    const shared = {name:"尤里卡"};
    Object.assign(sampleData.awards.unusual, {gameId:"A",puuid:"mate",damage:52330,augments:[{name:"回归基本功"},shared]});
    sampleData.awards.peak = {gameId:"B",puuid:"me",championName:"双界灵兔",damage:191528,augments:[shared]};
    await renderRecap(box, 1);
    for (const s of ["隔空默契","查看魂锁典狱长本局战绩","查看双界灵兔本局战绩","52,330","191,528","回归基本功","尤里卡"])
      verify(box.innerHTML.includes(s), "Missing showdown: " + s);
    const body = {};
    const fakeDialog = { setAttribute:noop, addEventListener:noop, showModal(){this.open=true}, querySelector:()=>body };
    document.createElement = () => fakeDialog;
    document.querySelector = () => ({append:noop});
    globalThis.esc = s => String(s ?? "");
    const player = {name:"test",championName:"魂锁典狱长",puuid:"mate",stats:{damage:52330},items:[],augments:[shared],contribution:{}};
    const match = {ok:true,match:{matchId:"A",supportsAugments:true},teams:[],rows:[player]};
    globalThis.api = () => ({review_from_game:async id => match});
    await openRecapMatch("unusual");
    verify(body.innerHTML.includes("review-player-active") && body.innerHTML.includes("尤里卡"), "Wrong match focus");
    verify(!body.innerHTML.includes("onclick=") && renderScoreboardHtml(match).includes("selectReviewPlayer"), "Changed review interactions");
    await openRecapMatch("peak");
    verify(body.textContent.includes("读取战绩失败"), "Mismatched game was accepted");
  })()`, context);
  console.log("recap.js render verification passed: 6 templates x 3 formats + 14 environments + two-way travel + atlas + bento wall");
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
