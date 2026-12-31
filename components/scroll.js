// Ties the Live page to the scroll position before a run starts. Nothing here runs on a timer and nothing
// touches the wheel: the page scrolls as usual, and each frame is worked out from where it has got to.
//   first screen   the dark sheet behind it fades to the light page; road slow, words normal, glass cards faster
//   next section   held for one screen while the fixed junction, the adaptive one and the results arrive in turn
// Without this script, or with reduced motion, the first screen is simply dark and every section is shown whole.
(() => {
  window.signalScroll?.abort();
  const stop = window.signalScroll = new AbortController();
  const root = document.documentElement, main = document.querySelector('[data-testid="stMain"]'), sheet = document.querySelector('.sheet');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  if (!main || !sheet) return;
  const SLOW = 0.4, MOVE = 40, ASIDE = 24;
  const clamp = v => Math.min(1, Math.max(0, v)), ramp = (v, a, b) => clamp((v - a) / (b - a));

  // The page's text colours in order of preference. Half way between dark and light neither of the first two
  // reaches 4.5 to 1, so pure white and pure black cover that short stretch.
  const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  let PAPER, INK, TONES;
  // The page's colours can arrive after this script. Until they do, the text keeps the colour the style sheet gives it
  function colours() {
    const css = getComputedStyle(root), [paper, ink] = ['--color-background-body', '--color-text-primary'].map(name => css.getPropertyValue(name).trim());
    if (paper && ink) { PAPER = rgb(paper); INK = rgb(ink); TONES = [['paper', PAPER], ['ink', INK], ['white', [255, 255, 255]], ['black', [0, 0, 0]]]; }
    return TONES;
  }
  const light = c => c.map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const contrast = (a, b) => { const [x, y] = [light(a), light(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const tone = dark => { const page = PAPER.map((v, i) => v + (INK[i] - v) * dark); return (TONES.find(([, c]) => contrast(c, page) >= 4.55) || TONES[contrast(TONES[2][1], page) > contrast(TONES[3][1], page) ? 2 : 3])[0]; };

  const road = sheet.querySelector('.road');
  let fan, track, parts = [], lifts = [0, 0, 0], stacked = false, pinned = false, begin = 1, length = 1, fast = 0.3;
  const put = (el, x, y, opacity) => { if (el) { el.style.transform = `translate(${x}px, ${y}px)`; el.style.opacity = opacity; } };
  const clear = el => { if (el) el.style.transform = el.style.opacity = ''; };

  // Sizes change only when the window or the section does, so they are read here and never while scrolling
  function measure() {
    fan = document.querySelector('.st-key-hero_fan'); track = document.querySelector('.st-key-story');
    const pin = track?.firstElementChild, grid = pin?.firstElementChild, junctions = track?.querySelector('.st-key-junction iframe');
    parts = [...(junctions?.contentDocument?.querySelectorAll('.panel') || []), track?.querySelector('[data-testid="stColumn"]:nth-child(2)')];
    parts.forEach(clear);
    if (grid) sizes.observe(grid);
    const bar = document.querySelector('[data-testid="stHeader"]').offsetHeight, room = main.clientHeight - bar - 8;
    pinned = parts.length === 3 && parts.every(Boolean);
    if (!pinned) junctions?.addEventListener('load', measure, {once: true, signal: stop.signal});     // the junctions are still loading
    if (pinned) {
      const inside = junctions.getBoundingClientRect().top, top = grid.getBoundingClientRect().top;
      const box = parts.map((el, i) => { const r = el.getBoundingClientRect(); return {top: r.top + (i < 2 ? inside : 0) - top, height: r.height}; });
      stacked = grid.offsetHeight > room;      // too tall to show whole, as on a phone: the three take turns in one place
      lifts = box.map(b => stacked ? box[0].top - b.top : 0);
      const tall = stacked ? Math.max(...box.map(b => b.height)) : grid.offsetHeight;
      pinned = tall <= room;
      root.style.setProperty('--pin-height', stacked ? tall + 'px' : 'auto');
      root.style.setProperty('--pin-top', Math.round(bar + 4 + (room - tall) / 2) + 'px');
    }
    root.dataset.scroll = pinned ? stacked ? 'turns' : 'whole' : 'free';
    const from = track ? track.getBoundingClientRect().top + main.scrollTop : main.clientHeight;
    begin = Math.max(1, from - (pinned ? parseFloat(root.style.getPropertyValue('--pin-top')) : bar));
    length = main.clientHeight; fast = matchMedia('(min-width: 1200px)').matches ? 0.3 : 0.15;
    wake();
  }

  function draw() {
    const y = main.scrollTop, dark = 1 - clamp(y / begin), held = clamp((y - begin) / length);
    sheet.style.opacity = dark;
    const near = Math.min(y, begin * 1.5);
    road.style.transform = `translateY(${-near * SLOW}px)`;
    if (fan) fan.style.transform = `translateY(${-near * fast}px)`;
    if (TONES || colours()) { const next = tone(dark); if (root.dataset.tone !== next) root.dataset.tone = next; }
    if (!pinned) return;
    if (stacked) {
      const out1 = ramp(held, 0.12, 0.22), in2 = ramp(held, 0.22, 0.36), out2 = ramp(held, 0.52, 0.62), in3 = ramp(held, 0.62, 0.76);
      put(parts[0], 0, 0, 1 - out1);
      put(parts[1], 0, lifts[1] + (1 - in2) * MOVE, Math.min(in2, 1 - out2));
      put(parts[2], 0, lifts[2] + (1 - in3) * MOVE, in3);
    } else {
      const second = ramp(held, 0.1, 0.35), third = ramp(held, 0.5, 0.75);
      put(parts[1], (second - 1) * ASIDE, 0, second);       // sideways: its frame would cut it off below
      put(parts[2], 0, (1 - third) * MOVE, third);
    }
  }

  // One loop: a scroll asks for the next frame, and it stops by itself when the page stops
  let frame = 0, seen = -1;
  const loop = () => { frame = 0; draw(); if (main.scrollTop !== seen || !TONES) { seen = main.scrollTop; wake(); } };
  function wake() { frame ||= requestAnimationFrame(loop); }

  const sizes = new ResizeObserver(() => { if (!stop.signal.aborted) measure(); });
  const gone = new MutationObserver(() => { if (!sheet.isConnected) stop.abort(); else if (!fan || !parts[2]) measure(); });     // a run started or another page opened; or the page is still arriving
  stop.signal.addEventListener('abort', () => {
    cancelAnimationFrame(frame); sizes.disconnect(); gone.disconnect();
    parts.forEach(clear); [fan, road].forEach(clear); sheet.style.opacity = '';
    delete root.dataset.scroll; delete root.dataset.tone; root.style.removeProperty('--pin-height'); root.style.removeProperty('--pin-top');
  });
  calm.addEventListener('change', () => stop.abort(), {signal: stop.signal});
  if (calm.matches) return;
  root.dataset.sheet = 'on';
  main.addEventListener('scroll', wake, {passive: true, signal: stop.signal});
  sizes.observe(main);
  gone.observe(document.body, {childList: true, subtree: true});
  stop.signal.addEventListener('abort', () => delete root.dataset.sheet);
  measure();
})();
