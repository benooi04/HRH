"""HR accounts: companies, registration, sign-in, sessions and profile management.

Security choices (local prototype):
- Passwords: PBKDF2-HMAC-SHA256, 310,000 iterations, 16-byte random salt per password (Python standard library).
  Only the hash is stored (database and Excel mirror); a password can never be read back.
- Sign-in: one generic error for an unknown account or a wrong password (no account discovery); 5 failed attempts
  lock the account for 15 minutes.
- Sessions: a random 256-bit token; only its SHA-256 hash is stored. 12 hours, or 14 days with "Remember me".
  Changing a password ends every session of that user.
"""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

import db

ITERATIONS = 310_000
SESSION_HOURS, REMEMBER_DAYS = 12, 14
MAX_FAILED, LOCK_MINUTES = 5, 15

EMAIL_RE = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$')
USERNAME_RE = re.compile(r'^[a-z0-9._-]{3,30}$')
PHONE_RE = re.compile(r'^\+?[0-9 ()-]{7,20}$')
COMMON_PASSWORDS = {'password', 'password1', 'password123', '1234567890', 'qwerty1234', 'letmein123', 'welcome123',
                    'admin12345', 'iloveyou12', 'abc1234567'}
INDUSTRIES = ['Information technology', 'Software and SaaS', 'Telecommunications', 'Banking and finance',
              'Consulting', 'E-commerce and retail', 'Manufacturing', 'Healthcare', 'Education', 'Government',
              'Logistics', 'Other']
COMPANY_FIELDS = ['name', 'email', 'phone', 'industry', 'address']
PROFILE_FIELDS = ['full_name', 'email', 'phone', 'job_title']


class AuthError(Exception):
    """A sign-in, registration or account action that cannot be completed (message is shown to the user)."""


class ValidationError(AuthError):
    def __init__(self, errors):
        self.errors = errors
        super().__init__('Please correct the highlighted fields.')


def _now():
    return datetime.now()


def _iso(dt):
    return dt.isoformat(timespec='seconds')


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


# ================================================================== passwords
def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}'


def verify_password(password, stored):
    try:
        algo, iterations, salt, digest = stored.split('$')
    except (ValueError, AttributeError):
        return False
    if algo != 'pbkdf2_sha256':
        return False
    test = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), int(iterations))
    return hmac.compare_digest(test.hex(), digest)


def password_problems(password, username='', email=''):
    """Plain-language list of what is missing; empty when the password is acceptable."""
    p = password or ''
    problems = []
    if len(p) < 10:
        problems.append('at least 10 characters')
    if not re.search(r'[A-Za-z]', p) or not re.search(r'[0-9]', p):
        problems.append('letters and numbers')
    if not re.search(r'[a-z]', p) or not re.search(r'[A-Z]', p):
        problems.append('upper- and lower-case letters')
    if p.lower() in COMMON_PASSWORDS:
        problems.append('not a common password')
    for part in [username, (email or '').split('@')[0]]:
        if part and len(part) >= 3 and part.lower() in p.lower():
            problems.append('must not contain your username or e-mail')
            break
    return problems


# ================================================================== validation
def _clean(d, fields):
    return {k: str(d.get(k) or '').strip() for k in fields}


def validate_company(con, c, company_id=None):
    errors = {}
    if len(c['name']) < 2:
        errors['company_name'] = 'Enter the company name.'
    elif con.execute('SELECT 1 FROM companies WHERE lower(name) = lower(?) AND id != ?',
                     (c['name'], company_id or 0)).fetchone():
        errors['company_name'] = ('This company is already registered. Ask its administrator for the company join '
                                  'code and choose "Join my company".')
    if not EMAIL_RE.match(c['email']):
        errors['company_email'] = 'Enter a valid e-mail address, e.g. hr@company.com.'
    elif con.execute('SELECT 1 FROM companies WHERE lower(email) = lower(?) AND id != ?',
                     (c['email'], company_id or 0)).fetchone():
        errors['company_email'] = 'This company e-mail is already registered.'
    if not PHONE_RE.match(c['phone']):
        errors['company_phone'] = 'Enter a phone number (7–20 digits; +, spaces, brackets and dashes allowed).'
    if c['industry'] not in INDUSTRIES:
        errors['industry'] = 'Choose an industry.'
    if len(c['address']) < 5:
        errors['address'] = 'Enter the company address.'
    return errors


def validate_user(con, u, user_id=None, need_password=True):
    errors = {}
    if len(u['full_name']) < 2:
        errors['full_name'] = 'Enter your full name.'
    if 'username' in u:
        if not USERNAME_RE.match(u['username']):
            errors['username'] = '3–30 characters: lower-case letters, numbers, dot, dash or underscore.'
        elif con.execute('SELECT 1 FROM users WHERE username = ? AND id != ?', (u['username'], user_id or 0)).fetchone():
            errors['username'] = 'This username is taken. Choose another one.'
    if not EMAIL_RE.match(u['email']):
        errors['email'] = 'Enter a valid e-mail address, e.g. name@company.com.'
    elif con.execute('SELECT 1 FROM users WHERE lower(email) = lower(?) AND id != ?', (u['email'], user_id or 0)).fetchone():
        errors['email'] = 'An account with this e-mail already exists. Log in, or ask your company admin for a temporary password.'
    if u['phone'] and not PHONE_RE.match(u['phone']):
        errors['phone'] = 'Enter a phone number (7–20 digits; +, spaces, brackets and dashes allowed).'
    if len(u['job_title']) < 2:
        errors['job_title'] = 'Enter your job title, e.g. HR Executive.'
    if need_password:
        problems = password_problems(u.get('password'), u.get('username', ''), u['email'])
        if problems:
            errors['password'] = 'Password needs ' + ', '.join(problems) + '.'
        elif u.get('password') != u.get('confirm'):
            errors['confirm'] = 'The two passwords do not match.'
    return errors


# ================================================================== registration
_USER_FIELDS = ['full_name', 'username', 'email', 'phone', 'job_title']


def _new_join_code(con):
    code = secrets.token_hex(4).upper()
    while con.execute('SELECT 1 FROM companies WHERE join_code = ?', (code,)).fetchone():
        code = secrets.token_hex(4).upper()
    return code


def _insert_user(con, company_id, u, role):
    cur = con.execute(
        'INSERT INTO users (company_id, full_name, username, email, phone, job_title, role, password_hash, created_at, '
        'updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (company_id, u['full_name'], u['username'], u['email'].lower(), u['phone'], u['job_title'], role,
         hash_password(u['password']), _iso(_now()), _iso(_now())))
    return cur.lastrowid


def register_company(con, company, user):
    """New organisation and its first HR user (the company administrator). Returns the new user id."""
    c = _clean(company, COMPANY_FIELDS)
    u = _clean(user, _USER_FIELDS)
    u['username'] = u['username'].lower()
    u['password'], u['confirm'] = user.get('password') or '', user.get('confirm') or ''
    errors = validate_company(con, c)
    errors.update(validate_user(con, u))
    if errors:
        raise ValidationError(errors)
    try:
        cur = con.execute('INSERT INTO companies (name, email, phone, industry, address, join_code, created_at, '
                          'updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                          (c['name'], c['email'].lower(), c['phone'], c['industry'], c['address'],
                           _new_join_code(con), _iso(_now()), _iso(_now())))
        co = cur.lastrowid
        uid = _insert_user(con, co, u, 'admin')
        con.execute("INSERT INTO company_settings (company_id, key, value) VALUES (?, 'org_name', ?)",
                    (co, f"{c['name']} recruitment team"))
        db.log(db.Scoped(con, co, u['full_name']), 'Company registered', f"{c['name']}; administrator {u['username']}")
        con.commit()
    except Exception:
        con.rollback()
        raise
    return uid


def company_by_code(con, join_code):
    r = con.execute('SELECT * FROM companies WHERE join_code = ?', (str(join_code).strip().upper(),)).fetchone()
    return dict(r) if r else None


def register_member(con, join_code, user):
    """Another HR user joins an existing company using the join code its administrator shares."""
    company = company_by_code(con, join_code)
    u = _clean(user, _USER_FIELDS)
    u['username'] = u['username'].lower()
    u['password'], u['confirm'] = user.get('password') or '', user.get('confirm') or ''
    errors = {} if company else {'join_code': 'Join code not recognised. Ask your company administrator for it.'}
    errors.update(validate_user(con, u))
    if errors:
        raise ValidationError(errors)
    uid = _insert_user(con, company['id'], u, 'member')
    db.log(db.Scoped(con, company['id'], u['full_name']), 'HR user joined', u['username'])
    con.commit()
    return uid


# ================================================================== sign-in and sessions
def user(con, user_id):
    r = con.execute('SELECT u.*, c.name AS company_name, c.industry AS company_industry FROM users u '
                    'JOIN companies c ON c.id = u.company_id WHERE u.id = ?', (user_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d.pop('password_hash', None)
    return d


def authenticate(con, login, password):
    """Returns the user (without password hash) or raises AuthError with a message safe to show."""
    login = str(login or '').strip().lower()
    r = con.execute('SELECT * FROM users WHERE username = ? OR lower(email) = ?', (login, login)).fetchone()
    generic = AuthError('Incorrect username/e-mail or password.')
    if r is None:
        verify_password(password or '', hash_password('timing-equaliser'))
        raise generic
    if r['locked_until'] and r['locked_until'] > _iso(_now()):
        raise AuthError(f'Too many failed attempts. Try again after {r["locked_until"][11:16]}, or ask your company admin for a temporary password.')
    if not r['active']:
        raise AuthError('This account has been deactivated by your company administrator.')
    if not verify_password(password or '', r['password_hash']):
        failed = r['failed_logins'] + 1
        locked = _iso(_now() + timedelta(minutes=LOCK_MINUTES)) if failed >= MAX_FAILED else None
        con.execute('UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?',
                    (0 if locked else failed, locked, r['id']))
        con.commit()
        if locked:
            raise AuthError(f'Too many failed attempts. The account is locked for {LOCK_MINUTES} minutes.')
        raise generic
    con.execute('UPDATE users SET failed_logins = 0, locked_until = NULL, last_login = ? WHERE id = ?',
                (_iso(_now()), r['id']))
    con.commit()
    return user(con, r['id'])


def create_session(con, user_id, remember=False):
    token = secrets.token_urlsafe(32)
    expires = _now() + (timedelta(days=REMEMBER_DAYS) if remember else timedelta(hours=SESSION_HOURS))
    con.execute('DELETE FROM sessions WHERE expires_at < ?', (_iso(_now()),))
    con.execute('INSERT INTO sessions (token_hash, user_id, remember, created_at, expires_at) VALUES (?, ?, ?, ?, ?)',
                (_sha(token), user_id, int(remember), _iso(_now()), _iso(expires)))
    con.commit()
    return token


def session_user(con, token):
    """The signed-in user for a session token, or None when missing, expired or the account is inactive."""
    if not token:
        return None
    r = con.execute('SELECT user_id FROM sessions WHERE token_hash = ? AND expires_at > ?',
                    (_sha(token), _iso(_now()))).fetchone()
    if not r:
        return None
    u = user(con, r['user_id'])
    return u if u and u['active'] else None


def end_session(con, token):
    if token:
        con.execute('DELETE FROM sessions WHERE token_hash = ?', (_sha(token),))
        con.commit()


def end_other_sessions(con, user_id, keep_token=None):
    con.execute('DELETE FROM sessions WHERE user_id = ? AND token_hash != ?', (user_id, _sha(keep_token or '')))
    con.commit()


# ================================================================== profile and company management
def update_profile(con, user_id, **fields):
    current = user(con, user_id)
    u = _clean({**current, **fields}, PROFILE_FIELDS)
    errors = validate_user(con, u, user_id, need_password=False)
    if errors:
        raise ValidationError(errors)
    changed = [k for k in PROFILE_FIELDS if (current.get(k) or '') != u[k]]
    if changed:
        u['email'] = u['email'].lower()
        con.execute('UPDATE users SET full_name = ?, email = ?, phone = ?, job_title = ?, updated_at = ? WHERE id = ?',
                    (u['full_name'], u['email'], u['phone'], u['job_title'], _iso(_now()), user_id))
        db.log(db.Scoped(con, current['company_id'], u['full_name']), 'Profile updated',
               'Changed: ' + ', '.join(changed).replace('_', ' '))
        con.commit()
    return changed


def change_password(con, user_id, current_password, new_password, confirm, keep_token=None):
    r = con.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if not verify_password(current_password or '', r['password_hash']):
        raise ValidationError({'current': 'Your current password is not correct.'})
    problems = password_problems(new_password, r['username'], r['email'])
    if problems:
        raise ValidationError({'password': 'Password needs ' + ', '.join(problems) + '.'})
    if new_password != confirm:
        raise ValidationError({'confirm': 'The two passwords do not match.'})
    if verify_password(new_password, r['password_hash']):
        raise ValidationError({'password': 'Choose a password different from the current one.'})
    con.execute('UPDATE users SET password_hash = ?, must_change_password = 0, updated_at = ? WHERE id = ?',
                (hash_password(new_password), _iso(_now()), user_id))
    con.execute('DELETE FROM sessions WHERE user_id = ? AND token_hash != ?', (user_id, _sha(keep_token or '')))
    db.log(db.Scoped(con, r['company_id'], r['full_name']), 'Password changed', 'Other sessions signed out.')
    con.commit()


def company(con, company_id):
    r = con.execute('SELECT * FROM companies WHERE id = ?', (company_id,)).fetchone()
    return dict(r) if r else None


def _require_admin(acting):
    if acting.get('role') != 'admin':
        raise AuthError('Only the company administrator can do this.')


def update_company(con, acting, **fields):
    _require_admin(acting)
    current = company(con, acting['company_id'])
    c = _clean({**current, **fields}, COMPANY_FIELDS)
    errors = validate_company(con, c, current['id'])
    if errors:
        raise ValidationError(errors)
    changed = [k for k in COMPANY_FIELDS if (current.get(k) or '') != c[k]]
    if changed:
        con.execute('UPDATE companies SET name = ?, email = ?, phone = ?, industry = ?, address = ?, updated_at = ? '
                    'WHERE id = ?', (c['name'], c['email'].lower(), c['phone'], c['industry'], c['address'],
                                     _iso(_now()), current['id']))
        db.log(db.Scoped(con, current['id'], acting['full_name']), 'Company information updated',
               'Changed: ' + ', '.join(changed))
        con.commit()
    return changed


def team(con, company_id):
    return [dict(r) for r in con.execute(
        'SELECT id, full_name, username, email, job_title, role, active, last_login, created_at FROM users '
        'WHERE company_id = ? ORDER BY role, full_name', (company_id,))]


def regenerate_join_code(con, acting):
    _require_admin(acting)
    code = _new_join_code(con)
    con.execute('UPDATE companies SET join_code = ?, updated_at = ? WHERE id = ?',
                (code, _iso(_now()), acting['company_id']))
    db.log(db.Scoped(con, acting['company_id'], acting['full_name']), 'Company join code changed',
           'The previous code no longer works.')
    con.commit()
    return code


def _member(con, acting, member_id):
    _require_admin(acting)
    r = con.execute('SELECT * FROM users WHERE id = ? AND company_id = ?', (member_id, acting['company_id'])).fetchone()
    if not r:
        raise AuthError('User not found in your company.')
    if r['id'] == acting['id']:
        raise AuthError('You cannot change your own account here. Use your profile instead.')
    return r


def set_member_active(con, acting, member_id, active):
    r = _member(con, acting, member_id)
    con.execute('UPDATE users SET active = ?, updated_at = ? WHERE id = ?', (int(active), _iso(_now()), member_id))
    if not active:
        con.execute('DELETE FROM sessions WHERE user_id = ?', (member_id,))
    db.log(db.Scoped(con, acting['company_id'], acting['full_name']),
           'HR user reactivated' if active else 'HR user deactivated', r['username'])
    con.commit()


def admin_reset_password(con, acting, member_id):
    """Temporary password for a colleague who has forgotten their password; they must change it after signing in."""
    r = _member(con, acting, member_id)
    temp = secrets.token_urlsafe(9) + '7a'
    con.execute('UPDATE users SET password_hash = ?, must_change_password = 1, failed_logins = 0, locked_until = NULL, '
                'updated_at = ? WHERE id = ?', (hash_password(temp), _iso(_now()), member_id))
    con.execute('DELETE FROM sessions WHERE user_id = ?', (member_id,))
    db.log(db.Scoped(con, acting['company_id'], acting['full_name']), 'Temporary password issued', r['username'])
    con.commit()
    return temp


def make_admin(con, acting, member_id):
    r = _member(con, acting, member_id)
    con.execute("UPDATE users SET role = 'admin', updated_at = ? WHERE id = ?", (_iso(_now()), member_id))
    db.log(db.Scoped(con, acting['company_id'], acting['full_name']), 'Administrator added', r['username'])
    con.commit()


ONBOARDING = ('completed', 'skipped')


def set_onboarding(con, user_id, status):
    """Remembers that this HR user finished or skipped the guided tour, so it is not shown automatically again."""
    if status not in ONBOARDING:
        raise ValueError(status)
    con.execute('UPDATE users SET onboarding_status = ?, onboarding_at = ? WHERE id = ?', (status, _iso(_now()), user_id))
    con.commit()
