// Shows in the button itself what became of a click: loading, then done or failed. A quick click shows nothing extra.
// Streamlit marks the app element while the page's Python runs; that mark is the only thing watched, so no result is guessed.
(() => {
  window.signalButtons?.abort();
  const stop = window.signalButtons = new AbortController(), on = (type, fn, more) => document.addEventListener(type, fn, {signal: stop.signal, capture: true, ...more});
  const BUTTON = ':is([data-testid="stButton"], [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"]) button';
  const SLOW = 200, SETTLED = 150, SHOW = 400, DONE = 1500;      // ms: when loading appears, when a run counts as over, shortest loading, how long the tick stays
  const app = () => document.querySelector('[data-testid="stApp"]');
  const busy = () => app()?.dataset.testScriptState === 'running', online = () => app()?.dataset.testConnectionState === 'CONNECTED';
  const alerts = () => [...document.querySelectorAll('[data-testid="stAlertContentError"]')].map(e => e.textContent);

  const said = document.querySelector('#button-status') || document.body.appendChild(Object.assign(document.createElement('div'), {id: 'button-status'}));
  said.setAttribute('role', 'status');
  const label = b => (b.querySelector('p') || b).textContent.trim();
  function show(b, state) {
    if (state) b.dataset.state = state; else delete b.dataset.state;
    for (const name of ['aria-busy', 'aria-disabled']) if (state === 'loading') b.setAttribute(name, 'true'); else b.removeAttribute(name);
    if (state) said.textContent = `${label(b)}: ${{loading: 'loading', done: 'done', failed: 'failed'}[state]}`;
  }

  const wait = ms => new Promise(r => setTimeout(r, ms));
  async function follow(b) {
    const before = alerts(), turn = b.turn = {}, mine = () => b.isConnected && b.turn === turn && !stop.signal.aborted;
    show(b, '');
    await wait(SLOW);
    if (!mine() || (!busy() && online())) return;
    const began = performance.now(); show(b, 'loading');
    for (let quiet = 0; quiet < SETTLED && online(); quiet = busy() ? 0 : quiet + 50) { await wait(50); if (!mine()) return; }
    await wait(Math.max(0, SHOW - (performance.now() - began)));
    if (!mine()) return;
    const failed = !online() || document.querySelector('[data-testid="stException"]') || alerts().some(text => !before.includes(text));
    if (failed) return show(b, 'failed');                        // stays until the next click, so it cannot be missed
    if (b.getAttribute('kind') === 'secondaryFormSubmit') return show(b, '');   // a quiz answer: a tick would read as "correct"
    show(b, 'done'); await wait(DONE); if (mine()) show(b, '');
  }

  // One run at a time: a second click on a loading button would start the work again
  on('click', e => {
    const b = e.target.closest?.(BUTTON); if (!b || b.disabled) return;
    if (b.dataset.state === 'loading') { e.preventDefault(); e.stopImmediatePropagation(); } else follow(b);
  });
  // Pictures and boards with nothing to operate would be Tab stops without a ring, so Tab passes over them
  on('keydown', e => {
    if (e.key !== 'Tab') return;
    for (const f of document.querySelectorAll('.stApp iframe')) {
      const inside = f.contentDocument?.body; if (!inside) continue;
      const use = inside.querySelector('a[href], button, input, select, summary, [tabindex="0"]') || [...inside.querySelectorAll('*')].some(x => x.scrollWidth > x.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(x).overflowX));
      if (use) f.removeAttribute('tabindex'); else f.tabIndex = -1;
    }
  });
  // Starting, resetting or choosing a scenario changes the height of the first screen, far above the settings. The settings
  // row stays where it was on the screen, so the person using it is not moved. Scrolling by hand always wins.
  const ROWS = '.st-key-grid_3_3_3_3_settings, .st-key-grid_3_3_3_3_actions', HOLD = 3000;
  let held = 0, inRow = false;
  function hold(e) {
    const menu = e.target.closest?.('[data-baseweb="popover"]');       // a list opened from the row is drawn elsewhere in the page
    if (!menu) inRow = Boolean(e.target.closest?.(ROWS));
    cancelAnimationFrame(held);
    const main = document.querySelector('[data-testid="stMain"]'), row = () => document.querySelector(ROWS)?.getBoundingClientRect().top;
    const top = row(), until = performance.now() + HOLD;
    if (!inRow || top === undefined) return;
    (function keep() {
      const moved = row() - top;
      if (Math.abs(moved) > 1) main.scrollTop += moved;
      if (performance.now() < until && !stop.signal.aborted) held = requestAnimationFrame(keep);
    })();
  }
  const release = () => cancelAnimationFrame(held);
  on('click', hold);
  on('keydown', e => { if (['Enter', ' '].includes(e.key)) hold(e); else release(); });
  for (const type of ['wheel', 'touchmove', 'pointerdown']) on(type, release, {passive: true});
  on('touchstart', () => {}, {passive: true});                   // iPhones show the pressed look only when a page listens for touch
})();
