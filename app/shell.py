"""The signed-in workspace frame: sidebar navigation, top bar with the user and company, profile menu, logout,
and the guided tour (Guideline) that first-time HR users see once."""
import json
import secrets

import streamlit as st
import streamlit.components.v1 as components

import auth
import session
import ui
from landing import wordmark
from nav import P

ss = st.session_state
NAV = [
    ('Recruitment', [
        ('dashboard', 'Dashboard', ':material/space_dashboard:', 'Overview: figures, tasks and top recommendations'),
        ('jobs', 'Job positions', ':material/work:', 'Create and manage job descriptions and position status'),
        ('add', 'Upload resumes', ':material/upload_file:', 'Add candidates from resumes and run the resume analysis'),
        ('candidates', 'Candidates', ':material/groups:', 'Search every candidate, their status and next action'),
        ('ranking', 'Rankings & results', ':material/leaderboard:', 'Ranked applicants and recommendations per position'),
        ('insights', 'Insights & analytics', ':material/insights:',
         'Charts for planning: positions, skills, hiring funnel and the IT talent market'),
        ('archive', 'Archive', ':material/inventory_2:', 'Archived positions and candidates (restore or delete)'),
    ]),
    ('Help', [
        ('about', 'How it works', ':material/help:', 'How scores are calculated, statuses and data rules'),
    ]),
]
BOTTOM = [('settings', 'Settings', ':material/tune:', 'Recruitment settings, sample data and Excel import'),
          ('account', 'Account', ':material/manage_accounts:', 'Your profile, company and password')]
SUBTITLE = {'dashboard': "Here's your recruitment overview"}
TOUR_DONE, TOUR_SKIP = 'tour_done_btn', 'tour_skip_btn'


def assets():
    """Loads the workspace script (tour, tooltips, page transitions, loading bar, counters) into the page once."""
    tips = {key: desc for _, items in NAV for key, _, _, desc in items}
    tips.update({key: desc for key, _, _, desc in BOTTOM})
    tips['guideline'] = 'Replay the step-by-step guide to HRH'
    components.html(f"""<script>
    (function () {{
      var P = window.parent, D = P.document;
      P.HRH_TIPS = {json.dumps(tips)};
      if (P.HRH_APP || D.getElementById('hrh-app-js')) return;
      var s = D.createElement('script'); s.id = 'hrh-app-js'; s.src = 'app/static/js/hrh-app.js?v=16';
      D.body.appendChild(s);
    }})();</script>""", height=0)


def tour_steps(user):
    name = ui.esc(first_name(user['full_name']))
    side = '[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][href$="{}"]'
    return [
        {'title': f'Welcome to HRH, {name}',
         'body': '<p>HRH helps you shortlist IT candidates. It reads each resume, compares it with the job, adds a '
                 'short personality questionnaire, and <b>explains every score</b>.</p><p>You always make the final '
                 'decision. This guide takes about one minute.</p>', 'target': []},
        {'title': 'Your dashboard',
         'body': '<p>The figures count <b>real records only</b>. Tasks that need you appear underneath, with one '
                 'button to open each list.</p>', 'target': ['.st-key-dash_kpis']},
        {'title': 'Candidate management',
         'body': '<p><b>Candidates</b> lists everyone with their progress and next step. Search by name or skill, '
                 'edit details, or remove a record (removing can be undone from the Archive).</p>',
         'target': [side.format('candidates')]},
        {'title': 'Job positions',
         'body': '<p>Create a position from a job description and pick the IT role template, or <b>none of these</b> '
                 'to rank on the technical score only.</p>',
         'target': [side.format('jobs')]},
        {'title': 'Candidate evaluation',
         'body': '<p><b>Upload resumes</b> and confirm the scan to get an instant resume match. Then copy the '
                 'questionnaire link for the candidate. The <b>final evaluation</b> combines both.</p>',
         'target': [side.format('add'), '.st-key-dash_actions']},
        {'title': 'Results and recommendations',
         'body': '<p>Each candidate gets a score and a band: <b>Strong</b>, <b>Good</b>, <b>Review</b> or '
                 '<b>Low match</b>. Open a candidate to see why: the factors behind the ML score, matched and missing '
                 'skills, and suggested interview questions.</p>',
         'target': [side.format('ranking')]},
        {'title': "You're ready",
         'body': '<p>Replay this guide any time from <b>Guideline</b> in the sidebar.</p>',
         'target': ['.st-key-nav_guideline']},
    ]


def tour_controls(user):
    """Hidden buttons the tour clicks when it ends, so the result is stored for this HR user."""
    with st.container(key='hrh_tour_ctl'):
        if st.button('tour done', key=TOUR_DONE):
            auth.set_onboarding(session.raw(), user['id'], 'completed')
            st.toast('Guide completed. Find it again under Guideline in the sidebar.', icon=':material/check_circle:')
        if st.button('tour skipped', key=TOUR_SKIP):
            auth.set_onboarding(session.raw(), user['id'], 'skipped')
            st.toast('Guide skipped. You can open it any time from Guideline in the sidebar.', icon=':material/info:')


def start_tour():
    ss['tour_requested'] = True
    st.switch_page(P['dashboard'])


def maybe_tour(user):
    """Called at the end of the dashboard: starts the guide on a first visit, or when Guideline was clicked."""
    requested = ss.pop('tour_requested', False)
    first = not user.get('onboarding_status') and not ss.get('tour_auto_shown')
    if not (requested or first):
        return
    ss['tour_auto_shown'] = True
    nonce = secrets.token_hex(4)
    cfg = json.dumps({'id': nonce, 'steps': tour_steps(user), 'done': f'.st-key-{TOUR_DONE} button',
                      'skip': f'.st-key-{TOUR_SKIP} button'})
    components.html(f"""<script>
    (function wait(n) {{
      var P = window.parent;
      if (P.HRH_APP) {{ setTimeout(function () {{ P.HRH_APP.tour({cfg}); }}, 450); return; }}
      if (n < 80) setTimeout(function () {{ wait(n + 1); }}, 100);
    }})(0);</script>""", height=0)


def initials(name):
    parts = [p for p in str(name).split() if p]
    return ''.join(p[0] for p in parts[:2]).upper() or '?'


def first_name(name):
    return str(name).split()[0] if str(name).split() else name


def open_account(section):
    ss['account_section'] = section
    st.switch_page(P['account'])


def unfinished_work():
    items = []
    if ss.get('staged'):
        items.append(f"{len(ss['staged'])} uploaded resume(s) that have not been analysed")
    if ss.get('q_stage') == 'questions':
        items.append('an open questionnaire page (answers on earlier pages are already saved)')
    return items


@st.dialog('Log out?')
def dlg_logout(items):
    st.markdown('You still have ' + ' and '.join(items) + '. Logging out discards what has not been saved.')
    a, b = st.columns(2)
    if a.button('Log out', type='primary', use_container_width=True):
        do_logout()
    if b.button('Stay signed in', use_container_width=True):
        st.rerun()


def do_logout():
    session.sign_out()
    ss['auth_notice'] = 'You have been logged out.'
    st.switch_page(P['login'])


def logout():
    items = unfinished_work()
    if items:
        dlg_logout(items)
    else:
        do_logout()


def active_css(page_key):
    """The current page's link gets the purple pill (Streamlit marks it only with a generated class name)."""
    if page_key not in P:
        return ''
    path = P[page_key].url_path
    sel = f'[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][href="{path}"][href="{path}"]'
    return (f'<style>{sel} {{background:linear-gradient(90deg, rgba(167,139,250,.24), rgba(167,139,250,.06)) !important;'
            f'box-shadow:inset 0 0 0 1px rgba(167,139,250,.3) !important;}}'
            f'{sel} p, {sel} span {{color:#F4F4F5 !important;}}'
            f'{sel} [data-testid="stIconMaterial"] {{color:#A78BFA !important;}}</style>')


def sidebar(user, page_key=None):
    """Rounded dark panel: logo, icon + label navigation, and Settings / Account / Log out pinned at the bottom."""
    with st.sidebar:
        assets()
        if page_key:
            st.html(active_css(page_key))
        st.html(f"<div class='rc-brand'>{wordmark('#FFFFFF')}</div>")
        for group, items in NAV:
            st.html(f"<div class='rc-nav-group'>{group}</div>")
            for key, label, icon, desc in items:
                st.page_link(P[key], label=label, icon=icon)
            if group == 'Help' and st.button('Guideline', icon=':material/explore:', key='nav_guideline',
                                             type='tertiary', use_container_width=True):
                start_tour()
        with st.container(key='side_bottom'):
            for key, label, icon, desc in BOTTOM:
                st.page_link(P[key], label=label, icon=icon)
            st.html(f"<div class='rc-usercard'><span class='rc-avatar'>{ui.esc(initials(user['full_name']))}</span>"
                    f"<div><b>{ui.esc(user['full_name'])}</b>{ui.esc(user['company_name'])}<br>"
                    f"{'Company administrator' if user['role'] == 'admin' else 'HR user'}</div></div>")
            if st.button('Log out', icon=':material/logout:', key='side_logout', use_container_width=True,
                         type='tertiary'):
                logout()


def topbar(user, page_key=None):
    """Welcome line, search, guide and help buttons, and the profile menu. Returns a submitted search, if any."""
    tips = {key: desc for _, items in NAV for key, _, _, desc in items}
    tips.update({key: desc for key, _, _, desc in BOTTOM})
    sub = SUBTITLE.get(page_key) or f"{user['company_name']} · HR workspace"
    query = None
    with st.container(key='topbar'):
        left, mid, icons, right = st.columns([3.1, 2.4, 0.9, 1.9], vertical_alignment='center')
        left.html(f"<div class='rc-top'><span class='hello'>Welcome back, {ui.esc(first_name(user['full_name']))}"
                  f"</span><span class='co'>{ui.esc(sub)}</span></div>")
        with mid.container(key='top_search'):
            with st.form('top_search_form', clear_on_submit=True, border=False, enter_to_submit=True):
                q = st.text_input('Search candidates or positions', placeholder='Search candidates or positions',
                                  label_visibility='collapsed', icon=':material/search:')
                if st.form_submit_button('Search', key='top_search_go') and q.strip():
                    query = q.strip()
        with icons.container(key='top_icons', horizontal=True, gap='small'):
            if st.button('', icon=':material/explore:', key='top_tour', help='Guideline: replay the guided tour'):
                start_tour()
            if st.button('', icon=':material/help:', key='top_help', help='How it works'):
                st.switch_page(P['about'])
        with right.container(key='top_user'):
            with st.popover(f"{first_name(user['full_name'])} · {user['company_name']}",
                            icon=':material/account_circle:', use_container_width=True):
                st.html(f"<div style='line-height:1.45'><b>{ui.esc(user['full_name'])}</b><br>"
                        f"<span class='ui-muted'>{ui.esc(user['email'])}</span><br>"
                        f"<span class='ui-muted'>{ui.esc(user['company_name'])} · "
                        f"{'Company administrator' if user['role'] == 'admin' else 'HR user'}</span></div>")
                if st.button('My account', icon=':material/manage_accounts:', key='pm_account',
                             use_container_width=True, type='tertiary'):
                    open_account('Profile')
                if st.button('Log out', icon=':material/logout:', key='pm_logout', use_container_width=True):
                    logout()
    return query
