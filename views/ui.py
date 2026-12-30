"""Shared look: CSS, chart styling and small HTML pieces."""
import streamlit as st

from components import TOKENS, panel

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

CSS = "<style>" + STAMP + FACES + TOKENS + """
:root { --face: 'Chivo Mono', ui-monospace, Consolas, monospace; --amber: #F4B52B; --quiet-on-ink: #A9B1BD; }
html, body, .stApp, .stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp label, .stApp input,
.stApp button, .stApp td, .stApp th { font-family: var(--face); }
.stApp { background: var(--color-background-body); color: var(--color-text-primary); font-variant-numeric: tabular-nums; font-variant-ligatures: none; }
.stApp p, .stApp li { font-size: 15px; line-height: 1.6; }
.stApp h1, .stApp h2, .stApp h3 { font-weight: 800; text-wrap: balance; }
.stApp h1 { font-size: 44px; line-height: 1.05; letter-spacing: -0.04em; padding: 0 0 8px; }
.stApp h2 { font-size: 28px; line-height: 1.2; letter-spacing: -0.03em; padding: 0; }
.stApp h3 { font-size: 18px; line-height: 1.3; letter-spacing: -0.01em; padding: 0 0 8px; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { font-size: 13px; color: var(--color-text-secondary); opacity: 1; }
.stApp [data-testid="stMarkdownContainer"] :is(p, li) { max-width: 78ch; }
.stMainBlockContainer { max-width: 1440px; padding: 88px 24px 32px; margin: 0 auto; }

/* The sign over the road: page names on an ink board */
.stApp [data-testid="stHeader"] { background: var(--color-text-primary); }
.stApp [data-testid="stHeader"] button, .stApp [data-testid="stHeader"] button * { color: var(--color-background-body); }
.stApp [data-testid="stHeader"] button:hover { background: #333A45; }
.stApp [data-testid="stTopNavLink"] { border-radius: 0; min-height: 36px; align-items: center; }
.stApp [data-testid="stTopNavLink"] * { color: var(--color-background-body); }
.stApp [data-testid="stTopNavLink"]:hover { background: #333A45; }
.stApp [data-testid="stTopNavLink"][aria-current="page"] { background: var(--amber); }
.stApp [data-testid="stTopNavLink"][aria-current="page"] * { color: var(--color-text-primary); font-weight: 800; }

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

/* Keyboard focus: one ring for every control, shown at once */
.stApp button, .stApp a { transition: none; }
.stApp button:focus-visible, .stApp a:focus-visible, .stApp div[tabindex="0"]:focus-visible, .stApp summary:focus-visible, .stApp [data-testid="stSlider"] div:has(> div > input:focus-visible),
.stApp :is([data-testid="stSelectbox"], [data-testid="stMultiSelect"]) [role="group"]:has(input:focus-visible), .stApp [data-testid="stNumberInputContainer"]:has(input:focus-visible) {
  outline: 3px solid var(--color-accent) !important; outline-offset: 2px !important; }
.stApp [data-testid="stHeader"] :is(a, button):focus-visible { outline-color: var(--color-background-body) !important; }
.stApp [data-testid="stButtonGroup"] button:focus-visible { position: relative; z-index: 1; }
#MainMenu, footer { display: none; }

/* A sign plate, an ink plate, a row of the board, and a ruled section */
[class*="st-key-panel_"] { background: var(--color-background-card); border: 2px solid var(--color-text-primary); padding: 20px; }
[class*="st-key-ink_"] { background: var(--color-text-primary); padding: 24px; gap: 32px; }
[class*="st-key-ink_"] :is(h2, h3, p, li, label) { color: var(--color-background-body); }
[class*="st-key-ink_"] [data-testid="stCaptionContainer"] p { color: var(--quiet-on-ink); }
[class*="st-key-row_"] { border-top: 2px solid var(--color-text-primary); padding: 18px 0; }
[class*="st-key-row_"] h2 { font-size: 26px; }
[class*="st-key-row_"] [data-testid="stHeading"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[class*="st-key-sec_"] { border-top: 2px solid var(--color-text-primary); padding: 24px 0 32px; }
[class*="st-key-sec_"] h2 { font-size: 24px; }
@media (max-width: 640px) { .stApp h1 { font-size: 34px; } .stApp h2 { font-size: 23px; } .stMainBlockContainer { padding: 80px 16px 24px; } }
</style>
"""


def global_css():
    st.html(CSS)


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
    name, body = st.container(key=f"sec_{key}").columns([1, 2.6], gap="medium")
    name.header(title, anchor=False)
    return body


def chart(fig, key):
    st.plotly_chart(fig, key=key, width="stretch", config={"displayModeBar": False})


def scores(names, values, active, reason, top=0.8):
    panel("scores", "scores", reason=reason, top=top,
          items=[{"name": n, "score": float(v), "active": i == active} for i, (n, v) in enumerate(zip(names, values))])


def table(df, key, digits=1, lamps=None, wide=None):
    """Numbers are right-aligned. lamps: optional column name and a value-to-colour map."""
    name, colours = lamps or (None, {})
    columns = [{"key": c, "header": c, "lamp": c == name, "align": "end" if df[c].dtype.kind in "fi" else "start",
                "weight": 4 if c == wide else None} for c in df]
    rows = [{**{c: f"{v:,.{digits}f}" if isinstance(v, float) else str(v) for c, v in r.items()},
             "_lamp": colours.get(r.get(name), RULE)} for r in df.to_dict("records")]
    panel("table", key, columns=columns, rows=rows)
