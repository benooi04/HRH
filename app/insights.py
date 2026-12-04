"""Insights & analytics page: charts that help a company plan its hiring.

Tab "Our recruitment"  - the company's own positions, candidates, scores and decisions.
Tab "IT talent market" - aggregates of 78,267 real IT CVs and 47,129 job posts (Djinni, 2020-2023), prepared by
                         notebooks/10_market_insights.ipynb and stored in models/market_insights.json.
Charts only describe; they never change a candidate's score or decision.
"""
import json
from collections import Counter
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import ui

ROOT = Path(__file__).resolve().parents[1]
MARKET_FILE = ROOT / 'models' / 'market_insights.json'
BANDS = ['Strong match', 'Good match', 'Review', 'Low match', 'Awaiting assessment']
BAND_RANGE = [ui.BAND_COLOURS['Strong match'], ui.BAND_COLOURS['Good match'], ui.BAND_COLOURS['Review'],
              ui.BAND_COLOURS['Low match'], '#5E5E66']
TRAIT_NAMES = {'EXT': 'Extraversion', 'EST': 'Emotional Stability', 'AGR': 'Agreeableness',
               'CSN': 'Conscientiousness', 'OPN': 'Openness'}
BLUE, AMBER, RED, TEAL = ui.theme.HONEY, ui.theme.WARN, ui.theme.LOW, '#93C5B5'


@st.cache_data(show_spinner=False)
def load_market():
    if not MARKET_FILE.exists():
        return None
    return json.loads(MARKET_FILE.read_text(encoding='utf-8'))


def _chart(c, height=None):
    if height:
        c = c.properties(height=height)
    st.altair_chart(c.configure_view(strokeWidth=0).configure_axis(labelFontSize=12, titleFontSize=12),
                    use_container_width=True)


def _insight(text):
    st.html(f"<div class='g-note'>{text}</div>")


def market_availability(job_skills, sample, role=None):
    """Share of the market candidates of the position's role (sample of real CVs) whose skills cover at least half
    of the position's skills - the coverage that earns full marks in the technical score."""
    need = set(job_skills)
    pool = [cv for cv in sample if cv['role'] == role] or sample
    if not need or not pool:
        return None
    half = len(need) / 2
    return sum(1 for cv in pool if len(need & set(cv['skills'])) >= half) / len(pool)


def _side_colours(domain):
    """Candidates/CVs always blue, jobs always amber, whatever the order of the labels."""
    return alt.Scale(domain=domain, range=[BLUE if ('CV' in d or 'andidate' in d) else AMBER for d in domain])


# ====================================================================== tab 1: the company's own recruitment
def company_tab(cands, jobs, apps, scores, job_skills, cand_skills, percentiles, is_final, market):
    """cands/jobs/apps: records already filtered by the sample toggle. scores: score matrix (candidate x position).
    job_skills: {job id: [skills]}; cand_skills: {candidate id: [skills]}; percentiles: {candidate id: {trait: pct}}."""
    if not jobs or not cands:
        st.html(ui.empty_state('Not enough data yet', 'The charts need at least one position and one candidate.'))
        return
    by_c, by_j = {c['id']: c for c in cands}, {j['id']: j for j in jobs}
    title = {j['id']: j['title'] for j in jobs}
    app_rows = [a for a in apps if a['candidate_id'] in by_c and a['job_id'] in by_j]
    s = scores.set_index(['candidate_id', 'job_id']) if len(scores) else None

    # ---- key figures
    n_final = sum(1 for c in cands if is_final(c))
    short = sum(1 for a in app_rows if a['status'] in ('shortlisted', 'hired'))
    hired = sum(1 for a in app_rows if a['status'] == 'hired')
    st.html("<div class='kpis'>" + ''.join([
        ui.kpi('Positions', len(jobs), 'Positions included in these charts.', 0),
        ui.kpi('Candidates', len(cands), 'Candidates in the talent pool (archived ones excluded).', 1),
        ui.kpi('Applications', len(app_rows), 'Candidate-position applications.', 2),
        ui.kpi('Assessed', n_final, 'Candidates with a completed personality assessment (final evaluation).', 3),
        ui.kpi('Shortlisted or hired', short, f'Applications shortlisted or hired ({hired} hired).', 4)]) + '</div>')

    # ---- 1. applicants and bands per position
    st.markdown('#### Which positions attract the strongest candidates?')
    rows = []
    for a in app_rows:
        c = by_c[a['candidate_id']]
        band = 'Awaiting assessment'
        if is_final(c) and s is not None and (c['id'], a['job_id']) in s.index:
            band = s.loc[(c['id'], a['job_id']), 'band']
        rows.append({'Position': title[a['job_id']], 'Band': band})
    if rows:
        df = pd.DataFrame(rows)
        agg = df.groupby(['Position', 'Band']).size().reset_index(name='Applicants')
        agg['order'] = agg['Band'].map(BANDS.index)
        order = list(df['Position'].value_counts().index)
        _chart(alt.Chart(agg).mark_bar().encode(
            y=alt.Y('Position:N', sort=order, title=None, axis=alt.Axis(labelLimit=260)),
            x=alt.X('Applicants:Q', title='Applicants', axis=alt.Axis(tickMinStep=1)),
            color=alt.Color('Band:N', scale=alt.Scale(domain=BANDS, range=BAND_RANGE), title=None,
                            legend=alt.Legend(orient='bottom')),
            tooltip=['Position', 'Band', 'Applicants']), height=150 + 48 * len(order))
        top = df[df['Band'].isin(['Strong match', 'Good match'])]['Position'].value_counts()
        if len(top):
            _insight(f"<b>{top.index[0]}</b> has the most Strong or Good matches ({int(top.iloc[0])}). "
                     'Positions with many "Awaiting assessment" candidates need questionnaire invitations before HR can '
                     'compare final results.')
    else:
        st.caption('No applications yet.')

    # ---- 2. where the talent pool fits best
    st.markdown('#### Which positions does the talent pool fit best?')
    if s is not None and len(jobs) > 1:
        best = scores.loc[scores.groupby('candidate_id')['technical'].idxmax(), ['candidate_id', 'job_id', 'technical']]
        best['Position'] = best['job_id'].map(title)
        best['Technical band'] = pd.cut(best['technical'], [-1, 0.5, 0.7, 0.85, 2],
                                        labels=['Low match', 'Review', 'Good match', 'Strong match']).astype(str)
        agg = best.groupby(['Position', 'Technical band']).size().reset_index(name='Candidates')
        agg['order'] = agg['Technical band'].map(BANDS.index)
        order = list(best['Position'].value_counts().index)
        _chart(alt.Chart(agg).mark_bar().encode(
            y=alt.Y('Position:N', sort=order, title=None, axis=alt.Axis(labelLimit=260)),
            x=alt.X('Candidates:Q', title='Candidates whose best technical fit is this position',
                    axis=alt.Axis(tickMinStep=1)),
            color=alt.Color('Technical band:N', scale=alt.Scale(domain=BANDS[:4], range=BAND_RANGE[:4]), title=None,
                            legend=alt.Legend(orient='bottom')),
            tooltip=['Position', 'Technical band', 'Candidates']),
            height=150 + 48 * len(order))
        _insight('Each candidate is counted once, at the position with their highest technical score, including '
                 'positions they did not apply for. This shows where the existing pool could be re-used before '
                 'advertising again.')
    else:
        st.caption('Needs at least two positions.')

    # ---- 3. skills in short supply among the company's candidates
    st.markdown("#### Which required skills are rare among our candidates?")
    pool = [set(v) for v in cand_skills.values()]
    need = Counter()
    for jid, sk in job_skills.items():
        for k in set(sk):
            need[k] += 1
    if pool and need:
        rare = pd.DataFrame([{'Skill': k, 'Positions needing it': n,
                              'Candidates who have it (%)': round(100 * sum(k in p for p in pool) / len(pool), 1)}
                             for k, n in need.items()])
        rare = rare.sort_values(['Candidates who have it (%)', 'Positions needing it'], ascending=[True, False]).head(12)
        _chart(alt.Chart(rare).mark_bar(color=RED).encode(
            y=alt.Y('Skill:N', sort=list(rare['Skill']), title=None, axis=alt.Axis(labelOverlap=False, labelLimit=220)),
            x=alt.X('Candidates who have it (%):Q', scale=alt.Scale(domain=[0, 100])),
            tooltip=['Skill', 'Positions needing it', 'Candidates who have it (%)']), height=26 * len(rare) + 40)
        zero = rare[rare['Candidates who have it (%)'] == 0]['Skill'].tolist()
        _insight('Skills the positions ask for, ordered from the rarest in the talent pool. '
                 + (f"No candidate lists <b>{', '.join(zero[:5])}</b>: candidates for these skills must come from "
                    'new sourcing or training.' if zero else 'Low bars point to skills worth targeting in job ads or '
                    'training.'))

    # ---- 4. hiring funnel
    st.markdown('#### Hiring funnel')
    final_apps = sum(1 for a in app_rows if is_final(by_c[a['candidate_id']]))
    funnel = pd.DataFrame({'Stage': ['Applied', 'Final evaluation', 'Shortlisted or hired', 'Hired'],
                           'Applications': [len(app_rows), final_apps, short, hired]})
    a_, b_ = st.columns([3, 2])
    with a_:
        _chart(alt.Chart(funnel).mark_bar(color=BLUE).encode(
            y=alt.Y('Stage:N', sort=None, title=None, axis=alt.Axis(labelLimit=200)), x=alt.X('Applications:Q', axis=alt.Axis(tickMinStep=1)),
            tooltip=['Stage', 'Applications']), height=170)
    with b_:
        rate = (final_apps / len(app_rows) * 100) if app_rows else 0
        st.metric('Assessment completion', f'{rate:.0f}%', help='Share of applications whose candidate has completed '
                  'the personality assessment.')
        st.metric('Rejected or withdrawn', sum(1 for a in app_rows if a['status'] in ('rejected', 'withdrawn')))

    # ---- 6. position health and market availability
    st.markdown('#### Position overview and talent availability')
    sample = (market or {}).get('cv_skill_sample') or []
    table = []
    for j in jobs:
        ja = [a for a in app_rows if a['job_id'] == j['id']]
        tech = [float(s.loc[(a['candidate_id'], j['id']), 'technical']) for a in ja
                if s is not None and (a['candidate_id'], j['id']) in s.index]
        missing = Counter(k for a in ja for k in set(job_skills.get(j['id'], [])) - set(cand_skills.get(a['candidate_id'], [])))
        avail = market_availability(job_skills.get(j['id'], []), sample, j['role'])
        table.append({'Position': j['title'], 'Status': j['status'], 'Applicants': len(ja),
                      'Average technical': round(sum(tech) / len(tech), 2) if tech else None,
                      'Most often missing skills': ', '.join(k for k, _ in missing.most_common(3)) or '-',
                      'Market availability': avail})
    tdf = pd.DataFrame(table)
    st.dataframe(tdf, hide_index=True, use_container_width=True, column_config={
        'Average technical': st.column_config.ProgressColumn(min_value=0, max_value=1, format='%.2f'),
        'Market availability': st.column_config.ProgressColumn(
            min_value=0, max_value=1, format='percent',
            help='Estimated share of market candidates of this role whose skills cover at least half of this '
                 'position\'s skills (sample of 10,000 real IT CVs).')})
    known = tdf.dropna(subset=['Market availability'])
    if len(known):
        hard = known.sort_values('Market availability').iloc[0]
        role = next(j['role'] for j in jobs if j['title'] == hard['Position'])
        _insight(f"<b>{hard['Position']}</b> is the hardest to fill: only {hard['Market availability']:.1%} of "
                 f"{role} candidates in the market have at least half of its skills. Expect fewer qualified "
                 'applicants and a longer search, or consider marking some skills as nice-to-have.')


# ====================================================================== tab 2: the IT talent market
def market_tab(market):
    if not market:
        st.info('Market data is not available. Run notebooks/10_market_insights.ipynb to create '
                'models/market_insights.json.')
        return
    st.caption(f"{market['source']}. {market['n_cvs']:,} CVs and {market['n_jobs']:,} job posts, "
               f"{market['period']}. Market context for planning; it does not affect any candidate's score.")

    st.markdown('#### Which IT roles are hardest to hire for?')
    sd = pd.DataFrame(market['supply_demand'])
    long = sd.melt(id_vars=['role', 'cvs_per_job'], value_vars=['cvs', 'jobs'], var_name='Side', value_name='Count')
    long['Side'] = long['Side'].map({'cvs': 'Candidates (CVs)', 'jobs': 'Job posts'})
    a_, b_ = st.columns([3, 2])
    with a_:
        SIDES = list(long['Side'].unique())
        _chart(alt.Chart(long).mark_bar().encode(
            y=alt.Y('role:N', title=None, sort=list(sd['role'])), yOffset='Side:N', x=alt.X('Count:Q'),
            color=alt.Color('Side:N', scale=_side_colours(sorted(SIDES)), title=None, legend=alt.Legend(orient='bottom')),
            tooltip=['role', 'Side', alt.Tooltip('Count:Q', format=',')]), height=300)
    with b_:
        _chart(alt.Chart(sd).mark_bar(color=TEAL).encode(
            y=alt.Y('role:N', title=None, sort='x'), x=alt.X('cvs_per_job:Q', title='Candidates per job post'),
            tooltip=['role', 'cvs_per_job']), height=300)
    rare = sd.sort_values('cvs_per_job').iloc[0]
    _insight(f"<b>{rare['role']}</b> has the fewest candidates per job post ({rare['cvs_per_job']:.1f}): the market "
             'is competitive for this role, so good candidates should be contacted quickly.')

    st.markdown('#### Skills employers ask for vs skills candidates have')
    td = pd.DataFrame(market['top_demand']).head(15)
    tl = td.melt(id_vars=['skill'], value_vars=['job_share', 'cv_share'], var_name='Side', value_name='Share')
    tl['Side'] = tl['Side'].map({'job_share': 'Job posts asking for it', 'cv_share': 'CVs listing it'})
    a_, b_ = st.columns(2)
    with a_:
        SIDES = list(tl['Side'].unique())
        _chart(alt.Chart(tl).mark_bar().encode(
            y=alt.Y('skill:N', title=None, sort=list(td['skill'])), yOffset='Side:N',
            x=alt.X('Share:Q', axis=alt.Axis(format='%')),
            color=alt.Color('Side:N', scale=_side_colours(sorted(SIDES)), title=None, legend=alt.Legend(orient='bottom')),
            tooltip=['skill', 'Side', alt.Tooltip('Share:Q', format='.1%')]), height=430)
        st.caption('The 15 most requested skills.')
    with b_:
        sc = pd.DataFrame(market['scarce']).head(12)
        _chart(alt.Chart(sc).mark_bar(color=RED).encode(
            y=alt.Y('skill:N', title=None, sort='-x'), x=alt.X('scarcity:Q', title='Job share ÷ CV share'),
            tooltip=['skill', alt.Tooltip('job_share:Q', format='.1%', title='job posts'),
                     alt.Tooltip('cv_share:Q', format='.1%', title='CVs'), 'scarcity']), height=430)
        st.caption('Scarcest skills: asked for more often than candidates offer them (above 1).')
    top = sc.iloc[0]
    _insight(f"<b>{top['skill']}</b> is the scarcest skill: {top['job_share']:.1%} of job posts ask for it but only "
             f"{top['cv_share']:.1%} of CVs list it. Scarce skills are good candidates for training budgets or "
             'for marking as "nice to have" instead of must-have.')

    st.markdown('#### One role in detail')
    roles = sorted(market['top_skills_per_role'])
    role = st.selectbox('Role', roles, key='mkt_role')
    a_, b_ = st.columns(2)
    with a_:
        rs = pd.DataFrame(market['top_skills_per_role'][role])
        rl = rs.melt(id_vars=['skill'], value_vars=['job_share', 'cv_share'], var_name='Side', value_name='Share')
        rl['Side'] = rl['Side'].map({'job_share': 'Job posts', 'cv_share': 'CVs'})
        SIDES = list(rl['Side'].unique())
        _chart(alt.Chart(rl).mark_bar().encode(
            y=alt.Y('skill:N', title=None, sort=list(rs['skill'])), yOffset='Side:N',
            x=alt.X('Share:Q', axis=alt.Axis(format='%')),
            color=alt.Color('Side:N', scale=_side_colours(sorted(SIDES)), title=None, legend=alt.Legend(orient='bottom')),
            tooltip=['skill', 'Side', alt.Tooltip('Share:Q', format='.1%')]), height=320)
        st.caption('Top skills in this role\'s job posts, and how often candidates of this role list them.')
    with b_:
        ex = market['experience'][role]
        el = pd.DataFrame({'Years': ex['buckets'] * 2, 'Share': ex['jobs'] + ex['cvs'],
                           'Side': ['Jobs ask for'] * len(ex['buckets']) + ['Candidates have'] * len(ex['buckets'])})
        SIDES = list(el['Side'].unique())
        _chart(alt.Chart(el).mark_bar().encode(
            x=alt.X('Years:N', sort=ex['buckets'], title='Years of experience'), xOffset='Side:N',
            y=alt.Y('Share:Q', axis=alt.Axis(format='%'), title=None),
            color=alt.Color('Side:N', scale=_side_colours(sorted(SIDES)), title=None, legend=alt.Legend(orient='bottom')),
            tooltip=['Years', 'Side', alt.Tooltip('Share:Q', format='.1%')]), height=320)
        st.caption(f"Median: jobs ask for {ex['job_median']:g} years; candidates have {ex['cv_median']:g} years.")

    st.markdown('#### Demand trend and English level')
    a_, b_ = st.columns([3, 2])
    with a_:
        tr = market['trend']
        tdf = pd.DataFrame([{'Quarter': q, 'Role': r, 'Job posts': n}
                            for r, vals in tr['roles'].items() for q, n in zip(tr['quarters'], vals)])
        _chart(alt.Chart(tdf).mark_line(point=True).encode(
            x=alt.X('Quarter:N', title=None, axis=alt.Axis(labelAngle=-45)), y=alt.Y('Job posts:Q'),
            color=alt.Color('Role:N', title=None, legend=alt.Legend(orient='bottom', columns=3)),
            tooltip=['Quarter', 'Role', 'Job posts']), height=320)
        ch = market['yearly_change']
        best = max(ch['pct'], key=ch['pct'].get)
        st.caption(f"Change in job posts {ch['from']} → {ch['to']}: " +
                   ', '.join(f"{r} {v:+.0f}%" for r, v in sorted(ch['pct'].items(), key=lambda x: -x[1])) +
                   '. A past trend, not a forecast.')
    with b_:
        en = market['english']
        edf = pd.DataFrame({'Level': en['levels'] * 2, 'Share': en['jobs'] + en['cvs'],
                            'Side': ['Jobs require'] * len(en['levels']) + ['Candidates have'] * len(en['levels'])})
        SIDES = list(edf['Side'].unique())
        _chart(alt.Chart(edf).mark_bar().encode(
            y=alt.Y('Level:N', sort=en['levels'], title=None), yOffset='Side:N', x=alt.X('Share:Q', axis=alt.Axis(format='%')),
            color=alt.Color('Side:N', scale=_side_colours(sorted(SIDES)), title=None, legend=alt.Legend(orient='bottom')),
            tooltip=['Level', 'Side', alt.Tooltip('Share:Q', format='.1%')]), height=320)
    _insight(f"Demand grew most for <b>{best}</b> ({ch['pct'][best]:+.0f}% from {ch['from']} to {ch['to']}). "
             'Salary is not shown: the job posts in the data carry no salary information.')
