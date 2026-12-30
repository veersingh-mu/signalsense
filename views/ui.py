"""Shared look: CSS, chart styling and small HTML pieces."""
from html import escape

import streamlit as st

COLOURS = {"Fixed": "#8A94A6", "Tuned fixed": "#C27C1A", "Adaptive": "#1F5FBF"}
INK, MUTED, BORDER = "#14213D", "#5B667A", "#D9DFE7"

CSS = """
<style>
@import url("https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap");
html, body, .stApp, .stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp label, .stApp input,
.stApp button, .stApp td, .stApp th { font-family: "IBM Plex Sans", system-ui, sans-serif; }
.stApp p, .stApp li { font-size: 15px; }
.stApp h1 { font-size: 28px; font-weight: 600; padding: 0; letter-spacing: 0; }
.stApp h2, .stApp h3 { font-size: 18px; font-weight: 600; padding: 0 0 6px; letter-spacing: 0; }
.stApp [data-testid="stCaptionContainer"] { color: #5B667A; opacity: 1; }
.stApp [data-testid="stCaptionContainer"] p { font-size: 13px; color: #5B667A; opacity: 1; }
.stMainBlockContainer { max-width: 1440px; padding: 72px 24px 32px; margin: 0 auto; }
#MainMenu, footer { display: none; }
.st-key-panel, [class*="st-key-panel_"] { background: #fff; border: 1px solid #D9DFE7; border-radius: 8px; padding: 16px; }
.pill { display: inline-block; padding: 4px 12px; border-radius: 6px; font-size: 14px; font-weight: 600; border: 1px solid; }
.pill.adaptive { color: #1F5FBF; border-color: #1F5FBF; background: #EDF3FC; }
.pill.emergency { color: #B3261E; border-color: #B3261E; background: #FCEEED; }
.pill.fallback { color: #7A5200; border-color: #C99A3B; background: #FFF7E3; }
.status { display: flex; gap: 16px; align-items: center; flex-wrap: wrap; font-size: 15px; color: #5B667A; }
.status b { color: #14213D; font-size: 18px; font-variant-numeric: tabular-nums; }
.strip { display: grid; grid-template-columns: repeat(5, 1fr); background: #fff; border: 1px solid #D9DFE7; border-radius: 8px; }
.strip > div { padding: 14px 16px; border-left: 1px solid #D9DFE7; min-width: 0; }
.strip > div:first-child { border-left: 0; }
.strip .name { font-size: 14px; color: #5B667A; }
.strip .big { font-size: 28px; font-weight: 600; color: #1F5FBF; font-variant-numeric: tabular-nums; line-height: 1.3; }
.strip .sub { font-size: 13px; color: #5B667A; font-variant-numeric: tabular-nums; }
.strip .sub b { color: #14213D; }
.reason { font-size: 18px; line-height: 1.45; color: #14213D; margin: 4px 0 14px; min-height: 52px; }
.score { display: grid; grid-template-columns: 96px 1fr 48px; gap: 10px; align-items: center; font-size: 14px; margin: 8px 0; }
.score .track { height: 12px; background: #EDF0F4; border-radius: 3px; overflow: hidden; }
.score .fill { height: 100%; background: #9DB9E2; }
.score.now { font-weight: 600; } .score.now .fill { background: #1F5FBF; }
.score span:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.flow { display: grid; grid-template-columns: repeat(4, 1fr); gap: 28px; }
.flow > div { background: #fff; border: 1px solid #D9DFE7; border-radius: 8px; padding: 16px; position: relative; font-size: 15px; }
.flow > div b { display: block; font-size: 18px; margin-bottom: 6px; }
.flow > div:not(:last-child)::after { content: "\\2192"; position: absolute; right: -22px; top: 40%; font-size: 18px; color: #5B667A; }
.loop { border: 1px solid #A9B3C1; border-top: 0; border-radius: 0 0 8px 8px; margin: 0 12% 0; padding: 8px; text-align: center; font-size: 14px; color: #5B667A; }
@media (max-width: 900px) {
  .strip { grid-template-columns: repeat(2, 1fr); } .strip > div { border-left: 0; border-top: 1px solid #D9DFE7; }
  .flow { grid-template-columns: 1fr; } .flow > div:not(:last-child)::after { content: "\\2193"; right: 50%; top: auto; bottom: -26px; }
  .loop { margin: 0; }
}
</style>
"""


def global_css():
    st.html(CSS)


def style(fig, height=300, y=None, x=None):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="#fff", plot_bgcolor="#fff",
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", size=13, color=INK),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None), hovermode="x unified")
    fig.update_xaxes(title=x, automargin=True, showgrid=False, linecolor=BORDER)
    fig.update_yaxes(title=y, automargin=True, gridcolor="#E9EDF2", zeroline=False, rangemode="tozero")
    return fig


def chart(fig, key):
    st.plotly_chart(fig, key=key, width="stretch", config={"displayModeBar": False})


def strip(cells):
    """cells: (name, big, sub_html)."""
    st.html('<div class="strip">' + "".join(
        f'<div><div class="name">{escape(n)}</div><div class="big">{escape(b)}</div><div class="sub">{s}</div></div>'
        for n, b, s in cells) + "</div>")


def score_bars(names, scores, active, top=0.8):
    st.html("".join(
        f'<div class="score{" now" if i == active else ""}"><span>{escape(n)}</span><div class="track">'
        f'<div class="fill" style="width:{min(100, s / top * 100):.1f}%"></div></div><span>{s:.2f}</span></div>'
        for i, (n, s) in enumerate(zip(names, scores))))
