"""Small UI kit for the HR system: score cards, progress bars, badges and chips (HTML + CSS on top of Streamlit).

Patterns follow common ATS/assessment designs: a big overall match number with a plain-word band, a short
breakdown of 3-4 bars underneath, and details one click away.
"""
import html

import streamlit as st

import theme

BAND_COLOURS = dict(theme.BANDS)
BAR_COLOURS = {'Technical': theme.HONEY, 'Skills': '#C4B5FD', 'Skills match': '#C4B5FD', 'Experience': '#A1A1AA',
               'Personality': '#93C5B5', 'ML field fit': '#C4B5FD', 'Overall': theme.GOOD}
_DARK = {'#78909C': '#A1A1AA', '#2E7D32': theme.GOOD, '#EF8F00': theme.WARN, '#546E7A': '#8A8A93',
         '#455A64': '#76767F', '#1565C0': '#8FB3D9', '#6A1B9A': '#C7A2E0', '#C62828': theme.LOW, '#6D4C41': '#B39C94',
         '#607D8B': '#A1A1AA', '#2F7D5B': theme.GOOD, '#1A6FB0': theme.HONEY, '#B7791F': theme.WARN,
         '#B4483C': theme.LOW}

CSS = '<style>' + theme.CSS + """
/* ---------- kit ---------- */
.ui-card {border:1px solid var(--line); border-radius:var(--r); padding:16px 18px; margin-bottom:12px; background:var(--s2);
          box-shadow:var(--shadow);}
.ui-card h4 {margin:0 0 2px 0; font-size:1.1rem;}
.ui-muted {color:var(--mute); font-size:.85rem;}
.ui-big {font-family:var(--display); font-size:2.4rem; font-weight:500; line-height:1.1; color:var(--paper); letter-spacing:-.04em;
         font-variant-numeric:tabular-nums;}
.ui-badge {padding:3px 11px; border-radius:999px; font-weight:500; font-size:.76rem; white-space:nowrap;
           display:inline-block; line-height:1.55; vertical-align:middle;}
.ui-bar {margin:8px 0;}
.ui-bar-top {display:flex; justify-content:space-between; font-size:.85rem; margin-bottom:5px; color:var(--mute);}
.ui-bar-top b {color:var(--paper); font-weight:500; font-variant-numeric:tabular-nums;}
.ui-bar-track {height:7px; border-radius:99px; background:rgba(244,244,245,.08); overflow:hidden;}
.ui-bar-fill {height:100%; border-radius:99px;}
.ui-chip {background:rgba(244,244,245,.07); color:var(--paper); padding:3px 10px; border-radius:999px; margin:2px;
          display:inline-block; font-size:.8rem; border:1px solid var(--line);}
.ui-chip-ok {background:rgba(134,192,143,.14); color:var(--good); border-color:rgba(134,192,143,.3);}
.ui-chip-miss {background:rgba(216,122,99,.14); color:var(--low); border-color:rgba(216,122,99,.3);}
.ui-steps {display:flex; flex-wrap:wrap; gap:6px; margin:4px 0 10px 0;}
.ui-step {padding:5px 13px; border-radius:999px; font-size:.84rem; background:var(--glass); color:var(--mute);
          border:1px solid var(--line);}
.ui-step-on {background:rgba(167,139,250,.22); color:var(--paper); border-color:rgba(167,139,250,.45);}
.ui-rank {font-family:var(--display); font-size:1.3rem; font-weight:400; color:var(--mute);}
.eyebrow {font-family:var(--mono); font-size:.68rem; letter-spacing:.08em; text-transform:uppercase; color:var(--mute);}

/* ---------- pixel language: scores, distributions, loading and the guide ---------- */
@keyframes pxOn {from {opacity:0; transform:scale(.15);} to {opacity:1; transform:none;}}
@keyframes riseIn {from {opacity:0; transform:translateY(12px);} to {opacity:1; transform:none;}}
.px {display:inline-grid; grid-auto-flow:column; gap:2px; vertical-align:middle;}
.px i {display:block; width:var(--c,9px); height:var(--c,9px); border-radius:2px; background:rgba(244,244,245,.09);}
.px i.on {background:var(--k,#A78BFA); animation:pxOn .5s cubic-bezier(.2,.8,.2,1) both; animation-delay:calc(var(--i) * 26ms);}
.px-row {display:flex; align-items:center; gap:10px; margin:6px 0;}
.px-row .lbl {font-size:.85rem; color:var(--mute); min-width:0; flex:1; line-height:1.35;}
.px-row b {font-size:.92rem; color:var(--paper); font-variant-numeric:tabular-nums; min-width:3.2em; text-align:right; font-weight:500;}
.waffle {display:flex; flex-wrap:wrap; gap:3px; margin:10px 0 6px;}
.waffle i {width:16px; height:16px; border-radius:4px; display:block; animation:pxOn .45s cubic-bezier(.2,.8,.2,1) both;
           animation-delay:calc(var(--i) * 40ms);}
.legend {display:flex; flex-wrap:wrap; gap:4px 14px; font-size:.8rem; color:var(--mute);}
.legend span {display:inline-flex; align-items:center; gap:6px;}
.legend b {color:var(--paper); font-weight:500;}
.legend i {width:9px; height:9px; border-radius:50%; display:inline-block;}

/* ---------- KPI cards ---------- */
.kpis {display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:14px;}
.kpi {position:relative; overflow:hidden; background:var(--s2); border:1px solid var(--line); border-radius:var(--r);
      padding:18px 20px 16px; box-shadow:var(--shadow); animation:riseIn .6s cubic-bezier(.16,1,.3,1) both;
      animation-delay:calc(var(--i) * 70ms); transition:border-color .2s, transform .2s;}
.kpi:before {content:''; position:absolute; inset:0; pointer-events:none;
             background:radial-gradient(60% 70% at 15% 0%, rgba(167,139,250,.13), transparent 70%);}
.kpi:hover {border-color:rgba(167,139,250,.35); transform:translateY(-2px);}
.kpi-top {position:relative; display:flex; justify-content:space-between; align-items:center; font-family:var(--mono);
          font-size:.7rem; letter-spacing:.08em; text-transform:uppercase; color:var(--mute);}
.kpi-help {width:18px; height:18px; border-radius:50%; border:1px solid var(--line); display:inline-flex; align-items:center;
           justify-content:center; font-size:.66rem; color:var(--mute); cursor:help; letter-spacing:0;}
.kpi-num {position:relative; font-family:var(--display); font-size:2.9rem; font-weight:500; letter-spacing:-.05em;
          color:var(--paper); line-height:1.05; margin:10px 0 6px; font-variant-numeric:tabular-nums;}
.kpi-note {position:relative; font-size:.8rem; color:var(--mute); margin-top:6px;}
.kpi-mini {display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; margin-top:12px;}
.kpi-mini div {background:var(--glass); border:1px solid var(--line); border-radius:16px; padding:10px 14px;
               display:flex; justify-content:space-between; align-items:baseline; gap:8px; font-size:.82rem; color:var(--mute);}
.kpi-mini b {font-family:var(--display); font-size:1.35rem; font-weight:500; color:var(--paper); letter-spacing:-.03em;
             font-variant-numeric:tabular-nums;}
@media (max-width:900px) {.kpis {grid-template-columns:1fr;} .kpi-mini {grid-template-columns:repeat(2, minmax(0,1fr));}}

/* ---------- sample records ---------- */
.sample-tag {display:inline-flex; align-items:center; gap:5px; padding:1px 8px 1px 6px; border-radius:999px;
             background:rgba(228,182,83,.12); color:var(--warn); border:1px dashed rgba(228,182,83,.5); font-size:.68rem;
             font-family:var(--mono); letter-spacing:.06em; text-transform:uppercase; vertical-align:middle;}
.sample-tag:before {content:''; width:6px; height:6px; background:var(--warn); border-radius:50%;}
.sample-box {border:1px dashed rgba(228,182,83,.4); background:linear-gradient(170deg, rgba(228,182,83,.07), rgba(228,182,83,.02));
             border-radius:var(--r); padding:16px 20px;}
.sample-box h4 {margin:0 0 4px 0;}
.sample-line {font-size:.9rem; line-height:1.55; color:var(--paper);}
.sample-line b {font-weight:500;}
.st-key-dash_sample {border-style:dashed !important; border-color:rgba(228,182,83,.35) !important;
                     background:linear-gradient(170deg, rgba(228,182,83,.05), rgba(228,182,83,.01)) !important;}
.st-key-dash_sample [data-testid="stExpander"] details {background:transparent !important; box-shadow:none !important;}
.guide-steps {display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; margin-top:12px;}
.guide-steps div {background:var(--glass); border:1px solid var(--line); border-radius:14px; padding:10px 12px; font-size:.84rem;
                  color:var(--mute);}
.guide-steps b {display:block; color:var(--paper); margin-bottom:2px; font-weight:500;}
.guide-steps b span {display:inline-grid; place-items:center; width:20px; height:20px; border-radius:50%; background:var(--honey);
                     color:var(--ink); font-size:.7rem; margin-right:6px;}
@media (max-width:900px) {.guide-steps {grid-template-columns:repeat(2, minmax(0,1fr));}}

/* ---------- checklist ---------- */
.check {display:flex; gap:10px; align-items:flex-start; padding:8px 0; border-bottom:1px solid var(--line); font-size:.9rem;}
.check:last-child {border-bottom:0;}
.check i {flex:none; width:18px; height:18px; border-radius:50%; border:1.5px solid rgba(244,244,245,.3); margin-top:1px;}
.check.done i {background:var(--good); border-color:var(--good); box-shadow:inset 0 0 0 3px #141416;}
.check.done span {color:var(--mute); text-decoration:line-through;}

/* ---------- candidates to review (watchlist rows) ---------- */
.rec {display:grid; grid-template-columns:36px minmax(0,1.5fr) minmax(0,1.3fr) 118px; gap:12px; align-items:center;
      padding:11px 0; border-bottom:1px solid var(--line); animation:riseIn .55s cubic-bezier(.16,1,.3,1) both;
      animation-delay:calc(var(--i) * 80ms);}
.rec:last-child {border-bottom:0;}
.rec .n {display:grid; place-items:center; width:32px; height:32px; border-radius:50%; background:rgba(244,244,245,.06);
         border:1px solid var(--line); font:500 .78rem var(--display); color:var(--paper);}
.rec .who b {display:block; color:var(--paper); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-weight:500;}
.rec .who span {font-size:.8rem; color:var(--mute);}
.rec .score {display:flex; align-items:center; gap:10px;}
.rec > div:last-child {justify-self:end;}
.rec .score b {font-family:var(--display); font-size:1.3rem; font-weight:500; color:var(--paper); letter-spacing:-.03em;
               font-variant-numeric:tabular-nums;}
@media (max-width:640px) {.rec {grid-template-columns:32px minmax(0,1fr) auto;} .rec > div:last-child {display:none;}
                          .rec .score .px {display:none;}}

/* ---------- position tiles (portfolio) ---------- */
.tile-head {display:flex; justify-content:space-between; align-items:flex-start; gap:10px;}
.tile-head b {font-family:var(--display); font-size:1.08rem; font-weight:500; letter-spacing:-.02em; color:var(--paper);}
.tile-head span.role {display:block; font-size:.8rem; color:var(--mute); margin-top:2px;}
.tile-figs {display:flex; gap:26px; margin:14px 0 4px;}
.tile-figs div {display:flex; flex-direction:column; gap:2px;}
.tile-figs span {font-family:var(--mono); font-size:.64rem; letter-spacing:.08em; text-transform:uppercase; color:var(--mute);}
.tile-figs b {font-family:var(--display); font-size:1.8rem; font-weight:500; letter-spacing:-.04em; color:var(--paper);
              font-variant-numeric:tabular-nums;}
.tile-pipe {font-size:.78rem; color:var(--mute); margin-top:2px;}

/* ---------- candidate progress line ---------- */
.pl {margin:10px 0 6px;}
.pl ol {list-style:none; display:grid; grid-template-columns:repeat(5, minmax(0,1fr)); margin:0; padding:0; position:relative;}
.pl li {position:relative; display:flex; flex-direction:column; align-items:center; gap:5px; text-align:center;
        font-size:.7rem; line-height:1.2; color:var(--mute); padding:0 2px;}
.pl li:before {content:''; position:absolute; top:10px; left:-50%; width:100%; height:2px; background:rgba(244,244,245,.1); z-index:0;}
.pl li:first-child:before {display:none;}
.pl li.done:before, .pl li.current:before {background:var(--honey);}
.pl li i {position:relative; z-index:1; display:grid; place-items:center; width:22px; height:22px; border-radius:50%;
          font:600 .68rem var(--display); font-style:normal; background:#1C1C1F; border:1.5px solid rgba(244,244,245,.18); color:var(--mute);}
.pl li.done i {background:var(--honey); border-color:var(--honey); color:#111113;}
.pl li.current i {border-color:var(--honey); color:var(--paper); box-shadow:0 0 0 4px rgba(167,139,250,.18);}
.pl li.current span {color:var(--paper); font-weight:500;}
.pl-next {margin-top:9px; font-size:.82rem; color:var(--paper); padding:7px 11px; border-radius:12px;
          background:rgba(167,139,250,.09); border:1px solid rgba(167,139,250,.22);}

/* ---------- empty states ---------- */
.empty {text-align:center; padding:22px 12px; color:var(--mute);}
.empty .glyph {display:inline-grid; grid-template-columns:repeat(5, 8px); gap:3px; margin-bottom:10px;}
.empty .glyph i {width:8px; height:8px; border-radius:2px; background:rgba(244,244,245,.1);}
.empty .glyph i.on {background:var(--honey);}
.empty b {display:block; color:var(--paper); margin-bottom:2px; font-weight:500;}

/* sidebar: Guideline and Log out look like navigation links */
[data-testid="stSidebar"] .st-key-nav_guideline button, [data-testid="stSidebar"] .st-key-side_logout button {
    justify-content:flex-start; padding:7px 12px; min-height:0; border-radius:12px !important; color:var(--mute) !important;
    font-weight:400; background:transparent !important; border:0 !important;}
[data-testid="stSidebar"] .st-key-nav_guideline button:hover, [data-testid="stSidebar"] .st-key-side_logout button:hover {
    background:rgba(244,244,245,.05) !important; color:var(--paper) !important;}
[data-testid="stSidebar"] .st-key-nav_guideline button > div, [data-testid="stSidebar"] .st-key-side_logout button > div {
    justify-content:flex-start; width:100%; gap:8px;}
[data-testid="stSidebar"] .st-key-nav_guideline button p, [data-testid="stSidebar"] .st-key-side_logout button p {color:inherit !important;
    font-size:.9rem;}
.st-key-hrh_tour_ctl {display:none !important;}
.rc-usercard {display:flex; gap:10px; align-items:center; padding:10px 8px 6px; font-size:.8rem; color:var(--mute); line-height:1.3;}
.rc-usercard b {display:block; color:var(--paper); font-weight:500; font-size:.88rem;}

/* liquid carve buttons (hrh-liquid.js draws the fill and the cursor-following bite) */
[data-liquid] {position:relative; isolation:isolate; background:transparent !important;}
[data-liquid] > .lq-svg {position:absolute; inset:0; z-index:0; overflow:visible; pointer-events:none;}
[data-liquid] > :not(.lq-svg) {position:relative; z-index:1;}

/* ---------- loading orb ---------- */
.orb-pill {display:inline-flex; align-items:center; gap:12px; padding:8px 20px 8px 8px; border-radius:999px;
           background:var(--glass); border:1px solid var(--line); color:var(--paper); font-size:.95rem; margin:6px 0 10px;
           backdrop-filter:blur(12px);}
.hrh-orb {width:44px; height:44px; border-radius:50%; display:block; position:relative;
          background:radial-gradient(circle at 50% 50%, #3B2F66 0%, #1D1830 55%, transparent 72%);
          animation:orbPulse 1.6s ease-in-out infinite;}
.hrh-orb[data-on] {background:none; animation:none;}
.hrh-orb canvas {width:44px; height:44px; display:block;}
@keyframes orbPulse {50% {transform:scale(.86); opacity:.7;}}
.orb-text i {font-style:normal; animation:orbDot 1.2s steps(1) infinite; opacity:0;}
.orb-text i:nth-child(2) {animation-delay:.2s;} .orb-text i:nth-child(3) {animation-delay:.4s;}
@keyframes orbDot {0%, 100% {opacity:0;} 30%, 80% {opacity:1;}}

/* ---------- sidebar tooltips ---------- */
.hrh-tip {position:fixed; z-index:1000080; transform:translate(-4px, -50%); max-width:260px; padding:7px 11px;
          border-radius:10px; background:#1C1C1F; border:1px solid var(--line); color:var(--paper); font-size:.8rem;
          line-height:1.35; pointer-events:none; opacity:0; transition:opacity .09s ease, transform .12s ease;
          box-shadow:0 10px 24px -12px rgba(0,0,0,.7);}
.hrh-tip.on {opacity:1; transform:translate(0, -50%); transition:opacity .14s ease, transform .16s ease;}

/* ---------- guided tour ---------- */
.hrh-tour {position:fixed; inset:0; z-index:1000100; pointer-events:auto; opacity:0; transition:opacity .3s;}
.hrh-tour.in {opacity:1;} .hrh-tour.out {opacity:0;}
.hrh-tour-shade {position:absolute; inset:0;}
.hrh-tour-spot {position:fixed; border-radius:18px; box-shadow:0 0 0 9999px rgba(4,4,5,.72), 0 0 0 2px var(--honey);
                transition:left .45s cubic-bezier(.16,1,.3,1), top .45s cubic-bezier(.16,1,.3,1),
                width .45s cubic-bezier(.16,1,.3,1), height .45s cubic-bezier(.16,1,.3,1); pointer-events:none;}
.hrh-tour.centred .hrh-tour-spot {box-shadow:0 0 0 9999px rgba(4,4,5,.78);}
.hrh-tour-tip {position:fixed; width:360px; max-width:calc(100vw - 24px); background:#141416; color:var(--paper);
               border:1px solid var(--line); border-radius:20px; padding:18px 20px 16px; box-shadow:0 24px 60px -20px rgba(0,0,0,.8);
               font-family:var(--body); line-height:1.5; font-size:.92rem;}
.hrh-tour.centred .hrh-tour-tip {left:50% !important; top:50% !important; transform:translate(-50%,-50%); width:440px;}
.hrh-tour-tip.docked {left:12px !important; right:12px; bottom:12px; top:auto !important; width:auto; transform:none !important;}
.hrh-tour-top {display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;}
.hrh-tour-count {font-family:var(--mono); font-size:.68rem; letter-spacing:.08em; text-transform:uppercase; color:var(--mute);}
.hrh-tour-pips {display:flex; gap:3px;}
.hrh-tour-pips i {width:8px; height:8px; border-radius:50%; background:rgba(244,244,245,.12); display:block; transition:background .3s;}
.hrh-tour-pips i.done {background:#6D5BB0;} .hrh-tour-pips i.on {background:var(--honey);}
.hrh-tour-tip h3 {color:var(--paper) !important; font-size:1.2rem !important; font-weight:500 !important; margin:0 0 6px !important;
                  padding:0 !important;}
.hrh-tour-tip p {margin:0 0 8px; color:#C4C4CC;}
.hrh-tour-tip b {color:var(--paper);}
.hrh-tour-actions {display:flex; justify-content:space-between; align-items:center; margin-top:12px; gap:8px;}
.hrh-tour-nav {display:flex; gap:8px;}
.hrh-tour button {font:inherit; font-size:.86rem; border-radius:999px; padding:7px 15px; cursor:pointer; border:1px solid var(--line);
                  background:transparent; color:var(--paper); transition:background .2s, color .2s;}
.hrh-tour button:hover {background:rgba(244,244,245,.06);}
.hrh-tour button:disabled {opacity:.35; cursor:default;}
.hrh-tour button.hrh-tour-next {background:var(--honey); color:var(--ink); border-color:var(--honey); font-weight:600;}
.hrh-tour button.hrh-tour-next:hover {background:#C4B5FD;}
.hrh-tour button.hrh-tour-skip {border:0; padding:7px 2px; color:var(--mute); text-decoration:underline; text-underline-offset:3px;}

/* ---------- loading wave along the top while HRH is working ---------- */
.hrh-load {position:fixed; top:0; left:0; right:0; height:3px; z-index:1000090; overflow:hidden; opacity:0;
           transition:opacity .3s; pointer-events:none; background:rgba(167,139,250,.08);}
.hrh-load.on {opacity:1;}
.hrh-load i {display:none;}
.hrh-load:before, .hrh-load:after {content:''; position:absolute; top:0; bottom:0; left:0; width:55%; border-radius:4px;
    background:linear-gradient(90deg, transparent, #6D28D9 30%, #A78BFA 55%, #C4B5FD 75%, transparent);
    box-shadow:0 0 12px rgba(167,139,250,.6); animation:loadWave 1.6s cubic-bezier(.65,0,.35,1) infinite;}
.hrh-load:after {width:30%; opacity:.7; animation-duration:2.3s; animation-delay:.5s;}
@keyframes loadWave {from {transform:translateX(-110%);} to {transform:translateX(220%);}}
[data-testid="stSpinner"] i, [data-testid="stSpinner"] svg {display:none;}
[data-testid="stSpinner"] > div {display:flex; align-items:center; gap:10px;}
[data-testid="stSpinner"] > div:before {content:''; width:6px; height:6px; border-radius:50%; background:#A78BFA;
    box-shadow:9px 0 #A78BFA, 18px 0 #A78BFA; margin-right:18px; animation:pxDots .9s steps(3) infinite;}
@keyframes pxDots {0% {box-shadow:9px 0 #2E2E33, 18px 0 #2E2E33;} 33% {box-shadow:9px 0 #A78BFA, 18px 0 #2E2E33;}
                   66% {box-shadow:9px 0 #A78BFA, 18px 0 #A78BFA;}}

/* surfaces get a honey border glow that follows the cursor (hrh-app.js sets --mx / --my) */
.hrh-card {position:relative;}
.hrh-card:before {content:''; position:absolute; inset:-1px; border-radius:inherit; padding:1px; pointer-events:none; opacity:0;
    transition:opacity .3s; background:radial-gradient(260px circle at var(--mx, 50%) var(--my, 50%), rgba(167,139,250,.55), transparent 60%);
    -webkit-mask:linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite:xor; mask-composite:exclude;}
.hrh-card:hover:before {opacity:1;}
.kpi:after {content:''; position:absolute; inset:0; pointer-events:none; opacity:0; transition:opacity .3s;
    background:radial-gradient(200px circle at var(--mx, 50%) var(--my, 50%), rgba(167,139,250,.14), transparent 70%);}
.kpi:hover:after {opacity:1;}

/* dialogs and popovers */
div[role="dialog"]:not([data-testid="stPopoverBody"]) {animation:dlgIn .38s cubic-bezier(.16,1,.3,1) both;}
@keyframes dlgIn {from {opacity:0; transform:translateY(10px) scale(.97);} to {opacity:1; transform:none;}}
[data-baseweb="popover"] > div {animation:fadeIn .2s ease both;}
@keyframes fadeIn {from {opacity:0;} to {opacity:1;}}
[data-testid="stTabPanel"] {animation:riseIn .45s cubic-bezier(.16,1,.3,1) both;}

/* page titles blur in word by word (hrh-app.js wraps the words) */
.hrh-w {display:inline-block; animation:blurIn .7s cubic-bezier(.16,1,.3,1) both; animation-delay:calc(var(--i) * 55ms);}
@keyframes blurIn {from {opacity:0; filter:blur(10px); transform:translateY(8px);} to {opacity:1; filter:none; transform:none;}}

/* in-app guidance */
[data-testid="stExpander"] .guide p {margin:0 0 8px; color:var(--mute); font-size:.9rem;}
.guide .g-row {display:grid; grid-template-columns:minmax(120px, 190px) 1fr; gap:4px 16px; padding:9px 0;
    border-top:1px solid var(--line); font-size:.88rem; line-height:1.5;}
.guide .g-row b {color:var(--paper); font-weight:500;}
.guide .g-row span {color:var(--mute);}
@media (max-width:640px) {.guide .g-row {grid-template-columns:1fr;}}
.g-note {font-size:.86rem; line-height:1.55; color:#D4D4D8; background:linear-gradient(90deg, rgba(167,139,250,.12), rgba(167,139,250,.02));
    border-left:3px solid var(--honey); border-radius:0 14px 14px 0; padding:9px 14px; margin:2px 0 12px;}
.g-note b {color:var(--paper);}

@media (prefers-reduced-motion: reduce) {* {animation:none !important; transition:none !important;}}
</style>
"""


def inject_css():
    st.html(CSS)


def esc(text):
    return html.escape(str(text))


def badge(band_name):
    return pill(band_name, BAND_COLOURS.get(band_name, '#607D8B'))


def bar(label, value, colour=None, note=None):
    """Horizontal progress bar; value 0-1 or None (shown as 'not available')."""
    colour = colour or BAR_COLOURS.get(label, theme.HONEY)
    if value is None:
        right, width = '—', 0
    else:
        right, width = f'{value * 100:.0f}%', max(0.0, min(1.0, value)) * 100
    note_html = f" <span class='ui-muted'>{esc(note)}</span>" if note else ''
    return (f"<div class='ui-bar'><div class='ui-bar-top'><span>{esc(label)}{note_html}</span><b>{right}</b></div>"
            f"<div class='ui-bar-track'><div class='ui-bar-fill' style='width:{width}%;background:{colour}'></div>"
            f"</div></div>")


def chips(items, kind=''):
    if not items:
        return "<span class='ui-muted'>none</span>"
    cls = f'ui-chip ui-chip-{kind}' if kind else 'ui-chip'
    return ' '.join(f"<span class='{cls}'>{esc(s)}</span>" for s in items)


def card(inner_html):
    st.markdown(f"<div class='ui-card'>{inner_html}</div>", unsafe_allow_html=True)


def score_card(title, subtitle, overall, band_name, bars):
    """Big overall score + band + breakdown bars. bars: list of (label, value, note)."""
    body = ''.join(bar(lbl, val, note=note) for lbl, val, note in bars)
    card(f"<h4>{esc(title)}</h4><div class='ui-muted'>{esc(subtitle)}</div>"
         f"<div style='display:flex;align-items:center;gap:12px;margin:8px 0 6px 0'>"
         f"<span class='ui-big'>{overall * 100:.0f}%</span>{badge(band_name)}</div>{body}")


def steps(labels, current):
    """Step indicator, current = index of the active step."""
    st.markdown("<div class='ui-steps'>" + ''.join(
        f"<span class='ui-step {'ui-step-on' if i == current else ''}'>{i + 1}. {esc(l)}</span>"
        for i, l in enumerate(labels)) + '</div>', unsafe_allow_html=True)


def breakdown(row):
    """Standard breakdown bars from a score_all row (dict-like)."""
    pers = row.get('personality_fit')
    pers_note = None if pers is not None else ('pending' if row.get('personality_status') == 'not taken'
                                               else 'unreliable')
    return [('Technical', row['technical'], None),
            ('Skills match', row['skill_coverage'], None),
            ('Experience', row['experience_fit'], None),
            ('Personality', pers, pers_note)]


# ---------------- workflow status ----------------
STATUS = {
    'not_requested': ('Awaiting HR decision', '#78909C'),
    'invited': ('Assessment pending', '#EF8F00'),
    'in_progress': ('Assessment in progress', '#1565C0'),
    'completed': ('Assessment completed', '#2E7D32'),
}
PENDING_COLOUR = theme.PENDING


def status_badge(status):
    label, colour = STATUS.get(status, (status, '#607D8B'))
    return pill(label, colour)


def timeline(stages):
    """stages: list of (label, state) with state in 'done' / 'current' / 'todo'."""
    icon = {'done': '✓', 'current': '●', 'todo': '○'}
    colour = {'done': theme.GOOD, 'current': theme.HONEY, 'todo': '#5E5E66'}
    parts = []
    for i, (label, state) in enumerate(stages):
        parts.append(f"<div style='flex:1;text-align:center;min-width:90px'>"
                     f"<div style='font-size:1.2rem;color:{colour[state]};font-weight:700'>{icon[state]}</div>"
                     f"<div style='font-size:.8rem;{'font-weight:700' if state == 'current' else 'opacity:.8'}'>"
                     f"{i + 1}. {esc(label)}</div></div>")
    st.markdown(f"<div class='ui-card' style='display:flex;gap:6px;flex-wrap:wrap'>{''.join(parts)}</div>",
                unsafe_allow_html=True)


def progress_line(stages, next_text=''):
    """A candidate's progress as a five-step line (done, current, still to come) with the next step underneath.
    stages: list of (label, state) with state in 'done' / 'current' / 'todo'."""
    steps = ''.join(f"<li class='{state}'><i>{'✓' if state == 'done' else i + 1}</i><span>{esc(label)}</span></li>"
                    for i, (label, state) in enumerate(stages))
    nxt = f"<div class='pl-next'>{esc(next_text)}</div>" if next_text else ''
    return f"<div class='pl'><ol aria-label='Recruitment progress'>{steps}</ol>{nxt}</div>"


def distribution(counts, total):
    """Stacked bar of band categories plus 'awaiting assessment'; counts: ordered {label: n}."""
    if total == 0:
        return "<span class='ui-muted'>No candidates yet</span>"
    segs, legend = [], []
    for label, n in counts.items():
        colour = BAND_COLOURS.get(label, PENDING_COLOUR)
        pct = n / total * 100
        if n:
            segs.append(f"<div title='{esc(label)}: {n}' style='width:{pct}%;background:{colour}'></div>")
        legend.append(f"<div style='display:flex;justify-content:space-between;font-size:.85rem;margin:3px 0'>"
                      f"<span><span style='display:inline-block;width:10px;height:10px;border-radius:3px;"
                      f"background:{colour};margin-right:6px'></span>{esc(label)}</span>"
                      f"<b>{n} <span class='ui-muted'>({pct:.0f}%)</span></b></div>")
    return (f"<div style='display:flex;height:14px;border-radius:7px;overflow:hidden;margin:8px 0 10px 0;"
            f"background:rgba(244,244,245,.08)'>{''.join(segs)}</div>{''.join(legend)}")


# ---------------- lifecycle badges (positions, applications, assessments) ----------------
def pill(label, colour):
    """Tinted status pill: readable text in the status colour on a dark wash of it."""
    colour = _DARK.get(colour, colour)
    return (f"<span class='ui-badge' style='background:{colour}1F;color:{colour};border:1px solid {colour}40'>"
            f"{esc(label)}</span>")


def job_badge(status):
    import workflow as wf
    return pill(*wf.JOB_STATUS[status])


def app_badge(status):
    import workflow as wf
    return pill(*wf.APP_STATUS[status])


def assessment_badge(status):
    import workflow as wf
    label, colour = wf.ASSESSMENT_STATUS[status]
    return pill(f'Personality: {label}', colour)


RECRUITMENT_COLOURS = {'Hired': '#2E7D32', 'Shortlisted': '#6A1B9A', 'In review': '#1565C0', 'Talent pool': '#546E7A',
                       'No open application': '#78909C', 'Archived': '#455A64'}


def recruitment_badge(label):
    return pill(label, RECRUITMENT_COLOURS.get(label, '#607D8B'))


# ---------------- pixel visualisations (always shown with the number, so they stay readable) ----------------
def px_meter(value, colour=None, cells=20, size=9):
    """A score as a row of pixels: one lit cell per 1/cells of the value; animated in sequence."""
    v = 0.0 if value is None else max(0.0, min(1.0, float(value)))
    lit = int(round(v * cells))
    colour = colour or theme.HONEY
    return (f"<span class='px' role='img' aria-label='{v * 100:.0f} percent' style='--k:{colour};--c:{size}px'>"
            + ''.join(f"<i class='on' style='--i:{i}'></i>" if i < lit else '<i></i>' for i in range(cells))
            + '</span>')


def px_row(label, value, colour=None, note=None, cells=20):
    """Label, pixel meter and the number, in one line."""
    right = '—' if value is None else f'{value * 100:.0f}%'
    note_html = f" <span class='ui-muted'>{esc(note)}</span>" if note else ''
    return (f"<div class='px-row'><span class='lbl'>{esc(label)}{note_html}</span>"
            f"{px_meter(value, colour or BAR_COLOURS.get(label), cells)}<b>{right}</b></div>")


def waffle(items):
    """One square per applicant, coloured by recommendation band. items: list of (label, colour, tooltip)."""
    if not items:
        return ''
    return "<div class='waffle'>" + ''.join(
        f"<i title='{esc(tip)}' aria-label='{esc(tip)}' style='background:{colour};--i:{i}'></i>"
        for i, (_, colour, tip) in enumerate(items)) + '</div>'


def legend(entries):
    return "<div class='legend'>" + ''.join(
        f"<span><i style='background:{c}'></i>{esc(label)} <b>{n}</b></span>" for label, c, n in entries) + '</div>'


def kpi(label, value, help_text, i=0, meter=None, colour=theme.HONEY, note=''):
    """Dashboard figure: label with a terminology tooltip, a counting number and an optional pixel meter."""
    meter_html = px_meter(meter, colour, cells=14, size=7) if meter is not None else ''
    return (f"<div class='kpi' style='--i:{i}' title='{esc(help_text)}'><div class='kpi-top'><span>{esc(label)}</span>"
            f"</div>"
            f"<div class='kpi-num px-count' data-to='{int(value)}'>{int(value)}</div>{meter_html}"
            f"{f'<div class=kpi-note>{esc(note)}</div>' if note else ''}</div>")


def sample_tag():
    return "<span class='sample-tag' title='Practice record for the guide. Not counted in figures or exports.'>Sample</span>"


def empty_state(title, text):
    glyph = ''.join(f"<i class='{'on' if k in (6, 8, 12, 16, 17, 18) else ''}'></i>" for k in range(25))
    return f"<div class='empty'><div class='glyph'>{glyph}</div><b>{esc(title)}</b>{esc(text)}</div>"


def hero_art(seed=7, cols=12, rows=8):
    """Decorative pixel field for the dashboard header (deterministic)."""
    import random
    rnd = random.Random(seed)
    cells = []
    for k in range(cols * rows):
        x = k % cols
        p = rnd.random() * (0.35 + x / cols)
        cls = 'hi' if p > .78 else ('' if p > .45 else 'dim')
        cells.append(f"<i class='{cls}' style='--i:{k}'></i>")
    return f"<div class='art' aria-hidden='true'>{''.join(cells)}</div>"


def skill_pixels(matched, missing):
    """Skill profile against the job: one pixel per job skill, filled when found in the resume."""
    total = len(matched) + len(missing)
    if not total:
        return ''
    cells = ''.join(f"<i class='on' title='{esc(s)}: found' style='--i:{i};background:#2F7D5B'></i>"
                    for i, s in enumerate(matched))
    cells += ''.join(f"<i title='{esc(s)}: not found' style='--i:{len(matched) + i};background:#F1DCD8;"
                     f"box-shadow:inset 0 0 0 1px #D9A79F'></i>" for i, s in enumerate(missing))
    return (f"<div style='font-size:.85rem;color:#44525A'><b style='color:#26323A'>Skill profile</b> · "
            f"{len(matched)} of {total} job skills found</div><div class='waffle'>{cells}</div>"
            + legend([('Found', '#2F7D5B', len(matched)), ('Not found', '#E9C3BC', len(missing))]))


# ---------------- loading orb (a rotating sphere of dots, drawn by hrh-app.js; CSS pulse without scripts) ----------
class _Orb:
    def __init__(self, text):
        self.ph = st.empty()
        self.update(text)

    def update(self, text):
        self.ph.html(f"<div class='orb-pill' role='status' aria-live='polite'><span class='hrh-orb' aria-hidden='true'>"
                     f"</span><span class='orb-text'>{esc(text)}<i>.</i><i>.</i><i>.</i></span></div>")


class orb:
    """with ui.orb('Reading resumes') as o: ... o.update('Reading cv.pdf') — the orb disappears when the work ends."""

    def __init__(self, text):
        self.text = text

    def __enter__(self):
        self.o = _Orb(self.text)
        return self.o

    def __exit__(self, *exc):
        self.o.ph.empty()
        return False
