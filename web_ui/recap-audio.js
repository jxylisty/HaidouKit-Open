/* Local procedural score and sound effects for the recap cinema. */
const RecapAudio = (() => {
  const { durations } = RecapFilm;
  const roots = [110, 98, 130.81, 146.83, 116.54, 98, 55, 130.81];
  let context = null;
  let active = [];
  let chargeOsc = null;
  let chargeGain = null;
  let liveGeneration = 0;
  let bed = [];
  let bedGain = null;
  let bedScene = -1;
  let cueNodes = [];
  const offsets = durations.map((_, i) => durations.slice(0, i).reduce((a, b) => a + b, 0));

  function events(scene) {
    const root = roots[scene] || 110;
    const out = [];
    const add = (at, hz, dur, gain, type = "sine", endHz = hz) => out.push({ at, hz, endHz, dur, gain, type });
    if (scene === 0) {
      [0, 1.5, 3, 4.5].forEach((t, i) => {
        add(t, 55 + i * 8, 1.35, 0.12, "triangle", 100 + i * 37);
        add(t + 0.25, 660 + i * 95, 0.5, 0.035, "sine", 250);
      });
      [0, 2, 4].forEach((t) => add(t, 880, 1.2, 0.07, "sine", 440));
    } else if (scene === 1) {
      for (let i = 0; i < 22; i++)
        add(
          i * 0.255,
          [root * 4, root * 5, root * 6, root * 8][i % 4],
          1.5,
          0.025 + (i % 5 === 0 ? 0.025 : 0),
          "sine",
        );
      [0, 2, 4].forEach((t) => add(t, root, 3, 0.085, "triangle", root * 1.5));
    } else if (scene === 2) {
      for (let i = 0; i < 12; i++) add(i * 0.5, i % 3 === 0 ? 880 : 660, 0.32, 0.035, "sine", 500);
      [0, 2, 4].forEach((t) => add(t, root, 1.8, 0.07, "triangle", root * 1.2));
    } else if (scene === 3) {
      [0, 1.4, 2.8, 4.2, 5.6].forEach((t, i) => {
        add(t, root * [2, 2.5, 3, 4, 3][i], 1.3, 0.055, "sine");
        add(t, 58, 0.65, 0.055, "triangle", 40);
      });
      add(5.8, 1046.5, 0.9, 0.045, "sine", 523);
    } else if (scene === 4) {
      [0, 1, 2].forEach((t) => add(t, root, 0.75, 0.045, "triangle", 260));
      [0.15, 0.68, 1.2, 1.75, 2.25].forEach((t, i) =>
        add(t, [392, 523, 659, 784, 1046][i], 0.9, 0.045, "sine", [494, 659, 784, 1046, 1318][i]),
      );
      // Prismatic reveal and glass-like fracture at 2.7 seconds.
      [392, 523, 659, 784, 1046, 1318].forEach((hz, i) =>
        add(2.7 + i * 0.045, hz, 2.5 - i * 0.18, 0.055, "triangle", hz * (i % 2 ? 1.006 : 0.997)),
      );
      add(2.7, 74, 0.9, 0.2, "sine", 38);
    } else if (scene === 5) {
      [0, 1.6, 3.2, 4.8].forEach((t, i) => {
        add(t, root * 2, 2.3, 0.045, "sine");
        add(t + 0.18, root * (i % 2 ? 3 : 2.5), 1.7, 0.04, "triangle");
      });
    } else if (scene === 6) {
      add(0, 39, 4.5, 0.145, "triangle", 209);
      [0, 0.8, 1.7, 2.45, 3.07, 3.58, 4, 4.35].forEach((t) => add(t, 128, 0.32, 0.12, "sine", 42));
      // Long tension pause, then the impact and luminous chord.
      [55, 73.42, 110].forEach((hz) => add(5.2, hz, 2.9, 0.2, "sine", hz * 0.92));
      [146.83, 220, 293.66, 440, 659.26, 880].forEach((hz, i) =>
        add(5.28 + i * 0.035, hz, 4.2, 0.045, "triangle", hz * 1.003),
      );
      [5.2, 6.5, 7.8].forEach((t) => add(t, 880, 1.8, 0.045, "sine", 440));
      [7.2, 7.38, 7.56, 7.74].forEach((t, i) => add(t, 440 * 2 ** (i / 4), 1.25, 0.04, "sine"));
    } else if (scene === 7) {
      [0, 0.18, 0.36, 0.54, 2, 4, 6].forEach((t, i) =>
        add(t, [146.83, 220, 293.66, 440][i % 4], 1.75, 0.082, "triangle", 110),
      );
    } else {
      [0, 1, 2].forEach((t, i) => add(t, root * (i + 1), 3.4, 0.065, "sine"));
      [3, 4.5, 6, 7.5].forEach((t, i) => add(t, [523, 659, 784, 1046][i], 2.4, 0.045, "sine"));
      add(3, 62, 1.8, 0.17, "sine", 42);
    }
    if (scene >= 1 && scene <= 5) {
      Array.from({ length: Math.ceil(durations[scene] / 2) }, (_, i) => i * 2)
        .filter((t) => t < durations[scene])
        .forEach((t, i) => {
          add(t, root * [1, 1.5, 2, 1.5, 1][i % 5], 2.7, 0.04);
          add(t + 0.32, root * [3, 4, 5, 4, 3][i % 5], 1.6, 0.021);
        });
    }
    const beat = { 1: 6.7, 2: 6.95, 5: 6.15, 7: 6.53 }[scene];
    if (beat) {
      [220, 330, 440, 660].forEach((f, i) => add(beat + 0.154 * i, f, 0.87, 0.04, "sine", f * 1.24));
      add(beat, 60, 1.17, 0.072, "triangle", 158);
    }
    if (scene === 7) [8, 10, 12, 14].forEach((t, i) => add(t, root * [1, 2, 1.5, 1][i], 1.8, 0.05));
    return out;
  }

  function schedule(ctx, dest, index, seconds = 0, includeBed = true) {
    const scene = Math.max(0, Math.min(durations.length - 1, Number(index) | 0));
    const offset = Math.max(0, Number(seconds) || 0);
    const base = ctx.currentTime;
    const mix = ctx.createGain();
    mix.gain.value = 0.86;
    mix.connect(dest);
    const nodes = [mix];
    // A shared harmonic bed is phase-continuous between exported scene segments.
    const bedRoot = 55;
    if (includeBed)
      [1, 1.5, 2].forEach((ratio, i) => {
        const osc = ctx.createOscillator(),
          amp = ctx.createGain();
        osc.type = i === 1 ? "sine" : "triangle";
        osc.frequency.value = bedRoot * ratio;
        osc.start(base);
        amp.gain.setValueAtTime(0.0001, base);
        amp.gain.linearRampToValueAtTime([0.014, 0.009, 0.005][i], base + 0.8);
        if (scene === 6) {
          amp.gain.setValueAtTime([0.014, 0.009, 0.005][i], base + 4.5);
          amp.gain.linearRampToValueAtTime(0.0001, base + 4.9);
          amp.gain.setValueAtTime(0.0001, base + 5.18);
          amp.gain.linearRampToValueAtTime([0.014, 0.009, 0.005][i], base + 5.35);
        }
        amp.gain.setValueAtTime([0.014, 0.009, 0.005][i], base + durations[scene] - offset);
        osc.connect(amp).connect(mix);
        osc.stop(base + durations[scene] - offset + 0.02);
        nodes.push(osc, amp);
      });
    // Clock the gentle pulse from the film's cumulative timeline, not the cut.
    if (scene < 6) {
      const firstBeat = (2 - ((offsets[scene] + offset) % 2)) % 2;
      for (let at = firstBeat; at < durations[scene] - offset; at += 2) {
        const osc = ctx.createOscillator(),
          amp = ctx.createGain(),
          t = base + at;
        osc.type = "sine";
        osc.frequency.setValueAtTime(72, t);
        osc.frequency.exponentialRampToValueAtTime(42, t + 0.19);
        amp.gain.setValueAtTime(0.0001, t);
        amp.gain.linearRampToValueAtTime(0.075, t + 0.018);
        amp.gain.exponentialRampToValueAtTime(0.0001, t + 0.32);
        osc.connect(amp).connect(mix);
        osc.start(t);
        osc.stop(t + 0.34);
        nodes.push(osc, amp);
      }
    }
    // 两侧的早期反射错开，长尾在高光前的静默处自然收住。
    if (ctx.createStereoPanner) {
      for (const [delay, gain, pan] of [
        [0.067, 0.16, -0.8],
        [0.116, 0.12, 0.8],
        [0.208, 0.075, -0.45],
        [0.31, 0.04, 0.45],
      ]) {
        const tap = ctx.createDelay(0.35),
          wet = ctx.createGain(),
          side = ctx.createStereoPanner();
        tap.delayTime.value = delay;
        wet.gain.value = gain;
        side.pan.value = pan;
        mix.connect(tap).connect(wet).connect(side).connect(dest);
        nodes.push(tap, wet, side);
      }
    }
    for (const ev of events(scene)) {
      if (ev.at + ev.dur <= offset) continue;
      const start = base + Math.max(0, ev.at - offset);
      const remain = Math.min(
        ev.dur - Math.max(0, offset - ev.at),
        durations[scene] - offset - Math.max(0, ev.at - offset),
      );
      if (remain <= 0.015) continue;
      const osc = ctx.createOscillator();
      const amp = ctx.createGain();
      osc.type = ev.type;
      const progressed = Math.max(0, offset - ev.at);
      osc.frequency.setValueAtTime(ev.hz + (ev.endHz - ev.hz) * Math.min(1, progressed / ev.dur), start);
      if (progressed < ev.dur)
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, ev.endHz), start + Math.max(0.015, remain));
      const peak = ev.gain;
      amp.gain.setValueAtTime(0.0001, start);
      amp.gain.linearRampToValueAtTime(peak, start + Math.min(0.035, remain / 3));
      amp.gain.setValueAtTime(peak * 0.72, start + remain * 0.35);
      amp.gain.exponentialRampToValueAtTime(0.0001, start + remain);
      osc.connect(amp);
      amp.connect(mix);
      osc.start(start);
      osc.stop(start + remain + 0.02);
      nodes.push(osc, amp);
    }
    return nodes;
  }

  function unlock() {
    if (typeof window === "undefined" || !window.AudioContext) return Promise.resolve(false);
    try {
      context ||= new window.AudioContext();
      return context
        .resume()
        .then(() => true)
        .catch(() => false);
    } catch (_) {
      return Promise.resolve(false);
    }
  }

  function stopEffects() {
    liveGeneration++;
    for (const node of active) {
      try {
        node.stop?.();
        node.disconnect?.();
      } catch (_) {}
    }
    active = [];
  }

  function stop() {
    stopEffects();
    for (const node of cueNodes) {
      try {
        node.stop?.();
        node.disconnect?.();
      } catch (_) {}
    }
    cueNodes = [];
    for (const node of bed) {
      try {
        node.stop?.();
        node.disconnect?.();
      } catch (_) {}
    }
    bed = [];
    bedGain = null;
    bedScene = -1;
    if (chargeGain && context) {
      const now = context.currentTime;
      try {
        chargeGain.gain.cancelScheduledValues(now);
        chargeGain.gain.setTargetAtTime(0, now, 0.035);
      } catch (_) {}
      const old = chargeOsc;
      chargeOsc = null;
      chargeGain = null;
      if (old) {
        try {
          old.stop(now + 0.2);
        } catch (_) {}
      }
    }
  }

  async function play(index, seconds = 0) {
    stopEffects();
    const generation = liveGeneration;
    await unlock();
    if (generation !== liveGeneration || !context || context.state !== "running") return;
    const scene = Math.max(0, Math.min(durations.length - 1, Number(index) | 0));
    const local = Math.max(0, Number(seconds) || 0);
    if (!bedGain) {
      bedGain = context.createGain();
      bedGain.gain.value = 0;
      bedGain.connect(context.destination);
      const base = context.currentTime,
        noiseBuffer = context.createBuffer(1, context.sampleRate * 2, context.sampleRate);
      const samples = noiseBuffer.getChannelData(0);
      for (let i = 0; i < samples.length; i++) samples[i] = Math.random() * 2 - 1;
      const noise = context.createBufferSource(),
        filter = context.createBiquadFilter(),
        wind = context.createGain();
      noise.buffer = noiseBuffer;
      noise.loop = true;
      filter.type = "lowpass";
      filter.frequency.value = 580;
      wind.gain.value = 0.007;
      noise.connect(filter).connect(wind).connect(bedGain);
      noise.start(base);
      const fundamental = context.createOscillator(),
        toneGain = context.createGain();
      fundamental.type = "sine";
      fundamental.frequency.value = 55;
      toneGain.gain.value = 0.023;
      fundamental.connect(toneGain).connect(bedGain);
      fundamental.start(base);
      bed = [noise, filter, wind, fundamental, toneGain];
      bedGain.gain.setTargetAtTime(1, base, 0.45);
    }
    const now = context.currentTime;
    if (bedScene !== scene) {
      // Scene tone shifts glide gently while the noise floor and bass phase continue.
      bedScene = scene;
      const fundamental = bed.find((node) => node instanceof OscillatorNode);
      if (fundamental) fundamental.frequency.setTargetAtTime(scene === 6 ? 49 : 55 + (scene % 4) * 2, now, 0.7);
      bedGain.gain.setTargetAtTime(scene === 6 ? 0.025 : 1, now, scene === 6 ? 0.18 : 0.7);
    }
    active = schedule(context, context.destination, scene, local, false);
  }

  function cue(kind) {
    if (!context || context.state !== "running") return;
    const at = context.currentTime;
    const presets = {
      lock: [{ f: 784, to: 1174.66, t: 0, d: 0.2, g: 0.045, wave: "sine", pan: 0.12 }],
      roll: [
        { f: 174.61, to: 349.23, t: 0, d: 0.3, g: 0.04, wave: "triangle", pan: -0.18 },
        { f: 261.63, to: 523.25, t: 0.045, d: 0.24, g: 0.025, wave: "sine", pan: 0.18 },
      ],
      fire: [{ f: 61.74, to: 493.88, t: 0, d: 0.32, g: 0.07, wave: "sawtooth", pan: 0 }],
      step: [{ f: 440, to: 587.33, t: 0, d: 0.105, g: 0.025, wave: "sine", pan: 0.32 }],
      back: [{ f: 523.25, to: 392, t: 0, d: 0.12, g: 0.025, wave: "sine", pan: -0.32 }],
      inspect: [
        { f: 659.25, to: 784, t: 0, d: 0.21, g: 0.035, wave: "sine", pan: -0.24 },
        { f: 987.77, to: 1174.66, t: 0.025, d: 0.18, g: 0.02, wave: "sine", pan: 0.24 },
      ],
      impact: [
        { f: 73.42, to: 41.2, t: 0, d: 0.27, g: 0.065, wave: "triangle", pan: 0 },
        { f: 880, to: 440, t: 0.008, d: 0.13, g: 0.027, wave: "sine", pan: 0.1 },
      ],
      crown: [
        { f: 523.25, to: 659.25, t: 0, d: 0.32, g: 0.033, wave: "sine", pan: -0.2 },
        { f: 659.25, to: 783.99, t: 0.025, d: 0.31, g: 0.026, wave: "sine", pan: 0 },
        { f: 783.99, to: 1046.5, t: 0.05, d: 0.3, g: 0.021, wave: "sine", pan: 0.2 },
      ],
    };
    const notes = presets[kind];
    if (!notes) return;
    const made = [];
    for (const note of notes) {
      const osc = context.createOscillator(),
        amp = context.createGain();
      const pan = context.createStereoPanner ? context.createStereoPanner() : null;
      const start = at + note.t;
      osc.type = note.wave;
      osc.frequency.setValueAtTime(note.f, start);
      osc.frequency.exponentialRampToValueAtTime(note.to, start + note.d * 0.48);
      amp.gain.setValueAtTime(0.0001, start);
      amp.gain.linearRampToValueAtTime(note.g, start + 0.012);
      amp.gain.exponentialRampToValueAtTime(0.0001, start + note.d);
      if (pan) {
        pan.pan.value = note.pan;
        osc.connect(amp).connect(pan).connect(context.destination);
        made.push(pan);
      } else osc.connect(amp).connect(context.destination);
      osc.start(start);
      osc.stop(start + note.d + 0.02);
      made.push(osc, amp);
    }
    cueNodes.push(...made);
    window.setTimeout(() => {
      cueNodes = cueNodes.filter((node) => !made.includes(node));
      made.forEach((node) => {
        try {
          node.disconnect();
        } catch (_) {}
      });
    }, 650);
  }

  function charge(amount) {
    if (!context || context.state !== "running") return;
    const value = Math.max(0, Math.min(1, Number(amount) || 0));
    if (!chargeOsc && value > 0.005) {
      chargeOsc = context.createOscillator();
      chargeGain = context.createGain();
      chargeOsc.type = "sine";
      chargeOsc.frequency.value = 42;
      chargeGain.gain.value = 0.0001;
      chargeOsc.connect(chargeGain);
      chargeGain.connect(context.destination);
      chargeOsc.start();
    }
    if (chargeGain)
      chargeGain.gain.setTargetAtTime(value > 0.005 ? 0.075 * value * value : 0.0001, context.currentTime, 0.08);
  }

  return { unlock, play, stop, charge, cue, schedule };
})();
