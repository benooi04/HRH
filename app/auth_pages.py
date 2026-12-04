"""Log in, sign up (public) and the account page (signed in)."""
import streamlit as st

import auth
import session
import theme
import ui
from landing import HIDE_CHROME, wordmark
from nav import P

ss = st.session_state

AUTH_CSS = """
[data-testid="stHorizontalBlock"]:has(.auth-panel) {gap:0 !important; min-height:100vh;}
[data-testid="stColumn"]:has(.auth-panel) {position:sticky; top:0; height:100vh; overflow:hidden; background:#0A0A0B;
  border-right:1px solid rgba(244,244,245,.08);}
.auth-panel {position:relative; height:100vh; color:#F4F4F5; overflow:hidden;
  background:radial-gradient(70% 55% at 55% 30%, rgba(167,139,250,.16), transparent 70%), #0A0A0B;}
.auth-panel .portrait {position:absolute; left:50%; bottom:0; height:92%; aspect-ratio:1002/974; transform:translateX(-46%);
  background:url('app/static/img/landing/ooi_cut.webp') no-repeat center bottom / contain; filter:grayscale(.15) contrast(1.05);}
.auth-panel .dots {position:absolute; inset:0; background-image:radial-gradient(rgba(167,139,250,.22) 1.1px, transparent 1.5px);
  background-size:18px 18px; mask-image:linear-gradient(180deg, transparent 0%, #000 60%, transparent 100%);
  -webkit-mask-image:linear-gradient(180deg, transparent 0%, #000 60%, transparent 100%); opacity:.6;}
.auth-panel .shade {position:absolute; inset:0; background:linear-gradient(180deg, rgba(10,10,11,.75) 0%, transparent 28%,
  transparent 52%, rgba(10,10,11,.92) 84%, #0A0A0B 100%);}
.auth-panel .top {position:absolute; left:44px; top:36px; right:44px; display:flex; justify-content:space-between; align-items:center;}
.auth-panel .top a {color:#F4F4F5; text-decoration:none;}
.auth-panel .back {font-size:.85rem; color:#A1A1AA !important; border:1px solid rgba(244,244,245,.14); border-radius:999px;
  padding:7px 14px; backdrop-filter:blur(10px); background:rgba(24,24,27,.5);}
.auth-panel .copy {position:absolute; left:44px; right:44px; bottom:40px;}
.auth-panel h2 {font-family:'Inter Tight',sans-serif; font-size:clamp(30px,2.8vw,44px); font-weight:500; letter-spacing:-.04em;
  line-height:1.02; color:#F4F4F5; margin:0 0 12px 0; max-width:15ch;}
.auth-panel p {color:#C4C4CC; line-height:1.55; max-width:42ch; margin:0 0 16px 0; font-size:.95rem;}
.auth-panel ol {list-style:none; padding:0; margin:0 0 18px 0; display:flex; flex-wrap:wrap; gap:6px; counter-reset:s;}
.auth-panel ol li {counter-increment:s; font-size:.78rem; color:#D4D4D8; padding:5px 11px 5px 6px; border-radius:999px;
  border:1px solid rgba(244,244,245,.12); background:rgba(24,24,27,.6); backdrop-filter:blur(8px);}
.auth-panel ol li:before {content:counter(s); display:inline-grid; place-items:center; width:18px; height:18px; margin-right:7px;
  border-radius:50%; background:#7C3AED; color:#fff; font-size:.68rem;}
.auth-panel small {color:#8A8A93; font-family:'IBM Plex Mono',monospace; font-size:.68rem; letter-spacing:.06em; text-transform:uppercase;}
[data-testid="stColumn"]:has(.auth-form-col) > div {padding:min(12vh,110px) 7vw 48px 6vw; max-width:640px;}
.auth-title {font-family:'Inter Tight',sans-serif; font-size:2.3rem; font-weight:500; letter-spacing:-.04em; margin:0 0 6px 0;
  color:#F4F4F5;}
.auth-sub {color:#A1A1AA; margin:0 0 26px 0;}
.fe {color:#E07A6A; font-size:.85rem; margin:-6px 0 8px 2px;}
.auth-sec {font-family:'IBM Plex Mono',monospace; font-size:.7rem; letter-spacing:.08em; text-transform:uppercase; color:#A1A1AA;
  margin:22px 0 6px 0; padding-top:14px; border-top:1px solid rgba(244,244,245,.10);}
@media (max-width: 900px) {[data-testid="stColumn"]:has(.auth-panel) {display:none;}
  [data-testid="stColumn"]:has(.auth-form-col) > div {padding:32px 16px;}}
"""

PANELS = {
    'login': ('Good to see you again.',
              'Pick up where your team left off: new applicants, pending assessments and decisions waiting for you.'),
    'signup': ('One workspace for your whole HR team.',
               'Register your company once. Colleagues join with the company code, and everyone works on the same '
               'positions and candidates, visible only to your organisation.'),
}


def _frame(kind):
    """Two-column frame: the creator's portrait with the page message on the left, the form column on the right."""
    st.html(HIDE_CHROME)
    st.html('<style>' + theme.CSS + AUTH_CSS + '</style>')
    left, right = st.columns([1, 1.15])
    title, text = PANELS[kind]
    left.html(f"""<div class="auth-panel"><div class="dots"></div><div class="portrait" role="img"
      aria-label="Ooi Dun Tzi, creator of HRH"></div><div class="shade"></div>
      <div class="top"><a href="/">{wordmark("#FFFFFF", 26, full=True)}</a><a class="back" href="/">← Back to home</a></div>
      <div class="copy"><h2>{title}</h2><p>{text}</p>
      <ol><li>Publish a position</li><li>Upload and analyse resumes</li><li>Invite to the personality assessment</li>
      <li>Review the explained recommendation</li><li>Record the decision</li></ol>
      <small>Your data is visible only to your organisation.</small></div></div>""")
    right.html("<div class='auth-form-col'></div>")
    return right


def _errors():
    return ss.get('form_errors', {})


def _err(key):
    msg = _errors().get(key)
    if msg:
        st.html(f"<div class='fe'>{ui.esc(msg)}</div>")


def _notice():
    msg = ss.pop('auth_notice', None)
    if msg:
        st.success(msg)


def _after_login():
    target = ss.pop('next_page', None)
    qp = ss.pop('next_qp', None) or {}
    page = P.get(target) if target else None
    if ss['user'].get('must_change_password'):
        ss['account_section'] = 'Password and sessions'
        page = P['account']
    if qp:
        st.query_params.from_dict(qp)
    st.switch_page(page or P['dashboard'])


# ================================================================== log in
def page_login():
    col = _frame('login')
    with col:
        st.html("<p class='auth-title'>Log in</p><p class='auth-sub'>Use the username or work e-mail you registered "
                'with.</p>')
        _notice()
        if ss.get('next_page'):
            st.info('Please log in to continue to that page.')
        if 'prefill_login' in ss:
            ss['login_name'] = ss.pop('prefill_login')
        with st.form('form_login', border=False):
            login = st.text_input('Username or work e-mail', key='login_name', autocomplete='username')
            password = st.text_input('Password', type='password', autocomplete='current-password')
            remember = st.checkbox('Keep me signed in on this computer for 14 days')
            submitted = st.form_submit_button('Log in', type='primary', use_container_width=True)
        if submitted:
            if not login.strip() or not password:
                st.error('Enter your username or e-mail and your password.')
            else:
                try:
                    u = auth.authenticate(session.raw(), login, password)
                except auth.AuthError as exc:
                    st.error(str(exc))
                else:
                    session.sign_in(u, remember)
                    _after_login()
        st.caption('Forgot your password? Ask the admin of your company account for a temporary password.')
        st.page_link(P['signup'], label='Create an account', icon=':material/person_add:')
        st.page_link(P['landing'], label='Back to the home page', icon=':material/arrow_back:')


# ================================================================== sign up
def page_signup():
    col = _frame('signup')
    with col:
        st.html("<p class='auth-title'>Create your HR account</p>"
                "<p class='auth-sub'>Fields marked * are required. We only ask for what is needed to identify you and "
                'your organisation.</p>')
        mode = st.segmented_control('Registration type', ['Register a new company', 'Join my company'],
                                    default='Register a new company', key='signup_mode')
        if mode != ss.get('_signup_mode_seen'):
            ss['_signup_mode_seen'] = mode
            ss['form_errors'] = {}
        new_company = mode != 'Join my company'
        errors = _errors()
        if errors:
            st.error(f'Please correct {len(errors)} field(s) below.')
        with st.form('form_signup', border=False):
            company = {}
            if new_company:
                st.html("<div class='auth-sec'>Company information</div>")
                company['name'] = st.text_input('Company name *', key='su_company_name')
                _err('company_name')
                a, b = st.columns(2)
                with a:
                    company['email'] = st.text_input('Company e-mail *', key='su_company_email',
                                                     placeholder='hr@company.com')
                    _err('company_email')
                with b:
                    company['phone'] = st.text_input('Company contact number *', key='su_company_phone',
                                                     placeholder='+60 3-1234 5678')
                    _err('company_phone')
                company['industry'] = st.selectbox('Industry *', auth.INDUSTRIES, index=None, key='su_industry',
                                                   placeholder='Choose an industry')
                _err('industry')
                company['address'] = st.text_area('Company address *', key='su_address', height=80)
                _err('address')
            else:
                st.html("<div class='auth-sec'>Your company</div>")
                join_code = st.text_input('Company join code *', key='su_join_code', max_chars=8,
                                          help='Your company administrator finds it under Account > Company.')
                _err('join_code')
            st.html("<div class='auth-sec'>Your details</div>")
            user = {}
            user['full_name'] = st.text_input('Full name *', key='su_full_name')
            _err('full_name')
            a, b = st.columns(2)
            with a:
                user['username'] = st.text_input('Username *', key='su_username', placeholder='e.g. aina.rahman',
                                                 autocomplete='username')
                _err('username')
            with b:
                user['job_title'] = st.text_input('Job title or HR position *', key='su_job_title',
                                                  placeholder='e.g. HR Executive')
                _err('job_title')
            a, b = st.columns(2)
            with a:
                user['email'] = st.text_input('Work e-mail *', key='su_email', placeholder='name@company.com')
                _err('email')
            with b:
                user['phone'] = st.text_input('Contact number', key='su_phone')
                _err('phone')
            a, b = st.columns(2)
            with a:
                user['password'] = st.text_input('Password *', type='password', key='su_password',
                                                  autocomplete='new-password')
                _err('password')
            with b:
                user['confirm'] = st.text_input('Confirm password *', type='password', key='su_confirm',
                                                 autocomplete='new-password')
                _err('confirm')
            st.caption('At least 10 characters with upper- and lower-case letters and numbers, not containing your '
                       'username. Passwords are stored only as salted hashes.')
            submitted = st.form_submit_button('Create account', type='primary', use_container_width=True)
        if submitted:
            try:
                if new_company:
                    auth.register_company(session.raw(), company, user)
                else:
                    auth.register_member(session.raw(), join_code, user)
            except auth.ValidationError as exc:
                ss['form_errors'] = exc.errors
                st.rerun()
            else:
                ss['form_errors'] = {}
                name = user['username'].strip().lower()
                for k in [k for k in ss if str(k).startswith('su_')]:
                    del ss[k]
                ss['prefill_login'] = name
                ss['auth_notice'] = (f'Account created for {name}. Log in to continue.' + (
                    ' As the company administrator you will find the join code for colleagues under Account > '
                    'Company.' if new_company else ''))
                st.switch_page(P['login'])
        st.page_link(P['login'], label='Already registered? Log in', icon=':material/login:')


# ================================================================== account (signed in)
SECTIONS = ['Profile', 'Password and sessions', 'Company', 'Team']


def _row(label, value):
    return (f"<div style='display:grid;grid-template-columns:170px 1fr;padding:9px 0;border-bottom:1px solid rgba(244,244,245,.10)'>"
            f"<span class='ui-muted'>{label}</span><span>{ui.esc(value or 'Not provided')}</span></div>")


@st.dialog('Issue a temporary password?')
def dlg_temp_password(member):
    con, me = session.raw(), ss['user']
    if 'temp_pw' not in ss:
        st.markdown(f"**{member['full_name']}** will be signed out everywhere and must choose a new password after "
                    'signing in with the temporary one.')
        a, b = st.columns(2)
        if a.button('Issue temporary password', type='primary', use_container_width=True):
            try:
                ss['temp_pw'] = auth.admin_reset_password(con, me, member['id'])
            except auth.AuthError as exc:
                st.error(str(exc))
                return
            st.rerun(scope='fragment')
        if b.button('Cancel', use_container_width=True):
            st.rerun()
    else:
        st.success('Give this password to your colleague in person. It is shown only once.')
        st.code(ss['temp_pw'], language=None)
        if st.button('Done', type='primary'):
            ss.pop('temp_pw')
            st.rerun()


@st.dialog('Change the company join code?')
def dlg_new_code():
    st.markdown('The current code stops working immediately. Colleagues who have not registered yet need the new code.')
    a, b = st.columns(2)
    if a.button('Create new code', type='primary', use_container_width=True):
        auth.regenerate_join_code(session.raw(), ss['user'])
        st.toast('New join code created.', icon=':material/key:')
        st.rerun()
    if b.button('Cancel', use_container_width=True):
        st.rerun()


def page_account():
    con, me = session.raw(), ss['user']
    st.title('Account')
    if me.get('must_change_password'):
        st.warning('You signed in with a temporary password. Choose a new password to continue.')
        ss['account_section'] = 'Password and sessions'
    sections = SECTIONS if me['role'] == 'admin' else SECTIONS[:-1]
    if ss.get('account_section') in sections:
        ss['acct_seg'] = ss.pop('account_section')
    elif ss.get('acct_seg') not in sections:
        ss['acct_seg'] = 'Profile'
    section = st.segmented_control('Section', sections, key='acct_seg', label_visibility='collapsed') or 'Profile'
    company = auth.company(con, me['company_id'])

    if section != 'Profile':
        ss['acct_editing'] = False
    if section == 'Profile' and not ss.get('acct_editing'):
        with st.container(border=True):
            st.html(f"<div style='display:flex;align-items:center;gap:14px;margin-bottom:8px'>"
                    f"<span class='rc-avatar' style='width:48px;height:48px;font-size:1.1rem'>"
                    f"{ui.esc(''.join(p[0] for p in me['full_name'].split()[:2]).upper())}</span>"
                    f"<div><div style='font-size:1.3rem;font-weight:500'>{ui.esc(me['full_name'])}</div>"
                    f"<div class='ui-muted'>{ui.esc(me['job_title'])}, {ui.esc(me['company_name'])}</div></div></div>"
                    + _row('Username', me['username']) + _row('Work e-mail', me['email'])
                    + _row('Contact number', me['phone']) + _row('Role', 'Company administrator' if me['role'] == 'admin'
                                                                  else 'HR user')
                    + _row('Member since', (me['created_at'] or '')[:10])
                    + _row('Last login', (me['last_login'] or '')[:16].replace('T', ' ')))
        if st.button('Edit profile', icon=':material/edit:'):
            ss['acct_editing'] = True
            st.rerun()

    elif section == 'Profile':
        errors = _errors()
        with st.form('form_profile'):
            full_name = st.text_input('Full name *', me['full_name'])
            _err('full_name')
            a, b = st.columns(2)
            with a:
                email = st.text_input('Work e-mail *', me['email'])
                _err('email')
            with b:
                phone = st.text_input('Contact number', me['phone'])
                _err('phone')
            job_title = st.text_input('Job title *', me['job_title'])
            _err('job_title')
            st.caption(f"Username **{me['username']}** cannot be changed.")
            a, b = st.columns([1, 4])
            save = a.form_submit_button('Save changes', type='primary')
            cancel = b.form_submit_button('Cancel', type='tertiary')
        if save:
            try:
                changed = auth.update_profile(con, me['id'], full_name=full_name, email=email, phone=phone,
                                              job_title=job_title)
            except auth.ValidationError as exc:
                ss['form_errors'] = exc.errors
                st.rerun()
            ss['form_errors'] = {}
            session.refresh_user()
            st.toast('Profile updated.' if changed else 'Nothing changed.', icon=':material/check_circle:')
            ss['acct_editing'] = False
            st.rerun()
        if cancel:
            ss['form_errors'] = {}
            ss['acct_editing'] = False
            st.rerun()
        _ = errors

    elif section == 'Password and sessions':
        with st.form('form_password'):
            current = st.text_input('Current password', type='password', autocomplete='current-password')
            _err('current')
            new = st.text_input('New password', type='password', autocomplete='new-password')
            _err('password')
            confirm = st.text_input('Confirm new password', type='password', autocomplete='new-password')
            _err('confirm')
            st.caption('At least 10 characters with upper- and lower-case letters and numbers. Changing it signs '
                       'out your other sessions.')
            go = st.form_submit_button('Change password', type='primary')
        if go:
            try:
                auth.change_password(con, me['id'], current, new, confirm, keep_token=ss.get('token'))
            except auth.ValidationError as exc:
                ss['form_errors'] = exc.errors
                st.rerun()
            ss['form_errors'] = {}
            session.refresh_user()
            st.toast('Password changed. Other sessions were signed out.', icon=':material/lock:')
            st.rerun()
        with st.container(border=True):
            st.markdown('**Other devices and browsers**')
            st.caption('Signs out every other session of your account, for example a browser you forgot to log out of.')
            if st.button('Sign out other sessions'):
                auth.end_other_sessions(con, me['id'], ss.get('token'))
                st.toast('Other sessions signed out.', icon=':material/lock:')

    elif section == 'Company':
        is_admin = me['role'] == 'admin'
        if not is_admin:
            st.info('Only your company administrator can change company information.')
        with st.container(border=True):
            st.html(_row('Company name', company['name']) + _row('Company e-mail', company['email'])
                    + _row('Contact number', company['phone']) + _row('Industry', company['industry'])
                    + _row('Address', company['address']) + _row('Registered', (company['created_at'] or '')[:10]))
        if is_admin:
            with st.container(border=True):
                st.markdown('**Join code for colleagues**')
                st.caption('Colleagues choose "Join my company" when they sign up and enter this code. They then see '
                           "the same positions and candidates as you.")
                a, b = st.columns([1, 1], vertical_alignment='center')
                a.code(company['join_code'], language=None)
                if b.button('Create a new code', icon=':material/refresh:'):
                    dlg_new_code()
            with st.expander('Edit company information'):
                with st.form('form_company'):
                    name = st.text_input('Company name *', company['name'])
                    _err('company_name')
                    a, b = st.columns(2)
                    with a:
                        cemail = st.text_input('Company e-mail *', company['email'])
                        _err('company_email')
                    with b:
                        cphone = st.text_input('Contact number *', company['phone'])
                        _err('company_phone')
                    industry = st.selectbox('Industry *', auth.INDUSTRIES,
                                            auth.INDUSTRIES.index(company['industry'])
                                            if company['industry'] in auth.INDUSTRIES else 0)
                    address = st.text_area('Address *', company['address'], height=80)
                    _err('address')
                    go = st.form_submit_button('Save company information', type='primary')
                if go:
                    try:
                        changed = auth.update_company(con, me, name=name, email=cemail, phone=cphone,
                                                      industry=industry, address=address)
                    except auth.ValidationError as exc:
                        ss['form_errors'] = exc.errors
                        st.rerun()
                    ss['form_errors'] = {}
                    session.refresh_user()
                    st.toast('Company information saved.' if changed else 'Nothing changed.', icon=':material/check_circle:')
                    st.rerun()

    else:
        st.caption('Everyone in your company shares the same recruitment records. Deactivated users cannot sign in.')
        for m in auth.team(con, me['company_id']):
            with st.container(border=True):
                a, b = st.columns([3, 2], vertical_alignment='center')
                status = ui.pill('Active', '#2F7D5B') if m['active'] else ui.pill('Deactivated', '#8A99A2')
                role = ui.pill('Administrator', '#1A6FB0') if m['role'] == 'admin' else ui.pill('HR user', '#44525A')
                a.html(f"<b>{ui.esc(m['full_name'])}</b> {role} {status}<br><span class='ui-muted'>"
                       f"{ui.esc(m['username'])}, {ui.esc(m['email'])}, last login "
                       f"{(m['last_login'] or 'never')[:16].replace('T', ' ')}</span>")
                if m['id'] == me['id']:
                    b.caption('This is you.')
                    continue
                x, y, z = b.columns(3)
                try:
                    if x.button('Deactivate' if m['active'] else 'Reactivate', key=f"act_{m['id']}",
                                use_container_width=True):
                        auth.set_member_active(con, me, m['id'], not m['active'])
                        st.toast('Account updated.', icon=':material/check_circle:')
                        st.rerun()
                    if y.button('Temp. password', key=f"tmp_{m['id']}", use_container_width=True,
                                disabled=not m['active']):
                        dlg_temp_password(m)
                    if m['role'] != 'admin' and z.button('Make admin', key=f"adm_{m['id']}", use_container_width=True):
                        auth.make_admin(con, me, m['id'])
                        st.toast(f"{m['full_name']} is now an administrator.", icon=':material/check_circle:')
                        st.rerun()
                except auth.AuthError as exc:
                    st.error(str(exc))
