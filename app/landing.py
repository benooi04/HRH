"""Public landing page of HRH (HR Helper).

Ported from the approved prototype (FYP/landing_prototype/index.html) on 21 Nov 2026:
- app/web/landing.html  the page markup (one pinned scroll film, then the content sections and the footer)
- app/web/landing.css   the prototype's styles, every selector scoped under .hl
- app/static/js/landing.js  the scroll choreography, loaded with the local gsap, ScrollTrigger and Lenis
st.html strips <script>, so a zero-height component (LOADER) appends the scripts to the parent page.
Earlier versions are kept in FYP/Landing_Backup_2026-11-21 and FYP/Landing_Backup_2026-11-21b.

HIDE_CHROME, logo() and wordmark() are shared with the log-in pages and the HR workspace; keep their behaviour.
"""
import base64
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

IMG = 'app/static/img'
JS = 'app/static/js'
WEB = Path(__file__).resolve().parent / 'web'
JS_VERSION = 9
_SVG_IDS = {}


def _svg_img(svg, alt, cls='', style=''):
    """st.html sanitises inline SVG and data-URI images away, but keeps <style>. So each SVG becomes the background of
    an element, declared in a small style rule next to it."""
    data = base64.b64encode(svg.encode('utf-8')).decode('ascii')
    key = _SVG_IDS.setdefault(data, f'svgi{len(_SVG_IDS)}')
    role = f'role="img" aria-label="{alt}"' if alt else 'aria-hidden="true"'
    return (f'<style>.{key}{{background:url("data:image/svg+xml;base64,{data}") no-repeat center / contain;}}</style>'
            f'<div class="{key} {cls}" {role} style="{style}"></div>')


def logo(colour='#26323A', size=28):
    """HRH mark: an H whose crossbar is a link between two people (the helper connecting HR and candidates)."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 32 32">'
           f'<rect x="1.5" y="1.5" width="29" height="29" rx="8" fill="none" stroke="{colour}" stroke-width="2"/>'
           f'<path d="M10 8v16M22 8v16" stroke="{colour}" stroke-width="2.6" stroke-linecap="round"/>'
           f'<path d="M10 16h12" stroke="{colour}" stroke-width="1.6" stroke-dasharray="2 2.4"/>'
           f'<circle cx="16" cy="16" r="2.6" fill="{colour}"/></svg>')
    return _svg_img(svg, '', style=f'width:{size}px;height:{size}px;flex:none')


STATIC_IMG = __import__('pathlib').Path(__file__).resolve().parent / 'static' / 'img'


def wordmark(colour='#26323A', size=28, full=False):
    """The HRH logo. Uses the brand artwork (tools/prepare_logo.py) when present: the letters-only mark for small
    places, the full lockup with "Human Resource Helper" where there is room. Dark backgrounds get the white version."""
    tone = 'white' if colour.upper() in ('#FFFFFF', '#FFF', 'WHITE') else 'black'
    kind = 'hrh_logo' if full else 'hrh_mark'
    if (STATIC_IMG / f'{kind}_{tone}.png').exists():
        height = int(size * (2.1 if full else 1.25))
        return (f"<img src='{IMG}/{kind}_{tone}.png' alt='HRH, Human Resource Helper' "
                f"style='height:{height}px;width:auto;display:block'>")
    return (f"<span style='display:inline-flex;align-items:center;gap:10px'>{logo(colour, size)}"
            f"<span style='display:flex;flex-direction:column;line-height:1'>"
            f"<b style='font-size:1.12rem;letter-spacing:.02em;color:{colour}'>HRH</b>"
            f"<small style='font-size:.68rem;opacity:.7;color:{colour};margin-top:3px'>HR Helper</small></span></span>")


LOGO = logo()

HIDE_CHROME = """<style>
header[data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stToolbar"], footer {display:none !important;}
[data-testid="stMainBlockContainer"] {padding:0 !important; max-width:100% !important;}
[data-testid="stAppViewContainer"] > .main, section.main {padding:0 !important;}
</style>"""

FONTS = ("@import url('https://fonts.googleapis.com/css2?family=Inter+Tight:wght@300;400;500;600"
         "&family=Inter:wght@400;500&family=IBM+Plex+Mono:wght@400;500&display=swap');")

FRAME = """
[data-testid="stMain"] {background:#0A0807;}
[data-testid="stMain"] [data-testid="stVerticalBlock"] {gap:0 !important;}
[data-testid="stMain"] [data-testid="stElementContainer"]:has(iframe[height="0"]) {display:none;}
[data-testid="stMain"] [data-testid="stHtml"] {overflow:visible;}
.hl footer.foot {display:flex !important;}
/* phone: step titles use the full width instead of shrinking to the longest word */
@media (max-width:820px) { .hl .steps {right:16px;} .hl .st {right:0;} }
/* reduced motion: no pinned film. The hero stays one screen tall, then all five steps and the closing line
   follow as plain text, so nothing overlaps and every step can be read */
@media (prefers-reduced-motion:reduce) {
  .hl .stage {overflow:visible;}
  .hl .space {position:relative; height:100vh; height:100svh;}
  .hl .s2, .hl #fx, .hl .dim, .hl .ticks {display:none;}
  .hl .mark {bottom:auto; top:calc(100svh - clamp(18px,4vh,40px)); transform:translateY(-100%) !important;}
  .hl .steps {position:relative; left:auto; bottom:auto; opacity:1 !important; transform:none !important;
    display:block; max-width:none; padding:clamp(60px,10vh,110px) clamp(16px,2.2vw,32px) 0;}
  .hl .idx {display:none;}
  .hl .stxt {min-height:0; min-width:0; display:grid; gap:34px;}
  .hl .st {position:relative; inset:auto; opacity:1 !important; transform:none !important;}
  .hl .nothing {position:relative; inset:auto; opacity:1 !important; padding:clamp(70px,12vh,130px) 16px;}
}   /* HIDE_CHROME hides every footer element (meant for Streamlit's own); no angle brackets in CSS, st.html drops it */
"""

LOADER = """<script>
(function () {
  const w = window.parent, d = w.document, base = '""" + JS + """/';
  const files = ['gsap.min.js', 'ScrollTrigger.min.js', 'lenis.min.js', 'landing.js?v=""" + str(JS_VERSION) + """'];
  function load(i) {
    if (i >= files.length) { if (w.HRHL) w.HRHL.init(); return; }
    const name = files[i].split('?')[0];
    if (d.querySelector('script[data-hrh="' + name + '"]')) { load(i + 1); return; }
    const s = d.createElement('script'); s.src = base + files[i]; s.dataset.hrh = name;
    s.onload = () => load(i + 1); s.onerror = () => load(i + 1); d.head.appendChild(s);
  }
  load(0);
})();
</script>"""


def _read(name):
    return (WEB / name).read_text(encoding='utf-8')


def render(signed_in_name=None):
    """The whole landing page. A signed-in HR user sees Dashboard where visitors see Get Started."""
    st.html(HIDE_CHROME)
    st.html(f'<style>{FONTS}{_read("landing.css")}{FRAME}</style>')
    if signed_in_name:
        nav_cta = '<a class="pill cta" href="dashboard">Dashboard</a>'
        mark_cta = '<a class="pill" href="dashboard">Dashboard →</a>'
    else:
        nav_cta = '<a class="pill cta" href="signup">Get Started</a>'
        mark_cta = '<a class="pill" href="signup">Get Started →</a>'
    page = _read('landing.html').replace('{{NAV_CTA}}', nav_cta).replace('{{MARK_CTA}}', mark_cta)
    st.html(f'<div class="hl">{page}</div>')
    components.html(LOADER, height=0)
