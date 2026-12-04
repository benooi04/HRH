"""HRH design tokens, shared by the landing page, the log-in pages, the HR workspace and every chart.

The workspace looks like the landing page: a warm near-black canvas, dark glass cards, honey as the one accent,
Inter Tight for headings and numbers, Inter for text, IBM Plex Mono for small uppercase labels.
Only the look lives here; no page logic.
"""
import altair as alt

INK = '#0A0A0B'
SURFACE_1 = '#111113'
SURFACE_2 = 'linear-gradient(170deg,#17171A,#101012)'
SURFACE_2_FLAT = '#141416'
GLASS = 'rgba(24,24,27,.6)'
LINE = 'rgba(244,244,245,.10)'
PAPER = '#F4F4F5'
MUTE = '#A1A1AA'
HONEY = '#A78BFA'
PRIMARY = '#7C3AED'
GOOD = '#86C08F'
WARN = '#E4B653'
LOW = '#E07A6A'
CREAM = '#F4F4F5'
CREAM_TEXT = '#111113'

BANDS = {'Strong match': GOOD, 'Good match': HONEY, 'Review': WARN, 'Low match': LOW}
PENDING = '#5E5E66'

DISPLAY = "'Inter Tight','Helvetica Neue',Arial,sans-serif"
BODY = "'Inter','Helvetica Neue',Arial,sans-serif"
MONO = "'IBM Plex Mono',ui-monospace,Menlo,monospace"
FONTS_URL = ('https://fonts.googleapis.com/css2?family=Inter+Tight:wght@400;500;600&family=Inter:wght@400;500;600'
             '&family=IBM+Plex+Mono:wght@400;500&display=swap')

RADIUS = '20px'
SHADOW = '0 24px 60px -30px rgba(0,0,0,.85), 0 2px 0 rgba(255,255,255,.02) inset'
GLOW = 'radial-gradient(60% 50% at 20% 0%, rgba(167,139,250,.10), transparent 70%)'


def band_pill(label, colour=None):
    """The band pill used everywhere: tinted background, coloured text, no border."""
    import html
    c = colour or BANDS.get(label, PENDING)
    return (f"<span class='ui-badge' style='background:{c}26;color:{c};border:1px solid {c}40'>"
            f"{html.escape(str(label))}</span>")


# ---------------------------------------------------------------- charts (Altair: the workspace's chart library)
def _altair_theme():
    return {'config': {
        'background': 'transparent',
        'font': BODY.replace("'", ''),
        'view': {'stroke': None},
        'axis': {'labelColor': MUTE, 'titleColor': MUTE, 'gridColor': LINE, 'domainColor': LINE, 'tickColor': LINE,
                 'labelFont': 'Inter', 'titleFont': 'Inter', 'labelFontSize': 11.5, 'titleFontSize': 12,
                 'titleFontWeight': 500},
        'legend': {'labelColor': PAPER, 'titleColor': MUTE, 'labelFont': 'Inter', 'titleFont': 'Inter',
                   'symbolType': 'circle'},
        'title': {'color': PAPER, 'font': 'Inter Tight', 'fontWeight': 500, 'fontSize': 15, 'anchor': 'start'},
        'header': {'labelColor': PAPER, 'titleColor': MUTE},
        'range': {'category': [HONEY, GOOD, WARN, LOW, '#B9A48C', '#7E8C86', '#C9B9A6']},
        'mark': {'color': HONEY},
        'bar': {'color': HONEY, 'cornerRadiusEnd': 4},
        'line': {'color': HONEY, 'strokeWidth': 2.2},
        'area': {'color': HONEY},
        'point': {'color': HONEY, 'filled': True},
        'text': {'color': PAPER, 'font': 'Inter'},
        'arc': {'stroke': INK},
    }}


if hasattr(alt, 'theme'):
    alt.theme.register('hrh', enable=True)(_altair_theme)
else:
    alt.themes.register('hrh', _altair_theme)
    alt.themes.enable('hrh')


# ---------------------------------------------------------------- global stylesheet for every page after login
CSS = f"""
@import url('{FONTS_URL}');
:root {{--ink:{INK}; --s1:{SURFACE_1}; --s2:{SURFACE_2}; --s2f:{SURFACE_2_FLAT}; --glass:{GLASS}; --line:{LINE};
  --paper:{PAPER}; --mute:{MUTE}; --honey:{HONEY}; --primary:{PRIMARY}; --good:{GOOD}; --warn:{WARN}; --low:{LOW};
  --display:{DISPLAY}; --body:{BODY}; --mono:{MONO}; --r:{RADIUS}; --shadow:{SHADOW};}}

/* ---------- canvas and type ---------- */
html, body, .stApp, [data-testid="stAppViewContainer"] {{background:var(--ink) !important; color:var(--paper);}}
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button {{font-family:var(--body);}}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5 {{font-family:var(--display) !important; color:var(--paper);
  letter-spacing:-.025em;}}
.stApp h1 {{font-weight:500 !important; font-size:2.1rem !important; padding-top:.1rem !important;}}
.stApp h2 {{font-weight:500 !important;}}
.stApp h3, .stApp h4 {{font-weight:500 !important;}}
.stApp h4 {{font-size:1.12rem !important;}}
.stApp a {{color:var(--honey);}}
[data-testid="stCaptionContainer"], .stApp small {{color:var(--mute) !important;}}
.stApp code {{background:rgba(244,244,245,.07); color:var(--paper);}}
::selection {{background:rgba(167,139,250,.35);}}
*:focus-visible {{outline:2px solid var(--honey) !important; outline-offset:2px;}}
[data-testid="stMainBlockContainer"] {{max-width:1320px; padding:1.4rem 2rem 4rem !important;}}
header[data-testid="stHeader"] {{background:transparent !important;}}
[data-testid="stMain"] {{background:radial-gradient(900px 520px at 85% -8%, rgba(167,139,250,.07), transparent 60%),
  radial-gradient(700px 500px at -10% 40%, rgba(167,139,250,.04), transparent 60%);}}

/* ---------- sidebar: a rounded panel with icon + label navigation ---------- */
[data-testid="stSidebar"] {{background:transparent !important; border:0 !important;}}
[data-testid="stSidebar"] > div:first-child {{background:var(--s1) !important; margin:12px 0 12px 12px;
  height:calc(100vh - 24px) !important; border:1px solid var(--line); border-radius:22px; box-shadow:var(--shadow);}}
[data-testid="stSidebarUserContent"] {{padding:18px 14px 16px !important; min-height:100%; display:flex; flex-direction:column;}}
[data-testid="stSidebarUserContent"] > div {{flex:1; display:flex; flex-direction:column;}}
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {{flex:1; gap:2px !important;}}
[data-testid="stSidebar"] .st-key-side_bottom {{margin-top:auto; padding-top:12px; border-top:1px solid var(--line);}}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{border-radius:12px; padding:7px 12px; margin:1px 0;
  transition:background .2s, color .2s; color:var(--mute);}}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p, [data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] span {{
  color:var(--mute) !important; font-size:.9rem;}}
/* hover: no background, the text and icon light up instead */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"],
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover,
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] * {{background:transparent !important;
  box-shadow:none !important; border-color:transparent !important;}}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover [data-testid="stIconMaterial"] {{color:var(--honey) !important;}}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover p,
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover span {{color:var(--paper) !important;}}
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button {{color:var(--mute);}}
/* only the current page is highlighted: no leftover focus or hover pills, no cursor glow in the sidebar */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:focus,
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:active {{background:transparent !important;}}
[data-testid="stSidebar"] .hrh-card:before, [data-testid="stSidebar"] .hrh-card:after {{display:none !important;}}
[data-testid="stSidebar"] [data-testid="stPageLink"] {{background:transparent !important; border:0 !important; box-shadow:none !important;}}
[data-testid="stSidebar"] > div:first-child, [data-testid="stSidebarContent"] {{scrollbar-width:none;}}
[data-testid="stSidebarContent"]::-webkit-scrollbar {{display:none;}}
.rc-brand {{display:flex; align-items:center; gap:10px; margin:2px 0 16px 8px;}}
[data-testid="stSidebar"] .st-key-side_bottom [data-testid="stVerticalBlock"], [data-testid="stSidebar"] .st-key-side_bottom {{gap:2px !important;}}
[data-testid="stSidebarHeader"] {{height:auto !important; min-height:0 !important; padding:10px 14px 0 !important; margin:0 !important;}}
.rc-nav-group {{font-family:var(--mono); font-size:.66rem; letter-spacing:.09em; text-transform:uppercase;
  color:#7A7A84; margin:14px 0 4px 12px;}}

/* ---------- top bar ---------- */
.rc-top .hello {{font-family:var(--display); font-size:1.55rem; font-weight:500; letter-spacing:-.03em; color:var(--paper);
  line-height:1.1;}}
.rc-top .co {{font-size:.88rem; color:var(--mute); margin-top:3px; display:block;}}
.st-key-topbar {{padding:4px 0 12px; border-bottom:1px solid var(--line); margin-bottom:4px;}}
.st-key-top_search [data-baseweb="input"] {{border-radius:999px !important; background:var(--glass) !important;
  backdrop-filter:blur(12px);}}
/* no "?" help icons (the same wrapper also holds buttons with a hover hint, so keep those) and no Enter hints */
[data-testid="InputInstructions"], [data-testid="stTooltipIcon"]:has(button[aria-label^="Help for"]),
[data-testid="stWidgetLabel"] [data-testid="stTooltipIcon"], [data-testid="stMetricLabel"] [data-testid="stTooltipIcon"] {{display:none !important;}}
.st-key-top_search [data-testid="stFormSubmitButton"] {{display:none;}}
.st-key-top_search [data-testid="stForm"] > div, .st-key-top_search [data-testid="stVerticalBlock"] {{gap:0 !important;}}
.st-key-top_search [data-testid="stElementContainer"]:has([data-testid="stFormSubmitButton"]) {{display:none;}}
.st-key-topbar [data-testid="stHorizontalBlock"] {{align-items:center !important;}}
.st-key-topbar [data-testid="stColumn"] > div {{justify-content:center;}}
.st-key-top_search [data-testid="stForm"] {{padding:0; border:0;}}
.st-key-top_icons button {{border-radius:999px !important; width:40px; height:40px; min-height:40px; padding:0 !important;
  background:var(--glass) !important; border:1px solid var(--line) !important;}}
.st-key-top_user [data-testid="stPopover"] button {{border-radius:999px !important; background:var(--glass) !important;
  border:1px solid var(--line) !important; justify-content:flex-start; min-height:44px;}}
.rc-avatar {{display:inline-grid; place-items:center; width:30px; height:30px; border-radius:50%; flex:none;
  background:linear-gradient(140deg, #C4B5FD, #6D28D9); color:#FFFFFF; font:600 .75rem var(--display);}}

/* ---------- surfaces ---------- */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]),
[data-testid="stLayoutWrapper"] > div[style*="border"], div[data-testid="stVerticalBlock"][style*="border"] {{
  background:var(--s2) !important; border:1px solid var(--line) !important; border-radius:var(--r) !important;
  box-shadow:var(--shadow);}}
.stApp [class*="st-key-"][data-testid="stVerticalBlock"][style*="border"] {{border-radius:var(--r) !important;}}
hr {{border-color:var(--line) !important;}}

/* ---------- buttons: pills ---------- */
.stButton button, .stDownloadButton button, .stFormSubmitButton button, .stPageLink a, [data-testid="stPopover"] button {{
  border-radius:999px !important; font-weight:500; transition:transform .15s, box-shadow .2s, background-color .2s, border-color .2s;}}
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {{background:var(--primary) !important;
  color:#FFFFFF !important; border:1px solid var(--primary) !important;}}
button[data-testid="stBaseButton-primary"] p, button[data-testid="stBaseButton-primaryFormSubmit"] p,
button[data-testid="stBaseButton-primary"] span {{color:#FFFFFF !important;}}
button[data-testid="stBaseButton-primary"]:hover {{box-shadow:0 10px 26px -12px rgba(124,58,237,.9); transform:translateY(-1px);}}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stPopover"] button, .stDownloadButton button {{background:#18181B !important; color:var(--paper) !important;
  border:1px solid var(--line) !important;}}
button[data-testid="stBaseButton-secondary"]:hover, .stDownloadButton button:hover {{border-color:rgba(244,244,245,.4) !important;}}
button[data-testid="stBaseButton-tertiary"] {{color:var(--mute) !important;}}
button[data-testid="stBaseButton-tertiary"]:hover {{color:var(--paper) !important;}}
button:disabled {{opacity:.45;}}

/* ---------- inputs ---------- */
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div, [data-testid="stNumberInputContainer"],
[data-baseweb="base-input"] {{background:rgba(244,244,245,.04) !important; border-color:var(--line) !important;
  border-radius:14px !important; color:var(--paper) !important;}}
[data-baseweb="input"] input, [data-baseweb="textarea"] textarea, [data-baseweb="select"] input {{color:var(--paper) !important;
  -webkit-text-fill-color:var(--paper);}}
input::placeholder, textarea::placeholder {{color:#7A7A84 !important; -webkit-text-fill-color:#7A7A84 !important;}}
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within, [data-baseweb="select"] > div:focus-within {{
  border-color:var(--honey) !important; box-shadow:0 0 0 3px rgba(167,139,250,.22) !important;}}
[data-baseweb="tag"] {{background:rgba(167,139,250,.18) !important; color:var(--paper) !important; border-radius:999px !important;}}
[data-baseweb="tag"] span {{color:var(--paper) !important;}}
[data-baseweb="popover"] [role="listbox"], [data-baseweb="menu"] {{background:#18181B !important; border:1px solid var(--line);
  border-radius:14px !important;}}
[data-baseweb="popover"] li[role="option"] {{color:var(--paper);}}
[data-baseweb="popover"] li[role="option"]:hover, [data-baseweb="popover"] li[aria-selected="true"] {{background:rgba(167,139,250,.14) !important;}}
.stApp label p, [data-testid="stWidgetLabel"] p {{color:var(--mute) !important; font-size:.86rem;}}
[data-testid="stCheckbox"] label span:first-child, [role="checkbox"] {{border-color:rgba(244,244,245,.35) !important;}}
[data-testid="stRadio"] [role="radiogroup"] label > div:first-child {{border-color:rgba(244,244,245,.35);}}

/* slider: honey track and thumb, like the landing page's score builder */
[data-testid="stSlider"] [role="slider"] {{background:var(--paper) !important; border:3px solid var(--honey) !important;
  box-shadow:0 0 0 6px rgba(167,139,250,.18) !important; width:18px; height:18px;}}
[data-testid="stSlider"] [data-testid="stSliderThumbValue"] {{color:var(--honey) !important; font-family:var(--mono);}}
[data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"] {{color:var(--mute) !important; font-family:var(--mono);}}

/* segmented controls, pills and tabs: segmented pill bars */
[data-testid="stButtonGroup"] [data-testid*="stBaseButton-segmented_control"], [data-testid="stButtonGroup"] [data-testid*="stBaseButton-pills"] {{
  background:transparent !important; border:1px solid var(--line) !important; color:var(--mute) !important; border-radius:999px !important;}}
[data-testid="stButtonGroup"] [data-testid*="Active"] {{background:rgba(167,139,250,.2) !important; color:var(--paper) !important;
  border-color:rgba(167,139,250,.5) !important;}}
[data-testid="stButtonGroup"] [data-testid*="stBaseButton-segmented_control"] p {{color:inherit !important;}}
[role="tablist"]:has([data-testid="stTab"]) {{background:var(--glass) !important; border:1px solid var(--line) !important;
  padding:4px; border-radius:999px; gap:2px !important; width:fit-content; max-width:100%; overflow-x:auto; box-shadow:none !important;}}
[data-testid="stTab"] {{border-radius:999px !important; padding:7px 16px !important; border:0 !important; color:var(--mute) !important;}}
[data-testid="stTab"] p {{color:inherit !important;}}
[data-testid="stTab"]:hover {{color:var(--paper) !important;}}
[data-testid="stTab"][aria-selected="true"] {{background:rgba(167,139,250,.22) !important; color:var(--paper) !important;
  box-shadow:inset 0 0 0 1px rgba(167,139,250,.4) !important;}}
[data-testid="stTab"]:after, [data-testid="stTab"]:before {{display:none !important;}}
[role="tablist"]:has([data-testid="stTab"]) > :not([data-testid="stTab"]) {{display:none !important;}}

/* file uploader: a dashed glass drop-zone */
[data-testid="stFileUploaderDropzone"] {{background:var(--glass) !important; backdrop-filter:blur(12px);
  border:1px solid var(--line) !important; border-radius:var(--r) !important; padding:28px !important;}}
[data-testid="stFileUploaderDropzone"]:hover {{border-color:var(--honey) !important; background:rgba(167,139,250,.06) !important;}}
[data-testid="stFileUploaderDropzoneInstructions"] span, [data-testid="stFileUploaderDropzoneInstructions"] small {{color:var(--mute) !important;}}
[data-testid="stFileUploaderFile"] {{background:rgba(244,244,245,.04); border-radius:12px; padding:6px 10px;}}

/* expanders, metrics, alerts, tables, dialogs, toasts */
[data-testid="stExpander"] details {{background:var(--s2) !important; border:1px solid var(--line) !important;
  border-radius:var(--r) !important;}}
[data-testid="stExpander"] summary:hover {{color:var(--honey) !important;}}
[data-testid="stMetric"] {{background:var(--s2); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px;}}
[data-testid="stMetricLabel"] p {{color:var(--mute) !important; font-family:var(--mono); font-size:.7rem !important;
  letter-spacing:.07em; text-transform:uppercase;}}
[data-testid="stMetricValue"] {{font-family:var(--display); font-weight:500; letter-spacing:-.03em; color:var(--paper);}}
/* alerts: the same dark card with a thin coloured accent on the left, instead of Streamlit's blue / green fills */
[data-testid="stAlert"] > div, [data-testid="stAlertContainer"] {{border-radius:16px !important; border:1px solid var(--line) !important;
  background:var(--s2f) !important; color:var(--paper) !important; box-shadow:none !important;}}
[data-testid="stAlert"] p, [data-testid="stAlertContainer"] p {{color:var(--paper) !important;}}
[data-testid="stAlertContentInfo"], [data-testid="stAlertContentSuccess"], [data-testid="stAlertContentWarning"],
[data-testid="stAlertContentError"] {{color:var(--paper) !important;}}
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) > div {{border-left:3px solid var(--honey) !important;}}
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) > div {{border-left:3px solid var(--good) !important;}}
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) > div {{border-left:3px solid var(--warn) !important;}}
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) > div {{border-left:3px solid var(--low) !important;}}
[data-testid="stAlertContentInfo"] [data-testid="stIconMaterial"] {{color:var(--honey) !important;}}
[data-testid="stAlertContentSuccess"] [data-testid="stIconMaterial"] {{color:var(--good) !important;}}
[data-testid="stAlertContentWarning"] [data-testid="stIconMaterial"] {{color:var(--warn) !important;}}
[data-testid="stAlertContentError"] [data-testid="stIconMaterial"] {{color:var(--low) !important;}}
[data-testid="stAlertContentInfo"], [data-testid="stAlertContainer"][data-baseweb] {{color:var(--paper);}}
[data-testid="stDataFrame"], [data-testid="stTable"] {{border:1px solid var(--line); border-radius:16px; overflow:hidden;}}
[data-testid="stTable"] table {{color:var(--paper);}}
[data-testid="stTable"] th {{color:var(--mute) !important; font-family:var(--mono); font-size:.72rem; letter-spacing:.06em;
  text-transform:uppercase; border-color:var(--line) !important;}}
[data-testid="stTable"] td {{border-color:var(--line) !important;}}
div[role="dialog"] {{background:#131315 !important; border:1px solid var(--line); border-radius:22px !important; color:var(--paper);}}
[data-testid="stPopoverBody"] {{background:#141416 !important; border:1px solid var(--line) !important; border-radius:18px !important;}}
[data-testid="stToast"] {{background:rgba(24,24,27,.92) !important; color:var(--paper) !important; border:1px solid var(--line);
  border-left:3px solid var(--honey) !important; border-radius:16px !important; backdrop-filter:blur(12px);}}
[data-testid="stProgress"] [role="progressbar"] > div {{background:rgba(244,244,245,.08) !important;}}
[data-testid="stProgress"] [role="progressbar"] > div > div {{background:linear-gradient(90deg, #6D28D9, var(--honey), #C4B5FD) !important;
  box-shadow:0 0 14px rgba(167,139,250,.4) !important;}}
[data-testid="stVegaLiteChart"] summary, .vega-embed summary {{background:#18181B !important;}}
[data-testid="stSpinner"] {{color:var(--mute);}}

/* narrow screens: stack and tighten */
@media (max-width:900px) {{
  [data-testid="stMainBlockContainer"] {{padding:1rem 1rem 3rem !important;}}
  .rc-top .hello {{font-size:1.25rem;}}
}}
@media (prefers-reduced-motion: reduce) {{* {{animation:none !important; transition:none !important;}}}}
"""
