/* 海斗回顾 · 每个停靠点固定一组数据。环境特效独立循环，不会向前翻页。 */
const RecapFilm = (() => {
  const durations = [6, 16, 16, 11, 10, 14, 12, 15, 11];

  function create(screenFX, data, reduced = false) {
    const g = screenFX.getContext("2d", { alpha: false });
    const { meta, overview: ov, champions, rhythm, augments, persona } = data;
    const hero = champions.top5[0] || champions.signature || {};
    const mate = data.social?.bestDuo;
    const aug = augments.topAugments?.[0];
    const record =
      data.records?.find((r) => r.key === "maxDamage" && Number(String(r.valueText).replace(/,/g, "")) > 0) ||
      data.records?.find((r) => r.key === "maxKills") ||
      data.records?.[0];
    const high = record?.valueText || String(ov.wins);
    const subject = record?.label || "获胜场次";
    const memory = record?.date?.replace("/", "   /   ") || meta.periodLabel;
    const lead =
      record?.championName && record.championId !== hero.id
        ? "还记得那一局，你用的是谁吗？"
        : "还记得那一局的数字吗？";
    const control = { x: 0, y: 0, hero: 0, honor: 0, page: 0, focus: 0 };
    const laurels = [
      { label: "出场榜", color: "#ffd78f", pick: hero },
      { label: "胜率王", color: "#73ffce", pick: champions.winLeaders?.[0] },
      { label: "MVP 王", color: "#ffe28c", pick: champions.mvpLeaders?.[0] },
      { label: "输出王", color: "#ff9387", pick: champions.damageKing },
    ].filter(h => h.pick);
    const lineup = champions.top5.slice(0, 5),
      pool = augments.topAugments || [];
    const kit = (record?.augments || []).slice(0, 6);
    const bests = (data.records || []).filter((r) => r !== record).slice(0, 8);
    const icons = new Map();
    const landscape = (zone) => RecapWorld.asset(data, zone);
    const siegeUrl = landscape(9);
    const art = (zone) => icons.get(landscape(zone));
    const preload = [
      ...RecapWorld.places.map((_, i) => landscape(i)),
      landscape("atlas"),
      landscape("gate"),
      meta.profileIconUrl,
      mate?.profileIconUrl,
      ...(data.social?.topTeammates || []).slice(0, 5).map((p) => p.profileIconUrl),
      ...lineup.flatMap((h) => [h.iconUrl, h.splashUrl, h.topAugment?.iconUrl]),
      ...laurels.flatMap(({pick}) => [pick.iconUrl, pick.splashUrl, pick.topAugment?.iconUrl]),
      ...pool.map((a) => a.iconUrl),
      ...kit.map((a) => a.iconUrl),
      ...bests.flatMap((r) => [r.championSplashUrl, ...(r.augments || []).map((a) => a.iconUrl)]),
    ];
    let artwork,
      skinName = "",
      highlightArt,
      augIcon,
      rewardArt;
    const portraits = new WeakMap();
    // 加载页竖画保留完整头部。只在素材变更时计算一次边缘蒙版。
    function portrait(img) {
      if (portraits.has(img)) return portraits.get(img);
      const layer = document.createElement("canvas");
      layer.width = img.naturalWidth;
      layer.height = img.naturalHeight;
      const c = layer.getContext("2d");
      c.drawImage(img, 0, 0);
      const mask = c.createLinearGradient(0, 0, layer.width, 0);
      for (const [x, a] of [
        [0, 0],
        [0.08, 0.54],
        [0.25, 1],
        [0.8, 1],
        [1, 0],
      ])
        mask.addColorStop(x, "rgba(0,0,0," + a + ")");
      c.globalCompositeOperation = "destination-in";
      c.fillStyle = mask;
      c.fillRect(0, 0, layer.width, layer.height);
      const ends = c.createLinearGradient(0, 0, 0, layer.height);
      for (const [at, opacity] of [
        [0, 0],
        [0.19, 1],
        [0.68, 1],
        [1, 0],
      ])
        ends.addColorStop(at, "rgba(0,0,0," + opacity + ")");
      c.fillStyle = ends;
      c.fillRect(0, 0, layer.width, layer.height);
      portraits.set(img, layer);
      return layer;
    }
    let active = true,
      choice = 0;
    async function imageOf(...urls) {
      for (const src of new Set(urls.filter(Boolean))) {
        if (!active) return null;
        const img = new Image();
        img.src = src;
        try {
          await img.decode();
          if (img.naturalWidth) return img;
        } catch (_) {
          /* 离线时用本地原画 */
        }
      }
      return null;
    }
    function chooseSkin(skin) {
      const version = ++choice;
      const id = Number(skin?.championId);
      const matched = lineup.find((h) => h.id === id);
      const local = Number.isSafeInteger(id) && id > 0 ? "/assets/heroes/" + id + "_splash.jpg" : "";
      const load = skin ? imageOf(skin.splashUrl, skin.portraitUrl) : Promise.resolve(null);
      return load.then(async (img) => {
        const picture = img || (await imageOf(matched?.splashUrl, hero.splashUrl, local));
        const main = skin && id === hero.id && img ? img : await imageOf(hero.splashUrl, local);
        if (!active || choice !== version) return;
        rewardArt = picture;
        artwork = main;
        skinName = skin && id === hero.id && img ? skin.skinName : "";
        return !!img;
      });
    }
    const ready = Promise.all([
      ...Array.from(new Set(preload.filter(Boolean)), (url) => imageOf(url).then((img) => icons.set(url, img))),
      imageOf(hero.splashUrl).then((img) => {
        if (!choice) artwork = rewardArt = img;
      }),
      imageOf(record?.championSplashUrl).then((img) => {
        highlightArt = img;
      }),
      imageOf(aug?.iconUrl).then((img) => {
        augIcon = img;
      }),
    ]);
    let halfW = 800,
      halfH = 450;
    function cover(img, x, y, w, h, focus = 0.5) {
      if (!img) return;
      const z = Math.max(w / img.naturalWidth, h / img.naturalHeight);
      g.drawImage(
        img,
        (img.naturalWidth - w / z) * focus,
        (img.naturalHeight - h / z) * 0.27,
        w / z,
        h / z,
        x,
        y,
        w,
        h,
      );
    }
    function fade(x, y, X, Y, ...colors) {
      const f = g.createLinearGradient(x, y, X, Y);
      colors.forEach((c, i) => f.addColorStop(i / (colors.length - 1), c));
      return f;
    }
    function title(str, y, size, color, tracking = 1, max = 1120, weight = 700) {
      ink(String(str || ""), y, size, color, tracking, "Microsoft YaHei", weight, max);
    }
    function disc(x, y, r, col) {
      g.fillStyle = col;
      g.beginPath();
      g.arc(x, y, r, 0, Math.PI * 2);
      g.fill();
    }
    function ring(x, y, r, col, w = 1) {
      g.strokeStyle = col;
      g.lineWidth = w;
      g.beginPath();
      g.arc(x, y, r, 0, Math.PI * 2);
      g.stroke();
    }
    function shards(t, size, reverse = false) {
      const f = reverse ? 1 - ease(t) : ease(t);
      for (const [a, h, u, w, p] of debris.slice(0, 105)) {
        const r = (h * 980 + 99) * f;
        transform(cos(a) * r, sin(a) * r, a + t * 3 + p, (0.24 + u) * size, () => {
          shape(
            [
              [-33, 0],
              [29, -7],
              [6, 10],
            ],
            fade(-30, 0, 30, 0, u > 0.4 ? cyan : pink, "#0d2f6d28"),
          );
          shape(
            [
              [-33, 0],
              [29, -7],
            ],
            pale,
            1.2,
          );
        });
      }
    }
    // 使用透视投影构造机械环和棱晶。
    const pi = Math.PI,
      tau = 2 * pi,
      { sin, cos, pow, abs } = Math,
      cyan = "#65f5ff",
      pink = "#f581ff",
      warm = "#ffb855",
      pale = "#fff5d1";
    let seed = 111 + ov.games * 7 + ov.wins * 31;
    const rand = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
    const clamp = (x) => Math.max(0, Math.min(1, x)),
      s = (x) => clamp(x) ** 2 * (3 - 2 * clamp(x)),
      ease = (x) => 1 - (1 - clamp(x)) ** 4;
    const debris = Array.from({ length: 530 }, () => [rand() * tau, rand(), rand(), rand(), rand() * tau]);
    function shape(v, color, w = 0) {
      g.beginPath();
      for (let i = 0; i < v.length; i++) g[i ? "lineTo" : "moveTo"](...v[i]);
      if (w) {
        g.lineWidth = w;
        g.strokeStyle = color;
        g.stroke();
      } else {
        g.closePath();
        g.fillStyle = color;
        g.fill();
      }
    }
    function transform(x, y, rot, z, draw) {
      g.save();
      g.translate(x, y);
      g.rotate(rot);
      g.scale(z, z);
      draw();
      g.restore();
    }
    function alpha(v, draw) {
      if (v <= 0) return;
      g.save();
      g.globalAlpha *= clamp(v);
      draw();
      g.restore();
    }
    function wash(x, y, w, h, c, v = 1) {
      alpha(v, () => {
        g.translate(x, y);
        g.scale(w, h);
        const f = g.createRadialGradient(0, 0, 0, 0, 0, 1);
        f.addColorStop(0, c);
        f.addColorStop(0.35, c + "63");
        f.addColorStop(1, c + "00");
        g.fillStyle = f;
        g.fillRect(-1, -1, 2, 2);
      });
    }
    function ink(text, y, n, c, ls = 0, font = "Bahnschrift", b = 500, max = 1160) {
      g.font = b + " " + n + "px " + font + ",Microsoft YaHei,sans-serif";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.letterSpacing = ls + "px";
      g.fillStyle = c;
      g.fillText(text, ls / 2, y, max);
    }
    function burn(x, y, r, c) {
      wash(x, y, r, r, c, 0.9);
      wash(x, y, 3 * r, r * 0.044, c, 0.85);
      wash(x, y, r * 0.023, r * 0.88, pale);
      wash(x, y, r * 0.26, r * 0.21, "#ffffff");
    }
    function gear(z, theta, tilt, j, t) {
      const R = 273,
        ct = cos(tilt),
        st = sin(tilt),
        major = j % 2 === 0 ? cyan : pink;
      function at(u, r = 1, deep = 0) {
        const x = cos(u) * R * r,
          y = sin(u) * R * r;
        const w = 805 / (z + st * y + deep);
        return [x * w, (y * ct - deep * st) * w];
      }
      function arc(r, a, b, c, l, k = 50, d = 0) {
        shape(
          Array.from({ length: k + 1 }, (_, i) => at(a + ((b - a) * i) / k, r, d)),
          c,
          l,
        );
      }
      transform(0, 0, j * 0.77 + 0.08 * t, 1, () => {
        arc(1.03, 0, tau, major + "68", 2, 96);
        arc(0.855, 0, tau, "#ffe4aa91", 1, 96);
        arc(1.154, 0, tau, major + "38", 1, 96);
        for (let i = 0; i < 12; i++) {
          const a = theta + (i * pi) / 6,
            b = a + 0.464;
          const points = [
            at(a, 1),
            at(a + 0.07, 0.92),
            at(b - 0.048, 0.92),
            at(b, 1),
            at(b - 0.05, 1.11),
            at(a + 0.063, 1.11),
          ];
          const f = g.createLinearGradient(...points[0], ...points[3]);
          f.addColorStop(0, "#081125");
          f.addColorStop(0.38, i % 3 ? "#14366a" : "#4c4577");
          f.addColorStop(0.83, "#070a1c");
          f.addColorStop(1, "#937f64");
          shape([points[1], points[2], at(b - 0.048, 0.92, 25), at(a + 0.07, 0.92, 25)], "#06081b");
          shape(points, f);
          shape([...points, points[0]], "#fcc681ac", 1.4);
          arc(0.973, a + 0.07, b - 0.06, major, 3.4, 9);
          arc(1.048, a + 0.08, b - 0.092, "#dcefff7c", 1.25, 8);
          const mid = a + 0.234;
          shape([at(mid, 0.86), at(mid + 0.037, 0.998), at(mid, 1.08), at(mid - 0.037, 0.998)], major);
          for (let m = 0; m < 5; m++) {
            const u = a + 0.071 * m + 0.09;
            shape([at(u, 1.158), at(u, m === 2 ? 1.21 : 1.18)], "#bdefff99", 1.5);
          }
          if (i % 3 === 0) burn(...at(mid, 0.94), Math.min(75, 26000 / z), major);
        }
        for (let r = 0; r < 3; r++) arc(0.8 - r * 0.028, -theta + r * 2, -theta + r * 2 + 1, major, 1.5);
      });
    }
    function prism(t, scale) {
      const model = [];
      function v(i, y, r = 1) {
        const u = (i * pi) / 3 + t * 1.19;
        let x = cos(u) * 115 * r,
          z = sin(u) * 115 * r;
        return [x, y * 0.965 + z * 0.26, z * 0.965 - y * 0.26];
      }
      const north = [0, -222, 56],
        south = [0, 222, -56];
      for (let i = 0; i < 6; i++) {
        const a = v(i, -48),
          b = v(i + 1, -48),
          c = v(i + 0.5, 53),
          d = v(i + 1.5, 53);
        model.push([north, a, b], [a, b, c], [b, c, d], [south, c, d]);
      }
      const avg = (f) => f.reduce((a, k) => a + k[2], 0) / 3;
      transform(0, 0, 0.14 * sin(t * 2), scale, () => {
        wash(0, 0, 255, 299, "#9232ff", 0.86);
        model
          .sort((a, b) => avg(a) - avg(b))
          .forEach((f, i) => {
            const pts = f.map(([x, y, z]) => [(x * 750) / (750 - z), (y * 750) / (750 - z)]);
            const gr = g.createLinearGradient(...pts[0], ...pts[1]);
            gr.addColorStop(0, ["#46f4ff", "#5624fc", "#f283ff", "#d3faff"][i % 4]);
            gr.addColorStop(0.54, ["#181053", "#0285bd", "#9e49f6"][i % 3]);
            gr.addColorStop(1, "#110b46");
            shape(pts, gr);
            shape([...pts, pts[0]], "#cdfaffaf", 1.9);
          });
        g.globalCompositeOperation = "lighter";
        burn(0, 0, 68 + 18 * cos(t * 8), cyan);
        burn(0, -210, 40, pink);
        burn(0, 210, 40, cyan);
      });
    }
    function impact(t) {
      const hit = t - 5.2,
        k = clamp(hit),
        charge = s((t - 3.46) / 1.26),
        after = hit >= 0,
        calm = s((hit - 2.3) / 2.2);
      g.save();

      const shake = reduced ? 0 : after ? 19 * Math.exp(-hit * 7) : charge * (1 - s((t - 4.4) / 0.3)) * 5;
      g.translate(shake * sin(t * 116), shake * cos(t * 81));
      if (!after) {
        clash(t);
      } else {
        const pop = ease(hit / 0.91),
          drift = 1 + hit * 0.14,
          flash = 1 - s(hit / 0.3);
        alpha(0.13 * s(hit / 0.7), () => cover(highlightArt, -halfW, -halfH, halfW * 2, halfH * 2));
        wash(0, 0, 1200, 810, "#4f0d4d", 0.67 * (1 - calm));
        wash(0, 0, 925, 536, "#ad4213", 0.71 - 0.53 * calm);
        wash(0, 0, 780, 285, "#17091b", 0.87);
        g.globalCompositeOperation = "lighter";
        for (const [a, h, u, w, p] of debris) {
          if (calm > 0.87 && u < 0.7) continue;
          const r = (100 + pow(h, 0.7) * 753) * pop * drift,
            m = cos(a),
            n = sin(a);
          const col = w > 0.5 ? warm : w < 0.12 ? focusColor() : "#ff4350";
          alpha((0.39 + 0.57 * u) * (1 - 0.85 * calm), () => {
            const l = 22 + u * 142 * (1 - s(hit / 0.8)) + 0.14 * r;
            shape(
              [
                [m * r, n * r],
                [m * (r + l), n * (r + l)],
              ],
              col + "9b",
              w * 2,
            );
            if (u > 0.82) {
              transform(m * r, n * r + hit * hit * 12, a + 0.47 * sin(hit * 2 + p), (0.2 + w) * pop, () => {
                const gr = g.createLinearGradient(-32, 0, 59, 0);
                gr.addColorStop(0, col);
                gr.addColorStop(1, "#5d0726");
                shape(
                  [
                    [-42, 0],
                    [41, -6],
                    [8, 14],
                  ],
                  gr,
                );
                shape(
                  [
                    [8, 14],
                    [34, 19],
                    [41, -6],
                  ],
                  col + "6e",
                );
                shape(
                  [
                    [-42, 0],
                    [41, -6],
                  ],
                  pale,
                  1.9,
                );
              });
            }
          });
        }
        for (let j = 0; j < 4; j++) {
          const v = clamp((hit - 0.074 * j) / 0.85);
          if (v > 0 && v < 1)
            alpha(1 - v, () => {
              g.beginPath();
              g.arc(0, 0, 920 * ease(v), 0, tau);
              g.lineWidth = 3 + j * 2;
              g.strokeStyle = j % 2 ? cyan : warm;
              g.stroke();
            });
        }
        g.globalCompositeOperation = "source-over";
        const metal = g.createLinearGradient(0, -160, 0, 130);
        ["#ffb44c", "#ffffed", "#ffed9c", "#ff8527", "#fff2bd"].forEach((h, i) => metal.addColorStop(i / 4, h));
        const settle = s((hit - 1.1) / 1.12);
        transform(
          0,
          -18 - 121 * settle,
          -0.048 * (1 - s(hit / 1.3)),
          1 + 0.68 * (1 - ease(hit / 0.49)) - 0.45 * settle,
          () => {
            g.shadowColor = "#3f0c16";
            g.shadowBlur = 18;
            ink(high, 11, 317, "#9c3f16", -11, "Bahnschrift", 700);
            ink(high, 0, 317, metal, -11, "Bahnschrift", 700);
            g.shadowBlur = 0;
            burn(-494 + 993 * ease(hit / 1.7), -111, 96, warm);
          },
        );
        alpha(s(hit / 0.6), () => ink(subject, -276, 29, pale, 10));
        alpha(settle, () => {
          title(record?.championName || meta.name, 10, 53, pale, 6, 890);
          const info = [
            record?.date,
            record?.durationText,
            record?.win == null ? "" : record.win ? "胜利" : "落败",
            record?.kdaText,
          ].filter(Boolean);
          title(info.join("     /     ") || meta.periodLabel, 83, 29, ivory, 2, 1020);
          if (kit.length) {
            const gap = Math.min(246, 1180 / kit.length);
            kit.forEach((a, i) =>
              at((i - (kit.length - 1) / 2) * gap, 205, () => {
                const k = ease((hit - 1.65 - i * 0.14) / 0.58);
                if (!k) return;
                badge(a, 0, 0, 65 * k, flow + i, true);
                word(a.name, 0, 99, 23, pale, gap - 16);
              }),
            );
          } else stat("场均输出", fmt(ov.avgDamage), 0, 225, 400, brass);
        });
        alpha(flash, () => {
          g.fillStyle = "#fff3d2";
          g.fillRect(-halfW - 55, -halfH - 55, halfW * 2 + 110, halfH * 2 + 110);
        });
      }
      g.restore();
    }

    function dust(t, color = cyan, speed = 1) {
      t = flow;
      for (const [a, h, u, w, p] of debris.slice(0, 225)) {
        const x = cos(a) * h * 1110 + sin(p + t * 0.51) * 35;
        const y = ((u * 1200 + t * (12 + w * 25) * speed) % 1200) - 600;
        alpha(0.23 + 0.4 * w, () => disc(x, y, w * 1.8 + 0.5, color));
      }
    }
    const mint = "#80efdf",
      ivory = "#fff6df",
      brass = "#f6ce82",
      steel = "#aec6dc";
    const fmt = (x) => Number(x ?? 0).toLocaleString("en-US");
    const percent = (x) => (x == null ? "—" : Number(x.toFixed(1)) + "%");
    const hex = (x, y, r, offset = 0) =>
      Array.from({ length: 6 }, (_, i) => [
        x + cos(offset + (i * pi) / 3) * r,
        y + sin(offset + (i * pi) / 3) * r,
      ]);
    function outline(pts, col, w = 1) {
      shape([...pts, pts[0]], col, w);
    }
    function at(x, y, fn) {
      transform(x, y, 0, 1, fn);
    }
    function word(str, x, y, n, col = ivory, max = 1080, b = 600, sp = 1) {
      at(x, 0, () => title(str, y, n, col, sp, max, b));
    }
    function stat(label, val, x, y, width = 230, col = ivory, n = 43) {
      at(x, y, () => {
        ink(String(val ?? "—"), -9, n, col, 0, "Bahnschrift", 650, width);
        title(label, 33, 21, steel, 2, width, 500);
      });
    }
    function stripe(x, y, w, c) {
      shape(
        [
          [x - w / 2, y],
          [x + w / 2, y],
        ],
        fade(x - w / 2, y, x + w / 2, y, c + "00", c, c + "00"),
        1.4,
      );
      shape(
        [
          [x - 6, y],
          [x, y - 5],
          [x + 6, y],
          [x, y + 5],
        ],
        c,
      );
    }
    // 每个槽位都取自这位玩家真实选择的强化，等级决定金属框和光束的颜色。
    function badge(entry, x, y, r, t, glow = false) {
      const c = entry?.rarityColor || brass,
        img = icons.get(entry?.iconUrl);
      at(x, y, () => {
        if (glow) wash(0, 0, r * 2.1, r * 1.98, c, 0.41);
        const edge = fade(-r, -r, r, r, "#fffbdf", c, "#33364f", c, "#fffbdf");
        shape(hex(0, 0, r, pi / 6), edge);
        shape(hex(0, 0, r * 0.925, pi / 6), fade(0, -r, 0, r, "#090e25", "#1d2340", "#070a17"));
        outline(hex(0, 0, r * 0.82, pi / 6), c + "ac", 1);
        wash(0, 0, r * 0.89, r * 0.88, c, 0.54);
        if (img) cover(img, -r * 0.59, -r * 0.59, r * 1.18, r * 1.18);
        else word(entry?.name?.slice(0, 1) || "?", 0, 0, r * 0.65, c, r);
        if (glow) {
          const a = ((flow + Math.abs(t) * 0.1) * 0.33) % 1,
            p = hex(0, 0, r, pi / 6),
            k = Math.floor(a * 6),
            u = a * 6 - k;
          const [ax, ay] = p[k],
            [bx, by] = p[(k + 1) % 6];
          burn(ax + (bx - ax) * u, ay + (by - ay) * u, r * 0.25, c);
        }
      });
    }
    // 固定阅读位置和环境动画分别计时。台座、晶柱和能量轨迹共享一个着地点。
    let flow = 0,
      rise = 1,
      flashAge = 5,
      burst = null;
    const palette = [cyan, brass, pink, mint, "#ff917e", "#9394ff"];
    function orbit(x, y, w, h, c, line = 1, start = 0, span = tau) {
      shape(
        Array.from({ length: 65 }, (_, i) => {
          const a = start + (span * i) / 64;
          return [x + w * cos(a), y + h * sin(a)];
        }),
        c,
        line,
      );
    }
    function dais(x, y, w, d, c, phase = 0) {
      const rim = (z, k = 1) =>
        Array.from({ length: 12 }, (_, j) => [x + w * k * cos((j * pi) / 6), y + z + d * k * sin((j * pi) / 6)]);
      const low = rim(19, 1.03),
        high = rim(0);
      wash(x, y + 15, w * 1.42, d * 2.7, "#010817", 0.92);
      for (let i = 0; i < 6; i++) {
        const face = [high[i], high[i + 1], low[i + 1], low[i]];
        shape(face, ["#152b42", "#16314a", "#0a182c", "#1d3852", "#152741", "#344d60"][i]);
        shape([low[i], low[i + 1]], i % 2 ? c + "99" : brass + "a1", 2);
      }
      shape(high, fade(0, y - d, 0, y + d, "#102843", "#081326", "#183551"));
      outline(high, brass + "af", 1.6);
      outline(rim(0, 0.91), c + "b8", 1.4);
      for (let j = 0; j < 3; j++)
        orbit(x, y, w * 0.78, d * 0.78, c, 2.3, phase + flow * 0.49 + (j * tau) / 3, 0.98);
      wash(x, y, w, d * 1.3, c, 0.42);
    }
    function flux(x, y, X, Y, col, lift = 60, phase = 0) {
      const pt = (u, k = 0) => [
        lerp(x, X, u),
        lerp(y, Y, u) - sin(pi * u) * (lift + k * sin(u * 7 + flow * 2.2 + phase)),
      ];
      for (const k of [-12, 0, 13]) {
        const nodes = Array.from({ length: 49 }, (_, i) => pt(i / 48, k));
        shape(nodes, col + "26", 6);
        shape(nodes, col + (k ? "87" : "df"), k ? 1.1 : 2);
      }
      const [a, b] = pt((flow * 0.39 + phase) % 1);
      burn(a, b, 22, col);
      disc(a, b, 3, ivory);
    }
    function lightwell(x, y, w, h, c, p) {
      const k = 0.64 + 0.21 * sin(flow * 2.5 + p);
      shape(
        [
          [x - w, y],
          [x - w * 0.49, y - h],
          [x + w * 0.49, y - h],
          [x + w, y],
        ],
        fade(0, y - h, 0, y, c + "00", c + "12", c + "62"),
      );
      for (let i = 0; i < 15; i++) {
        const u = (i * 0.174 + flow * (0.18 + 0.23 * salt(i + p))) % 1;
        const px = x + (salt(i + 51 + p) - 0.5) * w * 1.77,
          py = y - h * u;
        alpha((1 - u) * k, () =>
          shape(
            [
              [px, py],
              [px, py - 2 - 14 * salt(i)],
            ],
            c,
            1.8,
          ),
        );
      }
      wash(x, y, w * 1.4, 23, c, 0.88);
    }
    function tower(x, y, w, h, col, selected, phase) {
      const d = w * 0.32,
        tip = y - h;
      dais(x, y, w * 1.31, d * 1.5, col, phase);
      lightwell(x, y, w * 1.08, h + 100, col, phase);
      const top = [x, tip],
        left = [x - w, tip + Math.min(h * 0.49, w * 1.35)],
        right = [x + w, left[1]],
        spine = [x + w * 0.23, tip + Math.min(h * 0.71, w * 2)];
      const a = [x - w * 0.65, y],
        b = [x + w * 0.6, y],
        f = [x, y + d * 0.74];
      shape([top, left, a, f, b, right], col);
      shape([left, a, f, spine], fade(x, tip, x, y, "#edffff", col, "#123750"));
      shape([right, spine, f, b], fade(x, tip, x, y, col, "#092343", col + "5a"));
      shape([top, left, spine], ivory + "cd");
      shape([top, right, spine], col + "d3");
      shape([a, [x - w * 0.52, y - h * 0.37], spine, f], "#ffffff25");
      shape([left, top, right, b], col, 1.5);
      shape([top, spine, f], ivory + "98", 1.15);
      if (selected) {
        const u = (flow * 0.6) % 1;
        orbit(x, y - u * h, w * 1.22, d, col, 2.2, flow, 4.9);
        burn(x, tip, 44, col);
        wash(x, tip, w * 3.1, 6, ivory, 0.97);
      }
    }
    function portal() {
      wash(-334, -70, 649, 512, "#03112a", 0.96);
      // 用召唤师头像作为城门通行徽记。外圈为当年的真实强化选择。
      at(309, -42, () => {
        wash(0, 0, 416, 390, "#00142d", 0.91);
        disc(0, 0, 187, "#081424ad");
        gear(902, flow * 0.105, 0.08, 0, flow);
        const rim = fade(0, -161, 0, 161, "#fff4c1", "#a67738", "#f3c977", "#70401b");
        outline(hex(0, 0, 164, pi / 6), rim, 9);
        outline(hex(0, 0, 175, pi / 6), brass + "70", 1.4);
        summoner(meta, 0, 0, 154, brass, meta.name?.slice(0, 1) || "✦");
        for (const d of [-1, 1]) burn(0, d * 164, 27, brass);
        pool.slice(0, 6).forEach((a, i) => {
          const b = (i * tau) / 6 + flow * 0.16;
          const x = cos(b) * 266,
            y = sin(b) * 236;
          badge(a, x, y, 37 + 7 * sin(b), flow + i, true);
        });
      });
      at(-311, -8, () => {
        title(meta.periodLabel, -221, 24, brass, 6, 493);
        title(meta.name, -157, 33, ivory, 2, 480);
        stripe(0, -111, 475, brass);
        title(aug ? "海克斯回顾" : "海斗回顾", -34, 78, ivory, 3, 532, 900);
        title(fmt(ov.games) + " 场对局　·　" + fmt(ov.activeDays) + " 天出战", 56, 30, mint, 2, 515);
        title(
          aug
            ? fmt(augments.totalPicked) + " 次选择   /   " + fmt(augments.uniqueCount) + " 种强化"
            : fmt(ov.wins) + " 场胜利",
          116,
          24,
          brass,
          2,
          502,
        );
        title(memory + "     " + subject, 213, 22, steel, 2, 486);
        title(record?.augments?.length ? "还记得那局选了什么强化吗？" : lead, 259, 23, ivory, 1, 510);
      });
    }

    const months = (rhythm.monthly || []).slice(-12);
    const bestMonth = months.reduce((best, m) => (m.games > (best?.games || 0) ? m : best), null);
    const modes = (ov.modeBreakdown || []).slice(0, 2);
    const roles = (ov.roleBreakdown || []).slice(0, 6);
    if (modes.length) {
      const tail = (ov.modeBreakdown || []).slice(2);
      const games = tail.reduce((n, m) => n + m.games, 0),
        wins = tail.reduce((n, m) => n + m.wins, 0);
      if (games)
        modes.push({
          name: tail.length === 1 ? tail[0].name : "其他模式",
          games,
          wins,
          winRate: (wins / games) * 100,
        });
    }
    function overview(t) {
      if (!modes.length || !roles.length) return ledger(t);
      const slide = s((t - 6.7) / 1.14);
      alpha(1 - slide, () => transform(0, -210 * slide, slide * 0.08, 1 + 0.4 * slide, () => paths(t)));
      alpha(slide, () => transform(0, 155 * (1 - slide), 0, 0.78 + 0.22 * slide, () => ledger(t - 6.7)));
    }
    function paths() {
      const role = roles[control.role] || roles[0];
      wash(-330, -52, 547, 469, "#041029", 0.91);
      word("对局模式", -327, -311, 32, brass, 450, 800, 4);
      word("英雄定位", 298, -311, 32, brass, 450, 800, 4);
      dais(-326, 92, 244, 48, cyan);
      at(-326, -86, () => {
        disc(0, 0, 176, "#06162eea");
        gear(1307, flow * 0.125, 0.08, 0, flow);
        let pos = -pi / 2;
        modes.forEach((m, i) => {
          const span = (tau * m.games) / Math.max(1, ov.games);
          orbit(0, 0, 132, 132, palette[i], 20, pos + 0.01, Math.max(0.001, span - 0.02));
          burn(132 * cos(pos), 132 * sin(pos), 23, palette[i]);
          pos += span;
        });
        ink(fmt(ov.games), -14, 79, ivory, -2);
        title("总场次", 48, 22, steel, 4);
      });
      modes.forEach((m, i) => {
        const y = 197 + 44 * i;
        shape(hex(-570, y, 8, pi / 6), palette[i]);
        word(m.name, -448, y, 22, palette[i], 205);
        word(m.games + " 局", -262, y, 23, ivory, 123);
        word("胜率 " + percent(m.winRate), -128, y, 20, steel, 150);
      });
      const roleBarWidth = 272;
      wash(348, -16, 485, 386, "#021126", 0.83);
      roles.forEach((r, i) => {
        const y = -188 + i * 62,
          c = palette[i],
          chosen = r === role;
        const progress = Math.max(0, Math.min(1, r.share / 100)) * ease((rise - 0.06 * i) * 1.3);
        if (chosen) wash(310, y, 330, 32, "#c8aa6e", 0.18);
        word(r.name, 78, y, 22, chosen ? brass : ivory, 112);
        g.fillStyle = "#15283a";
        g.fillRect(145, y - 5, roleBarWidth, 10);
        const barColor = chosen ? brass : c;
        g.fillStyle = fade(145, y, 145 + roleBarWidth * progress, y, barColor + "85", barColor);
        g.fillRect(145, y - 5, roleBarWidth * progress, 10);
        word(r.games + " 局", 469, y, 18, steel, 64);
        word(percent(r.share), 548, y, 18, chosen ? brass : c, 76);
      });
      word(role.name + " 出战 " + role.games + " 局   ·   占比 " + percent(role.share), 309, 254, 22, brass, 577);
    }

    // 用 UTC 日序避免遇到夏令时错列。短周期按日展开，跨年长周期按月汇总。
    const days = rhythm.daily || rhythm.heatmap?.cells?.filter((d) => d.games) || [];
    const serial = (date) => Math.floor(Date.parse(date + "T00:00:00Z") / 86400000);
    const firstDay = serial(days[0]?.date),
      lastDay = serial(days.at(-1)?.date);
    const origin = firstDay - ((firstDay + 3) % 7);
    const weeks = Math.ceil((lastDay - origin + 1) / 7);
    const pitch = Math.min(47, 1104 / weeks);
    const byDate = new Map(days.map((d) => [serial(d.date), d]));
    const hotDay = days.reduce((best, d) => (d.games > (best?.games || 0) ? d : best), null);
    const tile = (i) => gridPoint(Math.floor((i - origin) / 7), (i - origin) % 7);
    const calendarOn = !!hotDay && weeks <= 54;
    const monthLabels = new Map();
    if (calendarOn) {
      let prev = -5;
      for (let i = firstDay; i <= lastDay; i++) {
        const d = new Date(i * 86400000);
        const col = Math.floor((i - origin) / 7);
        if (
          (i === firstDay || d.getUTCDate() === 15) &&
          (col - prev) * pitch >= 48 &&
          ![...monthLabels.values()].includes(d.getUTCMonth() + 1 + "月")
        ) {
          monthLabels.set(i, d.getUTCMonth() + 1 + "月");
          prev = col;
        }
      }
    }
    const gridPoint = (col, row) => {
      const k = row / 6;
      return [(col - (weeks - 1) / 2) * pitch * (0.79 + 0.23 * k), -134 + 221 * k + 47 * k * (k - 1)];
    };
    function timeline(t) {
      if (!calendarOn || t < 7.7) return clock(4);
      const current = byDate.get(control.date) || hotDay;
      word("你点亮了 " + fmt(days.length) + " 天", 0, -324, 47, ivory, 1020, 900, 4);
      word(
        days[0].date.replaceAll("-", ".") +
          "   —   " +
          days.at(-1).date.replaceAll("-", ".") +
          "       /       最长连续出战 " +
          ov.maxActiveDayStreak +
          " 天",
        0,
        -267,
        23,
        brass,
        1120,
      );
      const width = Math.min(578, (weeks * pitch) / 2 + 20);
      const plane = [
        [-width * 0.8, -164],
        [width * 0.8, -164],
        [width, 129],
        [-width, 129],
      ];
      shape(plane, fade(0, -160, 0, 132, "#102b43", "#081727"));
      outline(plane, "#8abdda", 3);
      for (const dir of [-1, 1]) {
        shape(
          [
            [dir * width * 0.8, -164],
            [dir * width, 129],
            [dir * (width + 8), 147],
            [dir * (width * 0.8 + 9), -162],
          ],
          "#304c66",
        );
        shape(
          [
            [dir * width * 0.8, -164],
            [dir * width, 129],
          ],
          brass,
          2,
        );
        flux(dir * width * 0.8, -164, dir * width, 129, cyan, 0);
      }
      shape(
        [
          [-width, 129],
          [width, 129],
          [width + 8, 147],
          [-width - 8, 147],
        ],
        "#0d223c",
      );
      for (const [i, label] of monthLabels)
        word(label, gridPoint(Math.floor((i - origin) / 7), 0)[0], -201, 19, steel, 56);
      const colors = ["#217898", "#17adc2", "#39dada", "#9dfff2"];
      for (let row = 0; row < 7; row++) {
        const [lo, y] = gridPoint(0, row);
        word("一二三四五六日"[row], lo - 56, y, 18, steel, 31);
        for (let col = 0; col < weeks; col++) {
          const i = origin + col * 7 + row;
          if (i < firstDay || i > lastDay) continue;
          const [x, y] = gridPoint(col, row),
            d = byDate.get(i),
            active = d === current,
            w = Math.min(22, pitch * (0.36 + row * 0.017));
          const h = d ? 5 + (14 * d.games) / hotDay.games : 2;
          const c = active ? brass : d ? colors[Math.min(3, Math.floor((d.games * 4) / hotDay.games))] : "#233d55";
          const top = hex(x, y - h, w, pi / 6).map(([a, b]) => [a, y - h + (b - y + h) * 0.86]);
          shape(
            top.map(([a, b]) => [a, b + h]),
            d ? "#124764" : "#142a43",
          );
          shape(top, c);
          outline(top, d ? ivory + "63" : "#3c566b", 1);
          if (d && d.games >= hotDay.games * 0.65) burn(x, y - h, w * 1.6, c);
        }
      }
      const i = serial(current.date),
        [x, y] = gridPoint(Math.floor((i - origin) / 7), (i - origin) % 7);
      lightwell(x, y - 10, 16, 113, brass, 1);
      burn(x, y - 14, 24, brass);
      transform(x, y - 49 + sin(flow * 2) * 3, 0, 0.47, () => {
        shape(
          [
            [0, -31],
            [18, 0],
            [0, 26],
            [-18, 0],
          ],
          brass,
        );
        shape(
          [
            [0, -31],
            [0, 26],
            [-18, 0],
          ],
          ivory,
        );
      });
      flux(x, y - 10, 0, 161, brass, -31);
      word(current === hotDay ? "出战最多的一天" : "当日战绩", -397, 211, 22, brass, 305);
      word(current.date.replaceAll("-", "."), -397, 264, 38, ivory, 310);
      stat("对局", current.games, -108, 238, 160, cyan);
      stat("胜 / 负", current.wins + " / " + (current.games - current.wins), 119, 238, 230, mint);
      stat("胜率", percent((100 * current.wins) / current.games), 391, 238, 240, brass);
    }
    function dayAt(x, y) {
      if (!calendarOn) return null;
      let hit = null,
        best = Infinity;
      for (const [i, d] of byDate) {
        const row = (i - origin) % 7,
          [u, v] = gridPoint(Math.floor((i - origin) / 7), row);
        const dist = Math.hypot(
          (x - u) / Math.min(25, pitch * (0.41 + 0.017 * row)),
          (y - v + 5 + (14 * d.games) / hotDay.games) / 17,
        );
        if (dist < 1.12 && dist < best) {
          best = dist;
          hit = i;
        }
      }
      return hit;
    }

    const duoMonths = (mate?.monthly || []).slice(-12);
    const peakDuo = duoMonths.reduce((best, m) => (m.games > (best?.games || 0) ? m : best), null);
    const friends = (data.social?.topTeammates || []).slice(0, 5);
    function team(t) {
      if (!peakDuo) return companion(t);
      const k = s((t - 6.15) / 1.1);
      alpha(1 - k, () => transform(-291 * k, -85 * k, 0, 1 - 0.78 * k, () => companion(t)));
      if (!k) return;
      alpha(k, () => {
        wash(-240, -8, 800, 600, "#094354", 0.84);
        wash(390, 145, 530, 590, "#46205a", 0.6);
        const current = duoMonths[control.month] || peakDuo;
        word(mate.name + " 和你的共同战绩", 0, -303, 42, ivory, 1030, 800, 4);
        word("同队 " + fmt(mate.games) + " 局     /     其中 " + fmt(mate.wins) + " 胜", 0, -235, 23, brass, 806);
        const step = Math.min(144, 636 / duoMonths.length);
        const coords = (m, i, key) => [
          -264 + (i - (duoMonths.length - 1) / 2) * step,
          96 - ((218 * m[key]) / peakDuo.games) * ease((t - 6.27 - 0.068 * i) / 1.58),
        ];
        duoMonths.forEach((m, i) => {
          const [x, y] = coords(m, i, "games");
          dais(x, 96, step * 0.44, 8, m === current ? brass : cyan, i);
          lightwell(x, 95, step * 0.29, 126 - y, cyan, i);
        });
        for (const key of ["games", "wins"]) {
          const c = key === "games" ? cyan : brass;
          const v = duoMonths.map((m, i) => coords(m, i, key));
          const x = key === "games" ? -429 : -144;
          shape(
            [
              [x - 55, -174],
              [x - 13, -174],
            ],
            c,
            4,
          );
          word(key === "games" ? "同队场次" : "共同胜场", x + 55, -174, 21, c, 185);
          shape([[v[0][0], 96], ...v, [v.at(-1)[0], 96]], fade(0, -130, 0, 97, c + "67", c + "04"));
          v.slice(1).forEach(([x, y], i) => flux(...v[i], x, y, c, 4, i * 0.138));
          v.forEach(([x, y], i) => {
            disc(x, y, 5, c);
            if (key === "games") {
              const m = duoMonths[i];
              word(m.month.slice(5) + "月", x, 127, 18, steel, step - 2);
              word(String(m.games), x, y - 24, 19, m === current ? brass : ivory, step - 2);
              if (m === current) {
                ring(x, y, 11, brass, 2);
                burn(x, y, 26, brass);
              }
            }
          });
        }
        stripe(-262, 173, 652, brass);
        word(
          current.month.replace("-", " 年 ") + " 月" + (current === peakDuo ? "   ·   并肩最多的月份" : ""),
          -262,
          211,
          23,
          brass,
          639,
        );
        word(
          current.games +
            " 局    " +
            current.wins +
            " 胜    胜率 " +
            percent((100 * current.wins) / current.games),
          -262,
          263,
          31,
          ivory,
          628,
        );
        word("同队出场榜", 350, -178, 25, brass, 402, 700, 4);
        friends.forEach((p, i) => {
          const y = -100 + i * 84,
            c = i === 0 ? brass : mint;
          const x = 350 + 170 * (1 - ease((t - 6.39 - i * 0.15) / 1.21));
          summoner(p, x - 160, y, 30, c, String(i + 1));
          word(p.name, x - 11, y - 13, 23, ivory, 215);
          word(p.games + " 局   " + p.wins + " 胜", x - 11, y + 19, 18, steel, 214);
          word(percent(p.winRate), x + 163, y, 25, c, 132);
        });
      });
    }
    function monthAt(x, y) {
      if (!duoMonths.length || y < -147 || y > 145) return null;
      const step = Math.min(144, 636 / duoMonths.length);
      const i = Math.round((x + 264) / step + (duoMonths.length - 1) / 2);
      return duoMonths[i] ? i : null;
    }

    const axes = persona.radar || [];
    function radar(t) {
      if (axes.length !== 6) return;
      const rise = ease((t - 3.03) / 1.65);
      const point = (i, r) => [r * cos((i * tau) / 6 - pi / 2), r * sin((i * tau) / 6 - pi / 2)];
      at(-283, -32, () => {
        title("你的六维表现", -269, 30, brass, 5, 501);
        for (const r of [41, 82, 123, 164]) outline(hex(0, 0, r, pi / 6), "#7bc9f763", 1.6);
        axes.forEach((a, i) => shape([[0, 0], point(i, 164)], "#c7eeff59", 1.2));
        const p = axes.map((a, i) => point(i, 164 * clamp(a.value / 100) * rise));
        shape(p, fade(-145, -110, 100, 159, cyan + "a6", pink + "93", brass + "97"));
        outline(p, mint, 2.5);
        axes.forEach((a, i) => {
          const [x, y] = point(i, 213);
          const xx = x * 1.23;
          word(a.label + "  " + a.value, xx, y - 9, 21, ivory, 172);
          word(a.rawText, xx, y + 19, 18, mint, 176, 500);
          disc(...p[i], 5, brass);
          burn(...p[i], 19, mint);
        });
        if (!reduced) shape([[0, 0], point(flow * 1.3, 166)], "#dfffefaa", 1.5);
      });
    }
    function recordFocus(r, t) {
      const img = icons.get(r.championSplashUrl);
      if (img) {
        if (img.naturalHeight > img.naturalWidth) {
          const w = Math.min(halfW * 1.05, 780),
            h = (w * img.naturalHeight) / img.naturalWidth;
          g.drawImage(portrait(img), 298 - w / 2, -halfH - 0.08 * Math.max(0, h - 2 * halfH), w, h);
        } else cover(img, -halfW, -halfH, halfW * 2, halfH * 2, 0.43);
      }
      g.fillStyle = fade(-halfW, 0, halfW, 0, "#050c21fa", "#081126b0", "#08112655");
      g.fillRect(-halfW, -halfH, halfW * 2, halfH * 2);
      g.fillStyle = fade(0, -195, 0, 300, "#02071600", "#040a1efe");
      g.fillRect(-halfW, -195, halfW * 2, halfH + 195);
      word(
        r.date + "    /    " + r.durationText + "    /    " + (r.win ? "胜利" : "落败"),
        -274,
        -285,
        26,
        r.win ? mint : brass,
        635,
      );
      word(r.label, -274, -192, 36, brass, 620, 700, 4);
      word(r.valueText, -274, -87, 81, ivory, 612, 900);
      word(r.championName + "      " + r.kdaText, -274, 10, 33, mint, 619);
      const picks = (r.augments || []).slice(0, 6);
      stripe(0, 70, 1151, brass);
      word(picks.length ? "该局强化" : "该局没有强化记录", 0, 110, 22, brass);
      const gap = Math.min(244, 1160 / Math.max(1, picks.length));
      picks.forEach((a, i) => {
        const x = (i - (picks.length - 1) / 2) * gap;
        badge(a, x, 201, 53, t, true);
        word(a.name, x, 281, 22, ivory, gap - 6);
      });
    }
    const pageOf = (t) => (bests.length > 4 && t >= 7.3 ? 1 : 0);
    function honors(t) {
      const detail = bests[control.detail];
      if (detail) return recordFocus(detail, t);
      const k = bests.length > 4 ? s((t - 6.53) / 1.54) : 0;
      if (!k) return monuments(t, bests.slice(0, 4));
      if (k < 1)
        alpha(1 - k, () =>
          transform(-1187 * k, 0, -0.09 * k, 1 - 0.26 * k, () => monuments(t, bests.slice(0, 4))),
        );
      alpha(k, () =>
        transform(1187 * (1 - k), 0, 0.09 * (1 - k), 0.74 + 0.26 * k, () =>
          monuments(t - 6.53, bests.slice(4, 8)),
        ),
      );
    }
    function inspect(index, t, x, y) {
      if (index === 1) {
        const isRole = t < 7.3 && modes.length && roles.length,
          items = isRole ? roles : months;
        const step = Math.min(161, 1172 / Math.max(1, months.length));
        const i = isRole
          ? Math.round((y + 188) / 62)
          : Math.round(x / step + (items.length - 1) / 2);
        if (items[i] && (isRole ? x >= 26 && x <= 600 : y >= -175 && y <= 185)) {
          control[isRole ? "role" : "ledgerMonth"] = i;
          return true;
        }
      }
      if (index === 2 && t < 7.7) {
        const d = Math.hypot(x - 306, y + 15);
        if (d > 121 && d < 337) {
          control.hour = (Math.round((Math.atan2(y + 15, x - 306) * 12) / pi) + 30) % 24;
          return true;
        }
      }
      if (index === 2 && t >= 8.7) {
        const d = dayAt(x, y);
        if (d != null) {
          control.date = d;
          return true;
        }
      }
      if (index === 5 && t >= 8.1) {
        const i = monthAt(x, y);
        if (i != null) {
          control.month = i;
          return true;
        }
      }
      if (index === 7 && t >= 1.4 && (bests.length <= 4 || t < 6.53 || t > 8.1) && Math.abs(y - 25) < 244) {
        if (control.detail != null) {
          control.detail = null;
          return true;
        }
        const start = pageOf(t) * 4,
          n = Math.min(bests.length - start, 4);
        const i = Math.round(x / Math.min(351, 1176 / n) + (n - 1) / 2);
        if (i >= 0 && i < n) {
          control.detail = start + i;
          return true;
        }
      }
      return false;
    }
    function ledger() {
      const m = months[control.ledgerMonth] || bestMonth;
      const gap = Math.min(161, 1172 / Math.max(1, months.length));
      for (const x of [-460, 0, 460]) wash(x, -299, 449, 128, "#050e20", 0.91);
      word(fmt(ov.games) + " 场对局", 0, -325, 39, ivory, 522, 800, 4);
      word(fmt(ov.wins) + " 胜    /    " + fmt(ov.losses) + " 负", 0, -270, 24, mint);
      stat("胜率", percent(ov.winRate), -477, -307, 212, mint, 39);
      stat("最长连胜", ov.maxWinStreak, -253, -307, 185, brass, 39);
      stat("KDA", ov.kda, 263, -307, 175, ivory, 39);
      stat("活跃天数", fmt(ov.activeDays) + " 天", 478, -307, 202, brass, 39);
      const baseline = 139;
      wash(0, 0, 956, 358, "#020e25", 0.72);
      for (const y of [baseline - 90, baseline - 180, baseline - 270])
        shape([[-576, y], [576, y]], "#c8e4ff1c", 1);
      const peakGames = Math.max(1, bestMonth?.games || 1);
      const nodes = months.map((q, i) => {
        const x = (i - (months.length - 1) / 2) * gap,
          reveal = ease((rise - i * 0.027) * 1.5),
          total = 238 * q.games / peakGames * reveal,
          win = total * q.wins / Math.max(1, q.games);
        return { q, i, x, total, win, selected: q === m };
      });
      const spread = months.length === 1 ? 220 : Math.min(118, gap * 0.82);
      const ends = [{ x: (nodes[0]?.x || 0) - spread, total: 0, win: 0 }, ...nodes, { x: (nodes.at(-1)?.x || 0) + spread, total: 0, win: 0 }];
      const ridge = (key) => {
        const pts = [];
        for (let i = 0; i < ends.length - 1; i++) {
          const a = ends[i], b = ends[i + 1];
          if (!i) pts.push([a.x, baseline - a[key]]);
          for (let j = 1; j <= 16; j++) {
            const u = j / 16, smooth = u * u * (3 - 2 * u);
            pts.push([a.x + (b.x - a.x) * u, baseline - (a[key] + (b[key] - a[key]) * smooth)]);
          }
        }
        return pts;
      };
      const totalRidge = ridge("total"), winRidge = ridge("win");
      const fillRidge = (top, bottom, color) => {
        g.beginPath();
        top.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
        [...bottom].reverse().forEach(([x, y]) => g.lineTo(x, y));
        g.closePath();
        g.fillStyle = color;
        g.fill();
      };
      const floor = [[ends[0].x, baseline], [ends.at(-1).x, baseline]];
      fillRidge(winRidge, floor, fade(0, -45, 0, baseline, "#65eee5c9", "#1689a78c", "#09284c0b"));
      fillRidge(totalRidge, winRidge, fade(0, -110, 0, baseline, "#c0a5ffbb", "#625e94a1", "#1723470c"));
      // 极光纹理沿胜负两层的边界起伏，保持数据点的位置固定。
      for (const [i, [x, y]] of totalRidge.entries()) {
        const split = winRidge[i][1];
        const glow = 0.5 + 0.5 * sin(x * 0.043 - flow * 1.7 + sin(x * 0.13 + flow));
        if (split - y > 2)
          shape([[x, y], [x, y + (split - y) * glow]], "#e6cdff28", 1.5);
        if (baseline - split > 2)
          shape([[x, split], [x, split + (baseline - split) * (1 - glow)]], "#8fffff2c", 1.5);
      }
      for (const [points, color] of [[winRidge, "#72f4eb"], [totalRidge, "#d7c5ff"]]) {
        g.beginPath();
        points.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
        g.strokeStyle = color + "bb";
        g.lineWidth = 2;
        g.shadowColor = color;
        g.shadowBlur = 12;
        g.stroke();
        g.shadowBlur = 0;
      }
      shape([[-576, baseline], [576, baseline]], "#9bb0bf", 1.2);
      nodes.forEach(({ q, i, x, total, selected }) => {
        const peakY = baseline - total;
        const hovered = control.hoverMonth === i;
        if (selected) {
          shape([[x, peakY - 12], [x, baseline]], brass, 1.3);
          ring(x, peakY, 10, brass, 2);
          ring(x, peakY, 14 + 2 * sin(flow * 2), brass + "70", 1);
          burn(x, peakY, 27, brass);
        }
        const wr = Math.max(0, Math.min(1, (q.winRate ?? 0) / 100));
        const tint = wr >= .6 ? "#56f5c8" : wr >= .5 ? "#77caff" : wr >= .4 ? "#c29aff" : "#ff8aac";
        const radius = (5.5 + 8 * Math.sqrt(q.games / peakGames)) * (hovered ? 1.32 : 1);
        const glow = g.createRadialGradient(x, peakY, 1, x, peakY, radius * 3.1);
        glow.addColorStop(0, tint + "bb");
        glow.addColorStop(1, tint + "00");
        g.fillStyle = glow;
        g.beginPath();
        g.arc(x, peakY, radius * 3.1, 0, tau);
        g.fill();
        const planet = g.createRadialGradient(x - radius*.36, peakY - radius*.4, 0, x, peakY, radius);
        planet.addColorStop(0, "#fff");
        planet.addColorStop(.38, tint);
        planet.addColorStop(1, "#1e254c");
        disc(x, peakY, radius, planet);
        if (hovered || selected)
          transform(x, peakY, -.45, 1, () => orbit(0, 0, radius*1.7, radius*.45, selected ? brass : ivory, 1.3, -.2, pi+.4));
        ring(x, peakY, radius + 2, hovered ? ivory : tint + "a0", hovered ? 1.8 : 1);
        if (hovered) ring(x, peakY, radius + 7, tint + "55", 1);
        word(fmt(q.games), x, peakY - radius - 22, 19, selected || hovered ? brass : ivory, gap - 3);
        word(q.label, x, 171, 19, selected || hovered ? brass : steel, gap - 3);
      });
      if (!reduced && nodes.length > 1) {
        [totalRidge, winRidge].forEach((points, j) => {
          const head = ((flow * 0.094 + j * 0.45) % 1) * (points.length - 1);
          const i = Math.floor(head), u = head - i;
          const [x0, y0] = points[i], [x1, y1] = points[i + 1];
          const x = x0 + (x1 - x0) * u, y = y0 + (y1 - y0) * u;
          const color = j ? "#77ffef" : "#e4d3ff";
          const trail = points.slice(Math.max(0, i - 10), i + 1);
          if (i) shape([...trail, [x, y]], fade(trail[0][0], 0, x, 0, color + "00", color), 3);
          burn(x, y, 19, color);
          disc(x, y, 2.7, ivory);
        });
      }
      if (!reduced && nodes.length) {
        const peak = nodes.reduce((a, b) => b.q.games > a.q.games ? b : a);
        const meteorPhase = (flow * 0.31) % 1;
        for (let j = 0; j < 3; j++) {
          const u = (meteorPhase + j / 3) % 1;
          const x = peak.x - 105 + u * 150;
          const y = -204 + j * 8 + u * 26;
          shape([[x - 35, y - 13], [x, y]], fade(x - 35, y - 13, x, y, "#d8f7ff00", "#e8fbff"), 2.2);
          disc(x, y, 1.5, "#dcf8ff");
        }
      }
      word("胜场", -486, 201, 16, "#72f4eb", 56);
      g.fillStyle = "#72f4eb";
      g.fillRect(-527, 195, 12, 12);
      word("负场", -409, 201, 16, "#d7c5ff", 56);
      g.fillStyle = "#d7c5ff";
      g.fillRect(-450, 195, 12, 12);
      const detailMonth = nodes.find((n) => n.i === control.hoverMonth)?.q || m;
      if (detailMonth)
        word(
          detailMonth.label +
            "　" +
            detailMonth.games +
            " 局　" +
            detailMonth.wins +
            " 胜 " +
            (detailMonth.games - detailMonth.wins) +
            " 负　胜率 " +
            percent(detailMonth.winRate),
          0,
          230,
          23,
          brass,
          1125,
        );
      stripe(0, 258, 1186, brass);
      [
        ["游戏时长", fmt(ov.totalHours) + " h"],
        ["总击杀", fmt(ov.totalKills)],
        ["总助攻", fmt(ov.totalAssists)],
        ["总伤害", fmt(ov.totalDamage)],
      ].forEach(([l, v], i) => stat(l, v, (i - 1.5) * 291, 298, 272, ivory, 32));
    }

    function clock(t) {
      wash(300, 10, 806, 598, "#1b3578", 0.85);
      wash(-430, -346, 800, 520, "#3f2667", 0.72);
      dust(t);
      const hour = control.hour ?? rhythm.peakHour ?? 0;
      const stats = rhythm.hours?.find((h) => h.hour === hour);
      at(306, -15, () => {
        const max = Math.max(1, rhythm.peakHourGames || 0);
        ring(0, 0, 193, "#648abd77");
        ring(0, 0, 283, "#8788d145");
        for (let i = 0; i < 24; i++) {
          const value = rhythm.hours?.find((x) => x.hour === i)?.games || 0;
          const a = (i * pi) / 12 - pi / 2,
            c = i === hour ? brass : i >= 22 || i <= 3 ? pink : cyan;
          const h = 173 + ((104 * value) / max) * ease((t - i * 0.027) / 1.28);
          transform(0, 0, a, 1, () => {
            shape(
              [
                [158, -15],
                [h, -18],
                [h + 7, 0],
                [h, 18],
                [158, 15],
              ],
              fade(158, 0, h + 7, 0, c + "38", c),
            );
            if (i === hour) burn(h, 0, 42, brass);
          });
          if (i % 3 === 0 || i === hour)
            word(String(i).padStart(2, "0"), 305 * cos(a), 305 * sin(a), 19, i === hour ? brass : steel, 43);
        }
        const a = ((hour * pi) / 12) * ease(t / 2.1) - pi / 2;
        transform(0, 0, a, 1, () =>
          shape(
            [
              [-35, 0],
              [0, 5],
              [241, 0],
              [0, -5],
            ],
            brass,
          ),
        );
        disc(0, 0, 12, brass);
        ring(0, 0, 142, "#c4eaff84");
        const peak = rhythm.hours?.find((h) => h.hour === hour);
        if (!peak?.games) {
          disc(0, 0, 113, "#091630");
          word("没有开局", 0, 0, 24, steel, 182);
        }
        if (peak?.games && peak.wins != null)
          alpha(s((t - 2.2) / 0.5), () => {
            disc(0, 0, 115, "#091630");
            ring(0, 0, 115, "#efc97e99", 1.4);
            word("该时段胜率", 0, -51, 20, steel, 177);
            word(percent(peak.winRate), 0, 1, 42, brass, 192);
            word(peak.wins + " 胜 " + (peak.games - peak.wins) + " 负", 0, 56, 21, mint, 186);
          });
      });
      at(-310, -13, () => {
        title(hour === rhythm.peakHour ? "最常开局的时段" : "你选中的时段", -250, 26, brass, 4);
        ink(String(hour).padStart(2, "0") + ":00", -159, 124, ivory, -4, "Bahnschrift", 700, 513);
        title("这一小时里，你开了 " + fmt(stats?.games ?? rhythm.peakHourGames) + " 局。", -63, 28, cyan, 1, 534);
        stat("深夜开局", percent(rhythm.nightRatio), -126, 46, 236, pink);
        stat("周末开局", percent(rhythm.weekendRatio), 126, 46, 236, cyan);
        stripe(0, 131, 500, brass);
        if (ov.busiestDay) {
          title("最忙的一天    " + ov.busiestDay.date, 189, 24, brass, 2, 527);
          title(
            ov.busiestDay.games +
              " 场   ·   " +
              ov.busiestDay.wins +
              " 胜   ·   " +
              (ov.busiestDay.games - ov.busiestDay.wins) +
              " 负",
            251,
            34,
            ivory,
            2,
            530,
          );
        }
      });
    }

    function champion(t) {
      const award = laurels[control.honor] || laurels[0], pick = selectedHero();
      const i = lineup.findIndex(h => h.id === pick.id);
      const art = !control.honor && !i ? artwork : icons.get(pick.splashUrl);
      const age = reduced || control.heroStart == null ? t : Math.max(0, flow - control.heroStart);
      const reveal = ease(age / 1.1), color = award.color;
      const zoom = 1.02 + .13 * (1 - reveal);
      const dash = award.label === "输出王", crown = award.label === "MVP 王";
      const headline = !control.honor ? fmt(champions.uniqueCount) + " 位英雄    /    出场榜 0" + (i + 1)
        : award.label + "    /    " + (dash ? fmt(pick.peakDamage) + " 单局伤害" :
          crown ? pick.mvp + " 次 MVP" : pick.wins + " 胜 " + (pick.games - pick.wins) + " 负");
      wash(-293, -42, 704, 616, "#090d1e", 0.91);
      wash(290, -92, 492, 367, color, .29);
      transform(277 - control.x*38, -78 - control.y*31, 0, 1, () => {
        for (const dir of [-1,1])
          orbit(0, 0, 307 + 16*dir, 239, color+"8c", 1.6, dir * flow*.14, tau*.82);
        if (pick.topAugment) {
          alpha(.28, () => badge(pick.topAugment, 240, -54, 154, t, true));
        }
      });
      alpha(reveal, () => {
        transform(control.x * 56 + (dash ? 318 : 0)*(1-reveal), control.y * 43 + (crown ? -185 : 88)*(1-reveal), 0, zoom, () => {
          const vertical = art && art.naturalHeight > art.naturalWidth;
          if (art && !vertical) {
            const width = Math.min(1000, halfW * 1.33);
            const height = (width * art.naturalHeight) / art.naturalWidth;
            g.drawImage(portrait(art), 277 - width / 2, -70 - height / 2, width, height);
          }
          if (vertical) {
            const w = Math.max(631, halfH * 1.32),
              h = (w * art.naturalHeight) / art.naturalWidth;
            g.drawImage(portrait(art), 274 - w / 2, -halfH - (h - halfH * 2) * 0.09, w, h);
          }
        });
        g.fillStyle = fade(-halfW, 0, halfW * 0.72, 0, "#020312b6", "#05091d83", "#17081100");
        g.fillRect(-halfW, -halfH, halfW * 2, halfH * 2);
        g.fillStyle = fade(0, 20, 0, halfH, "#01051800", "#010418e8", "#020611");
        g.fillRect(-halfW, 20, halfW * 2, halfH);
      });
      if (!art) transform(280, 0, 0, 0.92, () => prism(t, 0.85));
      dust(flow, color);
      if (!reduced && age < 1.45) alpha(1 - s(age / 1.45), () => {
        if (dash) {
          for (const y of [-80, 0, 80]) {
            const x = 820 - 1340 * s(age / 1.1 + y / 1000);
            shape([[x, 260 + y], [x+410, -390+y]], color, 5);
            burn(x+215, -82+y, 80, color);
          }
        } else if (crown) {
          for (let j=0;j<11;j++) {
            const a = pi*(1.1+j*.08);
            const r = 400 * reveal;
            shape([[277,-85],[277+r*cos(a),-85+r*sin(a)]], color, 4);
            burn(277+r*cos(a),-85+r*sin(a),34,color);
          }
        } else {
          for (let j=0;j<3;j++) ring(270,-80,(240 + 110*j)*reveal,color,2);
          at(260, 0, () => shards(0.49 + age, 1.25));
        }
      });
      at(-299 - 92 * (1 - reveal), 0, () => {
        title(headline, -274, 25, color, 3, 530);
        title(pick.name || "深渊行者", -198, 78, ivory, 3, 553, 900);
        title(
          (pick.games || ov.games) + " 局   ·   胜率 " + percent(pick.winRate ?? ov.winRate) +
            (pick.scoredGames ? "   ·   " + pick.mvp + " MVP" : ""),
          -116,
          32,
          mint,
          2,
          511,
        );
        stripe(0, -64, 536, brass);
        stat("KDA", pick.kda ?? ov.kda, -143, 0, 221, ivory, 43);
        stat("场均输出", fmt(pick.avgDamage ?? ov.avgDamage), 112, 0, 256, ivory, 43);
        if (pick.topAugment) {
          badge(pick.topAugment, -198, 115, 47, t, true);
          word("最常选   " + pick.topAugment.name + "   ×" + pick.topAugment.games, 53, 115, 25, pale, 384);
        }
        if (!i && !control.honor && skinName) word(skinName, 627, 71, 23, pale, 431);
        if (pick.bestGame) {
          const x = 644;
          wash(x, 119, 308, 87, "#050b1d", 0.85);
          word("最佳战绩   " + pick.bestGame, x, 125, 27, ivory, 431);
        }
      });
      lineup.forEach((h, j) => {
        const x = (j - (lineup.length - 1) / 2) * 236,
          y = 232;
        const tint = h.id === pick.id ? color : steel;
        alpha(s((t - 0.29 - j * 0.098) / 0.6), () =>
          at(x, y, () => {
            if (i === j) wash(0, 0, 184, 106, brass, 0.29);
            const img = icons.get(h.iconUrl);
            ring(-74, 0, 34, tint, i === j ? 3 : 1.3);
            if (img) {
              g.save();
              g.beginPath();
              g.arc(-74, 0, 30, 0, tau);
              g.clip();
              cover(img, -104, -30, 60, 60);
              g.restore();
            }
            word(h.name, 34, -15, 22, tint, 142);
            word(h.games + " 局  " + percent(h.winRate), 34, 19, 19, ivory, 150, 500);
          }),
        );
      });
    }
    function plate(x, a, t, j) {
      const c = a.rarityColor || cyan,
        selected = j === control.focus;
      const y = -76 + sin(flow * 1.65 + j * 1.7) * 7;
      const k = burst?.kind === "roll" ? ease((flashAge - 0.062 * j) / 0.51) : ease((rise - 0.09 * j) * 1.3);
      dais(0, 149, 163, 51, c, j);
      lightwell(0, 143, selected ? 97 : 65, selected ? 544 : 374, c, j);
      if (selected) {
        for (let q = 0; q < 3; q++) {
          const orbitA = flow * 0.85 + (q * tau) / 3;
          const X = cos(orbitA) * 133,
            Y = 145 + sin(orbitA) * 37;
          flux(X, Y, 0, y, c, 26, 0.13 * q);
        }
      }
      at(x, y, () => {
        if (selected) gear(1912, flow * 0.37, 0.09, 0, flow);
        transform(0, 0, (1 - k) * 1.1, Math.max(0.02, k), () =>
          badge(a, 0, 0, selected ? 101 : 85, flow + j, true),
        );
        for (let r = 0; r < 3; r++) {
          const u = -flow * 0.37 + (r * tau) / 3;
          orbit(0, 0, selected ? 143 : 109, selected ? 143 : 109, c, 2, u, 1.27);
          burn(cos(u) * (selected ? 143 : 109), sin(u) * (selected ? 143 : 109), 20, c);
        }
      });
      wash(0, 111, 199, 74, "#031124", 0.98);
      word(a.name, 0, 87, 30, ivory, 323, 800);
      word((a.rarity || "强化") + "    /    第 " + (control.page * 3 + j + 1) + " 名", 0, 132, 19, c, 293);
      word(fmt(a.games) + " 次    胜率 " + percent(a.winRate), 0, 212, 23, selected ? brass : ivory, 341);
    }

    function augment(t) {
      wash(0, 80, 680, 411, "#160d1d", 0.63);
      wash(-320, -28, 717, 660, "#46257c", 0.71);
      wash(332, -150, 688, 673, "#075369", 0.53);
      dust(t, pink);
      const a = pool.slice(control.page * 3, control.page * 3 + 3);
      if (!a.length) {
        title("最长连胜", -136, 44, brass);
        ink(ov.maxWinStreak + " 连胜", 0, 109, ivory);
        title("累计获胜 " + fmt(ov.wins) + " 场", 135, 35, mint);
        return;
      }
      word("你最常选的强化", 0, -328, 44, ivory, 780, 900, 6);
      word(
        fmt(augments.totalPicked) + " 次选择    /    " + fmt(augments.uniqueCount) + " 种强化",
        0,
        -267,
        23,
        brass,
        744,
        500,
        3,
      );

      a.forEach((p, j) =>
        transform((j - (a.length - 1) / 2) * 381, 0, 0, 1, () => {
          plate(0, p, t, j);
        }),
      );
      const rates = [
        ["棱彩", augments.prismaticRate, pink],
        ["黄金", augments.goldRate, brass],
        ["白银", augments.silverRate, steel],
      ];
      let pos = -504;
      rates.forEach(([name, v, c], i) => {
        const w = (1008 * (v || 0)) / 100;
        if (w > 0) {
          shape(
            [
              [pos, 246],
              [pos + w - 2, 246],
            ],
            c,
            7,
          );
          pos += w;
        }
        word(name + "   " + percent(v), (i - 1) * 332, 288, 23, c, 290);
      });
      if (t >= 2.7 && t < 3.24) alpha(1 - s((t - 2.7) / 0.54), () => shards((t - 2.7) / 0.54, 0.63));
    }
    function summoner(person, x, y, r, col, fallback) {
      const image = icons.get(person?.profileIconUrl);
      const frame = hex(x, y, r, pi / 6);
      shape(frame, "#07172e");
      if (image) {
        g.save();
        g.clip();
        cover(image, x - r, y - r, 2 * r, 2 * r);
        g.restore();
      } else word(fallback, x, y, r * 0.71, col, r * 1.27);
      outline(frame, col, 2);
    }
    function companion(t) {
      const arrive = s((t - 0.45) / 1.6);
      wash(-340, -39, 654, 520, "#041527", 0.67);
      wash(345, 30, 657, 510, "#301827", 0.64);
      dust(t);
      if (!mate) {
        title("独自开局的日子", -212, 47, ivory);
        ink(fmt(ov.activeDays) + " 天", -60, 132, pale);
        stat("最长连续出战", fmt(ov.maxActiveDayStreak) + " 天", -225, 128, 373, mint);
        stat("最长连胜", fmt(ov.maxWinStreak) + " 局", 225, 128, 373, brass);
        return;
      }
      const share = mate.share ?? (mate.games / Math.max(1, ov.games)) * 100;
      for (const sign of [-1, 1]) {
        const col = sign > 0 ? brass : cyan;
        const x = sign * (364 + 380 * (1 - arrive));
        for (let j = -5; j <= 5; j++) {
          const points = Array.from({ length: 96 }, (_, k) => {
            const u = k / 95,
              r = (1 - u) * x;
            return [r, -17 + sign * sin(u * pi) * sin(u * tau - flow * 1.23 + j * 0.18) * 53];
          });
          shape(points, j === 0 ? col : col + "44", j === 0 ? 2.3 : 1.25);
        }
        at(x, -15, () => {
          wash(0, 0, 124, 124, col, 0.6);
          const person = sign < 0 ? meta : mate;
          outline(hex(0, 0, 97, pi / 6), col, 2);
          summoner(person, 0, 0, 87, col, person.name?.slice(0, 1) || "?");
          word(sign < 0 ? meta.name : mate.name, 0, 125, 31, ivory, 340, 800);
        });
      }
      word("一起守过的深渊", 0, -302, 41, ivory, 814, 800, 5);
      word("每 100 局里，约有 " + Math.round(share) + " 局并肩作战", 0, -229, 26, steel, 830);
      alpha(arrive, () => {
        at(0, -16, () => {
          disc(0, 0, 143, "#071221");
          ring(0, 0, 142, "#314558", 8);
          g.beginPath();
          g.arc(0, 0, 142, -pi / 2, -pi / 2 + tau * share * 0.01 * ease((t - 0.8) / 2));
          g.lineWidth = 8;
          g.strokeStyle = fade(-143, 0, 143, 0, cyan, brass);
          g.stroke();
          ink(fmt(mate.games), -22, 91, pale, 0, "Bahnschrift", 700, 231);
          title("同队场次", 53, 22, mint, 4);
        });
        stripe(0, 187, 1060, brass);
        stat("共同胜利", fmt(mate.wins) + " 场", -345, 252, 258, mint);
        stat("同队胜率", percent(mate.winRate), 0, 252, 258, brass);
        stat("同队占比", percent(share), 345, 252, 258, cyan);
      });
    }
    function monuments(t, list) {
      wash(-240, -51, 961, 633, "#183a60", 0.38);
      wash(0, -293, 740, 106, "#050d1a", 0.79);
      word(
        "你的单局纪录" + (bests.length > 4 ? (list[0] === bests[0] ? "    01 / 02" : "    02 / 02") : ""),
        0,
        -312,
        43,
        ivory,
        920,
        800,
        4,
      );
      if (!list.length) {
        stat("胜率", percent(ov.winRate), 0, 0, 500, mint, 92);
        return;
      }
      const w = Math.min(351, 1176 / list.length);
      list.forEach((r, i) => {
        const col = [cyan, brass, pink, mint][i],
          img = icons.get(r.championSplashUrl);
        const k = ease((t - 0.15 * i) / 1.1);
        if (!k) return;
        transform((i - (list.length - 1) / 2) * w, (1 - k) * (i % 2 ? 580 : -580) + 25, 0, 1, () => {
          const a = w / 2 - 19;
          dais(-21, 250, w * 0.41, 22, col, i);
          lightwell(-21, 250, w * 0.24, 113, col, i);
          for (const sign of [-1, 1]) {
            const x = sign * (a - 33) + 28;
            shape(
              [
                [x, -halfH - 80],
                [x, -222],
              ],
              "#192a3f",
              7,
            );
            shape(
              [
                [x, -halfH - 80],
                [x, -222],
              ],
              brass,
              1.6,
            );
          }
          shape(
            [
              [-a + 9, -251],
              [a + 41, -251],
            ],
            brass,
            9,
          );
          g.transform(1, 0, 0.016 * sin(flow * 1.2 + i), 1, 0, 0);
          const poly = [
            [-a + 28, -249],
            [a + 28, -249],
            [a - 28, 201],
            [0, 249],
            [-a - 28, 201],
          ];
          shape(poly, "#0c1532");
          g.save();
          g.clip();
          if (img) cover(img, -a - 31, -249, 2 * a + 62, 512);
          g.fillStyle = fade(0, -233, 0, 213, "#02081300", "#03091a55", "#050917ee", "#050917");
          g.fillRect(-a - 31, -251, 2 * a + 62, 510);
          g.restore();
          outline(poly, col + "aa", 2);
          if (r.kdaText) word(r.kdaText, 4, -42, 23, r.win ? mint : brass, w - 80);
          word(r.label, 0, 6, 22, ivory, w - 58);
          word(r.valueText, -6, 71, 41, col, w - 78, 900);
          word(r.championName, -13, 134, 23, ivory, w - 94);
          word(r.date, -20, 179, 19, steel, w - 113);
        });
      });
    }

    const galaxy = champions.galaxy?.length ? champions.galaxy : lineup;
    let fetchingGalaxy = false;
    function loadGalaxy() {
      if (fetchingGalaxy || reduced) return;
      fetchingGalaxy = true;
      // 从英雄殿堂开始后台预取，优先加载中心的常用英雄。
      const pending = [...new Set(galaxy.map(h => h.iconUrl).filter(url => url && !icons.has(url)))].reverse();
      async function loadNext() {
        while (active && pending.length) {
          const url = pending.pop();
          icons.set(url, await imageOf(url));
        }
      }
      for (let i=0; i<6; i++) loadNext();
    }
    function constellation(t) {
      // 先按黄金角分布在旋臂上，近处的大头像最后汇入召唤师徽记。
      const gather = s((t - .9) / 1.6);
      const appear = s(t / .46);
      g.fillStyle = "#020720a8";
      g.fillRect(-halfW, -halfH, halfW*2, halfH*2);
      wash(0, 0, halfW, 320, "#25428d", .42);
      const tilt = .398;
      const spread = 1 - .9*gather;
      const spin = t*.27 + gather*2;
      alpha(appear, () => {
        wash(0, 0, 570*spread, 196*spread, "#588cf6", .44);
        burn(0, 0, 79 + 26*gather, brass);
        for (const [a,u,h,w] of debris) {
          const angle = spin + Math.floor(a*4/tau)*pi/2 + u*3 + (h-.5)*.32;
          const r = 680*u*spread;
          disc(r*cos(angle), tilt*r*sin(angle), .55 + w*1.35, a < pi ? "#ffdb978c" : "#cef5ff8c");
        }
      });
      for (let j=0;j<4;j++) {
        const a = j*pi/2 + spin;
        const points = Array.from({length:48}, (_,i) => {
          const u = i/47, r = 680*u*spread;
          return [r*cos(a+u*3), tilt*r*sin(a+u*3)];
        });
        shape(points, j%2 ? "#a2eefd16" : "#ffc5761a", 8);
        shape(points, j%2 ? "#a2eefd70" : "#ffc57680", 1.6);
      }
      for (let i=galaxy.length-1;i>=0;i--) {
        const h = galaxy[i], img = icons.get(h.iconUrl);
        const u = (i+.5)/galaxy.length, scale = Math.sqrt(u);
        const a = i*2.399963 + spin;
        const r = (126+515*scale)*(1-gather);
        const x = r*cos(a), y = r*sin(a)*tilt;
        const size = Math.max(9, Math.min(34, 230/Math.sqrt(galaxy.length)))*(1.25 - u*.58)*(1-.84*gather);
        alpha(appear*(1-s((gather-.77)/.23)), () => {
          if (!img) return disc(x, y, 2.7, ivory);
          ring(x, y, size + 1, i < 5 ? brass : "#99d8edb0", 1.5);
          g.beginPath();
          g.arc(x,y,size,0,tau);
          g.clip();
          cover(img,x-size,y-size,2*size,2*size);
        });
      }
      const reveal = s((t-1.42)/.87);
      alpha(reveal, () => {
        burn(0,0,205,brass);
        summoner(meta,0,0,108*reveal,brass,meta.name?.slice(0,1) || "我");
        ring(0,0,122*reveal,brass,2);
        word(meta.name,0,170,31,pale,620);
      });
      word(`${champions.uniqueCount} 位英雄   ·   ${fmt(ov.games)} 场对局`,0,-302,27,ivory,890,700,4);
    }
    function finale(t) {
      const lock = s((t - 2.2) / 0.85),
        show = s((t - 2.7) / 0.73);
      wash(-281, 0, 696, 590, "#10172e", 0.92);
      dust(t, warm);
      if (!reduced && t < 3.1 && galaxy.length) {
        alpha(1-s((t-2.57)/.53), () => constellation(t));
        if (t < 2.57) return;
      }
      const center = (axes.length === 6 ? 306 : 220) * lock;
      transform(center, -28, 0, 1, () => {
        alpha(lock, () => {
          for (const r of [302, 318, 370]) outline(hex(0, 0, r, pi / 6), brass + "44", 1.5);
          wash(0, 0, 468, 423, pink, 0.24);
        });
        alpha(show, () =>
          transform(
            0,
            0,
            0.055 * sin(t * 1.25) * (1 - s((t - 3) / 3)),
            0.61 + 0.39 * ease((t - 2.7) / 0.7),
            () => {
              g.beginPath();
              g.roundRect(-202, -271, 404, 542, 19);
              g.clip();
              g.fillStyle = "#081426";
              g.fillRect(-202, -271, 404, 542);
              cover(rewardArt || artwork, -202, -271, 404, 542);
              g.fillStyle = fade(0, -265, 0, 264, "#020617ac", "#02061720", "#020617ad", "#020617");
              g.fillRect(-202, -271, 404, 542);
              g.strokeStyle = pale;
              g.lineWidth = 5;
              g.stroke();
              g.strokeStyle = "#ffde9a99";
              g.lineWidth = 1.5;
              g.strokeRect(-189, -258, 378, 516);
              ink(persona.rarity || "HAIDOU", -222, 19, pale, 5, "Bahnschrift", 600, 340);
              title(meta.name, 81, 24, "#fff", 3, 342, 500);
              if (hero.name) title("本命英雄  ·  " + hero.name, 35, 19, pale, 1, 345);
              title(persona.title, 145, 42, pale, 2, 345, 900);
              title(ov.games + " 局    /    " + ov.winRate + "% 胜率", 216, 20, cyan, 1, 340, 500);
              const h = -570 + 1080 * s((t - 3) / 1.9);
              g.fillStyle = fade(h - 165, 110, h + 165, 0, "#ffffff00", "#feffec65", "#ffffff00");
              g.fillRect(-202, -271, 404, 542);
            },
          ),
        );
        alpha(1 - s(Math.abs(t - 3) / 0.48), () => burn(0, 0, 380, warm));
      });
      if (axes.length === 6) {
        alpha(s((t - 3.02) / 0.85), () => {
          radar(t);
          word(mate ? mate.name + "，再来一局？" : "下一局见。", -283, 265, 26, pale, 580, 700, 2);
        });
        return;
      }
      alpha(s((t - 3.08) / 0.78), () =>
        transform(-291, -39, 0, 1, () => {
          title(meta.periodLabel, -134, 24, cyan, 4, 440, 500);
          title(mate ? mate.name + "，" : meta.name + "，", -41, 44, pale, 3, 477);
          title(mate ? "再来一局？" : "下局见。", 58, 78, "#fff9e9", 4, 481, 900);
          alpha(s((t - 4.5) / 0.9), () => title("你的收藏卡已解锁", 163, 23, pale, 4, 451, 500));
        }),
      );
    }
    // 相机仅在导航时移动。停留时，只更新呼吸光、飘雪与指针视差。

    const lerp = (x, y, k) => x + (y - x) * k;
    const salt = (n) => {
      const f = sin(n * 32.118 + 19.371) * 8691.723;
      return f - Math.floor(f);
    };

    const focusPick = () => pool[control.page * 3 + control.focus];
    const focusColor = () => focusPick()?.rarityColor || cyan;
    const selectedHero = () => control.honor ? laurels[control.honor].pick : lineup[control.hero] || hero;
    function crest(h, x, y, r) {
      const img = icons.get(h?.iconUrl);
      wash(x, y, r * 2.1, r * 2.1, cyan, 0.5);
      disc(x, y, r + 3, "#051323");
      ring(x, y, r + 2, brass, 2.5);
      if (img) {
        g.save();
        g.beginPath();
        g.arc(x, y, r, 0, tau);
        g.clip();
        cover(img, x - r, y - r, r * 2, r * 2);
        g.restore();
      } else word(h?.name?.slice(0, 1) || "我", x, y, Math.max(12, r * 0.88), pale, r * 1.4);
    }

    // 源图的水晶核心、塔眼与基座位置以图片中心为原点，不会随鼠标漂移。
    const heart = [-5, -110];
    function citadel(power, shot) {
      const plate = icons.get(siegeUrl);
      const z = Math.min(halfH / 470.5, halfW / 689) * (1 + 0.037 * power + 0.65 * shot ** 4);
      const beat = 0.5 + 0.5 * sin(flow * 2.45);
      transform(0, -110 * (1 - z), 0, z, () => {
        if (plate) {
          g.drawImage(plate, -836, -470.5, 1672, 941);
          if (halfW > 836 * z) {
            for (const d of [-1, 1]) {
              g.fillStyle = fade(d * 714, 0, d * 836, 0, "#06112300", "#031020");
              g.fillRect(d * 714, -471, d * (halfW / z + 1), 942);
            }
          }
        } else {
          dais(0, 135, 240, 53, "#ef5660");
          for (const dir of [-1, 1]) tower(dir * 409, 112, 62, 296, "#ea6366", true, 1);
          at(0, -76, () => prism(flow * 0.3, 0.86));
        }
        // 高塔由蓄力压制，光从两侧熄灭，集中到红晶的内核。
        for (const x of [-481, 482]) {
          const dim = s(power * 1.4);
          wash(x, -232, 103, 32, "#0b101f", dim);
          alpha((1 - dim) * (0.67 + beat * 0.28), () => {
            wash(x, -232, 131, 27, "#ff2514");
            wash(x, -231, 97, 6, "#ffaf4e");
            wash(x, -232, 216, 2.7, "#ff6532");
          });
        }
        g.save();
        g.globalCompositeOperation = "lighter";
        wash(...heart, 148, 227, "#ff2912", 0.2 + beat * 0.24);
        wash(...heart, 146, 3.5, "#ffbc50", 0.4 + 0.57 * beat);
        wash(0, 224, 66, 144, "#ea2f16", 0.18 * beat);
        for (let i = 0; i < 42; i++) {
          const k = (salt(i) + flow * (0.13 + salt(i + 8) * 0.14)) % 1;
          const x = heart[0] + (salt(i + 81) - 0.5) * 182 + sin(flow + i) * 10;
          const y = 80 - k * 378;
          alpha(sin(pi * k) * 0.9, () =>
            shape(
              [
                [x, y],
                [x + 1.5, y - 3 - 6 * salt(i)],
              ],
              i % 4 ? "#ff583a" : brass,
              1 + salt(i + 23) * 1.4,
            ),
          );
        }
        g.restore();
        if (shot > 0.5) {
          const k = s((shot - 0.5) / 0.44);
          // 裂隙沿切面生长，抵达边缘后才闪白。
          for (let i = 0; i < 13; i++) {
            const a = i * 2.4;
            const points = [heart];
            for (let j = 1; j <= 8; j++) {
              const u = (j / 8) * k;
              points.push([
                heart[0] + cos(a) * u * 96 + u * (salt(i * 13 + j) - 0.5) * 41,
                heart[1] + sin(a) * u * 188 + u * (salt(j + 8 * i) - 0.5) * 37,
              ]);
            }
            shape(points, "#ffb5636b", k * 7 + 0.01);
            shape(points, ivory, k * 2 + 0.01);
          }
          burn(...heart, 211 * k + 1, "#ff8855");
        }
      });
      // 三层风雪与独立景深，高速突进时向视野外缘拉长。
      for (let i = 0; i < 135; i++) {
        const depth = salt(i + 9);
        const x = ((salt(i + 21) * 2 * halfW + flow * (8 + depth * 36)) % (halfW * 2)) - halfW;
        const y = ((salt(i + 24) * 2 * halfH + flow * (17 + depth * 74)) % (2 * halfH)) - halfH;
        const dx = 1.1 + depth * 3 + x * shot * 0.055,
          dy = 1.3 + depth * 4 + (y + 110) * shot * 0.055;
        shape(
          [
            [x, y],
            [x + dx, y + dy],
          ],
          depth < 0.5 ? "#a8dfff4a" : "#dcf7ffa3",
          0.6 + depth * 1.45,
        );
      }
    }

    // 符文是唯一的发射源。拖动改变能量矛的弧线，终点始终锁在水晶中心。
    function siegeCast(power, shot, col) {
      const bend = control.aimX ?? 0,
        pull = control.aimY ?? 160;
      const originY = 231;
      function path(u, offset = 0) {
        const k = 4 * u * (1 - u);
        return [
          lerp(0, heart[0], u) + k * (bend * 0.54 + offset),
          lerp(originY, heart[1], u) + k * (pull - 160) * 0.38,
        ];
      }
      if (power > 0 && !shot) {
        for (let j = 0; j < 3; j++) {
          const a = (j * tau) / 3 + flow * 0.73;
          orbit(...heart, 111 - 38 * power, 111 - 38 * power, col, 2.2, a, 1.59);
          const x = heart[0] + (116 - 38 * power) * cos(a),
            y = heart[1] + (116 - 38 * power) * sin(a);
          shape(hex(x, y, 5, pi / 6), ivory);
        }
        for (let j = -1; j <= 1; j++) {
          const line = Array.from({ length: 44 }, (_, i) => path(i / 43, j * 18));
          shape(line, j ? col + "60" : ivory + "a8", j ? 1.2 : 2);
        }
        for (let i = 0; i < 24; i++) {
          const u = (i / 24 + flow * 0.57) % 1;
          shape([path(u, i % 2 ? 18 : -18), path(Math.min(1, u + 0.032), i % 2 ? 18 : -18)], col, 2.7);
        }
      }
      if (!shot) return;
      const u = ease(Math.min(1, shot * 1.35) ** 2);
      const branches = focusPick()?.rarity === "棱彩" ? [-133, 0, 133] : [0];
      g.save();
      g.globalCompositeOperation = "lighter";
      for (const dir of branches) {
        const c = dir > 0 ? pink : dir < 0 ? cyan : col;
        const pts = Array.from({ length: 47 }, (_, i) => path((i / 46) * u, dir));
        const [x, y] = pts.at(-1);
        const [a, b] = pts[pts.length - 2];
        const size = (dir ? 0.59 : 1) * (0.54 + 0.46 * power);
        alpha(1 - s((shot - 0.73) / 0.26), () => {
          shape(pts, c + "26", size * 36);
          shape(pts, c + "84", size * 13);
          shape(pts, ivory, size * 3.7);
          for (let j = 0; j < 4; j++) {
            const braid = pts.map(([X, Y], i) => [
              X + sin(i * 0.36 + shot * 13 + j * pi * 0.5) * sin((pi * i) / 46) * size * 20,
              Y,
            ]);
            shape(braid, c, 1.3);
          }
          transform(x, y, Math.atan2(b - y, a - x) - pi * 0.5, size, () => {
            shape(
              [
                [0, -38],
                [15, 30],
                [0, 78],
                [-15, 30],
              ],
              c,
            );
            shape(
              [
                [0, -38],
                [6, 28],
                [0, 53],
                [-6, 28],
              ],
              ivory,
            );
            burn(0, 0, 49, c);
          });
        });
      }
      g.restore();
      if (shot > 0.65)
        alpha(1 - s((shot - 0.85) / 0.15), () => {
          const r = 28 + 242 * s((shot - 0.65) / 0.35);
          orbit(...heart, r, r * 0.86, col, 4, flow, tau);
          wash(...heart, r * 1.2, r, col, 0.66);
        });
    }
    function siegeHud(power, shot, col) {
      const pick = focusPick(),
        player = selectedHero();
      const z = Math.min(halfH / 470.5, halfW / 689);
      const day = record?.date?.match(/^(\d+)\/(\d+)$/);
      const date = day ? Number(day[1]) + " 月 " + Number(day[2]) + " 日" : record?.date || meta.periodLabel;
      const sides =
        record?.kdaText && record?.durationText
          ? [
              ["击杀 / 死亡 / 助攻", record.kdaText.split("/").join(" / ")],
              ["对局时长", record.durationText],
            ]
          : [
              ["出战场次", fmt(ov.games)],
              ["胜率", percent(ov.winRate)],
            ];
      alpha(1 - s(shot / 0.28), () => {
        g.fillStyle = fade(0, -halfH, 0, -325, "#020915d9", "#02091500");
        g.fillRect(-halfW, -halfH, 2 * halfW, Math.max(0, halfH - 325));
        wash(0, -382, 428, 74, "#020817", 0.88);
        word(date + "    ·    " + subject, 0, -382, 27, ivory, 757, 650, 3);
        sides.forEach(([label, val], i) => {
          const x = (i === 0 ? -481 : 482) * z;
          wash(x, 24, 216, 114, "#020714", 0.97);
          wash(x, 24, 168, 71, "#020714", 0.94);
          stripe(x, 66, 208, brass);
          word(label, x, -12, 19, brass, 213, 600, 2);
          word(val, x, 29, 36, ivory, 232, 800, 1);
        });
        g.fillStyle = fade(0, 125, 0, halfH, "#040a1600", "#020816cc", "#020716fb");
        g.fillRect(-halfW, 125, 2 * halfW, halfH - 125);
        const y = 231;
        for (const d of [-1, 1]) {
          const X = d * 187;
          shape(
            [
              [d * 18, y - 32],
              [d * 313, y - 32],
              [d * 352, y],
              [d * 313, y + 32],
              [d * 18, y + 32],
            ],
            fade(0, 0, d * 350, 0, "#060e1cf5", "#060e1cb9", "#060e1c00"),
          );
          for (const j of [-1, 1])
            shape(
              [
                [d * 46, y + 33 * j],
                [d * 272, y + 33 * j],
                [d * 306, y + 22 * j],
              ],
              fade(d * 44, y, d * 305, y, brass, brass + "00"),
              1.6,
            );
          const name = d < 0 ? player?.name : pick?.name;
          word(d < 0 ? "所选英雄" : pick ? "所选强化" : "普通攻击", X, y - 14, 15, steel, 173, 500, 2);
          word(name || (d < 0 ? meta.name : "蓄力突击"), X, y + 11, 22, d < 0 ? ivory : col, 198);
        }
        if (player?.iconUrl) crest(player, -302, y, 34);
        const r = 51 + power * 6;
        if (pick) badge(pick, 0, y, r, flow, true);
        else crest(player, 0, y, 41);
        if (power > 0) {
          for (let j = 0; j < 6; j++) {
            const a = (j * pi) / 3 - pi / 2;
            orbit(0, y, 67, 67, col, 4, a, 0.93 * clamp(6 * power - j));
          }
          for (let j = 0; j < 30; j++) {
            const u = (flow * 0.73 + j * 0.073) % 1,
              a = j * 2.4 + u * 0.4;
            const rad = 61 + (1 - u) * 141;
            alpha(sin(pi * u), () =>
              shape(
                [
                  [cos(a) * rad, y + sin(a) * rad * 0.47],
                  [cos(a) * (rad + 16), y + sin(a) * (rad + 16) * 0.47],
                ],
                col,
                1.9,
              ),
            );
          }
          wash(0, y, 146, 83, col, 0.38 * power);
        }
      });
    }

    function clash(t) {
      const shot = clamp((t - 4.54) / 0.66);
      const power = control.force ?? (shot ? 1 : 0),
        col = focusColor();
      g.fillStyle = "#031020";
      g.fillRect(-halfW, -halfH, halfW * 2, halfH * 2);
      citadel(power, shot);
      siegeCast(power, shot, col);
      siegeHud(power, shot, col);
      if (shot > 0.86) wash(...heart, 1720, 1300, "#fff1ce", s((shot - 0.86) / 0.14));
    }

    const stops = [];
    function stop(zone, scene, time, label, side = false) {
      stops.push({ scene, time, label, side, station: stops.length, zone, place: RecapWorld.name(zone) });
    }
    stop(0, 0, 3.6, "冰桥入口");
    if (modes.length && roles.length) stop(1, 1, 4, "模式与定位");
    stop(2, 1, 11, "月度战绩", true);
    stop(3, 2, 4, "开局时钟");
    if (calendarOn) stop(4, 2, 11, "出战日历", true);
    stop(5, 3, 4, "英雄出场榜");
    stop(6, 4, 4, "强化选择台");
    stop(7, 5, 4, "宿命搭子");
    if (peakDuo) stop(8, 5, 10, "同队足迹", true);
    stop(9, 6, 2.65, "蓄力开团");
    stop(10, 6, 9, "高光时刻", true);
    stop(11, 7, 4, "单局纪录");
    if (bests.length > 4) stop(12, 7, 10, "更多纪录", true);
    if (data.awards?.fun?.length) {
      stop(12, 7, 10, "年度抽象大赏", true);
      Object.assign(stops.at(-1), { fun:true, place:"颁奖台", coords:[810, 435] });
    }
    stop(13, 8, 6.5, "年度收藏卡");
    const brushes = { shape, outline, fade, wash, hex, alpha, transform, disc, ring, orbit, burn, gear };
    const world = RecapWorld.create(g, brushes, stops);
    const passage = RecapWorld.passage(g, brushes, stops, art);
    const scenes = [portal, overview, timeline, champion, augment, team, impact, honors, finale];
    function draw(index, t, view) {
      if (!active) return;
      if (index >= 3 && !fetchingGalaxy && !reduced) loadGalaxy();
      const scale = Math.min(screenFX.width / 1280, screenFX.height / 900);
      halfW = screenFX.width / (2 * scale);
      halfH = screenFX.height / (2 * scale);
      g.save();
      g.translate(screenFX.width / 2, screenFX.height / 2);
      g.scale(scale, scale);
      flow = reduced ? 0 : (view?.now ?? t);
      burst = view?.flash;
      flashAge = burst ? flow - burst.at : 5;
      const from = view?.previous,
        to =
          view?.current ||
          stops.find((q) => q.scene === index && q.side === t > (index === 6 ? 5.2 : 7.6)) ||
          stops.find((q) => q.scene === index);
      const p = from ? view.progress : 1,
        k = s(p),
        boost = sin(pi * k);
      const road = view?.road ?? lerp(from?.station ?? to.station, to.station, k);
      rise = 1;

      // 在断桥停留时，完整的堡垒环境覆盖远景，无需重复绘制被遮挡的路线。
      if (index === 6 && t < 5.2 && !from) {
        impact(t);
        g.restore();
        return;
      }
      const travel = from ? { start: view.startRoad ?? from.station, end: to.station, p } : null;
      // 水晶碎裂的闪光直接衔接原址废墟，返程才沿道路倒退。
      const here = index === 6 && t >= 5.2 && !from ? to.station : road;
      const painted = passage.render(here, flow, halfW, halfH, control, travel);
      if (!painted) world.render(road, boost, flow, halfW, halfH, control);
      const idle = 1 - boost;
      const dimFor = (zone) =>
        [0.08, 0.16, 0.15, 0.12, 0.22, 0.07, 0.13, 0.15, 0.19, 0, 0.09, 0.13, 0.16, 0.12][zone] ?? 0.16;
      const dim = lerp(dimFor(from?.zone ?? to.zone), dimFor(to.zone), k) * idle;
      g.fillStyle = "rgba(0,5,20," + dim + ")";
      g.fillRect(-halfW, -halfH, halfW * 2, halfH * 2);
      const shade = fade(0, -halfH, 0, halfH, "#010617bc", "#05112300", "#050b1500", "#020b1700", "#000718da");
      g.fillStyle = shade;
      g.fillRect(-halfW, -halfH, halfW * 2, halfH * 2);
      if (idle > 0.02) {
        wash(0, 263, halfW * 1.27, 249, "#020715", 0.85 * idle);
        wash(0, -282, halfW * 0.96, 200, "#020715", 0.69 * idle);
        wash(0, 0, halfW * 0.98, 517, "#061325", 0.51 * idle);
      }
      function exhibit(i, time, step) {
        if (step?.fun) {
          g.fillStyle = "#02091b9e";
          g.fillRect(-halfW, -halfH, 2 * halfW, 2 * halfH);
          dust(flow, brass);
          return;
        }
        if (i === 2 && time < 7.7) {
          dais(306, 269, 241, 45, pink);
          gearAtClock();
        }
        if (i === 5 && time < 6.7 && mate) {
          for (const n of [-1, 1]) {
            const x = n * 364,
              c = n < 0 ? cyan : brass;
            dais(x, 151, 154, 47, c);
            lightwell(x, 142, 73, 375, c, n);
            flux(x, 154, 0, 145, c, 73, n + 1);
          }
          dais(0, 150, 189, 40, mint);
        }
        if (i === 8) dais(299, 249, 255, 55, brass);
        scenes[i](time);
        if (i >= 4 && i <= 5 && halfW > 713) {
          crest(selectedHero(), -halfW + 75, -208, 35);
          if (i === 5 && focusPick()) badge(focusPick(), -halfW + 75, -109, 45, flow, true);
        }
      }
      // 地标信息在靠近时亮起。站点和镜头分开绘制，避免把整幅画面缩成一张飘动的卡片。
      if (from && !from.inTransit && p < 0.31) {
        const f = s(p / 0.31);
        alpha(1 - f, () => exhibit(from.scene, from.time, from));
      }
      if (p > 0.62) {
        const v = s((p - 0.62) / 0.38);
        rise = s((p - 0.62) / 0.34);
        alpha(v, () => exhibit(index, t, to));
      }
      if (burst && flashAge >= 0 && flashAge < 0.89) {
        const { x, y } = burst,
          u = flashAge / 0.89,
          c = index === 4 ? focusColor() : brass;
        alpha(1 - s(u), () => {
          for (let i = 0; i < 2; i++) outline(hex(x, y, (58 + i * 85) * ease(u), pi / 6 + u * 0.32), c, 2);
          for (let i = 0; i < 36; i++) {
            const a = i * 2.4,
              r = (30 + salt(i) * 116) * ease(u);
            const px = x + cos(a) * r,
              py = y + sin(a) * r + 61 * u * u;
            shape(
              [
                [px, py],
                [px + cos(a) * 14, py + sin(a) * 14],
              ],
              i % 3 ? c : ivory,
              1.8,
            );
          }
          wash(x, y, 174, 16, ivory, 0.82);
        });
      }
      g.restore();
    }
    function gearAtClock() {
      at(306, -15, () => {
        disc(0, 0, 287, "#050d26cb");
        gear(909, flow * 0.095, 0.08, 0, flow);
      });
    }
    return {
      draw,
      ready,
      chooseSkin,
      inspect,
      honors: laurels,
      stops,
      control,
      dispose() {
        active = false;
      },
    };
  }
  return { create, durations };
})();
