"""IT Recruitment Decision Support System (Streamlit).

Run from the project folder:  streamlit run app/app.py

Lifecycle (rules enforced in db.py / workflow.py):
  Position:    Draft -> Active <-> On hold -> Closed -> Archived (Closed -> Active = reopen)
  Application: In review -> Shortlisted -> Hired;  In review/Shortlisted -> Rejected / Withdrawn;  reopen with reason
  Personality: Not requested -> Invitation sent -> In progress -> Completed  (+ Expired, Cancelled, resend, retake)
  Candidate:   Active <-> Archived -> permanent deletion (from the Archive only)
The final evaluation exists only once the personality assessment is completed.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote, urlparse

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'app'))

import auth
import auth_pages
import db
import excel_sync
import guides
import insights
import landing
import nav
import samples
import session
import shell
import ui
import workflow as wf
from engine import ROLES, TECHNICAL_ONLY, Engine
from personality import ITEMS
from resume_parser import extract_profile, read_resume
from scoring import BANDS, TECH_WEIGHT_RANGE

st.set_page_config(page_title='HRH | HR Helper', page_icon=str(ROOT / 'app' / 'static' / 'hrh_icon.png'), layout='wide')

ENGLISH = {'Not stated': -1, 'No English': 0, 'Basic': 1, 'Pre-intermediate': 2, 'Intermediate': 3,
           'Upper-intermediate': 4, 'Fluent': 5}
ENGLISH_NAME = {v: k for k, v in ENGLISH.items()}
EDUCATION = ['Not stated', 'Diploma', "Bachelor's", "Master's", 'PhD']
SCALE = {1: 'Disagree', 2: 'Slightly disagree', 3: 'Neutral', 4: 'Slightly agree', 5: 'Agree'}
QUESTION_ORDER = [f'{t}{i}' for i in range(1, 11) for t in ['EXT', 'AGR', 'CSN', 'EST', 'OPN']]
PER_PAGE = 10
POOL = 'Talent pool (no specific position)'
STAGES = ['Resume analysed', 'Personality decision', 'Personality assessment', 'Final evaluation', 'Recruitment decision']
DUP_CHOICES = ['Add as a new candidate', "Replace the existing candidate's resume", 'Skip this resume']
ss = st.session_state


# ================================================================== data helpers
@st.cache_resource(show_spinner='Loading models…')
def get_engine():
    return Engine(ROOT)


def get_db():
    """The signed-in company's data: every query through this connection is limited to that company."""
    return session.company_db()


def settings():
    return db.get_settings(get_db())


def _cand_payload(c):
    return {k: c.get(k) for k in ['id', 'cv_text', 'skills', 'experience_years', 'english_level', 'responses']}


def _job_payload(j):
    return {k: j.get(k) for k in ['id', 'role', 'jd_text', 'min_experience', 'english_level', 'must_have', 'tech_weight']}


@st.cache_data(show_spinner=False)
def _score_all(cands_json, jobs_json):
    return get_engine().score_all(json.loads(cands_json), json.loads(jobs_json))


EMPTY_SCORES = pd.DataFrame(columns=['candidate_id', 'job_id', 'technical', 'personality_fit', 'personality_status',
                                     'overall', 'band', 'matched_skills', 'fit_probability', 'skill_coverage',
                                     'experience_fit', 'flags'])


def score_matrix(cands, jobs):
    """Every candidate x every position (fast, cached). 'overall' equals the technical score until a usable
    personality result exists; is_final() decides whether it counts as a final evaluation."""
    if not cands or not jobs:
        return EMPTY_SCORES
    try:
        return _score_all(json.dumps([_cand_payload(c) for c in cands], sort_keys=True),
                          json.dumps([_job_payload(j) for j in jobs], sort_keys=True))
    except Exception as exc:
        st.error(f'Scoring failed: {exc}. Please check the candidate and position data.')
        return EMPTY_SCORES


@st.cache_data(show_spinner=False)
def _evaluate(cand_json, job_json, w):
    return get_engine().evaluate(json.loads(cand_json), json.loads(job_json), w)


def evaluate(cand, job, w=None):
    try:
        return _evaluate(json.dumps(_cand_payload(cand), sort_keys=True), json.dumps(_job_payload(job), sort_keys=True),
                         float(job['tech_weight'] if w is None else w))
    except Exception as exc:
        st.error(f'The evaluation could not be generated: {exc}')
        return None


def is_final(c):
    return c['assessment_status'] == 'completed'


def tech_only(job):
    """A position outside the five IT roles is ranked on the technical score only (no personality part)."""
    return bool(job) and job.get('role') == TECHNICAL_ONLY


def final_for(c, job):
    """Final evaluation for this position: after the assessment, or straight away for a technical-only position."""
    return is_final(c) or tech_only(job)


def job_label(j):
    suffix = '' if j['status'] == 'active' else f" · {wf.JOB_STATUS[j['status']][0]}"
    return f"{j['title']} (#{j['id']}){suffix}{' · SAMPLE' if db.is_sample(j) else ''}"


def edu_value(label):
    return '' if label in (None, 'Not stated') else label


def apps_of(con, cid):
    return db.applications(con, candidate_id=cid)


def recruitment_status(con, c):
    return wf.candidate_status(bool(c.get('archived_at')), [a['status'] for a in apps_of(con, c['id'])])


def snapshot(c, job):
    r = evaluate(c, job)
    if r is None:
        return None
    return {'technical': round(r['technical']['technical_score'], 4),
            'personality': round(r['personality']['fit'], 4) if r['personality_used'] else None,
            'overall': round(r['overall_score'], 4) if final_for(c, job) else None,
            'band': r['band'] if final_for(c, job) else None, 'weight': r['tech_weight']}


def questionnaire_link(code):
    public = os.environ.get('HRH_PUBLIC_URL', '').strip().rstrip('/')
    if public:
        return f'{public}/questionnaire?code={code}'
    try:
        u = urlparse(st.context.url)
        return f'{u.scheme}://{u.netloc}/questionnaire?code={code}'
    except Exception:
        return f'/questionnaire?code={code}'


def invitation_message(c, job_title):
    return (f"Dear {c['name']},\n\nThank you for your application ({job_title}). As the next step, please complete a short "
            f"work-style questionnaire (about 5–8 minutes, 50 statements).\n\nLink: {questionnaire_link(c['invite_code'])}"
            f"\nInvitation code: {c['invite_code']}\nPlease complete it within {settings()['invite_expiry_days']} days. "
            f"You can save your progress and continue later. There are no right or wrong answers.\n\n"
            f"Best regards,\n{ss['user']['company_name']}")


# ================================================================== feedback and navigation
def notify(message, icon=':material/check_circle:'):
    ss.setdefault('_toasts', []).append((message, icon))


def flush_toasts():
    for message, icon in ss.pop('_toasts', []):
        st.toast(message, icon=icon)


def act(fn, success, icon=':material/check_circle:'):
    """Run a database action; show the rule that blocked it instead of crashing."""
    try:
        fn()
    except db.WorkflowError as exc:
        st.error(str(exc))
        return False
    notify(success, icon)
    st.rerun()


def go(page, **state):
    ss.update(state)
    st.switch_page(page)


def unfinished_banner(current):
    if current != 'add' and ss.get('staged'):
        st.warning(f"You have **{len(ss['staged'])} uploaded resume(s) not analysed yet**. They are kept for you.",
                   icon=':material/edit_note:')
        st.page_link(PAGE_ADD, label='Return to Upload resumes', icon=':material/upload_file:')
    if current != 'questionnaire' and ss.get('q_stage') == 'questions':
        st.warning('A personality questionnaire is open and unfinished. Answers are saved on every page.', icon=':material/psychology:')
        st.page_link(PAGE_QUESTIONNAIRE, label='Return to the questionnaire', icon=':material/edit_note:')


def page_header(title, caption, current):
    flush_toasts()
    if current == 'questionnaire':
        db.expire_overdue(session.raw())
        n = 0
    else:
        n = db.expire_overdue(get_db(), settings()['invite_expiry_days'])
    if n:
        st.toast(f'{n} assessment invitation(s) expired (no response within {settings()["invite_expiry_days"]} days).',
                 icon=':material/hourglass_bottom:')
    unfinished_banner(current)
    st.title(title)
    if caption:
        st.caption(caption)
    guides.page(current)


def confirm_buttons(label, primary=True):
    a, b = st.columns(2)
    ok = a.button(label, type='primary' if primary else 'secondary', use_container_width=True)
    if b.button('Cancel', use_container_width=True):
        st.rerun()
    return ok


# ================================================================== dialogs: positions
@st.dialog('Position', width='large')
def dlg_job_form(job_id=None):
    con, engine = get_db(), get_engine()
    j = db.job(con, job_id) if job_id else None
    title = st.text_input('Job title *', j['title'] if j else '', placeholder='e.g. Junior Python Developer')
    options = ROLES + [TECHNICAL_ONLY]
    role = st.selectbox('IT role template *', options, options.index(j['role']) if j and j['role'] in options else 0,
                        help=guides.HELP['role'])
    jd_text = st.text_area('Job description *', j['jd_text'] if j else '', height=170, help=guides.HELP['jd'])
    jd_skills = engine.skills(jd_text) if jd_text.strip() else []
    if jd_skills:
        st.markdown('Skills detected: ' + ui.chips(jd_skills), unsafe_allow_html=True)
    a, b = st.columns(2)
    min_exp = a.number_input('Minimum experience (years)', 0.0, 20.0, float(j['min_experience'] if j else 1.0), 0.5,
                             help=guides.HELP['min_exp'])
    eng_names = list(ENGLISH)
    eng = b.selectbox('English level required', eng_names,
                      eng_names.index(ENGLISH_NAME.get(j['english_level'], 'Not stated')) if j else 4,
                      help=guides.HELP['english'])
    must = []
    default_w = float(j['tech_weight']) if j else float(settings()['default_tech_weight'])
    if role == TECHNICAL_ONLY:
        tech_w = default_w
        st.caption('No role personality profile: candidates are ranked on the **technical score only** and no '
                   'personality questionnaire is needed for this position.')
    else:
        tech_w = st.slider('Technical weight (personality share = 1 − weight, at most 40%)', *TECH_WEIGHT_RANGE,
                           default_w, 0.05, help=guides.HELP['weight'])
        prof = engine.profiles[engine.profiles['role'] == role]
        st.caption('Personality targets for this role: ' + ', '.join(
            f"{r['trait_name']} ≥ {r['target_percentile']}th percentile"
            for _, r in prof.iterrows() if r['target_percentile'] > 0))
    fields = dict(title=title.strip(), role=role, jd_text=jd_text, min_experience=min_exp,
                  english_level=ENGLISH[eng], must_have=must, tech_weight=tech_w)
    valid = bool(title.strip() and jd_text.strip())
    if not valid:
        st.caption('Title and description are required.')
    if j:
        st.info('Changing the description, role or weighting recalculates the scores of every candidate for this '
                'position. Decisions already recorded keep their score snapshot.')
        x, y = st.columns(2)
        if x.button('Save changes', type='primary', use_container_width=True, disabled=not valid):
            act(lambda: db.update_job(con, job_id, **fields), 'Position updated. Scores recalculated.')
        if y.button('Cancel', use_container_width=True):
            st.rerun()
    else:
        x, y, z = st.columns(3)
        if x.button('Publish', type='primary', use_container_width=True, disabled=not valid,
                    help='Active immediately: candidates can be added and matched.'):
            act(lambda: db.add_job(con, status='active', **fields), f'Position "{title.strip()}" published.')
        if y.button('Save as draft', use_container_width=True, disabled=not valid,
                    help='Not visible for matching until published.'):
            act(lambda: db.add_job(con, status='draft', **fields), f'Draft "{title.strip()}" saved.', ':material/edit_note:')
        if z.button('Cancel', use_container_width=True):
            st.rerun()


JOB_EXPLAIN = {
    'active': 'The position becomes active: candidates can be added and matched against it.',
    'on_hold': 'The position is paused: no new candidates can be added. Existing applications and assessments '
               'continue.',
    'closed': 'The position is closed. **{n} open application(s)** will be closed as "Position closed" (their '
              'evaluations are kept). Pending personality assessments continue, because results are reused for other '
              'positions.',
    'archived': 'The position is moved to the Archive and becomes read-only. It can be restored later.',
}


@st.dialog('Change position status')
def dlg_job_status(job_id, new):
    con = get_db()
    j = db.job(con, job_id)
    n_open = sum(a['status'] in wf.OPEN_APP for a in db.applications(con, job_id=job_id))
    st.markdown(f"**{j['title']}**: {ui.job_badge(j['status'])} → {ui.job_badge(new)}", unsafe_allow_html=True)
    text = JOB_EXPLAIN[new].format(n=n_open)
    if j['status'] == 'closed' and new == 'active':
        text = 'The position is reopened. Closed applications stay closed; reopen them individually if needed.'
    st.markdown(text)
    note = st.text_input('Note (optional, saved in the history)')
    if confirm_buttons(wf.JOB_ACTIONS[(j['status'], new)]):
        act(lambda: db.set_job_status(con, job_id, new, note), f"Position is now {wf.JOB_STATUS[new][0]}.")


@st.dialog('Delete position permanently?')
def dlg_delete_job(job_id):
    con = get_db()
    j = db.job(con, job_id)
    n = len(db.applications(con, job_id=job_id))
    st.error(f"**{j['title']}** and its **{n} application(s)** will be removed permanently. This cannot be undone. "
             'Candidate records are kept.')
    typed = st.text_input('Type DELETE to confirm')
    if confirm_buttons('Delete permanently') and typed == 'DELETE':
        act(lambda: db.delete_job(con, job_id), 'Position deleted permanently.', ':material/delete:')
    elif typed and typed != 'DELETE':
        st.caption('Type DELETE in capital letters.')


# ================================================================== dialogs: candidates
@st.dialog('Edit candidate', width='large')
def dlg_edit_candidate(cid):
    con, c = get_db(), db.candidate(get_db(), cid)
    a, b = st.columns(2)
    name = a.text_input('Full name *', c['name'])
    email = b.text_input('E-mail', c.get('email') or '')
    a, b, d = st.columns(3)
    title = a.text_input('Current title', c['title'])
    exp = b.number_input('Experience (years)', 0.0, 50.0, float(c['experience_years'] or 0.0), 0.5)
    eng = d.selectbox('English level', list(ENGLISH), list(ENGLISH).index(ENGLISH_NAME.get(c['english_level'], 'Not stated')))
    edu = st.selectbox('Education', EDUCATION, EDUCATION.index(c['education'] or 'Not stated'))
    skills = st.multiselect('Skills', get_engine().skill_names, [s for s in c['skills'] if s in get_engine().skill_names])
    new = {'name': name.strip(), 'email': email.strip(), 'title': title, 'experience_years': exp,
           'english_level': ENGLISH[eng], 'education': edu_value(edu), 'skills': skills}
    changed = [k for k, v in new.items() if (c.get(k) or ([] if k == 'skills' else '')) != (v or ([] if k == 'skills' else ''))]
    if changed:
        st.info('You are about to change: **' + ', '.join(changed).replace('_', ' ') +
                '**. Scores for all positions will be recalculated; recorded decisions keep their snapshot.')
    a, b = st.columns(2)
    if a.button('Confirm changes', type='primary', use_container_width=True, disabled=not changed or not name.strip()):
        act(lambda: db.update_candidate(con, cid, **new), f'{name.strip()} updated. Scores recalculated.')
    if b.button('Cancel', use_container_width=True):
        st.rerun()


@st.dialog('Replace resume', width='large')
def dlg_replace_resume(cid):
    con, c = get_db(), db.candidate(get_db(), cid)
    st.markdown(f"Upload the correct resume for **{c['name']}**. The old resume text is replaced and all scores are "
                'recalculated. Decisions already recorded keep their score snapshot.')
    f = st.file_uploader('New resume (PDF, DOCX or TXT)', type=['pdf', 'docx', 'txt'])
    if f is None:
        if st.button('Cancel'):
            st.rerun()
        return
    try:
        text = read_resume(f.name, f.getvalue())
    except Exception as exc:
        st.error(f'Could not read {f.name}: {exc}')
        return
    new_skills = get_engine().skills(text)
    st.markdown(f'Skills found in the new resume ({len(new_skills)}): ' + ui.chips(new_skills), unsafe_allow_html=True)
    update_skills = st.checkbox('Replace the skill list with the skills found in the new resume', value=True)
    if confirm_buttons('Replace resume'):
        act(lambda: db.replace_resume(con, cid, text, f.name, new_skills if update_skills else None),
            'Resume replaced. Scores recalculated.')


@st.dialog('Archive candidate?')
def dlg_archive_candidate(cid):
    con, c = get_db(), db.candidate(get_db(), cid)
    n_open = sum(a['status'] in wf.OPEN_APP for a in apps_of(con, cid))
    st.markdown(f"**{c['name']}** will be moved to the **Archive**: hidden from lists, rankings and matching, but "
                f"kept and **restorable**. {n_open} open application(s) will be marked **Withdrawn**.")
    reason = st.text_input('Reason (saved in the history)', placeholder='e.g. duplicate record, candidate withdrew')
    if confirm_buttons('Archive'):
        act(lambda: db.archive_candidate(con, cid, reason), f"{c['name']} archived.", ':material/inventory_2:')


@st.dialog('Delete candidate permanently?')
def dlg_delete_candidate(cid):
    con, c = get_db(), db.candidate(get_db(), cid)
    st.error(f"**{c['name']}**, their resume, questionnaire answers, applications and history will be **removed "
             'permanently**. An anonymised entry stays in the activity log. This cannot be undone.')
    typed = st.text_input('Type DELETE to confirm')
    if confirm_buttons('Delete permanently') and typed == 'DELETE':
        act(lambda: db.delete_candidate(con, cid), 'Candidate deleted permanently.', ':material/delete:')
    elif typed and typed != 'DELETE':
        st.caption('Type DELETE in capital letters.')


@st.dialog('Add to a position')
def dlg_add_to_position(cid):
    con, c = get_db(), db.candidate(get_db(), cid)
    linked = {a['job_id'] for a in apps_of(con, cid)}
    options = [j for j in db.jobs(con, ['active']) if j['id'] not in linked]
    if not options:
        st.info('This candidate is already linked to every active position.')
        return
    j = options[st.selectbox('Active position', range(len(options)), format_func=lambda i: options[i]['title'])]
    st.caption('A new application is created with status "In review". The existing personality result (if any) is '
               'reused.')
    if confirm_buttons('Add to position'):
        def run():
            db.create_application(con, cid, j['id'])
            ss['profile_job'] = j['id']
        act(run, f"{c['name']} added to {j['title']}.")


@st.dialog('Change recruitment status')
def dlg_app_status(app_id, cid, job_id, new):
    con, c, j = get_db(), db.candidate(get_db(), cid), db.job(get_db(), job_id)
    a = db.application(con, cid, job_id)
    old = a['status']
    st.markdown(f"**{c['name']}** → **{j['title']}**: {ui.app_badge(old)} → {ui.app_badge(new)}", unsafe_allow_html=True)
    st.markdown(wf.APP_CONSEQUENCE[new])
    needs_reason = (old, new) in wf.NEEDS_REASON
    note = st.text_area('Reason' + (' *' if needs_reason else ' (recommended for the audit trail)'))
    snap = snapshot(c, j)
    if snap:
        st.caption('Saved with this decision: technical {:.0%}{}{}.'.format(
            snap['technical'], f", personality {snap['personality']:.0%}" if snap['personality'] is not None else '',
            f", overall {snap['overall']:.0%} ({snap['band']})" if snap['overall'] is not None else ''))
    if confirm_buttons(wf.APP_ACTIONS[(old, new)]):
        act(lambda: db.set_application_status(con, app_id, new, note, snap, final_ready=final_for(c, j)),
            f"Status changed to {wf.APP_STATUS[new][0]}.")


# ================================================================== dialogs: assessment
@st.dialog('Create the questionnaire link?')
def dlg_send_invitation(cid, job_title):
    con, c = get_db(), db.candidate(get_db(), cid)
    renew = c['assessment_status'] in ('invited', 'expired', 'cancelled')
    st.markdown(f"This {'creates a new' if renew else 'creates the'} **personality questionnaire link** for "
                f"**{c['name']}**. Copy it and send it to the candidate yourself (e-mail, WhatsApp or any chat). "
                f"The link opens only the questionnaire, and it expires after {settings()['invite_expiry_days']} days "
                'without a response.')
    if confirm_buttons('Create new link' if renew else 'Create link'):
        try:
            db.invite(con, cid)
        except db.WorkflowError as exc:
            st.error(str(exc))
            return
        ss['show_invitation'] = cid
        notify('Questionnaire link created. Copy it and send it to the candidate.', ':material/link:')
        st.rerun()

@st.dialog('Answer the assessment now?')
def dlg_answer_now(cid, back_page):
    c = db.candidate(get_db(), cid)
    st.markdown(f"The questionnaire for **{c['name']}** opens **on this computer**.\n\n"
                '- Hand the computer to the candidate, or read the statements to them.\n'
                '- Progress is saved after every page; you can stop and continue later.\n'
                '- A back button returns you to this page.')
    if confirm_buttons('Open questionnaire'):
        try:
            if c['assessment_status'] != 'in_progress':
                db.start_assessment(get_db(), cid)
        except db.WorkflowError as exc:
            st.error(str(exc))
            return
        go(PAGE_QUESTIONNAIRE, q_code=c['invite_code'], q_back=back_page, q_from_hr=True)


@st.dialog('Cancel the assessment?')
def dlg_cancel_assessment(cid):
    c = db.candidate(get_db(), cid)
    st.markdown(f"The assessment for **{c['name']}** will be **cancelled** and **{len(c['partial_responses'])} saved "
                'answer(s) discarded**. The invitation code stops working. You can send a new invitation later.')
    if confirm_buttons('Cancel assessment'):
        ss['q_stage'] = 'code'
        act(lambda: db.cancel_assessment(get_db(), cid), f"Assessment cancelled for {c['name']}.", ':material/warning:')


@st.dialog('Ask for a retake?')
def dlg_retake(cid):
    c = db.candidate(get_db(), cid)
    st.markdown(f"The current result for **{c['name']}** will be **removed** and a new invitation recorded. Final "
                'evaluations are hidden until new answers arrive. Recorded decisions keep their snapshot.')
    if confirm_buttons('Request retake'):
        def run():
            db.request_retake(get_db(), cid)
            ss['show_invitation'] = cid
        act(run, f"Retake requested for {c['name']}.", ':material/replay:')


@st.dialog('Discard the uploaded resumes?')
def dlg_cancel_upload():
    st.markdown(f"The **{len(ss['staged'])} resume(s)** in the list have not been analysed and will be **discarded**. "
                'Candidates already saved are not affected.')
    if confirm_buttons('Discard'):
        ss['staged'] = []
        ss['upload_round'] = ss.get('upload_round', 0) + 1
        ss['seen_files'] = set()
        notify('Upload cancelled.', ':material/warning:')
        st.rerun()


@st.dialog('Top candidate', width='large')
def dlg_view_details(cid, job_id):
    c, j = db.candidate(get_db(), cid), db.job(get_db(), job_id)
    r = evaluate(c, j)
    if r is None:
        return
    t = r['technical']
    tag = ui.badge(r['band']) if is_final(c) else ui.assessment_badge(c['assessment_status'])
    st.markdown(f"### {c['name']} {tag}", unsafe_allow_html=True)
    st.caption(f"{c['title'] or 'No title'} · {(c['experience_years'] or 0):g} years · evaluated for {j['title']}")
    a, b = st.columns(2)
    a.markdown(ui.bar('Resume & technical match', t['technical_score']) + ui.bar('Skills match', t['skill_coverage'])
               + ui.bar('Experience', t['experience_fit']), unsafe_allow_html=True)
    b.markdown(ui.bar('Personality & role fit', r['personality']['fit'] if r['personality_used'] else None,
                      note=None if r['personality_used'] else 'not available')
               + ui.bar('Overall recommendation', r['overall_score'] if is_final(c) else None,
                        note=None if is_final(c) else 'after assessment'), unsafe_allow_html=True)
    st.markdown('**Matched skills** ' + ui.chips(t['matched_skills'], 'ok'), unsafe_allow_html=True)
    st.markdown('**Missing skills** ' + ui.chips(t['missing_skills'][:12], 'miss'), unsafe_allow_html=True)
    st.markdown('**Main reasons:** ' + '; '.join(
        f"{d['label'][0].lower() + d['label'][1:]} {'raised' if d['impact'] > 0 else 'lowered'} the score"
        for d in t['drivers'][:3]) + '.')
    if st.button('Open candidate profile', type='primary'):
        go(PAGE_PROFILE, profile_candidate=cid, profile_job=job_id, profile_back=PAGE_HOME)


# ================================================================== shared blocks
def invitation_panel(c, job_title):
    with st.container(border=True):
        st.markdown(f":material/link: **Questionnaire link for {c['name']}** {ui.assessment_badge(c['assessment_status'])}",
                    unsafe_allow_html=True)
        st.caption(f"Created {(c.get('invited_at') or '')[:16].replace('T', ' ')} · valid "
                   f"{settings()['invite_expiry_days']} days. Copy the link (button on the right of the box) and send "
                   'it to the candidate. It opens the questionnaire only; the candidate cannot see any HR page.')
        st.code(questionnaire_link(c['invite_code']), language=None)
        st.caption(f"Code (if the candidate types it in instead): {c['invite_code']}")
        with st.expander('Copy a ready-made message'):
            st.code(invitation_message(c, job_title), language=None)

def assessment_actions(c, job_title, back_page, key):
    """Personality assessment controls for one candidate, according to its status."""
    status = c['assessment_status']
    if c.get('archived_at'):
        st.caption('Archived candidate: restore to continue the assessment.')
        return
    if status in ('not_requested', 'expired', 'cancelled'):
        msg = {'not_requested': 'How should this candidate complete the **personality assessment**?',
               'expired': ':material/hourglass_bottom: The questionnaire link **expired** without a response. Create a new link, or let the candidate answer now.',
               'cancelled': 'The assessment was **cancelled**. Create a new link, or let the candidate answer now.'}
        st.markdown(msg[status])
        a, b = st.columns(2)
        if a.button(':material/link: New questionnaire link' if status != 'not_requested' else ':material/link: Create questionnaire link', key=f'inv_{key}',
                    type='primary', use_container_width=True):
            dlg_send_invitation(c['id'], job_title)
        if b.button(':material/psychology: Answer now on this computer', key=f'now_{key}', use_container_width=True):
            dlg_answer_now(c['id'], back_page)
    elif status in ('invited', 'in_progress'):
        answered = len(c['partial_responses'])
        if status == 'in_progress':
            st.progress(answered / 50, text=f'Assessment in progress: {answered} of 50 answered (saved)')
        else:
            st.info('Waiting for the candidate to open the link. You can leave this page and return later; the link '
                    f"expires after {settings()['invite_expiry_days']} days without a response.")
        a, b, d, e = st.columns(4)
        if a.button(':material/psychology: Continue here' if answered else ':material/psychology: Answer now', key=f'cont_{key}', use_container_width=True):
            dlg_answer_now(c['id'], back_page)
        showing = ss.get('show_invitation') == c['id']
        if b.button('Hide link' if showing else ':material/link: Show link', key=f'show_{key}', use_container_width=True):
            ss['show_invitation'] = None if showing else c['id']
            st.rerun()
        if d.button(':material/replay: New link', key=f'res_{key}', use_container_width=True, disabled=status != 'invited'):
            dlg_send_invitation(c['id'], job_title)
        if e.button(':material/close: Cancel', key=f'cancel_{key}', use_container_width=True):
            dlg_cancel_assessment(c['id'])
        if showing:
            invitation_panel(c, job_title)
    else:
        unreliable = c['responses'] and get_engine().personality(c['responses'], ROLES[0])['status'] == 'unreliable'
        if unreliable:
            st.warning('Completed, but the answers look careless or contradictory, so final evaluations use the resume '
                       'analysis only.')
        else:
            st.success(f"Assessment completed {(c.get('assessed_at') or '')[:10]}. The result is used for every position.")
        if st.button(':material/replay: Request retake', key=f'retake_{key}', type='primary' if unreliable else 'secondary'):
            dlg_retake(c['id'])


def stage_states(c, app):
    status = c['assessment_status']
    done = {'not_requested': 1, 'expired': 1, 'cancelled': 1, 'invited': 2, 'in_progress': 2, 'completed': 4}[status]
    if app and status == 'completed' and app['status'] != 'active':
        done = 5
    return [(s, 'done' if i < done else ('current' if i == done else 'todo')) for i, s in enumerate(STAGES)]


def technical_section(c, job, r):
    t = r['technical']
    guides.note(guides.TECHNICAL)
    a, b = st.columns(2)
    with a:
        st.markdown(f"<div class='ui-big'>{t['technical_score'] * 100:.0f}%</div>"
                    "<div class='ui-muted'>Resume & technical match</div>", unsafe_allow_html=True)
        st.html(ui.px_row('ML field fit', t['fit_probability'], note='profile matches this field')
                + ui.px_row('Skills match', t['skill_coverage'], note="of the job's skills")
                + ui.px_row('Experience', t['experience_fit'],
                            note=f"{(c['experience_years'] or 0):g} vs min. {job['min_experience']:g} yrs"))
        st.caption('Technical score = 50% ML field fit + 30% skills (50% coverage = full marks) + 20% experience.')
    with b:
        st.html(ui.skill_pixels(t['matched_skills'], t['missing_skills']))
        st.markdown('**Matched skills**<br>' + ui.chips(t['matched_skills'], 'ok')
                    + '<br><br>**Job skills not found in the resume**<br>' + ui.chips(t['missing_skills'], 'miss'),
                    unsafe_allow_html=True)
    st.markdown('**What influenced the ML field-fit score**')
    guides.note(guides.SHAP)
    drv = pd.DataFrame(t['drivers'][:6])
    drv['Effect'] = drv['impact'].map(lambda v: 'raises the score' if v > 0 else 'lowers the score')
    st.altair_chart(alt.Chart(drv).mark_bar().encode(
        x=alt.X('impact:Q', title='Effect on the score'),
        y=alt.Y('label:N', sort=None, title=None, axis=alt.Axis(labelLimit=420)),
        color=alt.Color('Effect:N', title=None, scale=alt.Scale(domain=['raises the score', 'lowers the score'],
                                                                 range=[ui.theme.GOOD, ui.theme.LOW])),
        tooltip=['label', alt.Tooltip('value:Q', format='.2f')]).properties(height=210), use_container_width=True)


def personality_section(r):
    if r['personality']['status'] == 'not used':
        st.info('This position has no IT role template (technical score only), so the personality result is not used for it.')
        return
    pers = r['personality']
    if pers['status'] == 'not taken':
        st.info(':material/lock: No personality result yet. Complete the personality assessment step first.')
        return
    guides.note(guides.PERSONALITY)
    if pers['status'] == 'unreliable':
        st.error('Answers look careless or contradictory; this result is shown for reference only and is **not** used.')
    st.markdown(f"<div class='ui-big'>{pers['fit'] * 100:.0f}%</div><div class='ui-muted'>Personality & role fit</div>",
                unsafe_allow_html=True)
    cols = st.columns(len(pers['details']))
    for col, d in zip(cols, pers['details']):
        colour = {'meets target': ui.theme.GOOD, 'below target': ui.theme.WARN, 'no minimum': '#8A8A93'}[d['status']]
        target = f"target ≥ {d['target_percentile']}th" if d['target_percentile'] else 'no minimum'
        col.markdown(f"<div class='ui-card' style='text-align:center'><div class='ui-muted'>{d['trait_name']}</div>"
                     f"<div class='ui-big' style='color:{colour}'>{d['percentile']:.0f}</div>"
                     f"<div class='ui-muted'>percentile · {target}</div></div>", unsafe_allow_html=True)
    st.caption('Percentile = position among ~600,000 people (50 = average). Norms are mostly from US respondents.')
    for line in pers['explanations']:
        st.markdown(f'- {line}')
    if pers['probe_questions']:
        st.markdown('**Suggested interview questions**')
        for trait, qs in pers['probe_questions'].items():
            for q in qs:
                st.markdown(f'- *{trait}:* {q}')


def overall_section(c, r):
    if r['personality']['status'] == 'not used':
        pass
    elif not is_final(c):
        st.info(':material/lock: **Final evaluation not available yet.** It is generated after the personality assessment is '
                'completed, so that both the resume and the personality results are considered.')
        return
    guides.note(guides.OVERALL)
    t, p, w = r['technical']['technical_score'], r['personality']['fit'], r['tech_weight']
    used = r['personality_used']
    st.html(f"<div style='display:flex;align-items:center;gap:12px;flex-wrap:wrap'><span class='ui-big'>"
            f"{r['overall_score'] * 100:.0f}%</span>{ui.badge(r['band'])}"
            f"{ui.px_meter(r['overall_score'], ui.BAND_COLOURS[r['band']], 25, 10)}</div>")
    if used:
        st.markdown(ui.bar(f'Resume & technical: {t * 100:.0f}% × {w:.0%} weight', w * t, colour=ui.theme.HONEY,
                           note='contribution')
                    + ui.bar(f'Personality & role: {p * 100:.0f}% × {1 - w:.0%} weight', (1 - w) * p, colour='#93C5B5',
                             note='contribution'), unsafe_allow_html=True)
        st.caption(f"Overall = {w:.2f} × {t:.2f} + {1 - w:.2f} × {p:.2f} = {r['overall_score']:.2f}. The weighting is "
                   'set per position (personality never more than 40%).')
    elif r['personality']['status'] == 'not used':
        st.caption('Overall = resume & technical score only: this position has no IT role template, so personality '
                   'is not part of it.')
    else:
        st.caption('Overall = resume & technical score only, because the personality answers were unreliable.')
    lines = [f"**Resume & technical suitability: {t * 100:.0f}%.** {len(r['technical']['matched_skills'])} of the job's "
             f"skills matched; experience fit {r['technical']['experience_fit'] * 100:.0f}%."]
    if used:
        below = [d['trait_name'] for d in r['personality']['details'] if d['status'] == 'below target']
        lines.append(f"**Personality & role suitability: {p * 100:.0f}%.** "
                     + (f"Below target on {', '.join(below)}; explore in the interview." if below else 'All targets met.'))
    lines.append(f"**Overall recommendation: {r['band']}.** This supports, but does not replace, your decision.")
    for line in lines:
        st.markdown(f'- {line}')
    for f in r['flags']:
        st.warning(f)


def history_list(entries):
    if not entries:
        st.caption('No history yet.')
        return
    for h in entries:
        snap = h.get('snapshot')
        extra = ''
        if snap:
            parts = [f"technical {snap['technical']:.0%}"]
            if snap.get('personality') is not None:
                parts.append(f"personality {snap['personality']:.0%}")
            if snap.get('overall') is not None:
                parts.append(f"overall {snap['overall']:.0%} ({snap['band']})")
            extra = f"<br><span class='ui-muted'>Scores at that time: {', '.join(parts)}</span>"
        st.markdown(f"<div style='margin:4px 0'><b>{ui.esc(h['event'])}</b> · <span class='ui-muted'>"
                    f"{h['at'][:16].replace('T', ' ')}{(', ' + ui.esc(h['user_name'])) if h.get('user_name') else ''}</span>"
                    f"{('<br>' + ui.esc(h['detail'])) if h.get('detail') else ''}{extra}</div>", unsafe_allow_html=True)


# ================================================================== Overview
def greeting():
    from datetime import datetime
    h = datetime.now().hour
    return 'Good morning' if h < 12 else ('Good afternoon' if h < 18 else 'Good evening')


@st.dialog('Remove the sample data?')
def dlg_remove_samples():
    st.markdown('This permanently deletes the **sample position and sample candidates** (records marked Sample) and '
                'their history. **Your real positions and candidates are not affected.**')
    st.caption('You can load the sample data again later from Settings → Data and Excel.')
    if confirm_buttons('Remove sample data'):
        n_c, n_j = db.remove_samples(get_db())
        notify(f'Sample data removed ({n_c} candidates, {n_j} position).', ':material/cleaning_services:')
        st.rerun()


def sample_panel(cands, jobs):
    """Shown while the practice records exist: what they are and the four steps to try."""
    n_c, n_j = sum(db.is_sample(c) for c in cands), sum(db.is_sample(j) for j in jobs)
    if not (n_c or n_j):
        return
    import samples
    steps = ''.join(f"<div><b><span>{i}</span>{ui.esc(t)}</b>{ui.esc(d)}</div>"
                    for i, (t, d) in enumerate(samples.GUIDE, start=1))
    with st.container(key='dash_sample', border=True):
        st.html(f"<div class='sample-line'>{ui.sample_tag()} <b>Practice workspace</b> <span class='ui-muted'>"
                f"{n_c} sample candidates and {n_j} sample position are loaded so you can try HRH safely. They are "
                f"scored by the same model, but <b>not counted</b> in the figures and <b>not exported</b> to Excel."
                f"</span></div>")
        with st.expander('How to try HRH with the sample data (4 steps)'):
            st.html(f"<div class='guide-steps'>{steps}</div>")
        a, b, c, _ = st.columns([1.3, 1.2, 1.3, 0.6])
        sample_job = next((j for j in jobs if db.is_sample(j)), None)
        if sample_job and a.button('See sample rankings', icon=':material/leaderboard:', use_container_width=True):
            go(PAGE_RANKING, ranking_job=sample_job['id'])
        if b.button('Start the guide', icon=':material/explore:', use_container_width=True):
            shell.start_tour()
        if c.button('Remove sample data', icon=':material/delete_sweep:', use_container_width=True):
            dlg_remove_samples()


def page_home():
    con = get_db()
    user = ss['user']
    flush_toasts()
    n = db.expire_overdue(con, settings()['invite_expiry_days'])
    if n:
        st.toast(f'{n} assessment invitation(s) expired (no response within {settings()["invite_expiry_days"]} days).',
                 icon=':material/hourglass_bottom:')
    unfinished_banner('home')
    cands, jobs = db.candidates(con), db.jobs(con)
    by_c = {c['id']: c for c in cands}
    all_apps = db.applications(con)
    live_apps = [a for a in all_apps if a['candidate_id'] in by_c]
    r_cands, r_jobs = db.real(cands), db.real(jobs)
    r_ids = {c['id'] for c in r_cands}
    r_apps = [a for a in live_apps if a['candidate_id'] in r_ids]
    open_jobs = [j for j in jobs if j['status'] in ('active', 'on_hold')]

    in_process = len({a['candidate_id'] for a in r_apps if a['status'] in wf.OPEN_APP})
    pending = sum(c['assessment_status'] in ('invited', 'in_progress') for c in r_cands)
    shortlisted = sum(a['status'] == 'shortlisted' for a in r_apps)
    hired = sum(a['status'] == 'hired' for a in r_apps)
    job_by_id = {j['id']: j for j in jobs}
    waiting = len({a['candidate_id'] for a in r_apps if a['status'] == 'active'
                   and final_for(by_c[a['candidate_id']], job_by_id.get(a['job_id']))})
    summary = (f'{waiting} candidate(s) have a final evaluation and are waiting for your decision.' if waiting else
               'Upload resumes to a position and HRH ranks and explains every candidate.' if not r_cands else
               'Nothing is waiting for a decision. Review the rankings or add more candidates.')

    # ---- summary line and quick actions (the greeting is in the top bar)
    with st.container(key='dash_actions'):
        a, b, c = st.columns(3)
        if a.button('Upload resumes', icon=':material/upload_file:', type='primary', use_container_width=True):
            go(PAGE_ADD)
        if b.button('New position', icon=':material/add_circle:', use_container_width=True):
            dlg_job_form()
        if c.button('View rankings', icon=':material/leaderboard:', use_container_width=True):
            go(PAGE_RANKING)

    # ---- figures (real records only)
    r_open = [j for j in r_jobs if j['status'] in ('active', 'on_hold')]
    applicants = len({a['candidate_id'] for a in r_apps})
    with st.container(key='dash_kpis'):
        st.html("<div class='kpis'>"
                + ui.kpi('Open positions', len(r_open), 'Positions that are Active or On hold.', 0,
                         note=f"{sum(j['status'] == 'active' for j in r_jobs)} active · "
                              f"{sum(j['status'] == 'on_hold' for j in r_jobs)} on hold · "
                              f"{sum(j['status'] == 'draft' for j in r_jobs)} draft")
                + ui.kpi('Applicants', applicants, 'Candidates with at least one application, in any status.', 1,
                         note=f'{len(r_cands)} candidate record(s) in total')
                + ui.kpi('Waiting for HR', waiting, 'Candidates with a final evaluation and an open application: '
                         'your decision is needed.', 2, note='final evaluation ready')
                + '</div>'
                + "<div class='kpi-mini'>"
                + f"<div title='Candidates with at least one application that is In review or Shortlisted.'>"
                  f"In process<b>{in_process}</b></div>"
                + f"<div title='Personality questionnaires sent or started but not yet completed.'>"
                  f"Assessments pending<b>{pending}</b></div>"
                + f"<div title='Applications moved to the shortlist.'>Shortlisted<b>{shortlisted}</b></div>"
                + f"<div title='Applications marked as hired.'>Hired<b>{hired}</b></div></div>")

    # ---- applicants over time + distribution by band
    left, right = st.columns([1.65, 1])
    with left.container(border=True, key='dash_trend'):
        h, f = st.columns([1.4, 1], vertical_alignment='center')
        h.markdown('#### Applicants over time')
        span = f.segmented_control('Range', ['1W', '1M', '6M', '1Y'], default='6M', key='dash_range',
                                   label_visibility='collapsed') or '6M'
        days = {'1W': 7, '1M': 31, '6M': 183, '1Y': 366}[span]
        every = pd.to_datetime(pd.Series([x.get('created_at') for x in r_apps], dtype='object'), errors='coerce').dropna()
        today = pd.Timestamp.now().normalize()
        start = today - pd.Timedelta(days=days - 1)
        stamps = every[every >= start]
        if every.empty:
            st.html(ui.empty_state('No applications yet', 'The chart appears as soon as candidates apply to a '
                                   'position.'))
        else:
            freq = 'D' if days <= 31 else 'W-MON'
            idx = pd.date_range(start, today, freq='D')
            daily = stamps.dt.normalize().value_counts().reindex(idx, fill_value=0)
            series = daily.resample(freq).sum() if freq != 'D' else daily
            df = pd.DataFrame({'Date': series.index, 'New': series.values, 'Applications': series.cumsum().values})
            label = 'Week of' if freq != 'D' else 'Day'
            base = alt.Chart(df).encode(x=alt.X('Date:T', title=None, axis=alt.Axis(format='%d %b', labelAngle=0,
                                                                                      grid=False, tickCount=6)))
            area = base.mark_area(line={'color': ui.theme.HONEY, 'strokeWidth': 2.2}, interpolate='monotone',
                                  color=alt.Gradient(gradient='linear', x1=1, x2=1, y1=1, y2=0, stops=[
                                      alt.GradientStop(color='rgba(167,139,250,0)', offset=0),
                                      alt.GradientStop(color='rgba(167,139,250,.38)', offset=1)])).encode(
                y=alt.Y('Applications:Q', title=None, axis=alt.Axis(tickMinStep=1, format='d')))
            hover = alt.selection_point(fields=['Date'], nearest=True, on='pointerover', empty=False)
            dots = base.mark_circle(size=70, color=ui.theme.HONEY, stroke=ui.theme.INK, strokeWidth=2).encode(
                y='Applications:Q', opacity=alt.condition(hover, alt.value(1), alt.value(0)),
                tooltip=[alt.Tooltip('Date:T', title=label, format='%d %b %Y'),
                         alt.Tooltip('New:Q', title='New applications'),
                         alt.Tooltip('Applications:Q', title='Total in this period')]).add_params(hover)
            rule = base.mark_rule(color='rgba(244,244,245,.25)', strokeDash=[3, 3]).encode(
                opacity=alt.condition(hover, alt.value(1), alt.value(0)))
            st.altair_chart((area + rule + dots).properties(height=230), use_container_width=True)
            st.caption(f'Running total: {len(stamps)} application(s) added in this period · real records only')
    with right.container(border=True, key='dash_bands'):
        st.markdown('#### Applicant distribution')
        dist = {name: 0 for name in ui.BAND_COLOURS}
        dist['Awaiting assessment'] = 0
        open_ids = {j['id'] for j in open_jobs}
        if open_jobs:
            sm = score_matrix(cands, open_jobs)
            for x in live_apps:
                if x['job_id'] in open_ids and x['status'] in wf.OPEN_APP and x['candidate_id'] in r_ids:
                    c = by_c[x['candidate_id']]
                    row = sm[(sm['job_id'] == x['job_id']) & (sm['candidate_id'] == c['id'])]
                    if is_final(c) and len(row):
                        dist[row['band'].iloc[0]] += 1
                    else:
                        dist['Awaiting assessment'] += 1
        st.caption('Open applications on open positions, by recommendation band')
        st.html(ui.distribution(dist, sum(dist.values())))

    shell.maybe_tour(user)


# ================================================================== Positions
def page_jobs():
    con = get_db()
    page_header('Job positions', 'Create a position from a job description, then publish it. Only Active positions '
                'accept new candidates; pause, close, reopen or archive them here.', 'jobs')
    if st.button(':material/add: Create a position', type='primary'):
        dlg_job_form()
    jobs = db.jobs(con)
    apps = db.applications(con)
    tabs = st.tabs([f"{wf.JOB_STATUS[s][0]} ({sum(j['status'] == s for j in jobs)})"
                    for s in ['active', 'draft', 'on_hold', 'closed']])
    for tab, status in zip(tabs, ['active', 'draft', 'on_hold', 'closed']):
        with tab:
            group = [j for j in jobs if j['status'] == status]
            if not group:
                st.info({'active': 'No active positions. Publish a draft or create a position.',
                         'draft': 'No drafts.', 'on_hold': 'No positions on hold.',
                         'closed': 'No closed positions. Closed positions can be reopened or archived.'}[status])
            for j in group:
                ja = [a for a in apps if a['job_id'] == j['id']]
                with st.container(border=True):
                    st.markdown(f"#### {j['title']} {ui.job_badge(j['status'])}", unsafe_allow_html=True)
                    weight = 'technical score only' if tech_only(j) else f"technical weight {j['tech_weight']:g}"
                    st.caption(f"{j['role']} · min. {j['min_experience']:g} years · English "
                               f"{ENGLISH_NAME.get(j['english_level'], 'Not stated')} · {weight} · {len(ja)} "
                               f"application(s), {sum(a['status'] in wf.OPEN_APP for a in ja)} open")
                    with st.expander('Job description'):
                        st.text(j['jd_text'][:2500])
                    buttons = []
                    if status != 'draft':
                        buttons.append((':material/leaderboard: Rankings', lambda j=j: go(PAGE_RANKING, ranking_job=j['id']), 'primary'))
                    buttons.append((':material/edit: Edit', lambda j=j: dlg_job_form(j['id']), 'secondary'))
                    for new in sorted(wf.JOB_TRANSITIONS[status]):
                        buttons.append((wf.JOB_ACTIONS[(status, new)],
                                        lambda j=j, new=new: dlg_job_status(j['id'], new), 'secondary'))
                    if status == 'draft':
                        buttons.append((':material/delete: Delete', lambda j=j: dlg_delete_job(j['id']), 'secondary'))
                    cols = st.columns(len(buttons))
                    for col, (label, fn, kind) in zip(cols, buttons):
                        if col.button(label, key=f"jb_{j['id']}_{label}", type=kind, use_container_width=True):
                            fn()
    archived = [j for j in jobs if j['status'] == 'archived']
    if archived:
        st.caption(f'{len(archived)} archived position(s) are in the Archive.')
        st.page_link(PAGE_ARCHIVE, label='Open Archive', icon=':material/inventory_2:')


# ================================================================== Add candidates
def _new_item(text, source):
    ref = ss['next_ref']
    ss['next_ref'] += 1
    p = extract_profile(text, source if source not in ('Pasted text', 'Manual entry') else None) if text else {}
    item = {'ref': ref, 'source': source, 'text': text, 'name': p.get('name', ''), 'title': p.get('title', ''),
            'email': p.get('email', ''), 'exp': p.get('experience_years'),
            'english': ENGLISH_NAME.get(p.get('english_level', -1), 'Not stated'),
            'education': p.get('education') or 'Not stated', 'skills': get_engine().skills(text) if text else []}
    return item


def _candidate_card(item, n, jobs):
    ref = item['ref']
    con = get_db()
    with st.container(border=True):
        head, remove = st.columns([8, 1])
        head.markdown(f"#### {n}. {ss.get(f'name_{ref}') or item['name'] or 'Unnamed candidate'}")
        head.caption(f"Source: {item['source']}")
        if remove.button(':material/delete:', key=f'rm_{ref}', help='Remove from this list'):
            ss['staged'] = [s for s in ss['staged'] if s['ref'] != ref]
            notify('Removed from the list.', ':material/delete:')
            st.rerun()
        st.markdown('**:material/person: Basic information**')
        a, b, c = st.columns(3)
        a.text_input('Full name *', item['name'], key=f'name_{ref}')
        b.text_input('E-mail', item['email'], key=f'email_{ref}')
        c.text_input('Current title', item['title'], key=f'title_{ref}')
        a, b, c, d = st.columns(4)
        a.number_input('Experience (years)', 0.0, 50.0, float(item['exp'] or 0.0), 0.5, key=f'exp_{ref}',
                       help='Suggested from dates in the resume. Please check. ' + guides.HELP['exp'])
        b.selectbox('English level', list(ENGLISH), list(ENGLISH).index(item['english']), key=f'eng_{ref}')
        c.selectbox('Education', EDUCATION, EDUCATION.index(item['education']), key=f'edu_{ref}')
        d.selectbox('Applying for', [POOL] + [job_label(j) for j in jobs], key=f'job_{ref}',
                    help='Only active positions are listed.')
        st.markdown('**:material/build: Skills**')
        st.multiselect(f"{len(item['skills'])} skills detected. Click × to remove; type to add.",
                       get_engine().skill_names, item['skills'], key=f'skills_{ref}', help=guides.HELP['skills'])
        dups = db.find_duplicates(con, ss.get(f'name_{ref}', item['name']), ss.get(f'email_{ref}', item['email']),
                                  item['text'])
        if dups:
            st.warning(':material/warning: Possible duplicate: ' + '; '.join(
                f"**{c['name']}** (#{c['id']}{', archived' if c.get('archived_at') else ''}): {why}" for c, why in dups))
            default = 2 if any('identical resume' in why for _, why in dups) else 1
            st.radio('How should this resume be handled?', DUP_CHOICES, index=default, key=f'dup_{ref}', horizontal=True)
            if len(dups) > 1:
                st.selectbox('Existing record to update', [c['id'] for c, _ in dups], key=f'dupid_{ref}',
                             format_func=lambda i: f"#{i} {db.candidate(con, i)['name']}")
        if item['text']:
            with st.expander(':material/description: Resume text'):
                st.text(item['text'][:4000])
        else:
            st.text_area('Resume text or notes (optional; improves the analysis)', key=f'text_{ref}', height=90)


def _analyse_staged(con, jobs):
    by_label = {job_label(j): j['id'] for j in jobs}
    missing = [i for i, it in enumerate(ss['staged'], start=1) if not ss.get(f"name_{it['ref']}", '').strip()]
    if missing:
        st.error(f"Please enter a name for candidate(s) {', '.join(map(str, missing))} before analysing.")
        return
    ids, skipped = [], 0
    loading = ui.orb(f"Analysing {len(ss['staged'])} resume(s) against your positions")
    loading.__enter__()
    with st.status('Analysing resumes…', expanded=True) as status:
        for it in ss['staged']:
            ref = it['ref']
            name = ss[f'name_{ref}'].strip()
            skills = ss.get(f'skills_{ref}', [])
            text = it['text'] or ss.get(f'text_{ref}', '')
            if not text.strip():
                text = f"{ss.get(f'title_{ref}', '')}. Skills: {', '.join(skills)}"
            job_id = by_label.get(ss.get(f'job_{ref}'))
            choice = ss.get(f'dup_{ref}')
            filename = it['source'] if it['source'] not in ('Pasted text', 'Manual entry') else None
            try:
                if choice == DUP_CHOICES[2]:
                    st.write(f'Skipped {name} (duplicate).')
                    skipped += 1
                    continue
                if choice == DUP_CHOICES[1]:
                    dups = db.find_duplicates(con, name, ss.get(f'email_{ref}', ''), it['text'])
                    target = ss.get(f'dupid_{ref}') or dups[0][0]['id']
                    if db.candidate(con, target).get('archived_at'):
                        db.restore_candidate(con, target)
                    st.write(f'Updating the existing record of {name}…')
                    db.replace_resume(con, target, text, filename, skills)
                    if job_id and not db.application(con, target, job_id):
                        db.create_application(con, target, job_id)
                    ids.append(target)
                    continue
                st.write(f'Reading and scoring {name}…')
                cid, _ = db.add_candidate(
                    con, name, text, filename, title=ss.get(f'title_{ref}', ''),
                    experience_years=float(ss.get(f'exp_{ref}', 0.0)),
                    english_level=ENGLISH[ss.get(f'eng_{ref}', 'Not stated')], education=edu_value(ss.get(f'edu_{ref}')),
                    skills=skills, applied_job_id=job_id, email=ss.get(f'email_{ref}', '').strip())
                ids.append(cid)
            except db.WorkflowError as exc:
                st.error(f'{name}: {exc}')
        score_matrix([db.candidate(con, i) for i in ids], jobs)
        status.update(label='Resume analysis complete', state='complete')
    loading.__exit__(None, None, None)
    ss['batch'] = ids
    ss['staged'] = []
    ss['upload_round'] += 1
    ss['seen_files'] = set()
    notify(f'{len(ids)} resume(s) analysed' + (f', {skipped} duplicate(s) skipped.' if skipped else '.'))
    st.rerun()


def target_job(con, c, jobs, scores):
    """The position to show first: the candidate's open application, else their best active match."""
    by_id = {j['id']: j for j in jobs}
    for a in apps_of(con, c['id']):
        if a['job_id'] in by_id and a['status'] in wf.OPEN_APP:
            return by_id[a['job_id']]
    s = scores[scores['candidate_id'] == c['id']]
    return by_id[int(s.loc[s['technical'].idxmax(), 'job_id'])] if len(s) else (jobs[0] if jobs else None)


def _batch_view(con, jobs):
    cands = [c for c in (db.candidate(con, i) for i in ss['batch']) if c and not c.get('archived_at')]
    if not cands:
        ss['batch'] = []
        st.rerun()
    st.caption('Initial resume results are below. Next, decide how each candidate completes the personality '
               'assessment. You can leave this page and continue later from **Candidates**.')
    scores = score_matrix(cands, jobs)
    titles = {j['id']: j['title'] for j in jobs}
    for c in cands:
        job = target_job(con, c, jobs, scores)
        r = evaluate(c, job)
        if r is None:
            continue
        app = db.application(con, c['id'], job['id'])
        with st.container(border=True):
            head, stat = st.columns([3, 2], vertical_alignment='center')
            head.markdown(f"### {c['name']}")
            head.caption(f"{c['title'] or 'No title'} · {(c['experience_years'] or 0):g} years · "
                         f"{'applying for' if app else 'best match (talent pool):'} **{job['title']}**")
            stat.markdown(ui.assessment_badge(c['assessment_status']), unsafe_allow_html=True)
            ui.timeline(stage_states(c, app))
            a, b = st.columns([3, 2])
            with a:
                st.markdown('**Step 2 · Resume analysis**')
                t = r['technical']
                st.markdown(f"<span class='ui-big'>{t['technical_score'] * 100:.0f}%</span> "
                            "<span class='ui-muted'>initial resume & technical match</span>"
                            + ui.bar('ML field fit', t['fit_probability']) + ui.bar('Skills match', t['skill_coverage'])
                            + ui.bar('Experience', t['experience_fit'])
                            + '<b>Matched:</b> ' + ui.chips(t['matched_skills'], 'ok')
                            + '<br><b>Missing:</b> ' + ui.chips(t['missing_skills'][:10], 'miss'),
                            unsafe_allow_html=True)
            with b:
                st.markdown('**Other active positions (resume match)**')
                s = scores[scores['candidate_id'] == c['id']].sort_values('technical', ascending=False)
                st.markdown(''.join(ui.bar(titles[x.job_id], x.technical, colour='#8A8A93') for x in s.itertuples()),
                            unsafe_allow_html=True)
            st.markdown('**Step 3 · Personality assessment decision**')
            assessment_actions(c, job['title'], PAGE_ADD, f"b{c['id']}")
            if st.button(':material/person: Open candidate profile', key=f"fe_{c['id']}"):
                go(PAGE_PROFILE, profile_candidate=c['id'], profile_job=job['id'], profile_back=PAGE_ADD)
    a, b = st.columns(2)
    if a.button(':material/add: Upload more resumes', use_container_width=True):
        ss['batch'] = []
        st.rerun()
    b.page_link(PAGE_POOL, label='Go to all candidates', icon=':material/group:')


def page_add():
    con = get_db()
    jobs = db.jobs(con, ['active'])
    for key, val in [('staged', []), ('seen_files', set()), ('upload_round', 0), ('next_ref', 1), ('batch', [])]:
        ss.setdefault(key, val)
    page_header('Upload resumes', 'Upload resumes (PDF, DOCX or text), check what was read, then run the resume analysis. Candidates can be linked to an active position now or later.', 'add')
    in_batch = bool(ss['batch']) and not ss['staged']
    ui.steps(['Upload & check', 'Resume analysis', 'Personality decision', 'Assessment', 'Final evaluation'],
             1 if in_batch else 0)
    st.write('')
    if not jobs:
        st.warning('There is no **active** position. Publish a position first, so resumes can be analysed against it.')
        st.page_link(PAGE_JOBS, label='Go to Positions', icon=':material/content_paste:')
        return
    if in_batch:
        _batch_view(con, jobs)
        return

    with st.container(border=True):
        st.markdown('**Step 1 · Upload resumes.** Drop one or more PDF, DOCX or TXT files. Details are extracted '
                    'automatically and checked for duplicates; you can correct everything before the analysis.')
        files = st.file_uploader('Resumes', type=['pdf', 'docx', 'txt'], accept_multiple_files=True,
                                 key=f"up_{ss['upload_round']}", label_visibility='collapsed')
        if st.button(':material/add: Add a candidate manually', use_container_width=True,
                     help='No resume file? Type the details in yourself.'):
            ss['staged'].append(_new_item('', 'Manual entry'))
            st.rerun()

    new = False
    todo = [f for f in files or [] if (f.name, f.size) not in ss['seen_files']]
    scan = bool(todo) and st.button(f':material/document_scanner: Confirm and scan {len(todo)} resume(s)',
                                    type='primary', use_container_width=True, key='scan_go')
    if todo and scan:
        with ui.orb('Reading resumes') as loading:
            for k, f in enumerate(todo, start=1):
                ss['seen_files'].add((f.name, f.size))
                loading.update(f'Reading {f.name} ({k} of {len(todo)})')
                try:
                    text = read_resume(f.name, f.getvalue())
                except Exception as exc:
                    st.error(f'Could not read {f.name}: {exc}. Check the file or add the candidate manually instead.')
                    continue
                if len(text.strip()) < 30:
                    st.warning(f'{f.name}: almost no text found (scanned image?). Add the candidate manually instead.')
                    continue
                loading.update(f'Finding skills and experience in {f.name}')
                ss['staged'].append(_new_item(text, f.name))
                new = True
    if new:
        notify('Resume details extracted. Please check them.')
        st.rerun()

    if not ss['staged']:
        if not todo:
            st.info('No resumes in the list yet. Upload files or add a candidate manually.')
        return
    st.markdown(f"**Check each candidate ({len(ss['staged'])}).** Everything was filled in automatically; correct "
                'anything that looks wrong. Fields marked * are required.')
    for n, item in enumerate(ss['staged'], start=1):
        _candidate_card(item, n, jobs)
    a, b = st.columns([1, 3])
    if a.button(':material/close: Cancel upload', use_container_width=True):
        dlg_cancel_upload()
    if b.button(f":material/manage_search: Analyse {len(ss['staged'])} resume(s)", type='primary', use_container_width=True):
        _analyse_staged(con, jobs)


# ================================================================== Candidates
def _open(apps):
    return [a for a in apps if a['status'] in wf.OPEN_APP]


POOL_FILTERS = {
    'All': lambda c, apps: True,
    'Needs action': lambda c, apps: bool(_open(apps)) and (
        c['assessment_status'] in ('not_requested', 'expired', 'cancelled')
        or (is_final(c) and any(a['status'] in ('active', 'shortlisted') for a in apps))),
    'Waiting for candidate': lambda c, apps: bool(_open(apps)) and c['assessment_status'] in ('invited', 'in_progress'),
    'Decided': lambda c, apps: any(a['status'] in ('shortlisted', 'hired', 'rejected', 'withdrawn') for a in apps),
    'Talent pool': lambda c, apps: not any(a['status'] in wf.OPEN_APP | {'hired'} for a in apps),
}
FILTER_HELP = {
    'Needs action': 'HR has the next step: choose how the assessment is taken, resend an expired invitation, or '
                    'record a decision.',
    'Waiting for candidate': 'The questionnaire was sent or started; the candidate has the next step.',
    'Decided': 'Shortlisted, hired, rejected or withdrawn for at least one position.',
    'Talent pool': 'No open application; can be added to any position.',
}


def next_step(c, apps):
    """The one sentence HR needs on a candidate card: what happens next and who does it."""
    status = c['assessment_status']
    if any(a['status'] == 'hired' for a in apps):
        return 'Hired. No action needed.'
    if not _open(apps):
        return 'In the talent pool: add to a position to start.'
    if status == 'not_requested':
        return 'Next for HR: choose how the personality assessment is taken.'
    if status in ('invited', 'in_progress'):
        return 'Waiting for the candidate to finish the questionnaire.'
    if status in ('expired', 'cancelled'):
        return 'Next for HR: resend the invitation or answer on site.'
    if any(a['status'] == 'shortlisted' for a in apps):
        return 'Next for HR: hire or reject.'
    return 'Next for HR: record a decision.'


def main_app(apps):
    """The application that shows the candidate's progress best (furthest along)."""
    order = {'hired': 0, 'shortlisted': 1, 'active': 2, 'rejected': 3, 'withdrawn': 4, 'closed': 5}
    return min(apps, key=lambda a: order.get(a['status'], 9)) if apps else None


def page_pool():
    con = get_db()
    page_header('Candidates', 'All active candidate records, their recruitment status and the next action.', 'pool')
    cands = db.candidates(con)
    if not cands:
        st.html(ui.empty_state('No candidates yet', 'Upload resumes to create candidate records. Each resume is '
                               'analysed and matched against your positions.'))
        st.page_link(PAGE_ADD, label='Upload resumes', icon=':material/upload_file:')
        return
    jobs = db.jobs(con, ['active', 'on_hold'])
    a, b = st.columns([2, 4])
    query = a.text_input('Search', placeholder='Name, title, e-mail or skill', label_visibility='collapsed',
                         key='pool_query')
    apps = {c['id']: apps_of(con, c['id']) for c in cands}
    counts = {k: sum(f(c, apps[c['id']]) for c in cands) for k, f in POOL_FILTERS.items()}
    if ss.get('pool_filter') not in POOL_FILTERS:
        ss['pool_filter'] = 'All'
    which = b.segmented_control('Filter', list(POOL_FILTERS), default=ss['pool_filter'],
                                format_func=lambda k: f'{k} ({counts[k]})', label_visibility='collapsed')
    ss['pool_filter'] = which or 'All'
    if ss['pool_filter'] in FILTER_HELP:
        st.caption(FILTER_HELP[ss['pool_filter']])
    scores = score_matrix(cands, jobs)
    titles = {j['id']: j['title'] for j in db.jobs(con)}
    shown = [c for c in cands
             if (not query or query.lower() in f"{c['name']} {c['title']} {c.get('email', '')} {' '.join(c['skills'])}".lower())
             and POOL_FILTERS[ss['pool_filter']](c, apps[c['id']])]
    st.caption(f'{len(shown)} of {len(cands)} candidates')
    if not shown:
        st.info('No candidates match this filter.')
    grid = st.columns(2)
    for i, c in enumerate(shown):
        rs = wf.candidate_status(False, [x['status'] for x in apps[c['id']]])
        s = scores[scores['candidate_id'] == c['id']]
        col = 'overall' if is_final(c) else 'technical'
        best = s.loc[s[col].idxmax()] if len(s) else None
        with grid[i % 2]:
            with st.container(border=True):
                st.markdown(f"**{c['name']}** {ui.sample_tag() if db.is_sample(c) else ''}<br>"
                            f"{ui.recruitment_badge(rs)} {ui.assessment_badge(c['assessment_status'])}",
                            unsafe_allow_html=True)
                st.caption(f"{c['title'] or 'No title'} · {(c['experience_years'] or 0):g} years")
                app_txt = ', '.join(f"{titles.get(x['job_id'], '?')} ({wf.APP_STATUS[x['status']][0]})"
                                    for x in apps[c['id']])
                st.caption('Applications: ' + (app_txt or 'none (talent pool)'))
                st.html(ui.progress_line(stage_states(c, main_app(apps[c['id']])), next_step(c, apps[c['id']])))
                if best is not None:
                    lbl = 'Best overall' if is_final(c) else 'Best resume match'
                    st.markdown(ui.bar(f"{lbl}: {titles[best['job_id']]}", best[col],
                                       colour=ui.BAND_COLOURS[best['band']] if is_final(c) else '#8A8A93'),
                                unsafe_allow_html=True)
                x, y, z = st.columns([2, 1, 1])
                if x.button('Open', key=f"o_{c['id']}", type='primary', use_container_width=True):
                    go(PAGE_PROFILE, profile_candidate=c['id'], profile_job=None, profile_back=PAGE_POOL)
                if y.button(':material/edit:', key=f"e_{c['id']}", help='Edit details', use_container_width=True):
                    dlg_edit_candidate(c['id'])
                if z.button(':material/inventory_2:', key=f"a_{c['id']}", help='Archive (recoverable)', use_container_width=True):
                    dlg_archive_candidate(c['id'])


# ================================================================== Pipeline (ranking per position)
def _rank_card(rank, c, r, job, app):
    final = final_for(c, job)
    with st.container(border=True):
        y, z, v = st.columns([2.8, 4, 1.5], vertical_alignment='center')
        score = r['overall'] if final else r['technical']
        tag = ui.badge(r['band']) if final else ui.assessment_badge(c['assessment_status'])
        status_html = ui.app_badge(app['status']) if app else ui.pill('Talent pool', '#8A8A93')
        y.markdown(f"<span class='ui-rank'>#{rank}</span>&nbsp; **{c['name']}** {status_html} "
                   f"{ui.sample_tag() if db.is_sample(c) else ''}<br>"
                   f"<span class='ui-muted'>{ui.esc(c['title'] or '')}</span><br>"
                   f"<span class='ui-big' style='font-size:1.8rem'>{score * 100:.0f}%</span> {tag}<br>"
                   f"{ui.px_meter(score, ui.BAND_COLOURS[r['band']] if final else '#8A8A93', 20, 7)}"
                   f"<div class='ui-muted'>{'overall recommendation' if final else 'initial resume match'}</div>",
                   unsafe_allow_html=True)
        bars = [('Technical', r['technical'], None), ('Skills match', r['skill_coverage'], None),
                ('Experience', r['experience_fit'], None)]
        if final and not tech_only(job):
            pfit = None if pd.isna(r['personality_fit']) else r['personality_fit']
            bars.append(('Personality', pfit, None if pfit is not None else 'unreliable'))
        z.html(''.join(ui.px_row(lbl, val, note=n) for lbl, val, n in bars))
        if app:
            if v.button('Open', key=f"rk_{c['id']}_{job['id']}", use_container_width=True, type='primary'):
                go(PAGE_PROFILE, profile_candidate=c['id'], profile_job=job['id'], profile_back=PAGE_RANKING)
        elif job['status'] == 'active':
            if v.button(':material/add: Add', key=f"ad_{c['id']}_{job['id']}", use_container_width=True,
                        help='Create an application for this position'):
                act(lambda: db.create_application(get_db(), c['id'], job['id']), f"{c['name']} added to {job['title']}.")
            if v.button('Open', key=f"rk_{c['id']}_{job['id']}", use_container_width=True):
                go(PAGE_PROFILE, profile_candidate=c['id'], profile_job=job['id'], profile_back=PAGE_RANKING)


def page_ranking():
    con = get_db()
    page_header('Rankings & results', 'Applicants ranked per position with their recommendation band. Open a candidate '
                'to see why they scored as they did.', 'ranking')
    jobs = db.jobs(con, ['active', 'on_hold', 'closed'])
    cands = db.candidates(con)
    if not jobs or not cands:
        st.html(ui.empty_state('Nothing to rank yet', 'Rankings need at least one position and one candidate.'))
        a, b, _ = st.columns([1, 1, 2])
        with a:
            st.page_link(PAGE_JOBS, label='Create a position', icon=':material/work:')
        with b:
            st.page_link(PAGE_ADD, label='Upload resumes', icon=':material/upload_file:')
        return
    ids = [j['id'] for j in jobs]
    default = ids.index(ss['ranking_job']) if ss.get('ranking_job') in ids else 0
    job = jobs[st.selectbox('Position', range(len(jobs)), index=default, format_func=lambda i: job_label(jobs[i]))]
    ss['ranking_job'] = job['id']
    if job['status'] != 'active':
        st.info(f"This position is **{wf.JOB_STATUS[job['status']][0]}**: no new candidates can be added.")
    w = float(job['tech_weight'])
    st.caption(f'Overall = {w:.2f} × technical + {1 - w:.2f} × personality. Change the weighting by editing the '
               'position (Job positions).')
    scores = score_matrix(cands, [job])
    by_c = {c['id']: c for c in cands}
    apps = {a['candidate_id']: a for a in db.applications(con, job_id=job['id']) if a['candidate_id'] in by_c}
    rows = scores.to_dict('records')
    key = lambda r: -(r['overall'] if final_for(by_c[r['candidate_id']], job) else r['technical'])
    open_rows = sorted([r for r in rows if r['candidate_id'] in apps
                        and apps[r['candidate_id']]['status'] in wf.OPEN_APP], key=key)
    decided = sorted([r for r in rows if r['candidate_id'] in apps
                      and apps[r['candidate_id']]['status'] not in wf.OPEN_APP], key=key)
    t1, t2 = st.tabs([f':material/leaderboard: Candidates ({len(open_rows)})', f':material/folder: Decided ({len(decided)})'])
    with t1:
        if not open_rows:
            st.info('No open applications for this position yet.')
        for rank, r in enumerate(open_rows, start=1):
            _rank_card(rank, by_c[r['candidate_id']], r, job, apps[r['candidate_id']])
    with t2:
        st.caption('Hired, rejected, withdrawn and closed applications. Their evaluations are kept; applications can '
                   'be reopened from the candidate profile.')
        if not decided:
            st.info('No decided applications yet.')
        for rank, r in enumerate(decided, start=1):
            _rank_card(rank, by_c[r['candidate_id']], r, job, apps[r['candidate_id']])


# ================================================================== Candidate profile
def page_profile():
    con = get_db()
    page_header('Candidate evaluation', 'Scores, explanations, the personality assessment and the recruitment '
                'decision for one candidate.', 'profile')
    back = ss.get('profile_back') or PAGE_POOL
    if st.button(f'← Back to {back.title}'):
        go(back)
    cands = db.candidates(con, include_archived=True)
    if not cands:
        st.html(ui.empty_state('No candidates to evaluate', 'Upload resumes first; each candidate then gets a full '
                               'evaluation here.'))
        st.page_link(PAGE_ADD, label='Upload resumes', icon=':material/upload_file:')
        return
    ids = [c['id'] for c in cands]
    if ss.get('profile_candidate') not in ids and str(st.query_params.get('id', '')).isdigit():
        ss['profile_candidate'] = int(st.query_params['id'])
    default = ids.index(ss['profile_candidate']) if ss.get('profile_candidate') in ids else 0
    cand = cands[st.selectbox('Candidate', range(len(cands)), index=default, format_func=lambda i: f"{cands[i]['name']} "
                              f"(#{cands[i]['id']}){' · archived' if cands[i].get('archived_at') else ''}"
                              f"{' · SAMPLE' if db.is_sample(cands[i]) else ''}")]
    if cand['id'] != ss.get('profile_candidate'):
        ss['profile_job'] = None
    ss['profile_candidate'] = cand['id']
    st.query_params['id'] = str(cand['id'])
    archived = bool(cand.get('archived_at'))
    apps = apps_of(con, cand['id'])
    all_jobs = {j['id']: j for j in db.jobs(con)}

    # ---- header and record actions
    rs = recruitment_status(con, cand)
    ui.card(f"<h4>{ui.esc(cand['name'])} &nbsp;{ui.recruitment_badge(rs)} {ui.assessment_badge(cand['assessment_status'])}"
            f" {ui.sample_tag() if db.is_sample(cand) else ''}"
            f"</h4><div class='ui-muted'>{ui.esc(cand['title'] or 'No title')} · {(cand['experience_years'] or 0):g} years · "
            f"English {ENGLISH_NAME.get(cand['english_level'], 'Not stated')} · "
            f"{ui.esc(cand['education'] or 'Education not stated')} · {ui.esc(cand.get('email') or 'no e-mail')} · "
            f"resume: {ui.esc(cand.get('cv_filename') or 'text')} · added {(cand.get('created_at') or '')[:10]}</div>"
            f"<div style='margin-top:8px'>{ui.chips(cand['skills'])}</div>")
    if archived:
        st.warning(f"This candidate was archived on {cand['archived_at'][:10]}. The record is read-only.")
        a, b = st.columns(2)
        if a.button(':material/restore_from_trash: Restore candidate', type='primary'):
            act(lambda: db.restore_candidate(con, cand['id']), f"{cand['name']} restored.")
        if b.button(':material/delete: Delete permanently'):
            dlg_delete_candidate(cand['id'])
    else:
        a, b, c, d = st.columns(4)
        if a.button(':material/edit: Edit details', use_container_width=True):
            dlg_edit_candidate(cand['id'])
        if b.button(':material/description: Replace resume', use_container_width=True):
            dlg_replace_resume(cand['id'])
        if c.button(':material/add: Add to position', use_container_width=True):
            dlg_add_to_position(cand['id'])
        if d.button(':material/inventory_2: Archive', use_container_width=True):
            dlg_archive_candidate(cand['id'])

    # ---- applications
    st.subheader('Applications')
    if not apps:
        st.info('Not linked to any position (talent pool). Use **Add to position** to start a recruitment process.')
    scores = score_matrix([cand], [all_jobs[a['job_id']] for a in apps]) if apps else EMPTY_SCORES
    for a in apps:
        j = all_jobs[a['job_id']]
        s = scores[scores['job_id'] == j['id']]
        val = (s['overall'].iloc[0] if is_final(cand) else s['technical'].iloc[0]) if len(s) else None
        with st.container(border=True):
            x, y, z = st.columns([3, 3, 1.2], vertical_alignment='center')
            stage = wf.app_stage('active', cand['assessment_status']) if a['status'] == 'active' else ''
            x.markdown(f"**{j['title']}** {ui.job_badge(j['status'])}<br>{ui.app_badge(a['status'])} "
                       f"<span class='ui-muted'>{stage}</span>",
                       unsafe_allow_html=True)
            y.markdown(ui.bar('Overall' if is_final(cand) else 'Resume match', val), unsafe_allow_html=True)
            if z.button('Selected' if ss.get('profile_job') == j['id'] else 'View', key=f"sel_{a['id']}",
                        use_container_width=True, disabled=ss.get('profile_job') == j['id']):
                ss['profile_job'] = j['id']
                st.rerun()
    hired_elsewhere = [a for a in apps if a['status'] == 'hired']
    others_open = [a for a in apps if a['status'] in wf.OPEN_APP]
    if hired_elsewhere and others_open:
        st.warning(f"Hired for {all_jobs[hired_elsewhere[0]['job_id']]['title']}, but "
                   f"{len(others_open)} other application(s) are still open. Consider marking them Withdrawn.")

    # ---- personality assessment (candidate level)
    st.subheader('Personality assessment')
    with st.container(border=True):
        job_for_msg = all_jobs[apps[0]['job_id']]['title'] if apps else 'your application'
        assessment_actions(cand, job_for_msg, PAGE_PROFILE, f"p{cand['id']}")

    # ---- evaluation for a position
    st.subheader('Evaluation')
    eval_jobs = [all_jobs[a['job_id']] for a in apps] + [j for j in db.jobs(con, ['active'])
                                                         if j['id'] not in {a['job_id'] for a in apps}]
    if not eval_jobs:
        st.info('No position to evaluate against.')
        return
    jids = [j['id'] for j in eval_jobs]
    pref = ss.get('profile_job') if ss.get('profile_job') in jids else jids[0]
    job = eval_jobs[st.selectbox('Evaluate for position', range(len(eval_jobs)), index=jids.index(pref),
                                 format_func=lambda i: eval_jobs[i]['title'] + (
                                     ' · application' if eval_jobs[i]['id'] in {a['job_id'] for a in apps}
                                     else ' · preview (not applied)'))]
    ss['profile_job'] = job['id']
    app = db.application(con, cand['id'], job['id'])
    ui.timeline(stage_states(cand, app))
    r = evaluate(cand, job)
    if r is None:
        return
    t1, t2, t3, t4 = st.tabs(['① Resume & technical', '② Personality & role', '③ Overall recommendation',
                              '④ Recruitment status'])
    with t1:
        technical_section(cand, job, r)
        with st.expander(':material/description: Original resume text'):
            st.text(cand['cv_text'][:6000])
    with t2:
        personality_section(r)
    with t3:
        overall_section(cand, r)
    with t4:
        if not app:
            st.info('This is a preview: the candidate has not applied for this position.')
            x, y, _ = st.columns([1.3, 1.3, 3])
            if job['status'] == 'active' and not archived and x.button(':material/add: Add to this position',
                                                                       type='primary', use_container_width=True):
                act(lambda: db.create_application(con, cand['id'], job['id']), f"Added to {job['title']}.")
            if not archived and y.button(':material/person_remove: Remove candidate', use_container_width=True,
                                         key=f"rm_{cand['id']}"):
                dlg_archive_candidate(cand['id'])
        else:
            stage = f" · {wf.app_stage('active', cand['assessment_status'])}" if app['status'] == 'active' else ''
            st.markdown(f"Current status: {ui.app_badge(app['status'])}{stage}", unsafe_allow_html=True)
            options = sorted(wf.APP_TRANSITIONS[app['status']])
            if archived or job['status'] == 'archived':
                st.caption('Read-only (archived).')
            elif options:
                st.markdown('**Change status**')
                cols = st.columns(len(options))
                for col, new in zip(cols, options):
                    blocked = new in wf.NEEDS_FINAL and not final_for(cand, job)
                    if col.button(wf.APP_ACTIONS[(app['status'], new)], key=f"tr_{app['id']}_{new}",
                                  use_container_width=True, disabled=blocked,
                                  type='primary' if new in ('shortlisted', 'hired') else 'secondary',
                                  help='Requires the final evaluation (complete the personality assessment).'
                                  if blocked else wf.APP_CONSEQUENCE[new]):
                        dlg_app_status(app['id'], cand['id'], job['id'], new)
                if any(new in wf.NEEDS_FINAL for new in options) and not final_for(cand, job):
                    st.caption(':material/lock: Shortlisting and hiring unlock once the final evaluation is available.')
            if not archived and st.button(':material/person_remove: Remove candidate', key=f"rm_{cand['id']}"):
                dlg_archive_candidate(cand['id'])


# ================================================================== Archive
def page_archive():
    con = get_db()
    page_header('Archive', 'Archived records are kept and restorable. Permanent deletion is only possible here.',
                'archive')
    months = settings()['retention_review_months']
    due = {c['id'] for c in db.retention_due(con, months)}
    t1, t2 = st.tabs([f"Candidates ({len(db.candidates(con, archived_only=True))})",
                      f"Positions ({len(db.jobs(con, ['archived']))})"])
    with t1:
        st.caption(f'Records archived for more than {months} months are flagged for a retention review (data '
                   'protection: keep personal data no longer than necessary). Nothing is deleted automatically.')
        arch = db.candidates(con, archived_only=True)
        if not arch:
            st.info('No archived candidates.')
        for c in arch:
            with st.container(border=True):
                x, y = st.columns([4, 3], vertical_alignment='center')
                x.markdown(f"**{c['name']}** · archived {c['archived_at'][:10]}"
                           + (" · :material/warning: <b>retention review due</b>" if c['id'] in due else '')
                           + f"<br><span class='ui-muted'>{ui.esc(c['title'] or '')}</span>", unsafe_allow_html=True)
                a, b, d = y.columns(3)
                if a.button('View', key=f"av_{c['id']}", use_container_width=True):
                    go(PAGE_PROFILE, profile_candidate=c['id'], profile_back=PAGE_ARCHIVE)
                if b.button('Restore', key=f"ar_{c['id']}", use_container_width=True):
                    act(lambda c=c: db.restore_candidate(con, c['id']), f"{c['name']} restored.")
                if d.button('Delete', key=f"ad_{c['id']}", use_container_width=True):
                    dlg_delete_candidate(c['id'])
    with t2:
        arch_jobs = db.jobs(con, ['archived'])
        if not arch_jobs:
            st.info('No archived positions.')
        for j in arch_jobs:
            with st.container(border=True):
                x, y = st.columns([4, 3], vertical_alignment='center')
                x.markdown(f"**{j['title']}** · {len(db.applications(con, job_id=j['id']))} application(s) kept")
                a, b = y.columns(2)
                if a.button('Restore', key=f"jr_{j['id']}", use_container_width=True):
                    dlg_job_status(j['id'], 'closed')
                if b.button('Delete', key=f"jd_{j['id']}", use_container_width=True):
                    dlg_delete_job(j['id'])


# ================================================================== Settings
@st.dialog('Save settings?')
def dlg_save_settings(values):
    st.markdown('The new settings apply from now on:\n'
                f"- Invitations expire after **{values['invite_expiry_days']} days** (also checked for invitations "
                'already sent).\n'
                f"- New positions start with technical weight **{values['default_tech_weight']:.2f}** (existing positions "
                'keep theirs).\n'

                f"- Archived records are flagged for review after **{values['retention_review_months']} months**.")
    if confirm_buttons('Save settings'):
        act(lambda: db.save_settings(get_db(), **values), 'Settings saved.')


def page_settings():
    con = get_db()
    page_header('Settings', f"Recruitment settings, data and activity for {ss['user']['company_name']}.", 'settings')
    s = settings()
    t1, t3 = st.tabs(['General', 'Data and Excel'])
    with t1:
        with st.form('settings'):
            a, b = st.columns(2)
            days = a.number_input('Questionnaire link validity (days)', 1, 60, s['invite_expiry_days'])
            months = b.number_input('Retention review after (months in archive)', 1, 120, s['retention_review_months'])
            w = st.slider('Default technical weight for new positions', *TECH_WEIGHT_RANGE, s['default_tech_weight'], 0.05)
            submitted = st.form_submit_button('Review and save', type='primary')
        if submitted:
            dlg_save_settings({'invite_expiry_days': int(days), 'default_tech_weight': float(w),
                               'org_name': s['org_name'], 'retention_review_months': int(months)})
    with t3:
        data_section(con)


def data_section(con):
    with st.container(border=True):
        st.markdown('**Sample (practice) data**')
        has = any(db.is_sample(j) for j in db.jobs(con))
        st.caption('One sample position and six fictional candidates for learning HRH. They are marked Sample, scored '
                   'by the same model, never counted in the dashboard figures, never exported to Excel, and cannot be '
                   'linked to real records. Removing them deletes only those records.')
        if has:
            if st.button('Remove sample data', icon=':material/delete_sweep:'):
                dlg_remove_samples()
        elif st.button('Load sample data', icon=':material/science:'):
            samples.load(con, get_engine())
            notify('Sample data loaded. See the Dashboard or Rankings & results.', ':material/science:')
            st.rerun()
    with st.container(border=True):
        st.markdown('**Import from Excel**')
        st.caption('Add positions or candidates from a workbook that follows the template. Each row is checked; '
                   'duplicates are skipped and existing records are never overwritten.')
        kind = st.segmented_control('What to import', ['positions', 'candidates'], default='positions',
                                    format_func=str.title, key='imp_kind') or 'positions'
        st.download_button(f'Download the {kind} template', excel_sync.template_bytes(kind),
                           file_name=f'{kind}_template.xlsx', icon=':material/description:',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        up = st.file_uploader('Workbook', type=['xlsx'], key=f"imp_{kind}_{ss.get('imp_round', 0)}")
        if up is not None:
            try:
                df = excel_sync.read_upload(up.getvalue())
            except Exception as exc:
                st.error(f'The file could not be read as an Excel workbook: {exc}')
                return
            st.caption(f'{len(df)} row(s) found.')
            st.dataframe(df.head(10), hide_index=True)
            if st.button(f'Import {len(df)} row(s)', type='primary'):
                try:
                    added, skipped = excel_sync.import_rows(con, kind, df, ROLES, get_engine().skills)
                except db.WorkflowError as exc:
                    st.error(str(exc))
                    return
                ss['imp_round'] = ss.get('imp_round', 0) + 1
                ss['imp_result'] = (kind, added, skipped)
                st.rerun()
        if ss.get('imp_result'):
            k, added, skipped = ss.pop('imp_result')
            st.success(f'{added} {k} imported.')
            for m in skipped:
                st.warning(m)


# ================================================================== Personality questionnaire
@st.dialog('Submit your answers?')
def dlg_submit(cid, answers):
    st.markdown('Your 50 answers will be **submitted** and cannot be changed afterwards.')
    a, b = st.columns(2)
    if a.button('Submit', type='primary', use_container_width=True):
        try:
            db.save_responses(session.raw(), cid, answers)
        except db.WorkflowError as exc:
            st.error(str(exc))
            return
        ss['q_stage'] = 'done'
        st.rerun()
    if b.button('Review answers', use_container_width=True):
        st.rerun()


CODE_MESSAGES = {
    'completed': ('success', 'This questionnaire has already been completed. Thank you.'),
    'not_requested': ('warning', 'This assessment has not been opened by the recruiter yet. Please contact them.'),
    'expired': ('error', 'This invitation has expired. Please ask the recruiter to send a new one.'),
    'cancelled': ('error', 'This assessment was cancelled by the recruiter. Please contact them.'),
}


def page_questionnaire():
    ui.inject_css()
    st.html(landing.HIDE_CHROME + '<style>[data-testid="stMainBlockContainer"]{max-width:860px !important;'
            'padding:40px 16px 80px 16px !important;margin:0 auto}</style>')
    st.html(f"<div class='rc-brand'>{landing.wordmark('#FFFFFF')}</div>")
    con = session.raw()
    if ss.get('q_code'):
        ss.update(q_active=ss.pop('q_code'), q_stage='consent', q_answers={}, q_page=0)
    elif st.query_params.get('code') and ss.get('q_stage', 'code') == 'code':
        ss['q_prefill'] = st.query_params.get('code')
    stage = ss.get('q_stage', 'code')
    page_header('Personality questionnaire',
                'For candidates · about 5–8 minutes · progress is saved after every page.', 'questionnaire')
    if ss.get('q_from_hr') and ss.get('q_back') and stage != 'done':
        if st.button(f"← Back to {ss['q_back'].title} (recruiter)"):
            if stage == 'questions':
                try:
                    db.save_partial(con, db.candidate_by_code(con, ss['q_active'])['id'], ss['q_answers'])
                    notify('Progress saved.', ':material/save:')
                except db.WorkflowError:
                    pass
            ss['q_stage'] = 'code'
            go(ss['q_back'])
    ui.steps(['Enter code', 'Read and agree', 'Answer 50 statements', 'Done'],
             {'code': 0, 'consent': 1, 'questions': 2, 'done': 3}[stage])
    st.write('')

    if stage == 'code':
        with st.container(border=True):
            st.markdown('Enter the 6-character **invitation code** from your recruiter (it is also in the invitation link).')
            code = st.text_input('Invitation code', value=ss.pop('q_prefill', ''), max_chars=6, placeholder='e.g. 3F9A1C')
            back, cont, _ = st.columns([1, 1.2, 3])
            if cont.button('Continue', type='primary', disabled=not code, use_container_width=True):
                cand = db.candidate_by_code(con, code)
                if not cand or cand.get('archived_at'):
                    st.error('Code not recognised. Please check it with your recruiter.')
                elif cand['assessment_status'] not in wf.CODE_VALID:
                    kind, msg = CODE_MESSAGES[cand['assessment_status']]
                    getattr(st, kind)(msg)
                else:
                    ss.update(q_active=cand['invite_code'], q_stage='consent', q_answers={}, q_page=0)
                    st.rerun()
        return

    cand = db.candidate_by_code(con, ss['q_active'])
    if cand is None or cand['assessment_status'] not in wf.CODE_VALID | {'completed'}:
        ss['q_stage'] = 'code'
        st.error('This assessment is no longer open.')
        return
    if stage == 'consent':
        saved = cand['partial_responses']
        with st.container(border=True):
            st.markdown(f"#### Hello, {cand['name']}")
            if saved:
                st.info(f'Welcome back: **{len(saved)} of 50** answers are saved. You will continue where you left off.')
            st.markdown('- You will see **50 short statements** about how you usually think, feel and act.\n'
                        '- Choose how much each one describes you, from **Disagree** to **Agree**.\n'
                        '- There are **no right or wrong answers**. Answer honestly and quickly.\n'
                        '- Your profile is shown to the recruiter **next to** your technical evaluation. It is never '
                        'used on its own to reject you, and it may suggest interview topics.\n'
                        '- You can **save and continue later** at any time.')
            agree = st.checkbox('I understand and agree to take part.')
            a, b = st.columns([1, 4])
            if a.button('Continue' if saved else 'Start', type='primary', disabled=not agree):
                if cand['assessment_status'] == 'invited':
                    db.start_assessment(con, cand['id'])
                ss['q_answers'] = dict(saved)
                first_missing = next((i for i, q in enumerate(QUESTION_ORDER) if q not in saved), 0)
                ss.update(q_stage='questions', q_page=first_missing // PER_PAGE)
                st.rerun()
            if b.button('← Back', help='Go back to the code step. Nothing is lost.'):
                ss['q_stage'] = 'code'
                if ss.get('q_from_hr') and ss.get('q_back'):
                    go(ss['q_back'])
                st.rerun()
        return

    if stage == 'questions':
        page = ss['q_page']
        items = QUESTION_ORDER[page * PER_PAGE:(page + 1) * PER_PAGE]
        progress = st.empty()
        with st.container(border=True):
            for n, item in enumerate(items, start=page * PER_PAGE + 1):
                prev = ss['q_answers'].get(item)
                val = st.radio(f'**{n}.** {ITEMS[item]}', list(SCALE), format_func=SCALE.get, horizontal=True,
                               index=None if prev is None else prev - 1, key=f"qq_{cand['id']}_{item}")
                if val is not None:
                    ss['q_answers'][item] = val
        progress.progress(len(ss['q_answers']) / 50, text=f"{len(ss['q_answers'])} of 50 answered · page {page + 1} of 5")
        missing = [i for i in items if i not in ss['q_answers']]

        def save():
            try:
                db.save_partial(con, cand['id'], ss['q_answers'])
                return True
            except db.WorkflowError as exc:
                st.error(f'{exc} Your answers could not be saved.')
                ss['q_stage'] = 'code'
                return False
        a, b, c, d = st.columns([1, 1.7, 1.6, 1.3])
        if a.button('← Back') and save():
            if page == 0:
                ss['q_stage'] = 'consent'
            else:
                ss['q_page'] -= 1
            st.rerun()
        if b.button(':material/save: Save and continue later') and save():
            notify(f"Progress saved ({len(ss['q_answers'])} of 50). Use the same code to continue.", ':material/save:')
            ss['q_stage'] = 'code'
            if ss.get('q_from_hr') and ss.get('q_back'):
                go(ss['q_back'])
            st.rerun()
        if ss.get('q_from_hr') and c.button(':material/close: Cancel assessment'):
            dlg_cancel_assessment(cand['id'])
        last = page == 4
        if d.button('Submit' if last else 'Next →', type='primary', disabled=bool(missing)) and save():
            if last:
                if len(ss['q_answers']) < 50:
                    st.error('Some statements on earlier pages are unanswered.')
                else:
                    dlg_submit(cand['id'], dict(ss['q_answers']))
            else:
                ss['q_page'] += 1
                st.rerun()
        if missing:
            st.caption(f'Answer all {len(items)} statements on this page to continue ({len(missing)} left).')
        return

    st.success('Thank you! Your answers have been submitted.')
    if ss.get('q_from_hr'):
        if st.button('Return to the candidate profile (recruiter)', type='primary'):
            ss.update(q_stage='code', q_from_hr=False)
            go(PAGE_PROFILE, profile_candidate=cand['id'], profile_back=ss.get('q_back') or PAGE_POOL)
    elif st.button('Finish'):
        ss['q_stage'] = 'code'
        st.rerun()


# ================================================================== Help
@st.cache_data(show_spinner=False)
def _text_skills(text):
    return get_engine().skills(text)


@st.cache_data(show_spinner=False)
def _percentiles(responses_json):
    """Big Five percentiles of one questionnaire (None when the answers are flagged as unreliable)."""
    pers = get_engine().personality(json.loads(responses_json), ROLES[0])
    return pers['percentiles'] if pers['status'] == 'ok' else None


def page_insights():
    con = get_db()
    page_header('Insights & analytics', 'Charts for planning: your positions, candidates and hiring results.',
                'insights')
    include = st.toggle('Include sample (practice) records', value=True,
                        help='Sample records are excluded from the dashboard figures and exports. Include them to see '
                             'the charts with the practice data.')
    cands = [c for c in db.candidates(con) if include or not db.is_sample(c)]
    jobs = [j for j in db.jobs(con, ['active', 'on_hold', 'closed']) if include or not db.is_sample(j)]
    apps = db.applications(con)
    scores = score_matrix(cands, jobs)
    job_skills = {j['id']: _text_skills(j['jd_text']) for j in jobs}
    cand_skills = {c['id']: sorted(set(c['skills'])) if c.get('skills') else _text_skills(c['cv_text']) for c in cands}
    pct = {}
    for c in cands:
        if is_final(c) and c.get('responses'):
            p = _percentiles(json.dumps(c['responses'], sort_keys=True))
            if p:
                pct[c['id']] = p
    insights.company_tab(cands, jobs, apps, scores, job_skills, cand_skills, pct, is_final, insights.load_market())


def page_about():
    page_header('How it works', 'How a result is produced, the recruitment process, statuses and data rules.', 'about')
    st.markdown('#### How a candidate\'s result is produced, step by step')
    steps = [
        ('1', 'Read the texts', 'The resume (PDF, DOCX or text) and the job description are cleaned: links, phone '
                                'numbers and formatting are removed. Name, e-mail and education are never scored.'),
        ('2', 'Find the skills', 'Both texts are matched against 344 IT skills and their other names (e.g. "k8s" = '
                                 'Kubernetes). HR can correct the skills found.'),
        ('3', 'Describe the pair with 15 numbers', 'Shared skills, share of the job\'s skills covered, skills from the '
                                                   'job\'s field, wording similarity (TF-IDF) and topic similarity (LSA).'),
        ('4', 'ML field fit', 'An XGBoost model trained on 48,000 real CV–job pairs (real candidate and employer job '
                              'categories) gives the probability that the resume belongs to the job\'s field. SHAP shows '
                              'which of the 15 numbers raised or lowered it.'),
        ('5', 'Technical score', '50% ML field fit + 30% skills (covering half the job\'s skills = full marks) + '
                                 '20% experience (1 year short = −0.33).'),
        ('6', 'Personality fit', 'The 50 answers become five Big Five scores, then percentiles against ~600,000 people. '
                                 'Only shortfalls below the role\'s targets (from O*NET job data) lower the fit; each '
                                 'gap becomes an interview question.'),
        ('7', 'Overall and band', 'Weight × technical + (1 − weight) × personality (personality at most 40%), then a '
                                  'band: Strong ≥ 85%, Good ≥ 70%, Review ≥ 50%, Low below. HR decides.'),
    ]
    st.html("<div class='kpis' style='grid-template-columns:repeat(auto-fit,minmax(128px,1fr))'>" + ''.join(
        f"<div class='kpi' style='--i:{i}'><div class='kpi-top'><span>Step {n}</span></div>"
        f"<div style='font-weight:600;margin:4px 0 6px;color:var(--ink)'>{ui.esc(t)}</div>"
        f"<div class='kpi-note' style='font-size:.8rem;line-height:1.45'>{ui.esc(d)}</div></div>"
        for i, (n, t, d) in enumerate(steps)) + '</div>')
    st.caption('Where the model comes from: trained on 48,000 and tested on 12,000 unseen CV–job pairs from real IT '
               'CVs and job posts (Djinni). On the unseen pairs it ranks a matching pair above a non-matching one 91% '
               'of the time (ROC-AUC 0.911), against 73–75% for keyword or TF-IDF matching. No pretrained AI model is '
               'used.')
    st.markdown('#### The recruitment process')
    ui.timeline([(s, 'todo') for s in ['Upload resume'] + STAGES])
    a, b = st.columns(2)
    with a.container(border=True):
        st.markdown('#### ① Resume & technical suitability')
        st.markdown('- Skills read from the resume and job description (344 recognised skills); HR can edit them\n'
                    '- An ML model (XGBoost) trained on real candidate and employer job categories estimates field fit\n'
                    '- Skill coverage and experience compared with the position; the factors are explained')
        st.markdown('#### ② Personality & role suitability')
        st.markdown('- 50-statement Big Five questionnaire with consent (by link or on site), assessed once per '
                    'candidate and reused for every position\n'
                    '- Percentiles against ~600,000 people; role targets from O\\*NET job data\n'
                    '- Gaps become interview questions, never automatic rejections')
        st.markdown('#### ③ Overall recommendation')
        st.markdown('Only after the assessment is completed: weight × technical + (1 − weight) × personality '
                    '(personality ≤ 40%). Both parts stay visible separately.')
    with b.container(border=True):
        st.markdown('#### Statuses')
        st.markdown('**Position:** ' + ' → '.join(v[0] for v in wf.JOB_STATUS.values()) + '\n\n'
                    '**Application:** In review → Shortlisted → Hired; or Rejected / Withdrawn / Position closed '
                    '(reopen with a reason). Shortlist and hire require the final evaluation.\n\n'
                    '**Personality assessment:** ' + ', '.join(v[0] for v in wf.ASSESSMENT_STATUS.values()) +
                    f" (questionnaire links expire after {settings()['invite_expiry_days']} days).")
        st.markdown('#### Data rules')
        st.markdown('- "Delete" means **archive** (recoverable). Permanent deletion only from the Archive, with a typed '
                    'confirmation.\n'
                    '- Closing a position closes its open applications but keeps every evaluation.\n'
                    '- Every decision stores the scores at that moment.\n'
                    '- Names and e-mails are never used in scoring.')


PAGE_LANDING = st.Page(lambda: landing.render(ss['user']['full_name'] if ss.get('user') else None),
                       title='HRH | HR Helper', url_path='home', default=True)
PAGE_LOGIN = st.Page(auth_pages.page_login, title='Log in', url_path='login')
PAGE_SIGNUP = st.Page(auth_pages.page_signup, title='Create account', url_path='signup')
PAGE_ACCOUNT = st.Page(auth_pages.page_account, title='Account', url_path='account')
PAGE_HOME = st.Page(page_home, title='Dashboard', url_path='dashboard')
PAGE_JOBS = st.Page(page_jobs, title='Job positions', url_path='jobs')
PAGE_ADD = st.Page(page_add, title='Upload resumes', url_path='add')
PAGE_POOL = st.Page(page_pool, title='Candidates', url_path='candidates')
PAGE_RANKING = st.Page(page_ranking, title='Rankings & results', url_path='ranking')
PAGE_PROFILE = st.Page(page_profile, title='Candidate evaluation', url_path='profile')
PAGE_ARCHIVE = st.Page(page_archive, title='Archive', url_path='archive')
PAGE_SETTINGS = st.Page(page_settings, title='Settings', url_path='settings')
PAGE_QUESTIONNAIRE = st.Page(page_questionnaire, title='Personality questionnaire', url_path='questionnaire')
PAGE_ABOUT = st.Page(page_about, title='How it works', url_path='about')
PAGE_INSIGHTS = st.Page(page_insights, title='Insights & analytics', url_path='insights')
nav.P.update(landing=PAGE_LANDING, login=PAGE_LOGIN, signup=PAGE_SIGNUP, account=PAGE_ACCOUNT,
             dashboard=PAGE_HOME, jobs=PAGE_JOBS, add=PAGE_ADD, candidates=PAGE_POOL, ranking=PAGE_RANKING,
             profile=PAGE_PROFILE, archive=PAGE_ARCHIVE, settings=PAGE_SETTINGS, questionnaire=PAGE_QUESTIONNAIRE,
             about=PAGE_ABOUT, insights=PAGE_INSIGHTS)
KEY_OF = {p.url_path: k for k, p in nav.P.items()}

# ------------------------------------------------------------------ routing: landing -> log in / sign up -> workspace
current_page = st.navigation(list(nav.P.values()), position='hidden')
page_key = KEY_OF.get(current_page.url_path, 'landing')
user = session.current_user()
if ss.get('_last_page') != page_key:
    ss['form_errors'] = {}
    ss['_last_page'] = page_key
session.flush_cookie()

if page_key not in nav.PUBLIC and not user:
    ss['next_page'], ss['next_qp'] = page_key, dict(st.query_params)
    st.switch_page(PAGE_LOGIN)
if user and page_key in ('login', 'signup'):
    st.switch_page(PAGE_HOME)
if user and user.get('must_change_password') and page_key not in ('account', 'questionnaire', 'landing'):
    ss['account_section'] = 'Password and sessions'
    st.switch_page(PAGE_ACCOUNT)

if page_key in nav.PUBLIC:
    current_page.run()
else:
    ui.inject_css()
    shell.sidebar(user, page_key)
    found = shell.topbar(user, page_key)
    if found:
        job_hit = next((j for j in db.jobs(get_db()) if found.lower() in j['title'].lower()
                        and j['status'] != 'archived'), None)
        if job_hit:
            go(PAGE_RANKING, ranking_job=job_hit['id'])
        go(PAGE_POOL, pool_query=found, pool_filter='All')
    shell.tour_controls(user)
    current_page.run()
