"""Shared look: CSS, chart styling and small HTML pieces."""
import re
from html import escape
from itertools import count
from urllib.parse import quote, urlparse

import streamlit as st

from components import GRID, GRID_OVERLAY, TOKENS, panel, script

# Charts take colours, not CSS variables, so read the same values out of the shared style files
_css = dict(re.findall(r"--([a-z-]+): (#[0-9A-F]{6})", TOKENS + GRID))
INK, QUIET, LINE, PAPER = (_css[k] for k in ("color-text-primary", "color-text-secondary", "color-border", "color-background-body"))
SIGNAL_GREEN = _css["signal-green"]
# Charts use the neutrals, darkest for Adaptive. The accent is kept for the main button and what is active.
COLOURS = {"Fixed": LINE, "Tuned fixed": QUIET, "Adaptive": INK}
FACE = "'Chivo Mono', ui-monospace, Consolas, monospace"
LABEL_PX = 13        # charts take pixels, not CSS variables: the same size as --type-label

FACES = "".join(f"""@font-face {{ font-family: 'Chivo Mono'; font-weight: {w}; font-display: fallback;
  src: url(component/components.panels/fonts/chivo-mono-latin-{w}-normal.woff2) format("woff2"); }}
""" for w in (400, 500, 800))

STAMP = """/* Hallmark · theme: Wayfind (platform) · genre: modern-minimal · shape: app screen · redesign: full · v2.0.0
 * signature: the departure board that sets fixed timing against adaptive
 * Hallmark · waive 64 · Chivo Mono sets every glyph · the mono is the sign's own typeface, as on a departure board */
"""

# Column spans in use, out of 12. Phones have 4 columns: "half" items take 2, the rest take all 4.
SPANS = [(4, 4, 4), (8, 4), (4, 8), (6, 6), (7, 5), (3, 9), (5, 4), (2, 3), (3, 6, 3), (3, 3, 3), (3, 2, 3), (3, 3, 3, 3)]
HALVES = {(2, 3), (3, 3, 3), (3, 2, 3), (3, 3, 3, 3)}


# The road behind the first screen, seen from above: one long road and a turning. Used as a mask, so CSS gives it its colour.
ROAD = "data:image/svg+xml," + quote("""<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="2400" fill="none" stroke="#000" stroke-width="2">
<path d="M400 0V2400M600 0V1070Q600 1100 630 1100H1500M1500 1300H630Q600 1300 600 1330V2400"/>
<path stroke-dasharray="28 24" d="M500 0V1060M500 1340V2400M640 1200H1500"/><path stroke-width="6" d="M400 1080H500M500 1320H600M620 1100V1200"/></svg>""".replace("\n", ""))


def _span_css():
    rules = []
    for spans in SPANS:
        row = f'[class*="st-key-grid_{"_".join(map(str, spans))}_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"]'
        if spans == (5, 4):    # sits inside the 9 columns of a section, so its own tracks are those 9
            rules.append(f"@media (min-width: 1200px) {{ {row} {{ grid-template-columns: repeat(9, minmax(0, 1fr)); }} }}")
        for i, n in enumerate(spans, 1):
            rules.append(f"{row} > :nth-child({i}) {{ grid-column: span {n}; }}")
        phone = "span 2" if spans in HALVES else "1 / -1"
        rules.append(f"@media (max-width: 1199px) {{ {row} > :nth-child(n) {{ grid-column: {phone}; }} }}")
    # On tablets half the page is too wide for the main button
    rules.append('@media (min-width: 641px) and (max-width: 1199px) { [class*="st-key-grid_2_3_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > :nth-child(n) { grid-column: span 1; } }')
    # On phones the last two of four (long menus, the scenario button) need the full width to show their words
    rules.append('@media (max-width: 640px) { [class*="st-key-grid_3_3_3_3_"]:not([class*="_inset_"]) > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > :nth-child(n+3) { grid-column: 1 / -1; } }')
    return "\n".join(rules)


CSS = "<style>" + STAMP + FACES + TOKENS + GRID + """
:root { --face: 'Chivo Mono', ui-monospace, Consolas, monospace; }
html, body, .stApp, .stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp label, .stApp input,
.stApp button, .stApp td, .stApp th { font-family: var(--face); }
.stApp { background: var(--color-background-body); color: var(--color-text-primary); font-variant-numeric: tabular-nums; font-variant-ligatures: none; }
/* Every size on the page is one of the four in grid.css: text inherits body unless a rule below says otherwise */
.stApp { font-size: var(--type-body); line-height: var(--leading-body); }
.stApp.stApp :not(svg, svg *, h1, h2, h1 *, h2 *) { font-size: inherit; }
.stApp :is(p, li, label, code, .katex) { line-height: var(--leading-body); }
.stApp :is(code, pre, .katex, .katex *) { font-family: var(--face) !important; }
.stApp h1, .stApp h2, .stApp h3 { font-weight: 800; text-wrap: balance; }
.stApp :is(h1, h2) { font-size: var(--type-title); line-height: var(--leading-tight); letter-spacing: var(--tracking-title); }
.stApp h1 { padding: 0 0 var(--space-8); }
.stApp h2 { padding: 0; }
.stApp h3 { line-height: var(--leading-body); padding: 0 0 var(--space-8); }
.stApp.stApp.stApp [data-testid="stCaptionContainer"] { font-size: var(--type-label); }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { max-width: var(--text-measure); color: var(--color-text-secondary); opacity: 1; }
.stApp [data-testid="stMarkdownContainer"] :is(p, li) { max-width: var(--text-measure); }
.stApp .stMainBlockContainer { max-width: none; padding: var(--space-96) var(--grid-edge) var(--space-48); }

/* The grid. ui.grid() names the column spans; gaps come only from the scale. */
[class*="st-key-grid_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] { display: grid; grid-template-columns: repeat(var(--grid-columns), minmax(0, 1fr)); gap: var(--grid-gap); }
[class*="st-key-grid_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > * { width: auto; min-width: 0; max-width: none; }
.stApp [data-testid="stHorizontalBlock"] { gap: var(--grid-gap); }
/* Columns inside a bordered panel: reach back out to the page's own column lines, then pad the outer two */
@media (min-width: 1200px) {
  [class*="st-key-grid_"][class*="_inset_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] { width: calc(100% + 52px); max-width: none; flex: none; margin-inline: -26px; }
  [class*="st-key-grid_"][class*="_inset_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > :first-child { padding-left: 26px; }
  [class*="st-key-grid_"][class*="_inset_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > :last-child { padding-right: 26px; }
  .stApp [data-testid="stTopNav"] { display: flex; justify-content: space-between; gap: var(--space-8); }
}
/* Bullets hang in the gap, so list text keeps the same left edge as everything else */
.stApp [data-testid="stMarkdownContainer"] :is(ul, ol) { padding-left: 0; }
.stApp [data-testid="stMarkdownContainer"] li { margin: var(--space-4) 0; padding-left: 0; }
@media (max-width: 1199px) { .stApp [data-testid="stMarkdownContainer"] ol { padding-left: var(--space-24); } }      /* the narrow margin has no room for hanging numbers */
.stApp [data-testid="stVerticalBlock"] { gap: var(--space-16); }
#grid-overlay { position: fixed; inset: 0 auto 0 0; z-index: 999999; box-sizing: border-box; padding: 0 var(--grid-edge); display: grid; grid-template-columns: repeat(var(--grid-columns), minmax(0, 1fr)); gap: var(--grid-gap); pointer-events: none; }
#grid-overlay[hidden] { display: none; }
#grid-overlay i { background: rgb(32 84 224 / .16); }

/* The sign over the road: page names on an ink board */
.stApp [data-testid="stHeader"] { background: var(--color-text-primary); }
.stApp [data-testid="stHeader"] button, .stApp [data-testid="stHeader"] button * { color: var(--color-background-body); }
.stApp [data-testid="stTopNav"] { padding: 0 calc(var(--grid-edge) - var(--space-8)); }      /* the names keep the page edge, their highlight reaches past it */
.stApp [data-testid="stTopNavLink"] { border-radius: 0; min-height: 36px; align-items: center; padding: 0 var(--space-8); }
@media (max-width: 768px) { .stApp [data-testid="stToolbar"] { padding-left: var(--grid-margin); } .stApp [data-testid="stToolbar"] :has(> [data-testid="stExpandSidebarButton"]) { margin: 0; padding: 0; } .stApp [data-testid="stExpandSidebarButton"] { margin: 0; padding: 0; } }
.stApp [data-testid="stTopNavLink"] * { color: var(--color-background-body); }
.stApp :is([data-testid="stTopNavLink"], [data-testid="stSidebarNavLink"]) p { display: block; line-height: inherit; }
.stApp [data-testid="stSidebarNavLink"] * { color: var(--color-text-primary); }
.stApp :is([data-testid="stTopNavLink"], [data-testid="stSidebarNavLink"])[aria-current="page"] { background: var(--color-accent); }
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] * { color: var(--color-on-accent); }
.stApp [data-testid="stSidebarResizeHandle"] { background-image: none; }
.stApp [data-testid="stTopNavLink"][aria-current="page"] * { font-weight: 800; }

/* Controls: square, one line colour, no fades. Only the main button and a chosen option take the accent */
.stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stDownloadButton"] button) { border-width: 2px; }
.stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stDownloadButton"] button) p { font-weight: 800; }
.stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stDownloadButton"] button) { background: transparent; border-color: var(--color-border-control); color: var(--color-text-primary); }
.stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stDownloadButton"] button):active:not(:disabled) { background: transparent; border-color: var(--color-border-control); color: var(--color-text-primary); }
.stApp :is(button[kind="primary"], button[kind="primaryFormSubmit"]) { color: var(--color-on-accent); }
.stApp :is(button[kind="primary"], button[kind="primaryFormSubmit"]):active:not(:disabled) { background: var(--color-accent); border-color: var(--color-accent); }
.stApp :is([data-testid="stAlertContainer"], .stMarkdownBadge) { background: transparent !important; color: var(--color-text-primary) !important; }
.stApp [data-testid="stAlertContainer"] { border: 2px solid var(--color-border); }
.stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stDownloadButton"] button):disabled { border-color: var(--color-border); color: var(--color-text-secondary); }
.stApp [data-testid="stButtonGroup"] button { min-height: 40px; border-color: var(--color-border-control); }
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] { border-color: var(--color-accent) !important; background: var(--color-accent) !important; color: var(--color-on-accent) !important; }
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] p { font-weight: 800; }
.stApp :is([data-testid="stSelectbox"], [data-testid="stMultiSelect"]) [role="group"], .stApp [data-testid="stNumberInputContainer"] { border: 2px solid var(--color-border-control); border-radius: 0; background: var(--color-background-card); }

.stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stDownloadButton"] button) { padding: var(--space-4) var(--space-16); }
@media (max-width: 640px) { .stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stDownloadButton"] button) { padding-inline: var(--space-8); } }
.stApp button[kind="tertiary"] p { text-decoration: underline; text-underline-offset: 4px; }

/* Before a run, the headline owns the first screen; once traffic moves it steps back */
.stApp .st-key-hero_ready { min-height: min(calc(100svh - 100px), 1000px); justify-content: center; gap: var(--space-24); }
.stApp .st-key-hero_ready h1 { font-size: var(--type-headline); line-height: var(--leading-tight); letter-spacing: var(--tracking-headline); padding: 0; }
.stApp.stApp.stApp .st-key-hero_ready button[kind="tertiary"] { font-size: var(--type-label); }
.stApp .st-key-hero_ready button[kind="primary"] { min-height: 56px; padding: 0 var(--space-24); }

/* The glass cards: right of the headline when there is room, under the buttons when there is not. They never take a click. */
.stApp .st-key-hero_ready { position: relative; }
.stApp .st-key-hero_ready iframe { display: block; width: 100%; height: 300px !important; pointer-events: none; }
@media (min-width: 1200px) {
  .stApp .st-key-hero_ready h1 { max-width: 6.7em; }
  .stApp .st-key-hero_ready .st-key-hero_fan { position: absolute; inset: 0 calc(-1 * var(--grid-margin)) 0 auto; width: calc(100% + var(--grid-margin) - 6.7 * var(--type-headline)); height: 100%; }
  .stApp .st-key-hero_ready .st-key-hero_fan iframe { position: absolute; inset: 0; height: 100% !important; }
}
/* The opening: letters, then the sentence, then the buttons, over in 1.2 s. The text is always on the page and
   visible by default; only this animation hides it for a moment, so nothing can leave it hidden. */
.stApp .headline { margin: 0 0 calc(-1 * var(--space-16)); }
.stApp .headline .word { display: inline-block; white-space: nowrap; }
.stApp .headline .letter { display: inline-block; }
@media (prefers-reduced-motion: no-preference) {
  @keyframes rise { from { opacity: 0; transform: translateY(0.2em); filter: blur(6px); } }
  .stApp .headline.reveal .letter { animation: rise 280ms var(--motion-curve) calc(var(--i) * 30ms) backwards; }
  .stApp .st-key-hero_ready:has(.headline.reveal) .st-key-hero_line { animation: rise 260ms var(--motion-curve) 840ms backwards; }
  .stApp .st-key-hero_ready:has(.headline.reveal) .st-key-hero_actions { animation: rise 260ms var(--motion-curve) 940ms backwards; }
}
/* The dark first screen. Its sheet covers only the first screen until scroll.js takes over; then it stays behind the
   page and its opacity follows the scroll. --page-text is whichever text colour reads on the page at that moment. */
.stApp [data-testid="stMain"] { isolation: isolate; }
.stApp [data-testid="stMain"]:has(.sheet) { overflow-x: hidden; }
.stApp .st-key-hero_ready { --page-text: var(--color-background-body); }
:root[data-tone="ink"] .st-key-hero_ready { --page-text: var(--color-text-primary); }
:root[data-tone="white"] .st-key-hero_ready { --page-text: #FFFFFF; }
:root[data-tone="black"] .st-key-hero_ready { --page-text: #000000; }
.stApp .st-key-hero_ready :is(h1, p, button[kind="tertiary"]):not(button[kind="primary"] *) { color: var(--page-text); }
.stApp .st-key-hero_ready button[kind="tertiary"] :is(p, span) { color: inherit; }
.stApp.stApp .st-key-hero_ready button:focus-visible { outline-color: var(--page-text) !important; }
.stApp .st-key-hero_ready > :has(.sheet) { position: absolute; inset: 0; z-index: -1; pointer-events: none; }
.stApp .sheet { position: absolute; inset: 0; background: var(--color-text-primary); box-shadow: 0 0 0 100vmax var(--color-text-primary); clip-path: inset(-120px -100vmax 0); }
:root[data-sheet="on"] .stApp .sheet { position: fixed; box-shadow: none; clip-path: none; overflow: hidden; }
.stApp .road { position: absolute; left: 50%; top: 72%; margin: -1200px 0 0 -500px; }
.stApp .road i { display: block; width: 1500px; height: 2400px; background: var(--color-border); mask: url("ROAD_IMAGE"); opacity: 0.4; transform-origin: 500px 1200px; transform: rotate(90deg) scale(0.6); }
@media (min-width: 1200px) {
  .stApp .road { left: calc(50% + min(28vw, 411px)); top: 58%; }
  .stApp .road i { transform: none; }
}
/* The next section waits for one screen of scrolling */
:root:is([data-scroll="whole"], [data-scroll="turns"]) .st-key-story::after { content: ""; flex: none; height: calc(100svh - var(--space-16)); }
:root:is([data-scroll="whole"], [data-scroll="turns"]) .st-key-story > :first-child { position: sticky; top: var(--pin-top); height: var(--pin-height); flex: none; }
:root[data-scroll="turns"] .st-key-story > :first-child { overflow: clip; overflow-clip-margin: 4px; }
.stApp .st-key-hero_live { gap: var(--space-8); padding-bottom: var(--space-8); }


/* Sliders: a plain rule and an ink handle, which takes the accent while it is held */
.stApp [data-testid="stSlider"] [role="group"] > div > div:first-child { background: var(--color-border); }
.stApp [data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) { background: var(--color-text-primary); }
.stApp [data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]):is(:active, :focus-within) { background: var(--color-accent); }
.stApp [data-testid="stSliderThumbValue"] * { color: var(--color-text-primary); }
.stApp [data-testid="stPlotlyChart"] :is(.xtitle, .ytitle) { opacity: 1 !important; fill: var(--color-text-secondary) !important; }

/* Keyboard focus: one ring for every control, shown at once */
.stApp button:focus-visible, .stApp a:focus-visible, .stApp div[tabindex="0"]:focus-visible, .stApp summary:focus-visible, .stApp [data-testid="stSlider"] div:has(> div > input:focus-visible),
.stApp :is([data-testid="stSelectbox"], [data-testid="stMultiSelect"]) [role="group"]:has(input:focus-visible), .stApp [data-testid="stNumberInputContainer"]:has(input:focus-visible) {
  outline: 3px solid var(--color-accent) !important; outline-offset: 2px !important; }
.stApp [data-testid="stRadio"] label:has(input:focus-visible) { outline: 3px solid var(--color-accent); outline-offset: 2px; }
.stApp :is([data-testid="stMain"], iframe):focus-visible { outline: 3px solid var(--color-accent) !important; outline-offset: -3px !important; }
.stApp [data-testid="stHeader"] :is(a, button):focus-visible { outline-color: var(--color-background-body) !important; }
.stApp [data-testid="stButtonGroup"] button:focus-visible { position: relative; z-index: 1; }

/* Touching a control. Every change uses the timing and curve in grid.css. Hover is a small change of colour, and only an arrow
   moves, the way it points. Pressing shrinks the control at once and lets it back softly. Cards change their edge, nothing more. */
.stApp :is(button, a, summary) { transition: background-color var(--motion-time) var(--motion-curve), border-color var(--motion-time) var(--motion-curve), color var(--motion-time) var(--motion-curve), scale var(--motion-time) var(--motion-curve); touch-action: manipulation; -webkit-tap-highlight-color: transparent; }
.stApp .st-key-hero_ready button[kind="tertiary"] { transition-property: scale; }      /* its colour follows the scroll and must not lag */
.stApp [data-testid="stIconMaterial"] { transition: translate var(--motion-time) var(--motion-curve); }
[class*="st-key-panel_"] { transition: border-color var(--motion-time) var(--motion-curve); }
.stApp [data-testid="stMarkdownContainer"] a { display: inline-block; }
@media (hover: hover) {
  .stApp :is(button[kind="primary"], button[kind="primaryFormSubmit"]):hover:not(:disabled) { background: color-mix(in srgb, var(--color-accent) 82%, var(--color-text-primary)); border-color: color-mix(in srgb, var(--color-accent) 82%, var(--color-text-primary)); }
  .stApp :is(button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stDownloadButton"] button, [data-testid="stButtonGroup"] button):hover:not(:disabled) { background: color-mix(in srgb, var(--color-text-primary) 10%, transparent); border-color: var(--color-text-secondary); color: var(--color-text-primary); }
  .stApp button[kind="tertiary"]:hover:not(:disabled) p { text-decoration-thickness: 2px; text-decoration-color: var(--color-accent); }
  .stApp :is([data-testid="stMarkdownContainer"] a, [data-testid="stPageLink-NavLink"], summary):hover, .stApp [data-testid="stPageLink-NavLink"]:hover * { color: var(--color-accent); }
  .stApp [data-testid="stPageLink-NavLink"]:hover { background: transparent; }
  .stApp :is([data-testid="stTopNavLink"]:not([aria-current="page"]), [data-testid="stHeader"] button):hover { background: var(--color-text-secondary); }
  .stApp [data-testid="stSidebarNavLink"]:not([aria-current="page"]):hover { background: color-mix(in srgb, var(--color-text-primary) 10%, transparent); }
  [class*="st-key-panel_"]:hover { border-color: var(--color-text-secondary); }
}
@media (hover: none) { .stApp :is(button[kind="primary"], button[kind="primaryFormSubmit"]):is(:hover, :focus):not(:disabled) { background: var(--color-accent); border-color: var(--color-accent); } }
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .stApp :is(.st-key-go_start, .st-key-go_start_settings, .st-key-use_sample) button:hover:not([data-state]) [data-testid="stIconMaterial"], .stApp [data-testid="stExpandSidebarButton"]:hover [data-testid="stIconMaterial"], .stApp details:not([open]) > summary:hover [data-testid="stIconMaterial"] { translate: var(--motion-nudge) 0; }
  .stApp [class*="st-key-back_"] button:hover:not([data-state]) [data-testid="stIconMaterial"], .stApp [data-testid="stSidebarCollapseButton"] button:hover [data-testid="stIconMaterial"] { translate: calc(-1 * var(--motion-nudge)) 0; }
  .stApp [data-testid="stDownloadButton"] button:hover:not([data-state]) [data-testid="stIconMaterial"] { translate: 0 var(--motion-nudge); }
  .stApp [data-testid="stFileUploaderDropzone"] button:hover [data-testid="stIconMaterial"] { translate: 0 calc(-1 * var(--motion-nudge)); }
}
@media (prefers-reduced-motion: no-preference) {
  .stApp :is(button, a, summary):active:not(:disabled, [data-state="loading"]) { scale: var(--motion-press); transition-duration: 0s; }
  @keyframes turn { to { rotate: 1turn; } }
}
.stApp a:active { color: var(--color-text-primary); }

/* What became of a click, set by buttons.js: a ring while it works, then a tick, or an exclamation mark that stays */
.stApp button[data-state] { position: relative; }
.stApp button[data-state="loading"] { cursor: progress; }
.stApp button[data-state] [data-testid="stIconMaterial"] { position: relative; -webkit-text-fill-color: transparent; }
.stApp button[data-state] [data-testid="stIconMaterial"]::after, .stApp button[data-state]:not(:has([data-testid="stIconMaterial"]))::after { content: ""; position: absolute; inset: 0; margin: auto; width: 16px; height: 16px; box-sizing: border-box; background: currentColor; mask: var(--mark) center / contain; }
.stApp button[data-state]:not(:has([data-testid="stIconMaterial"]))::after { inset: 0 auto 0 12px; }
.stApp button[kind="tertiary"][data-state]::after { left: calc(100% + var(--space-8)) !important; }
.stApp :is(button[kind="primaryFormSubmit"], button[kind="secondaryFormSubmit"]) { padding-inline: 36px; }      /* room for the mark beside the words */
.stApp button[data-state="loading"] { --mark: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='%23000' stroke-width='2.5'%3E%3Cpath d='M8 2a6 6 0 1 1-6 6'/%3E%3C/svg%3E"); } .stApp button[data-state="done"] { --mark: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='%23000' stroke-width='2.5'%3E%3Cpath d='M2 8.5l4 4 8-9'/%3E%3C/svg%3E"); } .stApp button[data-state="failed"] { --mark: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='%23000' stroke-width='2.5'%3E%3Cpath d='M8 1.5v8.5M8 12v2.5'/%3E%3C/svg%3E"); }
@media (prefers-reduced-motion: no-preference) { .stApp button[data-state="loading"] :is([data-testid="stIconMaterial"])::after, .stApp button[data-state="loading"]:not(:has([data-testid="stIconMaterial"]))::after { animation: turn calc(6 * var(--motion-time)) linear infinite; } }
#button-status { position: fixed; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
#MainMenu, footer { display: none; }

.stApp .stMarkdownBadge, .stApp .stMarkdownBadge * { font-size: var(--type-label) !important; }
.stApp.stApp.stApp .small-table { font-size: var(--type-label); }
.stApp .small-table { width: 100%; border-collapse: collapse; }
.stApp .small-table :is(th, td) { padding: var(--space-4) 0 var(--space-4) var(--space-8); border: 0; border-bottom: 1px solid var(--color-border); text-align: right; font-weight: 500; }
.stApp .small-table :is(th, td):first-child { padding-left: 0; text-align: left; }
.stApp .small-table td:not(:last-child) { white-space: nowrap; }
.stApp .small-table thead th { border-bottom: 2px solid var(--color-border); font-weight: 800; color: var(--color-text-secondary); vertical-align: bottom; }

/* A sign plate, an ink plate, a row of the board, and a ruled section */
[class*="st-key-panel_"] { background: var(--color-background-card); border: 2px solid var(--color-border); padding: var(--space-24); }
[class*="st-key-ink_"] { background: var(--color-text-primary); padding: var(--space-24); gap: var(--space-24); }
[class*="st-key-ink_"] h2 { padding-bottom: var(--space-8); }
[class*="st-key-ink_"] :is(h2, h3, p, li, label) { color: var(--color-background-body); }
[class*="st-key-ink_"] [data-testid="stCaptionContainer"] p { color: var(--color-border); }
.stApp .st-key-report_top { gap: 0; padding-bottom: var(--space-24); }
.stApp .st-key-ink_result { padding-inline: var(--space-16); }      /* in line with the board below it */
@media (max-width: 440px) { .stApp .st-key-ink_result { padding-inline: var(--space-8); } }
.stApp .st-key-ink_result h2 { padding: 0; }
.stApp .st-key-ink_result [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[class*="st-key-row_"] { border-top: 2px solid var(--color-border); padding: var(--space-16) 0; }

[class*="st-key-row_"] [data-testid="stHeading"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[class*="st-key-sec_"] { border-top: 2px solid var(--color-border); padding: var(--space-24) 0 var(--space-48); }
[class*="st-key-sec_"] h2 { padding-right: var(--space-24); }

""".replace("ROAD_IMAGE", ROAD) + _span_css() + "</style>"


def global_css():
    st.html(CSS)
    st.html(f"<script>{script('buttons.js')}</script>", unsafe_allow_javascript=True)
    if urlparse(st.context.url or "").hostname in ("localhost", "127.0.0.1"):    # development only
        st.html(f"<script>{GRID_OVERLAY}</script>", unsafe_allow_javascript=True)


def sheet():
    """The dark first screen: a sheet behind the words with a road drawn on it, and the script that ties both to the scroll."""
    st.html(f'<div class="sheet" aria-hidden="true"><div class="road"><i></i></div></div><script>' + script('scroll.js') + '</script>', unsafe_allow_javascript=True)


def headline(text, reveal=False):
    """The page's h1, split into letters so they can arrive one by one. Screen readers get the whole text from aria-label."""
    letters, words = count(), []
    for word in text.split(" "):          # a non-breaking space keeps its two words on one line
        words.append('<span class="word">' + "".join(
            "&nbsp;" if c == "\u00a0" else f'<span class="letter" style="--i:{next(letters)}">{escape(c)}</span>' for c in word) + "</span>")
    label = escape(text.replace("\u00a0", " "), quote=True)
    st.html(f'<h1 class="headline{" reveal" if reveal else ""}" aria-label="{label}"><span aria-hidden="true">{" ".join(words)}</span></h1>')


def grid(key, *spans, **options):
    """Columns on the page grid. Spans are out of 12 and must be listed in SPANS."""
    assert spans in SPANS, spans
    return st.container(key=f"grid_{'_'.join(map(str, spans))}_{key}").columns(spans, **options)


def style(fig, height=300, y=None, x=None):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor=PAPER, plot_bgcolor=PAPER,
        font=dict(family=FACE, size=LABEL_PX, color=INK),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None, font_size=LABEL_PX), hovermode="x unified")
    fig.update_xaxes(title=dict(text=x, font_size=LABEL_PX), tickfont_size=LABEL_PX, automargin=True, showgrid=False, linecolor=LINE, linewidth=2)
    fig.update_yaxes(title=dict(text=y, font_size=LABEL_PX), tickfont_size=LABEL_PX, automargin=True, gridcolor=LINE, griddash="dot", zeroline=False, rangemode="tozero")
    return fig


def section(key, title):
    """A ruled section: its name on the left, its content on the right."""
    with st.container(key=f"sec_{key}"):
        name, body = grid(key, 3, 9)
    name.header(title, anchor=False)
    return body


def chart(fig, key):
    st.plotly_chart(fig, key=key, width="stretch", config={"displayModeBar": False})


def scores(names, values, active, reason, top=0.8):
    panel("scores", "scores", reason=reason, top=top,
          items=[{"name": n, "score": float(v), "active": i == active} for i, (n, v) in enumerate(zip(names, values))])


def difference(fixed, adaptive, unit, more_is_better=False):
    d = adaptive - fixed
    if abs(d) < 0.05:
        return "Same"
    better = (d > 0) == more_is_better
    return f"{abs(d):.{0 if unit == '' else 1}f}{unit} {'more' if d > 0 else 'less'}{'' if better else ' (worse)'}"


def measure(name, fixed, adaptive, unit, digits=1, more=False):
    """One figure of the metrics board: SignalSense, with fixed timing beside it."""
    return {"name": name, "value": f"{adaptive:.{digits}f}", "unit": unit.strip(), "baseline": f"{fixed:.{digits}f}{unit}",
            "change": difference(fixed, adaptive, unit, more)}


def small_table(rows, digits=2):
    """A few short columns that always fit their panel, on phones too. The first column names the row."""
    def cell(v):
        return f"{v:.{digits}f}" if isinstance(v, float) else escape(str(v))
    head = "".join(f'<th scope="col">{escape(c)}</th>' for c in rows[0])
    body = "".join("<tr>" + "".join(f'<th scope="row">{cell(v)}</th>' if i == 0 else f"<td>{cell(v)}</td>" for i, v in enumerate(r.values())) + "</tr>"
                   for r in rows)
    st.html(f'<table class="small-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>')


def table(df, key, digits=1, lamps=None, wide=None):
    """Numbers are right-aligned. lamps: optional column name and a value-to-colour map."""
    name, colours = lamps or (None, {})
    columns = [{"key": c, "header": c, "lamp": c == name, "align": "end" if df[c].dtype.kind in "fi" else "start",
                "weight": 4 if c == wide else None} for c in df]
    rows = [{**{c: f"{v:,.{digits}f}" if isinstance(v, float) else str(v) for c, v in r.items()},
             "_lamp": colours.get(r.get(name), LINE)} for r in df.to_dict("records")]
    panel("table", key, columns=columns, rows=rows)
