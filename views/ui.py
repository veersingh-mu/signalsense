"""Shared look: CSS, chart styling and small HTML pieces."""
from html import escape
from urllib.parse import urlparse

import streamlit as st

from components import GRID, GRID_OVERLAY, TOKENS, panel

# One blue series against two greys: the eye goes to Adaptive first
COLOURS = {"Fixed": "#A7B0BC", "Tuned fixed": "#4A5361", "Adaptive": "#2054E0"}
INK, RULE, CARD = "#0A0D13", "#BFC5CE", "#FBFDFF"
LIVE, SOFT = COLOURS["Adaptive"], "#A9BDF3"
FACE = "'Chivo Mono', ui-monospace, Consolas, monospace"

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
:root { --face: 'Chivo Mono', ui-monospace, Consolas, monospace; --amber: #F4B52B; --quiet-on-ink: #A9B1BD; }
html, body, .stApp, .stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp label, .stApp input,
.stApp button, .stApp td, .stApp th { font-family: var(--face); }
.stApp { background: var(--color-background-body); color: var(--color-text-primary); font-variant-numeric: tabular-nums; font-variant-ligatures: none; }
.stApp p, .stApp li { font-size: 15px; line-height: 1.6; }
.stApp h1, .stApp h2, .stApp h3 { font-weight: 800; text-wrap: balance; }
.stApp h1 { font-size: 44px; line-height: 1.05; letter-spacing: -0.04em; padding: 0 0 var(--space-8); }
.stApp h2 { font-size: 28px; line-height: 1.2; letter-spacing: -0.03em; padding: 0; }
.stApp h3 { font-size: 18px; line-height: 1.3; letter-spacing: -0.01em; padding: 0 0 var(--space-8); }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { max-width: var(--text-measure); font-size: 13px; color: var(--color-text-secondary); opacity: 1; }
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
  .stApp [data-testid="stTopNav"] { display: grid; grid-template-columns: repeat(var(--grid-columns), minmax(0, 1fr)); gap: var(--grid-gap); }
  .stApp [data-testid="stTopNav"] > * { grid-column: span 2; }
}
/* Bullets hang in the gap, so list text keeps the same left edge as everything else */
.stApp [data-testid="stMarkdownContainer"] :is(ul, ol) { padding-left: 0; }
.stApp [data-testid="stMarkdownContainer"] li { margin-left: 0; padding-left: 0; }
.stApp [data-testid="stVerticalBlock"] { gap: var(--space-16); }
#grid-overlay { position: fixed; inset: 0 auto 0 0; z-index: 999999; box-sizing: border-box; padding: 0 var(--grid-edge); display: grid; grid-template-columns: repeat(var(--grid-columns), minmax(0, 1fr)); gap: var(--grid-gap); pointer-events: none; }
#grid-overlay[hidden] { display: none; }
#grid-overlay i { background: rgb(32 84 224 / .16); }

/* The sign over the road: page names on an ink board */
.stApp [data-testid="stHeader"] { background: var(--color-text-primary); }
.stApp [data-testid="stHeader"] button, .stApp [data-testid="stHeader"] button * { color: var(--color-background-body); }
.stApp [data-testid="stHeader"] button:hover { background: #333A45; }
.stApp [data-testid="stTopNav"] { padding: 0 var(--grid-edge); gap: var(--space-24); }
.stApp [data-testid="stTopNavLink"] { border-radius: 0; min-height: 36px; align-items: center; padding: 0; }
@media (max-width: 768px) { .stApp [data-testid="stToolbar"] { padding-left: var(--grid-margin); } .stApp [data-testid="stToolbar"] :has(> [data-testid="stExpandSidebarButton"]) { margin: 0; padding: 0; } .stApp [data-testid="stExpandSidebarButton"] { margin: 0; padding: 0; } }
.stApp [data-testid="stTopNavLink"] * { color: var(--color-background-body); }
.stApp [data-testid="stTopNavLink"]:hover { background: #333A45; }
.stApp [data-testid="stTopNavLink"][aria-current="page"] { box-shadow: inset 0 -3px var(--amber); }
.stApp [data-testid="stTopNavLink"][aria-current="page"] * { font-weight: 800; }

/* Controls: square, ink border, no fades */
.stApp :is(button[kind="secondary"], button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stDownloadButton"] button) { border-width: 2px; }
.stApp :is(button[kind="secondary"], button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stDownloadButton"] button) p { font-size: 14px; font-weight: 800; }
.stApp :is(button[kind="secondary"], [data-testid="stDownloadButton"] button) { background: transparent; border-color: var(--color-border-control); color: var(--color-text-primary); }
.stApp :is(button[kind="secondary"], [data-testid="stDownloadButton"] button):hover:not(:disabled) { background: var(--color-text-primary); color: var(--color-background-body); }
.stApp :is(button[kind="secondary"], [data-testid="stDownloadButton"] button):disabled { border-color: var(--color-border); color: var(--color-text-secondary); }
.stApp [data-testid="stButtonGroup"] button { min-height: 40px; border-color: var(--color-border-control); }
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] { border-color: var(--color-text-primary) !important; background: var(--color-text-primary) !important; color: var(--color-background-body) !important; }
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] p { font-weight: 800; }
.stApp :is([data-testid="stSelectbox"], [data-testid="stMultiSelect"]) [role="group"], .stApp [data-testid="stNumberInputContainer"] { border: 2px solid var(--color-border-control); border-radius: 0; background: var(--color-background-card); }

.stApp :is(button[kind="secondary"], button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stDownloadButton"] button) { padding: var(--space-4) var(--space-16); }
.stApp button[kind="tertiary"] p { font-size: 14px; text-decoration: underline; text-underline-offset: 4px; }

/* Before a run, the headline owns the first screen; once traffic moves it steps back */
.stApp .st-key-hero_ready { min-height: min(calc(100svh - 100px), 1000px); justify-content: center; gap: var(--space-24); }
.stApp .st-key-hero_ready h1 { font-size: clamp(46px, 7.6vw, 112px); line-height: 1; letter-spacing: -0.055em; padding: 0; }
.stApp .st-key-hero_ready > [data-testid="stElementContainer"]:nth-child(3) p { font-size: 20px; }
.stApp .st-key-hero_ready button[kind="primary"] { min-height: 56px; padding: 0 var(--space-24); }
.stApp .st-key-hero_ready button[kind="primary"] p { font-size: 18px; }
.stApp .st-key-hero_live { gap: var(--space-8); padding-bottom: var(--space-8); }
.stApp .st-key-hero_live h1 { font-size: 30px; }

/* Keyboard focus: one ring for every control, shown at once */
.stApp button, .stApp a { transition: none; }
.stApp button:focus-visible, .stApp a:focus-visible, .stApp div[tabindex="0"]:focus-visible, .stApp summary:focus-visible, .stApp [data-testid="stSlider"] div:has(> div > input:focus-visible),
.stApp :is([data-testid="stSelectbox"], [data-testid="stMultiSelect"]) [role="group"]:has(input:focus-visible), .stApp [data-testid="stNumberInputContainer"]:has(input:focus-visible) {
  outline: 3px solid var(--color-accent) !important; outline-offset: 2px !important; }
.stApp [data-testid="stHeader"] :is(a, button):focus-visible { outline-color: var(--color-background-body) !important; }
.stApp [data-testid="stButtonGroup"] button:focus-visible { position: relative; z-index: 1; }
#MainMenu, footer { display: none; }

.stApp .small-table { width: 100%; border-collapse: collapse; }
.stApp .small-table :is(th, td) { padding: var(--space-4) 0 var(--space-4) var(--space-8); border: 0; border-bottom: 1px solid var(--color-border); text-align: right; font-size: 13px; font-weight: 500; }
.stApp .small-table :is(th, td):first-child { padding-left: 0; text-align: left; }
.stApp .small-table thead th { border-bottom: 2px solid var(--color-text-primary); font-weight: 800; color: var(--color-text-secondary); vertical-align: bottom; }

/* A sign plate, an ink plate, a row of the board, and a ruled section */
[class*="st-key-panel_"] { background: var(--color-background-card); border: 2px solid var(--color-text-primary); padding: var(--space-24); }
[class*="st-key-ink_"] { background: var(--color-text-primary); padding: var(--space-24); gap: var(--space-24); }
[class*="st-key-ink_"] :is(h2, h3, p, li, label) { color: var(--color-background-body); }
[class*="st-key-ink_"] [data-testid="stCaptionContainer"] p { color: var(--quiet-on-ink); }
[class*="st-key-row_"] { border-top: 2px solid var(--color-text-primary); padding: var(--space-16) 0; }
[class*="st-key-row_"] h2 { font-size: 26px; }
[class*="st-key-row_"] [data-testid="stHeading"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[class*="st-key-sec_"] { border-top: 2px solid var(--color-text-primary); padding: var(--space-24) 0 var(--space-48); }
[class*="st-key-sec_"] h2 { font-size: 24px; padding-right: var(--space-24); }
@media (max-width: 640px) { .stApp h1 { font-size: 34px; } .stApp h2 { font-size: 23px; } }
""" + _span_css() + "</style>"


def global_css():
    st.html(CSS)
    if urlparse(st.context.url or "").hostname in ("localhost", "127.0.0.1"):    # development only
        st.html(f"<script>{GRID_OVERLAY}</script>", unsafe_allow_javascript=True)


def grid(key, *spans, **options):
    """Columns on the page grid. Spans are out of 12 and must be listed in SPANS."""
    assert spans in SPANS, spans
    return st.container(key=f"grid_{'_'.join(map(str, spans))}_{key}").columns(spans, **options)


def style(fig, height=300, y=None, x=None):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor=CARD, plot_bgcolor=CARD,
        font=dict(family=FACE, size=13, color=INK),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None), hovermode="x unified")
    fig.update_xaxes(title=x, automargin=True, showgrid=False, linecolor=INK, linewidth=2)
    fig.update_yaxes(title=y, automargin=True, gridcolor="#DCE1E8", zeroline=False, rangemode="tozero")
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
             "_lamp": colours.get(r.get(name), RULE)} for r in df.to_dict("records")]
    panel("table", key, columns=columns, rows=rows)
