/* 冰桥沿途的建筑、地貌与相机。z 轴是沿路距离，单位与桥宽一致。 */
const RecapWorld = (() => {
  const { sin, cos, PI: pi, floor, abs, max, min } = Math,
    tau = pi * 2;
  const mix = (a, b, t) => a + (b - a) * t;
  const sat = (x) => max(0, min(1, x));
  const smooth = (x) => sat(x) ** 2 * (3 - 2 * sat(x));
  const salt = (i) => {
    const v = sin(72.17 * i + 188.4) * 27317;
    return v - floor(v);
  };
  // 地名、横向路线、高度、地平线、天顶、天际、灯火、石材
  const map = [
    ["霜境城门", 0, 0, -116, "#060e2b", "#41bcd2", "#71faff", "#132d4b"],
    ["环形斗场", 4, 1, -87, "#130e26", "#b86854", "#ffcf77", "#402640"],
    ["云港码头", -5, 4, -22, "#191639", "#f7a16d", "#ffe3a1", "#412c51"],
    ["星轨观测台", -12, 9, 42, "#030625", "#5040af", "#9ceeff", "#181739"],
    ["冰晶洞窟", -3, 3, -234, "#00182f", "#07a6bc", "#7cfff2", "#093856"],
    ["英灵长廊", 9, 2, -86, "#1e0c21", "#b14851", "#ffcc83", "#3d1525"],
    ["熔核工坊", 13, -2, -62, "#210c25", "#fb4d21", "#ff9a4a", "#3e202b"],
    ["暖灯驿站", 2, 1, -90, "#1a1236", "#ff9c83", "#ffe19b", "#382438"],
    ["双瀑峡谷", -10, 6, -158, "#021930", "#259ca7", "#89ffe4", "#103846"],
    ["极寒断桥", -6, 2, -135, "#041430", "#8ad7fe", "#55ebff", "#162d51"],
    ["碎星陨坑", 4, 0, -18, "#150629", "#ba43a6", "#ff95e7", "#33163d"],
    ["赤金战殿", 13, 3, -106, "#22091b", "#c14144", "#ffbc63", "#4b1a2e"],
    ["浮空遗迹", 9, 9, 6, "#031338", "#337db5", "#70faff", "#12365f"],
    ["曙光王座", 0, 14, -73, "#1b1234", "#ffbd78", "#ffe5a6", "#4c3247"],
  ];
  const gap = 24;
  function create(g, helpers, stops) {
    const { shape, outline, fade, wash, hex, alpha, transform, disc, ring, orbit, burn, gear } = helpers;
    let time = 0;
    const idx = (i) => stops[max(0, min(stops.length - 1, i))].zone;
    const env = (i) => map[idx(i)];
    function sample(u, n) {
      const i = floor(u),
        t = u - i;
      const a = env(i - 1)[n],
        b = env(i)[n],
        c = env(i + 1)[n],
        d = env(i + 2)[n];
      return b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
    }
    const stroke = (x, y, X, Y, c, w = 1) =>
      shape(
        [
          [x, y],
          [X, Y],
        ],
        c,
        w,
      );
    const slab = (x, y, w, h, c) => {
      g.fillStyle = c;
      g.fillRect(x, y, w, h);
    };
    const gold = "#efd28c",
      night = "#070f22";
    function spire(x, y, w, h, c, lit) {
      const top = y - h;
      shape(
        [
          [x - w, y],
          [x - w * 0.64, top + 68],
          [x, top - 47],
          [x + w * 0.64, top + 68],
          [x + w, y],
        ],
        c,
      );
      shape(
        [
          [x, top - 47],
          [x + w * 0.64, top + 68],
          [x + w, y],
          [x, y],
        ],
        "#01071669",
      );
      shape(
        [
          [x - w * 0.75, top + 73],
          [x, top + 38],
          [x + w * 0.75, top + 73],
          [x, top + 63],
        ],
        "#adcce95b",
      );
      if (lit) {
        for (let i = -1; i < 2; i++) slab(x + w * i * 0.33 - 2, top + 97 - 10 * cos(i * 2), w * 0.09, 34, lit);
        burn(x, top + 106, w * 0.9, lit);
      }
    }
    function needle(x, y, w, h, c) {
      shape(
        [
          [x - w, y],
          [x - w * 0.63, y - h * 0.74],
          [x + w * 0.14, y - h],
          [x + w, y - h * 0.38],
          [x + w * 0.82, y],
        ],
        fade(x - w, y, x + w, y - h, c + "1e", c + "bd", c),
      );
      shape(
        [
          [x + w * 0.14, y - h],
          [x + w, y - h * 0.38],
          [x + w * 0.82, y],
          [x - w * 0.12, y - h * 0.13],
        ],
        "#04112a91",
      );
      shape(
        [
          [x - w * 0.63, y - h * 0.74],
          [x + w * 0.14, y - h],
          [x - w * 0.12, y - h * 0.13],
        ],
        "#efffff50",
      );
      stroke(x - w * 0.63, y - h * 0.74, x + w * 0.14, y - h, "#ddffffdb", 2);
    }
    function pennant(x, y, w, h, c) {
      const offset = sin(time * 1.35 + x) * w * 0.12;
      const cloth = [
        [x - w, y],
        [x + w, y],
        [x + w + offset, y + h * 0.77],
        [x + offset, y + h],
        [x - w + offset, y + h * 0.77],
      ];
      shape(cloth, fade(x - w, y, x + w, y, "#140e22", c, "#291424", c));
      outline(cloth, gold + "97", 2);
      stroke(x - w - 13, y, x + w + 13, y, gold, 5);
      outline(hex(x, y + h * 0.38, w * 0.57, pi / 6), gold, 3);
      shape(
        [
          [x, y + h * 0.2],
          [x + w * 0.2, y + h * 0.38],
          [x, y + h * 0.61],
          [x - w * 0.2, y + h * 0.38],
        ],
        gold,
      );
    }
    function pine(x, y, h, c) {
      const v = [[x, y - h]];
      for (const side of [1, -1])
        for (let k = 0; k < 5; k++) {
          const j = side === 1 ? k : 4 - k;
          const a = [x + side * (0.073 + 0.037 * j) * h, y - (0.7 - 0.17 * j) * h];
          const b = [x + side * (0.029 + 0.022 * j) * h, y - (0.74 - 0.17 * j) * h];
          v.push(...(side === 1 ? [a, b] : [b, a]));
        }
      shape(v, c);
      shape(
        [
          [x, y - h],
          [x - h * 0.093, y - h * 0.63],
          [x, y - h * 0.71],
          [x - h * 0.08, y - h * 0.47],
          [x, y - h * 0.51],
        ],
        "#bce8ef66",
      );
    }
    function lantern(x, y, r) {
      transform(x, y, sin(time * 0.95 + x) * 0.055, r / 40, () => {
        stroke(0, -590, 0, 0, "#c78c52", 2);
        burn(0, 0, 143, "#ff943a");
        shape(
          [
            [-24, -52],
            [24, -52],
            [40, 0],
            [24, 52],
            [-24, 52],
            [-40, 0],
          ],
          fade(-42, 0, 42, 0, "#d34720", "#ffeb8b", "#ff6028"),
        );
        for (const u of [-1, 1]) {
          shape(
            [
              [u * 18, -49],
              [u * 28, 0],
              [u * 18, 49],
            ],
            "#b05325",
            2.4,
          );
          slab(-30, u * 50 - 5, 60, 10, "#65351e");
          slab(-29, u * 52, 58, 3, gold);
        }
        stroke(0, 55, 0, 98, "#ff9e42", 5);
        disc(0, 65, 6, gold);
      });
    }
    function island(x, y, w, c) {
      const hull = [
        [x - w, y],
        [x - w * 0.81, y + 45],
        [x - w * 0.53, y + 74],
        [x - w * 0.17, y + w],
        [x + w * 0.25, y + w * 0.57],
        [x + w * 0.64, y + 73],
        [x + w, y],
      ];
      shape(hull, fade(x - w, y, x + w, y, night, "#264f74", "#080e28"));
      shape([hull[1], hull[3], [x, y + 18]], "#a1dfff3a");
      shape(
        [
          [x - w, y],
          [x - w * 0.4, y - 28],
          [x + w * 0.63, y - 19],
          [x + w, y],
          [x, y + 21],
        ],
        "#326380",
      );
      stroke(x - w, y, x, y + 21, c, 2);
      stroke(x, y + 21, x + w, y, c, 2);
      spire(x, y - 10, w * 0.25, w * 1.2, "#214369", c);
      wash(x, y + w, 23, 230, c, 0.69);
    }
    function airship(x, y, z) {
      transform(x, y + 7 * sin(time * 0.74 + x), -0.09, z, () => {
        const arc = Array.from({ length: 39 }, (_, i) => [cos((tau * i) / 38) * 133, sin((tau * i) / 38) * 54]);
        shape(arc, fade(0, -55, 0, 56, "#ffc386", "#984b44", "#331d34"));
        outline(arc, gold, 2);
        for (let i = -2; i < 3; i++) {
          const h = 54 * Math.sqrt(1 - (i * 0.32) ** 2);
          stroke(i * 42, -h, i * 42, h, "#573348", 4);
          stroke(i * 42, h, i * 28, 84, gold, 1.4);
        }
        shape(
          [
            [-95, 73],
            [101, 73],
            [57, 104],
            [-52, 104],
          ],
          "#271c34",
        );
        stroke(-95, 73, 101, 73, gold, 4);
        for (let i = -2; i <= 2; i++) slab(i * 20, 82, 8, 9, gold);
        shape(
          [
            [85, -27],
            [158, -69],
            [138, 0],
            [158, 38],
            [101, 20],
          ],
          "#7d3548",
        );
        burn(-88, 72, 31, gold);
      });
    }
    function vista(zone, stage) {
      const [, , , , sky, fog, lit, stone] = map[zone];
      // 远层在移动时的位移比前景小。
      if ([0, 2, 7, 8, 9, 12, 13].includes(zone)) {
        if ([2, 7, 13].includes(zone)) {
          const x = zone === 2 ? -364 : zone === 7 ? 35 : 235;
          burn(x, -115, 352, "#ff9d56");
          disc(x, -115, 108, "#ffe2af");
          for (let i = 0; i < 5; i++) wash(x, -137 + i * 23, 395, 12, "#e89773", 0.6);
        }
        for (let layer = 0; layer < 3; layer++) {
          const scale = 1 + layer * 0.6;
          for (let i = -14; i < 15; i++) {
            const x = (i * 109 + salt(i * 51 + layer) * 31) * scale + stage * layer * 21;
            const y = -116 + layer * 101 + sin(i * 0.81) * 45;
            const peak = y - salt(i + 97 * layer + zone) * 242 - abs(x) * 0.115;
            const c = ["#6986ad55", "#254669bf", stone][layer];
            if ([0, 2, 13].includes(zone) && layer < 2) spire(x, y + 257, 74 * scale, y + 212 - peak, c, null);
            else {
              shape(
                [
                  [x - 160 * scale, y + 234],
                  [x, peak],
                  [x + 150 * scale, y + 234],
                ],
                c,
              );
              shape(
                [
                  [x, peak],
                  [x + 158 * scale, y + 234],
                  [x + 22 * scale, y + 77],
                ],
                "#040b2277",
              );
              shape(
                [
                  [x, peak],
                  [x - 36, peak + 108],
                  [x - 4, peak + 63],
                  [x + 11, peak + 113],
                  [x + 20, peak + 89],
                  [x + 57, peak + 164],
                ],
                "#d2f7ff80",
              );
            }
          }
          wash(0, yFor(layer), 1441, 142, fog, 0.47);
        }
      }
      function yFor(j) {
        return -85 + j * 111;
      }
      if (zone === 0 || zone === 9) {
        for (let j = 0; j < 3; j++) {
          const band = Array.from({ length: 68 }, (_, i) => [
            i * 37 - 1240,
            -340 + 73 * sin(i * 0.21 + time * 0.22 + j) + 29 * cos(i * 0.47 + j),
          ]);
          shape(
            [...band, ...band.map(([x, y]) => [x + 136, y - 186]).reverse()],
            fade(0, -505, 0, -206, "#30fce000", j ? "#47f4eb55" : "#977bff66", "#46bbff00"),
          );
          shape(band, "#b9ffe968", 1.4);
        }
      }
      if (zone === 0) {
        for (const a of [-1, 1]) {
          spire(a * 516, 244, 147, 600, "#132440", lit);
          spire(a * 726, 276, 161, 760, "#12213a", lit);
          pennant(a * 571, -230, 43, 299, "#13679a");
        }
        for (let k = 0; k < 3; k++) {
          const points = Array.from({ length: 55 }, (_, i) => [
            cos((i * pi) / 54) * (618 + k * 44),
            216 - sin((i * pi) / 54) * (608 + k * 46),
          ]);
          shape(points, stone, 42);
          shape(points, k === 0 ? lit : gold, 3);
        }
      } else if (zone === 1) {
        for (let i = 0; i < 4; i++) {
          const y = -172 + i * 111;
          const curve = Array.from({ length: 53 }, (_, n) => [n * 43 - 1118, y - 175 * ((n - 26) / 21) ** 2]);
          shape(curve, stone, 110);
          shape(curve, "#150e21", 72);
          for (let j = 0; j < 182; j++) {
            const x = (salt(i * 900 + j) - 0.5) * 2110,
              Y = y - 175 * (x / 903) ** 2 + salt(j + 7 * i) * 55 - 28;
            disc(x, Y, 1.8 + 1.3 * sin(time * 2 + 64 * j), j % 4 ? "#ffc888" : "#e46c4a");
          }
          shape(
            curve.map(([x, v]) => [x, v + 45]),
            "#db8857",
            5,
          );
        }
        for (let i = -5; i <= 5; i++) pennant(i * 192, -365 - abs(i) * 19, 39, 122, i % 2 ? "#aa3b45" : "#116397");
      } else if (zone === 2) {
        for (let i = 0; i < 17; i++)
          wash((i - 8) * 140 + 42 * sin(i + time * 0.12), -98 + 64 * cos(51 * i), 355, 52, fog, 0.61);
        airship(-582, -210, 0.78);
        airship(629, -232, 0.53);
        airship(-49, -136, 0.35);
      } else if (zone === 3) {
        const x = 308,
          y = -16;
        for (let i = 0; i < 5; i++)
          orbit(x, y, 351 + i * 43, 349 + i * 44, i % 2 ? lit + "70" : gold + "88", i % 2 ? 2 : 5);
        for (let i = 0; i < 36; i++) {
          const a = (pi * i) / 18;
          stroke(
            x + 351 * cos(a),
            y + 351 * sin(a),
            x + 524 * cos(a),
            y + 524 * sin(a),
            gold + "52",
            i % 3 ? 1.5 : 8,
          );
        }
        for (let i = 0; i < 9; i++) {
          const line = Array.from({ length: 6 }, (_, n) => [
            salt(i * 30 + n) * 382 - 871 + (i % 3) * 231,
            salt(n + 51 * i) * 555 - 389,
          ]);
          shape(line, "#bda8ff56", 1.25);
          line.forEach(([u, v]) => {
            disc(u, v, 3, "#f8e6ff");
            burn(u, v, 12, lit);
          });
        }
        burn(-478, -217, 219, "#8979ff");
        disc(-478, -217, 87, "#d1ceff");
        disc(-451, -238, 86, "#2b2561");
      } else if (zone === 4) {
        for (let i = -18; i <= 18; i++) {
          const x = i * 64 + salt(i) * 36;
          needle(x, 379, 84, 186 + salt(i) * 362 + abs(x) * 0.49, lit);
          transform(x, -550, pi, 1, () => needle(0, 0, 47, 115 + salt(i + 63) * 216 + abs(x) * 0.26, "#99e6ff"));
        }
        wash(0, -67, 666, 428, "#032935", 0.85);
      } else if (zone === 5 || zone === 11) {
        for (let i = -6; i <= 6; i++) {
          const x = i * 174;
          slab(x - 87, -700, 174, 1200, fade(x - 87, 0, x + 87, 0, "#130e1e", stone, "#100918"));
          stroke(x - 86, -600, x - 86, 386, gold + "b6", 2);
          if (zone === 5) {
            shape(
              [
                [x - 63, 253],
                [x - 63, -192],
                [x, -343],
                [x + 63, -192],
                [x + 63, 253],
              ],
              fade(0, -312, 0, 190, "#ffbd7a", "#c83e47", "#250d20"),
            );
            for (let j = -1; j <= 1; j++) stroke(x + j * 33, -185, x + j * 33, 208, night, 6);
            outline(hex(x, -138, 54, pi / 6), gold, 4);
          } else pennant(x, -412 - abs(i) * 26, 69, 330 + cos(i) * 101, i % 2 ? "#9b2e31" : "#702839");
        }
      } else if (zone === 6) {
        for (let i = -5; i <= 5; i++) {
          const x = 198 * i + 81;
          slab(x - 86, -680, 164, 1410, fade(x - 86, 0, x + 78, 0, "#120c19", "#442035", "#190e22"));
          slab(x - 100, -700, 15, 1120, "#fe6532");
          wash(x - 94, -120, 46, 835, "#ff6520", 0.94);
          for (let j = 0; j < 20; j++)
            slab(x - 99 + salt(j) * 11, -583 + ((j * 141 + time * 138) % 923), 2, 31, "#ffde79ba");
        }
        for (const d of [-1, 1])
          transform(d * 566, -137, 0, 1.51, () => gear(956, d * time * 0.158, 0.38, 1, time));
      } else if (zone === 7) {
        for (const d of [-1, 1]) {
          for (let j = 0; j < 8; j++) pine(d * (371 + 76 * j), 211, 283 + salt(j + 8 * d) * 252, stone);
          const x = d * 604;
          slab(x - 177, -144, 354, 427, "#231527");
          for (let j = -3; j <= 3; j++) {
            slab(x + j * 46 - 15, -95, 32, 198, fade(0, -96, 0, 103, "#b65a38", "#ffdc94", "#963923"));
            for (let v = 0; v < 4; v++) slab(x + j * 46 - 15, -70 + v * 48, 32, 7, "#4e2c31");
          }
          for (let j = 0; j < 2; j++) {
            const y = -112 - 90 * j,
              w = 259 - 62 * j;
            const roof = [
              [x - w, y],
              [x - w * 0.7, y - 24],
              [x, y - 154],
              [x + w * 0.7, y - 24],
              [x + w, y],
            ];
            shape(roof, "#2a1e37");
            shape(roof.slice(0, 5), "#b69db4", 9);
            stroke(x - w, y, x + w, y, gold, 4);
          }
        }
        for (let i = -6; i <= 6; i++) {
          const x = i * 133,
            y = -234 - 4.9 * i * i;
          if (i < 6) stroke(x, y, x + 133, -234 - 4.9 * (i + 1) ** 2, "#271323", 4);
          transform(x, y + 35, 0, 0.38, () => lantern(0, 0, 40));
        }
      } else if (zone === 8) {
        for (const d of [-1, 1]) {
          const x = d * 580;
          shape(
            [
              [x - 230, -254],
              [x + 230, -254],
              [x + 357, 412],
              [x - 263, 412],
            ],
            stone,
          );
          for (let j = 0; j < 8; j++) pine(x + (j - 4) * 60, -227, 103 + salt(j) * 131, "#092c3e");
          slab(x - 95, -249, 193, 710, fade(x - 95, 0, x + 98, 0, "#a9fff780", "#51dbe6", "#156d89", "#defafaaf"));
          for (let j = 0; j < 58; j++) {
            const X = x + salt(j + 11) * 185 - 94;
            const y = -236 + ((time * (103 + salt(j) * 311) + j * 130) % 610);
            stroke(X, y, X, y + salt(j) * 100, "#ecffff8e", 1 + salt(j) * 4);
          }
          wash(x, 223, 445, 146, "#aaffed", 0.76);
        }
      } else if (zone === 10) {
        for (let i = 0; i < 13; i++) {
          const theta = i * 2.4;
          const points = Array.from({ length: 13 }, (_, j) => [
            cos(theta) * j * 94 + salt(j + i) * 28,
            sin(theta) * j * 94 + salt(j - i) * 31,
          ]);
          shape(points, "#e358ff57", 11);
          shape(points, "#ffe6ff", 2);
          transform(cos(theta) * 544, sin(theta) * 437, theta, 1, () => needle(0, 0, 36, 121, "#da91ff"));
        }
        burn(0, 0, 578, lit);
      } else if (zone === 12) {
        for (let i = -5; i < 6; i++) {
          const x = i * 225 + 33,
            y = -146 - 137 * salt(i) + sin(time * 0.56 + i) * 12;
          island(x, y, 47 + 104 * salt(i + 61), lit);
        }
        for (let j = 0; j < 6; j++) wash(51 + 164 * (j - 3), 218 + 46 * sin(j), 516, 54, "#8adfff", 0.5);
      } else if (zone === 13) {
        for (let n = 0; n < 72; n++) {
          const a = (n * pi) / 36;
          const pt = (k, r) => [272 + cos(k) * r, 33 + sin(k) * r];
          shape([pt(a, 208), pt(a - 0.032, 1140), pt(a + 0.028, 1140)], n % 2 ? "#ffedb887" : "#ffc4503a");
          if (n % 3 === 0) shape([pt(a, 292), pt(a, 838)], gold, 4);
        }
        for (let i = 0; i < 5; i++) ring(272, 33, 356 + i * 32, gold, 2.6);
      }
    }
    // 入口的门柱固定在世界坐标中。前进时从两侧掠过，回退时沿同一条路径返回。
    function jamb(zone, d, time) {
      const [, , , , , , lit, stone] = map[zone];
      if (zone === 4 || zone === 9) {
        needle(0, 0, 84, 489, lit);
        needle(-d * 65, 10, 49, 288, "#96dcff");
        if (zone === 9) {
          needle(0, -360, 36, 181, d > 0 ? "#ff757d" : lit);
          burn(0, -500, 90, lit);
        }
        return;
      }
      if (zone === 8) {
        pine(0, 15, 829, "#08272e");
        pine(-d * 70, 0, 437, "#0e3944");
        return;
      }
      if (zone === 12) {
        island(0, -226 + sin(time) * 12, 86, lit);
        return;
      }
      const timber = zone === 7;
      const w = timber ? 43 : zone === 3 ? 18 : 69;
      const c = timber ? "#583035" : stone;
      const h = zone === 1 ? 539 : zone === 2 ? 421 : 1290;
      slab(-w, -h, w * 2, h, fade(-w, 0, w, 0, night, c, "#040918", c));
      for (const side of [-1, 1])
        stroke(side * (w - 4), -h, side * (w - 4), -40, timber ? "#99604f" : gold + "a9", 3);
      for (let n = 0; n < 3; n++) {
        const x = w + n * 14,
          y = -71 + 24 * n;
        slab(-x, y, x * 2, 25, fade(-x, 0, x, 0, stone, "#080d1e", stone));
        stroke(-x, y, x, y, gold, 2);
      }
      if (timber) {
        stroke(-d * 174, -721, d * 42, -792, c, 24);
        transform(-d * 124, -483, 0, 1, () => lantern(0, 0, 46));
      } else if (zone === 11 || zone === 5) pennant(-d * 48, -668, 56, 354, zone === 5 ? "#5e3d78" : "#ae303a");
      else if (zone === 6) {
        for (let i = 0; i < 13; i++) orbit(0, -i * 55, 18, 34, i % 2 ? gold : lit, 6);
      } else if (zone === 2) {
        stroke(0, -373, d * 280, -450, gold, 6);
        lantern(0, -279, 26);
      } else {
        const y = zone === 1 ? -502 : -376;
        outline(hex(0, y, 52, pi / 6), gold, 2);
        needle(0, y + 44, 18, 99, lit);
        burn(0, y, 73, lit);
        stroke(0, y + 69, 0, -96, lit + "aa", 2.4);
      }
    }
    function render(road, boost, now, W, H, control) {
      time = now;
      const a = floor(road),
        b = a + 1,
        u = road - a;
      const weight = smooth(u),
        zone = idx(a),
        dest = idx(b);
      const roll = 0.042 * sin(road * pi) * boost;
      const eyeX = sample(road, 1) + control.x * 0.62,
        eyeY = sample(road, 2) + 3.85 + boost * 1.36;
      const f = 750 + 54 * (1 - boost),
        horizon = sample(road, 3) + control.y * 21 - boost * 85;
      const aim = (sample(road + 0.36, 1) - sample(road - 0.36, 1)) / (gap * 0.72);
      const tilt = (sample(road + 0.35, 2) - sample(road - 0.35, 2)) / (gap * 0.7);
      const yaw = aim * 0.65 + sin(road * tau) * boost * 0.19;
      const project = (z, x, y) => {
        const dz = (z - road) * gap;
        const l = f / max(0.35, dz);
        const X = sample(z, 1) + x - eyeX,
          Y = sample(z, 2) + y - eyeY;
        return [X * l - yaw * f, horizon - Y * l + tilt * f, l];
      };
      const hi = H * 1.3 + 60,
        wide = W * 1.3 + 54;
      g.save();
      g.rotate(roll);
      function sky(i) {
        const m = env(i);
        slab(-wide, -hi, wide * 2, hi * 2, fade(0, -hi, 0, hi, m[4], m[5], m[7], night));
      }
      sky(a);
      if (u) alpha(weight, () => sky(b));
      for (let i = 0; i < 135; i++) {
        const x = (salt(i + 32) - 0.5) * wide * 2 - yaw * 228,
          y = -hi + salt(i * 9) * hi * 1.13;
        disc(x, y, salt(i) * 1.6 + 0.26, "#fff9e8a8");
      }
      function layer(i, t) {
        const delta = i - road;
        const z = 1 / (1 + delta * 0.37);
        const x = (env(i)[1] - eyeX) * 14 - yaw * 284;
        const y = (eyeY - 3.85 - env(i)[2]) * 12 + tilt * 270;
        alpha(t, () => transform(x, y, 0, z, () => vista(idx(i), delta)));
      }
      if (u) layer(b, smooth(u / 0.79));
      layer(a, 1 - smooth((u - 0.14) / 0.69));
      wash(0, horizon, wide, 166, env(a)[5], 0.18);
      // 道路由前后两排顶点围成，不会在翻页时重置纹理。
      const row = floor(road * 12);
      const floors = (i, z, Z) => {
        const m = env(Math.round(z)),
          id = idx(Math.round(z));
        const w = 4.3 + 2.86 * (0.5 + 0.5 * cos((z - 0.26) * tau));
        const w2 = 4.3 + 2.86 * (0.5 + 0.5 * cos((Z - 0.26) * tau));
        const pt = (x, y = 0) => project(z, x * w, y).slice(0, 2);
        const far = (x, y = 0) => project(Z, x * w2, y).slice(0, 2);
        const lane = (x, X, c) => shape([pt(x), far(x), far(X), pt(X)], c);
        lane(-1, 1, night);
        const wood = id === 2 || id === 7 || id === 8;
        const blocks = wood ? 2 : 6;
        for (let j = 0; j < blocks; j++) {
          const x = -1 + (2 * j) / blocks,
            X = x + 2 / blocks;
          lane(x + 0.002, X - 0.002, wood ? "#563443" : m[7]);
          lane(x + 0.002, X - 0.002, "#91dffe" + (salt(i * 39 + j) > 0.4 ? "0e" : "1e"));
          shape([far(x), far(X)], "#9acee52a", 1.6);
          if (wood)
            for (let h = 0; h < 4; h++) {
              const v = h / 4;
              shape(
                [project(mix(z, Z, v), x * w, 0).slice(0, 2), project(mix(z, Z, v), X * w, 0).slice(0, 2)],
                "#140e1f",
                2,
              );
            }
        }
        for (const d of [-1, 1]) {
          lane(d * 0.91, d, stoneEdge(id));
          lane(d * 0.903, d * 0.914, m[6]);
          if (!wood) {
            lane(d * 0.18, d * 0.191, gold + "a3");
            lane(d * 0.201, d * 0.212, m[6] + "65");
          }
          if (i % 2 === 0) {
            const [x, y, r] = project(z, d * w * 0.97, 0);
            if (abs(x) < W + 1.8 * r) {
              const h = (wood ? 0.74 : 1.15) * r;
              const end = project(Z + 1 / 12, d * w2 * 0.98, 0.71);
              shape([[x, y - h * 0.72], end.slice(0, 2)], wood ? "#bd805a" : m[6] + "aa", max(1, r * 0.043));
              shape(
                [
                  [x - r * 0.24, y],
                  [x - r * 0.15, y - h],
                  [x + r * 0.14, y - h],
                  [x + r * 0.24, y],
                ],
                night,
              );
              needle(x, y - h * 0.78, r * 0.12, r * 0.62, m[6]);
              burn(x, y - h, r * 0.69, m[6]);
            }
          }
        }
      };
      function stoneEdge(id) {
        return [0, 4, 8, 9].includes(id) ? "#86b8d3" : "#30263d";
      }
      for (let i = row + 25; i >= row; i--) {
        const z = max(road + 0.025, i / 12),
          Z = (i + 1) / 12;
        if (z >= Z) continue;
        const fog = sat((z - road - 0.29) / 0.63);
        if (fog < 1) alpha(1 - fog, () => floors(i, z, Z));
      }
      // 远方标记、侧墙、灯笼与跨路拱廊使用同一相机，遮挡按前后分层。
      for (let i = min(stops.length - 1, b); i >= a; i--) {
        const rel = i + 0.255 - road;
        if (rel < 0.025 || rel > 1.65) continue;
        const [cx, cy, r] = project(i + 0.255, 0, 0),
          m = env(i),
          id = idx(i);
        const opacity = smooth(rel / 0.17) * (1 - smooth((rel - 0.42) / 0.82));
        const size = r / 125;
        alpha(opacity, () =>
          transform(cx, cy, 0, size, () => {
            if ([0, 1, 3, 5, 7, 11, 13].includes(id)) {
              const arch = Array.from({ length: 53 }, (_, j) => [
                740 * cos((j * pi) / 52),
                -426 - 497 * sin((j * pi) / 52),
              ]);
              shape(arch, m[7], 104);
              shape(arch, gold + "c7", 4);
              shape(
                arch.map(([x, y]) => [x * 0.944, y + 34]),
                m[6] + "88",
                2.6,
              );
            }
            for (const d of [-1, 1]) transform(d * 740, 0, 0, 1, () => jamb(id, d, time));
          }),
        );
      }
      for (let j = 0; j < 110; j++) {
        const r = salt(j * 7 + 33),
          x = (salt(j + 34) - 0.5) * wide * 2 + 28 * sin(time * 0.61 + 31 * j) - yaw * r * 743;
        const sparks = [1, 6, 7, 10, 11, 13].includes(weight > 0.5 ? dest : zone);
        const y = (((salt(j * 16) * 2 * hi + time * (r * 51 + 14)) % (2 * hi)) - hi) * (sparks ? -1 : 1);
        const c = sparks ? "#ffb945c9" : "#d7f7ffaf";
        stroke(x, y, x + 1.3 + r * 2 + boost * x * 0.06, y + (sparks ? -2 : 3) + boost * y * 0.07, c, r * 2 + 0.6);
      }
      g.restore();
    }
    return { render };
  }
  // 路线图、远距离飞越和停靠点共用同一组地标坐标。缺少数据时只跳过对应地标。
  const places = [
    [116, 108],
    [325, 155],
    [526, 92],
    [733, 145],
    [922, 91],
    [974, 296],
    [741, 337],
    [516, 278],
    [279, 337],
    [99, 454],
    [276, 587],
    [503, 515],
    [730, 580],
    [942, 523],
  ];
  const asset = (data, zone) =>
    zone === 9 ? data.siegeArt || data.landscapes?.[9] || "/recap-art/9.webp" : data.landscapes?.[zone] || "/recap-art/" + zone + ".webp";
  // 摄影机沿桥移动。远景、地面灯带、拱门、近景雪粒分别投影到不同深度。
  function passage(g, helpers, stops, art) {
    const { alpha, shape, disc, ring, wash, transform, fade } = helpers;
    const zone = (i) => stops[i].zone;
    function vista(image, x, y, scale, w, h) {
      const zoom = max((2 * w) / image.naturalWidth, (2 * h) / image.naturalHeight) * scale;
      const a = (image.naturalWidth * zoom) / 2,
        b = (image.naturalHeight * zoom) / 2;
      g.drawImage(image, x - a, y - b, 2 * a, 2 * b);
    }
    function atlas(road, w, h, opacity) {
      const img = art("atlas");
      if (!img) return;
      const i = min(stops.length - 2, floor(road)),
        t = road - i;
      const points = stops.map((row) => row.coords || places[row.zone]);
      const [X, Y] = points[i],
        [U, V] = points[i + 1];
      const u = X + (U - X) * t * (1.5 + t * (t - 1.5)),
        v = mix(Y, V, smooth(t));
      const scale = max((2 * w) / 1100, (2 * h) / 680) * (2.34 - opacity * 0.79);
      const fit = (x, a, r) => max(r / scale, min(a - r / scale, x));
      alpha(opacity, () =>
        transform(-fit(u, 1100, w) * scale, -fit(v, 680, h) * scale, 0, scale, () => {
          g.drawImage(img, 0, 0, 1100, 680);
          slab(0, 0, 1100, 680, "#000c2090");
          g.beginPath();
          points.forEach(([x, y], j) => {
            if (!j) return g.moveTo(x, y);
            const [a, b] = points[j - 1],
              m = (x + a) / 2;
            g.bezierCurveTo(m, b, m, y, x, y);
          });
          for (const [width, col] of [
            [7, "#03101d"],
            [2, "#ffd58a"],
          ]) {
            g.lineWidth = width;
            g.strokeStyle = col;
            g.stroke();
          }
          points.forEach(([x, y], j) => {
            const picture = art(zone(j));
            disc(x, y, 23, "#061629");
            if (picture) {
              g.save();
              g.beginPath();
              g.arc(x, y, 20, 0, tau);
              g.clip();
              vista(picture, x, y, 1, 20, 20);
              g.restore();
            }
            ring(x, y, 21, j < road ? "#ffe4a0" : "#87b4ce", 1.5);
          });
          wash(u, v, 57, 49, "#ffc75e", 0.95);
          ring(u, v, 12, "#fff7c2", 2);
          disc(u, v, 5, "#fffbe1");
        }),
      );
    }
    function slab(x, y, w, h, c) {
      g.fillStyle = c;
      g.fillRect(x, y, w, h);
    }
    // 在远处桥面先看到下一座建筑。遮罩沿视线向近处展开，保留两侧近景遮挡。
    let layer;
    function approach(img, w, h, u, yaw, pitch, px, py) {
      if (!layer) layer = document.createElement("canvas");
      const width = min(1600, g.canvas.width),
        height = Math.round((width * h) / w);
      if (layer.width !== width || layer.height !== height) {
        layer.width = width;
        layer.height = height;
      }
      const c = layer.getContext("2d");
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, width, height);
      const fraction = smooth((u - 0.13) / 0.59);
      const r = 2.28 * fraction;
      const near = smooth((u - 0.1) / 0.34);
      const zoom = 0.32 + 0.701 * near + 0.023 * smooth((u - 0.44) / 0.56);
      const factor = max(width / img.naturalWidth, height / img.naturalHeight) * zoom;
      const dx = px / w - yaw * (0.01 + 0.17 * (1 - near));
      const dy = py / h + (0.14 + pitch * 0.05) * (1 - near);
      const W = img.naturalWidth * factor,
        H = img.naturalHeight * factor;
      c.translate(((1 + dx) * width) / 2, ((1 + dy) * height) / 2);
      c.drawImage(img, -W / 2, -H / 2, W, H);
      c.scale(width / 2, height / 2);
      const mask = c.createRadialGradient(0, 0, 0, 0, 0, r);
      mask.addColorStop(0, "#000");
      mask.addColorStop(0.66, "#000");
      mask.addColorStop(0.83, "rgba(0,0,0,.5)");
      mask.addColorStop(1, "transparent");
      c.globalCompositeOperation = "destination-in";
      c.fillStyle = mask;
      c.fillRect(-3, -3, 6, 6);
      c.globalCompositeOperation = "source-over";
      g.drawImage(layer, -w, -h, w * 2, h * 2);
    }
    function render(road, time, w, h, control, travel) {
      const wide = travel && abs(travel.start - travel.end) > 1.01 && art("atlas");
      const fly = wide ? smooth(travel.p / 0.27) * smooth((1 - travel.p) / 0.29) : 0;
      if (fly >= 1) {
        atlas(road, w, h, 1);
        return true;
      }
      // 跨站时只渲染起点和终点，防止航图边缘闪过中间站的建筑。
      const local = wide ? (travel.p < 0.5 ? travel.start : travel.end) : road;
      const i = min(stops.length - 2, max(0, floor(local))),
        u = sat(local - i);
      const a = zone(i),
        b = zone(i + 1);
      const A = art(a),
        B = art(b);
      if ((!A && u < 1) || (!B && u > 0)) return false;
      const swing = sin(u * pi),
        move = wide ? 0 : swing;
      const turn = sat(abs(map[b][1] - map[a][1]) / 11) * Math.sign(map[b][1] - map[a][1]);
      const climb = (map[b][2] - map[a][2]) / 7;
      const yaw = turn * move,
        pitch = climb * move;
      const lookX = control.x * 9,
        lookY = control.y * 6;
      const arch = [0, 4, 5, 10].includes(a) && art("gate");
      const incoming = smooth((u - 0.13) / 0.59);
      const seed = road * 12;
      const z = 1.044 + fly * 0.08;
      const horizon = h * (0.18 + pitch * 0.11);
      // 远景的速度小于桥面，焦点随弯道向画面内侧偏转。
      g.save();
      g.rotate(-0.009 * yaw);
      if (incoming < 1) vista(A, lookX - w * yaw * 0.21, lookY + h * pitch * 0.17, z + 0.78 * u, w, h);
      if (incoming >= 1) vista(B, lookX - w * yaw * 0.01, lookY, z - 0.023 * smooth((1 - u) / 0.56), w, h);
      else if (incoming > 0) approach(B, w, h, u, yaw, pitch, lookX, lookY);
      g.restore();
      const weather = (id, amount) => {
        if (!amount) return;
        const fire = [1, 5, 6, 7, 10, 11, 13].includes(id),
          color = fire ? "#ffbd69" : "#cdf5ff";
        const indoors = [5, 6, 7, 11].includes(id);
        const vapor = [2, 4, 8, 12].includes(id);
        const density = indoors ? 64 : 112;
        alpha(amount, () => {
          // 月光雾层、谷底水汽、炉火余烬，停留时也独立更新。
          for (const d of [-1, 1]) {
            const x = d * w * (0.8 + 0.082 * sin(time * 0.24 + id));
            if (vapor) wash(x, h * (0.36 + 0.075 * sin(time * 0.63 + d)), w * 0.64, h * 0.28, map[id][6], 0.17);
            if (fire)
              wash(
                x,
                h * 0.11,
                w * 0.29,
                h * 0.57,
                "#ff8130",
                0.16 + 0.036 * sin(time * 5 + d) + 0.012 * cos(time * 11),
              );
          }
          for (let n = 0; n < density; n++) {
            const r = salt(n * 7 + 33);
            const x = (salt(n + 34) - 0.5) * w * 2 + 24 * sin(time * 0.6 + n) - lookX * r * 3;
            const y = (((salt(n * 16) * h * 2 + time * (r * 43 + 13)) % (2 * h)) - h) * (fire ? -1 : 1);
            const f = r * 1.6 + 0.3;
            disc(x, y, f, color + (r > 0.84 ? "b2" : "74"));
          }
        });
      };
      weather(a, 1 - incoming);
      weather(b, incoming);
      if (move > 0.002) {
        const mist = move ** 2;
        wash(-yaw * w * 0.24, horizon, w * 1.22, h * 0.68, map[a][6], 0.24 * mist * (1 - incoming));
        wash(-yaw * w * 0.24, horizon, w * 1.22, h * 0.68, map[b][6], 0.24 * mist * incoming);
        // 共用同一条三维道路。归一化站距是 12，灯柱、路沿和雪尘从远到近通过镜头。
        const point = (x, y, d) => {
          const k = 1 / max(0.09, d);
          const bend = turn * (0.021 * d * d - 0.24 * d) * move;
          return [(x + bend) * w * k, horizon + (y + pitch * d * 0.12) * h * k, k];
        };
        alpha(mist, () => {
          const col = map[b][6];
          for (let n = 13; n >= 0; n--) {
            const d = n + 1.0 - seed + floor(seed);
            const m = smooth((13 - d) / 7);
            for (const side of [-1, 1]) {
              const x = side * 2.85;
              const [X, Y, k] = point(x, 2.35, d);
              const [X2, Y2] = point(x, 2.35, d + 1);
              if (abs(X) > 2.2 * w || !m) continue;
              alpha(m, () => {
                shape(
                  [
                    [X, Y],
                    [X2, Y2],
                  ],
                  "#06152583",
                  17 * k,
                );
                shape(
                  [
                    [X, Y],
                    [X2, Y2],
                  ],
                  col + "ca",
                  5 * k,
                );
                if ((floor(seed) + n) % 3 !== 0) return;
                wash(X, Y, w * 0.59 * k, h * 0.19 * k, col, 0.83);
                const [tx, ty] = point(x, 0.99, d);
                const width = k * 35;
                shape(
                  [
                    [X - width, Y],
                    [tx - width * 0.49, ty],
                    [tx + width * 0.49, ty],
                    [X + width, Y],
                  ],
                  fade(X - width, Y, X + width, Y, "#382c20", "#0c172d", "#997851", "#101929"),
                );
                shape(
                  [
                    [tx, ty],
                    [X, Y],
                  ],
                  col,
                  3 * k,
                );
                wash(tx, ty, k * 99, k * 130, col, 0.88);
                disc(tx, ty, 13 * k, "#fff4c2");
              });
            }
          }
        });
        // 实体拱门只设在城门和室内入口。穿越时门楣掠过头顶，折返沿原轨迹退出。
        if (arch && u < 0.78) {
          const depth = 1.24 - u * 1.31;
          const width = (max(w, h * 1.778) * 1.1) / depth;
          const height = (width * arch.naturalHeight) / arch.naturalWidth;
          const X = -yaw * w * 0.09,
            Y = horizon * 0.36;
          alpha(smooth((u - 0.07) / 0.24) * smooth((0.76 - u) / 0.14), () => {
            g.drawImage(arch, X - width, Y - height, 2 * width, 2 * height);
            for (const d of [-1, 1])
              wash(X + d * width * 0.667, Y - height * 0.042, width * 0.107, width * 0.123, "#59eeff", 0.62);
          });
        }
        alpha(mist, () => {
          for (let n = 0; n < 140; n++) {
            const d = 0.2 + ((salt(n + 42) * 12 + 204 - seed) % 12);
            const x = (salt(n * 9) - 0.5) * 15,
              y = (salt(n * 13) - 0.5) * 10;
            const [X, Y, k] = point(x, y, d);
            if (abs(X) > w || abs(Y) > h) continue;
            const [P, Q] = point(x, y, d + 0.18);
            shape(
              [
                [X, Y],
                [P, Q],
              ],
              "#fff2c290",
              min(3, k * 4),
            );
          }
        });
      }
      if (fly > 0) atlas(road, w, h, fly);
      return true;
    }
    return { render };
  }
  return { create, passage, places, asset, name: (i) => map[i][0] };
})();
