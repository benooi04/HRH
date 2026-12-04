"""SQLite storage and lifecycle rules for the HR system.

Records: companies and HR users (see auth.py), positions (jobs), candidates, applications (candidate x position,
with a recruitment status), the personality assessment (per candidate), an audit history and settings.
Every status change is validated here (see workflow.py), so no page can skip a stage.

Company separation: pages use a `Scoped` connection, and every query below filters by its company, so one company's
records can never be read or changed through another company's account. A plain connection is "system" scope
(seed script, Excel export, the candidate questionnaire which is reached by invitation code).
"""
import hashlib
import json
import secrets
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import workflow as wf

DB_PATH = Path(os.environ.get('HRH_DB_PATH') or Path(__file__).resolve().parent / 'data' / 'hr_system_v2.db')

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT DEFAULT '',
    industry TEXT DEFAULT '',
    address TEXT DEFAULT '',
    join_code TEXT UNIQUE NOT NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    full_name TEXT NOT NULL,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT DEFAULT '',
    job_title TEXT DEFAULT '',
    role TEXT NOT NULL DEFAULT 'member',
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    last_login TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    remember INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    role TEXT NOT NULL,
    jd_text TEXT NOT NULL,
    min_experience REAL,
    english_level INTEGER DEFAULT -1,
    must_have TEXT DEFAULT '[]',
    tech_weight REAL DEFAULT 0.75,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    title TEXT DEFAULT '',
    invite_code TEXT UNIQUE NOT NULL,
    cv_text TEXT NOT NULL,
    cv_filename TEXT,
    experience_years REAL,
    english_level INTEGER DEFAULT -1,
    education TEXT DEFAULT '',
    skills TEXT DEFAULT '[]',
    applied_job_id INTEGER,
    responses TEXT,
    assessed_at TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    decision TEXT NOT NULL,
    note TEXT,
    decided_at TEXT
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL REFERENCES candidates(id),
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT,
    updated_at TEXT,
    UNIQUE(candidate_id, job_id)
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER,
    job_id INTEGER,
    application_id INTEGER,
    event TEXT NOT NULL,
    detail TEXT,
    snapshot TEXT,
    at TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS company_settings (
    company_id INTEGER NOT NULL REFERENCES companies(id),
    key TEXT NOT NULL,
    value TEXT,
    PRIMARY KEY (company_id, key)
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL DEFAULT 0);
INSERT OR IGNORE INTO meta (key, value) VALUES ('rev', 0), ('excel_rev', -1);
"""

_MIGRATIONS = {
    ('candidates', 'email'): "ALTER TABLE candidates ADD COLUMN email TEXT DEFAULT ''",
    ('candidates', 'assessment_status'): "ALTER TABLE candidates ADD COLUMN assessment_status TEXT DEFAULT 'not_requested'",
    ('candidates', 'invited_at'): 'ALTER TABLE candidates ADD COLUMN invited_at TEXT',
    ('candidates', 'partial_responses'): 'ALTER TABLE candidates ADD COLUMN partial_responses TEXT',
    ('candidates', 'archived_at'): 'ALTER TABLE candidates ADD COLUMN archived_at TEXT',
    ('candidates', 'updated_at'): 'ALTER TABLE candidates ADD COLUMN updated_at TEXT',
    ('candidates', 'company_id'): 'ALTER TABLE candidates ADD COLUMN company_id INTEGER REFERENCES companies(id)',
    ('jobs', 'status'): "ALTER TABLE jobs ADD COLUMN status TEXT DEFAULT 'active'",
    ('jobs', 'updated_at'): 'ALTER TABLE jobs ADD COLUMN updated_at TEXT',
    ('jobs', 'company_id'): 'ALTER TABLE jobs ADD COLUMN company_id INTEGER REFERENCES companies(id)',
    ('history', 'company_id'): 'ALTER TABLE history ADD COLUMN company_id INTEGER',
    ('history', 'user_name'): 'ALTER TABLE history ADD COLUMN user_name TEXT',
    ('jobs', 'is_sample'): 'ALTER TABLE jobs ADD COLUMN is_sample INTEGER NOT NULL DEFAULT 0',
    ('candidates', 'is_sample'): 'ALTER TABLE candidates ADD COLUMN is_sample INTEGER NOT NULL DEFAULT 0',
    ('users', 'onboarding_status'): 'ALTER TABLE users ADD COLUMN onboarding_status TEXT',
    ('users', 'onboarding_at'): 'ALTER TABLE users ADD COLUMN onboarding_at TEXT',
}
_LEGACY_DECISION = {'Shortlist for interview': 'shortlisted', 'Not progressing': 'rejected'}
_TRACKED = ['companies', 'users', 'jobs', 'candidates', 'applications', 'history', 'company_settings']

SETTINGS_DEFAULTS = {'invite_expiry_days': 7, 'default_tech_weight': 0.75, 'org_name': 'Recruitment Team',
                     'retention_review_months': 12}
SAMPLES_KEY = 'sample_workspace'

JOB_FIELDS = ['title', 'role', 'jd_text', 'min_experience', 'english_level', 'must_have', 'tech_weight']
CANDIDATE_FIELDS = ['name', 'title', 'email', 'experience_years', 'english_level', 'education', 'skills']


class WorkflowError(Exception):
    """An action that the lifecycle rules do not allow (shown to the user as an error message)."""


class Scoped:
    """A connection limited to one company's records, acting on behalf of one HR user."""

    def __init__(self, con, company_id, user_name=''):
        if not company_id:
            raise ValueError('A company is required.')
        self.con, self.company_id, self.user_name = con, int(company_id), user_name

    def execute(self, *args):
        return self.con.execute(*args)

    def commit(self):
        self.con.commit()


def _co(con):
    return getattr(con, 'company_id', None)


def _scope(con, alias=''):
    """SQL fragment and argument that limit a query to the connection's company (nothing for system scope)."""
    co = _co(con)
    return (f' AND {alias}company_id = ?', [co]) if co else ('', [])


def _require_company(con):
    if not _co(con):
        raise WorkflowError('Sign in to a company account first.')
    return _co(con)


def _now():
    return datetime.now().isoformat(timespec='seconds')


def connect(path=DB_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA busy_timeout=10000')
    con.executescript(SCHEMA)
    for (table, column), sql in _MIGRATIONS.items():
        if column not in {r['name'] for r in con.execute(f'PRAGMA table_info({table})')}:
            con.execute(sql)
    for table in _TRACKED:
        for op in ('INSERT', 'UPDATE', 'DELETE'):
            con.execute(f'CREATE TRIGGER IF NOT EXISTS rev_{table}_{op.lower()} AFTER {op} ON {table} '
                        "BEGIN UPDATE meta SET value = value + 1 WHERE key = 'rev'; END")
    con.execute("UPDATE candidates SET assessment_status = 'completed' "
                "WHERE responses IS NOT NULL AND assessment_status != 'completed'")
    if not con.execute("SELECT 1 FROM settings WHERE key = 'migrated_v3'").fetchone():
        _migrate_v3(con)
    _adopt_orphans(con)
    con.commit()
    return con


def _migrate_v3(con):
    """One-off: turn applied_job_id into applications and legacy decisions into application statuses."""
    for r in con.execute('SELECT id, applied_job_id FROM candidates WHERE applied_job_id IS NOT NULL').fetchall():
        if con.execute('SELECT 1 FROM jobs WHERE id = ?', (r['applied_job_id'],)).fetchone():
            con.execute('INSERT OR IGNORE INTO applications (candidate_id, job_id, status, created_at, updated_at) '
                        "VALUES (?, ?, 'active', ?, ?)", (r['id'], r['applied_job_id'], _now(), _now()))
    for d in con.execute('SELECT * FROM decisions WHERE id IN (SELECT MAX(id) FROM decisions '
                         'GROUP BY candidate_id, job_id)').fetchall():
        new = _LEGACY_DECISION.get(d['decision'])
        con.execute('INSERT OR IGNORE INTO applications (candidate_id, job_id, status, created_at, updated_at) '
                    "VALUES (?, ?, 'active', ?, ?)", (d['candidate_id'], d['job_id'], _now(), _now()))
        if new:
            con.execute('UPDATE applications SET status = ? WHERE candidate_id = ? AND job_id = ?',
                        (new, d['candidate_id'], d['job_id']))
        con.execute('INSERT INTO history (candidate_id, job_id, event, detail, at) VALUES (?, ?, ?, ?, ?)',
                    (d['candidate_id'], d['job_id'], f"Decision (earlier version): {d['decision']}", d['note'],
                     d['decided_at']))
    con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('migrated_v3', '1')")


def _adopt_orphans(con):
    """Records created before companies existed are moved into one 'Legacy data' company (never shown to others)."""
    if not (con.execute('SELECT 1 FROM jobs WHERE company_id IS NULL').fetchone()
            or con.execute('SELECT 1 FROM candidates WHERE company_id IS NULL').fetchone()):
        return
    row = con.execute("SELECT id FROM companies WHERE name = 'Legacy data (before accounts)'").fetchone()
    co = row['id'] if row else con.execute(
        'INSERT INTO companies (name, email, join_code, created_at, updated_at) VALUES (?, ?, ?, ?, ?)',
        ('Legacy data (before accounts)', 'legacy@localhost', secrets.token_hex(4).upper(), _now(), _now())).lastrowid
    con.execute('UPDATE jobs SET company_id = ? WHERE company_id IS NULL', (co,))
    con.execute('UPDATE candidates SET company_id = ? WHERE company_id IS NULL', (co,))
    con.execute('UPDATE history SET company_id = (SELECT company_id FROM candidates WHERE id = history.candidate_id) '
                'WHERE company_id IS NULL AND candidate_id IS NOT NULL')
    con.execute('UPDATE history SET company_id = (SELECT company_id FROM jobs WHERE id = history.job_id) '
                'WHERE company_id IS NULL AND job_id IS NOT NULL')
    con.execute('UPDATE history SET company_id = ? WHERE company_id IS NULL', (co,))


def revision(con):
    """(current change counter, counter at the last Excel export)."""
    r = {row['key']: row['value'] for row in con.execute('SELECT * FROM meta')}
    return r['rev'], r['excel_rev']


# ================================================================== history and settings
def log(con, event, detail='', candidate_id=None, job_id=None, application_id=None, snapshot=None):
    co = _co(con)
    if co is None and candidate_id is not None:
        r = con.execute('SELECT company_id FROM candidates WHERE id = ?', (candidate_id,)).fetchone()
        co = r['company_id'] if r else None
    if co is None and job_id is not None:
        r = con.execute('SELECT company_id FROM jobs WHERE id = ?', (job_id,)).fetchone()
        co = r['company_id'] if r else None
    con.execute('INSERT INTO history (candidate_id, job_id, application_id, event, detail, snapshot, at, company_id, '
                'user_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (candidate_id, job_id, application_id, event, detail, json.dumps(snapshot) if snapshot else None,
                 _now(), co, getattr(con, 'user_name', '') or None))


def history(con, candidate_id=None, job_id=None, limit=200):
    where, args = _scope(con)
    sql = 'SELECT * FROM history WHERE 1=1' + where
    if candidate_id is not None:
        sql, args = sql + ' AND candidate_id = ?', args + [candidate_id]
    if job_id is not None:
        sql, args = sql + ' AND job_id = ?', args + [job_id]
    rows = [dict(r) for r in con.execute(sql + ' ORDER BY id DESC LIMIT ?', args + [limit])]
    for r in rows:
        r['snapshot'] = json.loads(r['snapshot']) if r['snapshot'] else None
    return rows


def get_settings(con, company_id=None):
    co = company_id or _co(con)
    stored = {r['key']: r['value'] for r in con.execute('SELECT key, value FROM company_settings WHERE company_id = ?',
                                                        (co,))} if co else {}
    return {key: type(default)(stored.get(key, default)) for key, default in SETTINGS_DEFAULTS.items()}


def save_settings(con, **values):
    co = _require_company(con)
    errors = []
    if not 1 <= int(values.get('invite_expiry_days', 7)) <= 60:
        errors.append('Invitation validity must be between 1 and 60 days.')
    if not 0.6 <= float(values.get('default_tech_weight', 0.75)) <= 0.9:
        errors.append('Default technical weight must be between 0.60 and 0.90.')
    if not 1 <= int(values.get('retention_review_months', 12)) <= 120:
        errors.append('Retention review must be between 1 and 120 months.')
    if not str(values.get('org_name', 'x')).strip():
        errors.append('Organisation name is required.')
    if errors:
        raise WorkflowError(' '.join(errors))
    for key, value in values.items():
        if key in SETTINGS_DEFAULTS:
            con.execute('INSERT OR REPLACE INTO company_settings (company_id, key, value) VALUES (?, ?, ?)',
                        (co, key, str(value)))
    log(con, 'Settings updated', ', '.join(f'{k} = {v}' for k, v in values.items()))
    con.commit()


# ================================================================== positions
def _job_row(r):
    j = dict(r)
    j['must_have'] = json.loads(j['must_have'] or '[]')
    j['status'] = j.get('status') or 'active'
    return j


def jobs(con, statuses=None):
    where, args = _scope(con)
    rows = [_job_row(r) for r in con.execute('SELECT * FROM jobs WHERE 1=1' + where + ' ORDER BY id', args)]
    return [j for j in rows if statuses is None or j['status'] in statuses]


def job(con, job_id):
    where, args = _scope(con)
    r = con.execute('SELECT * FROM jobs WHERE id = ?' + where, [job_id] + args).fetchone()
    return _job_row(r) if r else None


def _job_or_fail(con, job_id):
    j = job(con, job_id)
    if j is None:
        raise WorkflowError('Position not found.')
    return j


def add_job(con, title, role, jd_text, min_experience, english_level, must_have, tech_weight, status='active',
            is_sample=False):
    co = _require_company(con)
    if not str(title).strip() or not str(jd_text).strip():
        raise WorkflowError('Job title and description are required.')
    if status not in ('draft', 'active'):
        raise WorkflowError('A new position is saved as Draft or Active.')
    cur = con.execute(
        'INSERT INTO jobs (title, role, jd_text, min_experience, english_level, must_have, tech_weight, status, '
        'created_at, updated_at, company_id, is_sample) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (title.strip(), role, jd_text, min_experience, english_level, json.dumps(must_have), tech_weight, status,
         _now(), _now(), co, int(bool(is_sample))))
    log(con, 'Position created', f"{title.strip()} ({wf.JOB_STATUS[status][0]})", job_id=cur.lastrowid)
    con.commit()
    return cur.lastrowid


def update_job(con, job_id, **fields):
    j = _job_or_fail(con, job_id)
    if j['status'] == 'archived':
        raise WorkflowError('Archived positions cannot be edited. Restore the position first.')
    fields = {k: v for k, v in fields.items() if k in JOB_FIELDS}
    if 'title' in fields and not str(fields['title']).strip():
        raise WorkflowError('Job title is required.')
    if 'jd_text' in fields and not str(fields['jd_text']).strip():
        raise WorkflowError('Job description is required.')
    changed = [k for k, v in fields.items() if j.get(k) != v]
    if not changed:
        return []
    if 'must_have' in fields:
        fields['must_have'] = json.dumps(fields['must_have'])
    sets = ', '.join(f'{k} = ?' for k in fields)
    con.execute(f'UPDATE jobs SET {sets}, updated_at = ? WHERE id = ?', (*fields.values(), _now(), job_id))
    log(con, 'Position edited', 'Changed: ' + ', '.join(changed).replace('_', ' '), job_id=job_id)
    con.commit()
    return changed


def update_job_weight(con, job_id, tech_weight):
    return update_job(con, job_id, tech_weight=tech_weight)


def set_job_status(con, job_id, new, note=''):
    """Returns the number of open applications closed (when a position is closed)."""
    j = _job_or_fail(con, job_id)
    if new not in wf.JOB_TRANSITIONS[j['status']]:
        raise WorkflowError(f"A position that is {wf.JOB_STATUS[j['status']][0]} cannot become "
                            f"{wf.JOB_STATUS[new][0]}.")
    closed = 0
    if new == 'closed':
        for a in con.execute("SELECT id, candidate_id FROM applications WHERE job_id = ? AND status IN "
                             "('active', 'shortlisted')", (job_id,)).fetchall():
            con.execute("UPDATE applications SET status = 'closed', updated_at = ? WHERE id = ?", (_now(), a['id']))
            log(con, 'Application closed (position closed)', note, a['candidate_id'], job_id, a['id'])
            closed += 1
    con.execute('UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?', (new, _now(), job_id))
    log(con, f"Position {wf.JOB_STATUS[new][0].lower()}", note, job_id=job_id)
    con.commit()
    return closed


def delete_job(con, job_id):
    """Permanent deletion: only for positions that were never used (Draft) or are Archived."""
    j = _job_or_fail(con, job_id)
    if j['status'] not in ('draft', 'archived'):
        raise WorkflowError('Only Draft or Archived positions can be deleted permanently. Close and archive it first.')
    con.execute('DELETE FROM applications WHERE job_id = ?', (job_id,))
    con.execute('DELETE FROM decisions WHERE job_id = ?', (job_id,))
    con.execute('DELETE FROM jobs WHERE id = ?', (job_id,))
    log(con, 'Position permanently deleted', j['title'])
    con.commit()


# ================================================================== candidates
def _decode(row):
    r = dict(row)
    r['skills'] = json.loads(r['skills'] or '[]')
    r['responses'] = json.loads(r['responses']) if r['responses'] else None
    r['partial_responses'] = json.loads(r['partial_responses']) if r.get('partial_responses') else {}
    r['assessment_status'] = r.get('assessment_status') or 'not_requested'
    return r


def candidates(con, include_archived=False, archived_only=False):
    where, args = _scope(con)
    rows = [_decode(r) for r in con.execute('SELECT * FROM candidates WHERE 1=1' + where + ' ORDER BY id', args)]
    if archived_only:
        return [c for c in rows if c.get('archived_at')]
    return rows if include_archived else [c for c in rows if not c.get('archived_at')]


def candidate(con, candidate_id):
    where, args = _scope(con)
    row = con.execute('SELECT * FROM candidates WHERE id = ?' + where, [candidate_id] + args).fetchone()
    return _decode(row) if row else None


def _candidate_or_fail(con, candidate_id):
    c = candidate(con, candidate_id)
    if c is None:
        raise WorkflowError('Candidate not found.')
    return c


def candidate_by_code(con, code):
    """Invitation codes are unique across companies; the questionnaire finds the candidate by code alone."""
    where, args = _scope(con)
    row = con.execute('SELECT * FROM candidates WHERE invite_code = ?' + where,
                      [str(code).strip().upper()] + args).fetchone()
    return _decode(row) if row else None


def _text_hash(text):
    return hashlib.sha1(' '.join(str(text).lower().split()).encode('utf-8')).hexdigest()


def find_duplicates(con, name, email, cv_text):
    """Existing candidates of this company (including archived) that look like the same person."""
    out, h = [], _text_hash(cv_text) if cv_text else None
    for c in candidates(con, include_archived=True):
        reasons = []
        if email and c.get('email') and c['email'].lower() == email.lower():
            reasons.append('same e-mail')
        if name and c['name'].strip().lower() == name.strip().lower():
            reasons.append('same name')
        if h and _text_hash(c['cv_text']) == h:
            reasons.append('identical resume')
        if reasons:
            out.append((c, ', '.join(reasons)))
    return out


def add_candidate(con, name, cv_text, cv_filename=None, title='', experience_years=None, english_level=-1,
                  education='', skills=None, applied_job_id=None, email='', is_sample=False):
    co = _require_company(con)
    if not str(name).strip():
        raise WorkflowError('Candidate name is required.')
    if applied_job_id:
        _job_or_fail(con, applied_job_id)
    code = secrets.token_hex(3).upper()
    while con.execute('SELECT 1 FROM candidates WHERE invite_code = ?', (code,)).fetchone():
        code = secrets.token_hex(3).upper()
    cur = con.execute(
        'INSERT INTO candidates (name, title, invite_code, cv_text, cv_filename, experience_years, english_level, '
        'education, skills, applied_job_id, email, assessment_status, created_at, updated_at, company_id, is_sample) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (name.strip(), title, code, cv_text, cv_filename, experience_years, english_level, education,
         json.dumps(skills or []), applied_job_id, email or '', 'not_requested', _now(), _now(), co,
         int(bool(is_sample))))
    cid = cur.lastrowid
    log(con, 'Candidate added', f'Resume: {cv_filename or "text"}', candidate_id=cid)
    con.commit()
    if applied_job_id:
        create_application(con, cid, applied_job_id)
    return cid, code


def update_candidate(con, candidate_id, **fields):
    c = _candidate_or_fail(con, candidate_id)
    if c.get('archived_at'):
        raise WorkflowError('Archived candidates cannot be edited. Restore the candidate first.')
    fields = {k: v for k, v in fields.items() if k in CANDIDATE_FIELDS}
    if 'name' in fields and not str(fields['name']).strip():
        raise WorkflowError('Candidate name is required.')

    def norm(k, v):
        return v or ([] if k == 'skills' else '')
    changed = [k for k, v in fields.items() if norm(k, c.get(k)) != norm(k, v)]
    if not changed:
        return []
    if 'skills' in fields:
        fields['skills'] = json.dumps(fields['skills'])
    sets = ', '.join(f'{k} = ?' for k in fields)
    con.execute(f'UPDATE candidates SET {sets}, updated_at = ? WHERE id = ?', (*fields.values(), _now(), candidate_id))
    log(con, 'Candidate details edited', 'Changed: ' + ', '.join(changed).replace('_', ' '), candidate_id=candidate_id)
    con.commit()
    return changed


def replace_resume(con, candidate_id, cv_text, cv_filename, skills=None):
    c = _candidate_or_fail(con, candidate_id)
    if c.get('archived_at'):
        raise WorkflowError('Restore the candidate before replacing the resume.')
    if len(str(cv_text).strip()) < 30:
        raise WorkflowError('The new resume has almost no text.')
    sql, args = 'UPDATE candidates SET cv_text = ?, cv_filename = ?, updated_at = ?', [cv_text, cv_filename, _now()]
    if skills is not None:
        sql, args = sql + ', skills = ?', args + [json.dumps(skills)]
    con.execute(sql + ' WHERE id = ?', args + [candidate_id])
    log(con, 'Resume replaced', f'New file: {cv_filename or "text"}; all scores recalculated', candidate_id=candidate_id)
    con.commit()


def archive_candidate(con, candidate_id, reason=''):
    """Soft delete: hidden from lists and rankings, recoverable. Open applications become Withdrawn."""
    c = _candidate_or_fail(con, candidate_id)
    if c.get('archived_at'):
        return 0
    n = 0
    for a in applications(con, candidate_id=candidate_id):
        if a['status'] in wf.OPEN_APP:
            con.execute("UPDATE applications SET status = 'withdrawn', updated_at = ? WHERE id = ?", (_now(), a['id']))
            log(con, 'Application withdrawn (candidate archived)', reason, candidate_id, a['job_id'], a['id'])
            n += 1
    con.execute('UPDATE candidates SET archived_at = ?, updated_at = ? WHERE id = ?', (_now(), _now(), candidate_id))
    log(con, 'Candidate archived', reason, candidate_id=candidate_id)
    con.commit()
    return n


def restore_candidate(con, candidate_id):
    _candidate_or_fail(con, candidate_id)
    con.execute('UPDATE candidates SET archived_at = NULL, updated_at = ? WHERE id = ?', (_now(), candidate_id))
    log(con, 'Candidate restored from archive', 'Applications stay closed; reopen them if needed.',
        candidate_id=candidate_id)
    con.commit()


def delete_candidate(con, candidate_id):
    """Permanent deletion: only for archived candidates. The audit log keeps an anonymised entry."""
    c = _candidate_or_fail(con, candidate_id)
    if not c.get('archived_at'):
        raise WorkflowError('Archive the candidate first. Only archived candidates can be deleted permanently.')
    con.execute('DELETE FROM applications WHERE candidate_id = ?', (candidate_id,))
    con.execute('DELETE FROM decisions WHERE candidate_id = ?', (candidate_id,))
    con.execute('DELETE FROM history WHERE candidate_id = ?', (candidate_id,))
    con.execute('DELETE FROM candidates WHERE id = ?', (candidate_id,))
    log(con, 'A candidate record was permanently deleted', 'Personal data, answers and applications removed.')
    con.commit()


# ================================================================== applications
_APP_SQL = 'SELECT a.* FROM applications a JOIN candidates c ON c.id = a.candidate_id WHERE 1=1'


def applications(con, candidate_id=None, job_id=None):
    where, args = _scope(con, 'c.')
    sql = _APP_SQL + where
    if candidate_id is not None:
        sql, args = sql + ' AND a.candidate_id = ?', args + [candidate_id]
    if job_id is not None:
        sql, args = sql + ' AND a.job_id = ?', args + [job_id]
    return [dict(r) for r in con.execute(sql + ' ORDER BY a.id', args)]


def application(con, candidate_id, job_id):
    where, args = _scope(con, 'c.')
    r = con.execute(_APP_SQL + where + ' AND a.candidate_id = ? AND a.job_id = ?',
                    args + [candidate_id, job_id]).fetchone()
    return dict(r) if r else None


def create_application(con, candidate_id, job_id):
    c, j = _candidate_or_fail(con, candidate_id), _job_or_fail(con, job_id)
    if c.get('company_id') != j.get('company_id'):
        raise WorkflowError('Candidate and position belong to different companies.')
    if bool(c.get('is_sample')) != bool(j.get('is_sample')):
        raise WorkflowError('Sample records are for practice only: sample candidates can only be linked to sample '
                            'positions, and real candidates only to real positions.')
    if c.get('archived_at'):
        raise WorkflowError('Archived candidates cannot be added to a position.')
    if j['status'] != 'active':
        raise WorkflowError(f"Only Active positions accept candidates (this one is {wf.JOB_STATUS[j['status']][0]}).")
    if application(con, candidate_id, job_id):
        raise WorkflowError('This candidate is already linked to this position.')
    cur = con.execute("INSERT INTO applications (candidate_id, job_id, status, created_at, updated_at) "
                      "VALUES (?, ?, 'active', ?, ?)", (candidate_id, job_id, _now(), _now()))
    log(con, 'Added to position', j['title'], candidate_id, job_id, cur.lastrowid)
    con.commit()
    return cur.lastrowid


def set_application_status(con, application_id, new, note='', snapshot=None, final_ready=False):
    where, args = _scope(con, 'c.')
    row = con.execute(_APP_SQL + where + ' AND a.id = ?', args + [application_id]).fetchone()
    if row is None:
        raise WorkflowError('Application not found.')
    a = dict(row)
    j = _job_or_fail(con, a['job_id'])
    old = a['status']
    if j['status'] == 'archived':
        raise WorkflowError('The position is archived; restore it before changing applications.')
    if new not in wf.APP_TRANSITIONS[old]:
        raise WorkflowError(f"'{wf.APP_STATUS[old][0]}' cannot change to '{wf.APP_STATUS[new][0]}'.")
    if new in wf.NEEDS_FINAL and not final_ready:
        raise WorkflowError('The final evaluation is required first (personality assessment not completed).')
    if (old, new) in wf.NEEDS_REASON and not str(note).strip():
        raise WorkflowError('Please give a reason for this change.')
    if new == 'active' and old == 'closed' and j['status'] != 'active':
        raise WorkflowError('Reopen the position first.')
    con.execute('UPDATE applications SET status = ?, updated_at = ? WHERE id = ?', (new, _now(), application_id))
    log(con, f"{wf.APP_STATUS[old][0]} → {wf.APP_STATUS[new][0]}", note, a['candidate_id'], a['job_id'],
        application_id, snapshot)
    con.commit()


# ================================================================== personality assessment
def _set_assessment(con, candidate_id, new, event, detail='', **extra):
    c = _candidate_or_fail(con, candidate_id)
    if new not in wf.ASSESSMENT_TRANSITIONS[c['assessment_status']]:
        raise WorkflowError(f"Assessment is {wf.ASSESSMENT_STATUS[c['assessment_status']][0]}; "
                            f"it cannot become {wf.ASSESSMENT_STATUS[new][0]}.")
    sets, args = ['assessment_status = ?', 'updated_at = ?'], [new, _now()]
    for k, v in extra.items():
        sets.append(f'{k} = ?')
        args.append(v)
    con.execute(f"UPDATE candidates SET {', '.join(sets)} WHERE id = ?", args + [candidate_id])
    log(con, event, detail, candidate_id=candidate_id)
    con.commit()


def expire_overdue(con, days=None):
    """Invitations not started in time become Expired (checked on page loads). System scope checks every company
    with its own validity setting."""
    if _co(con) is None:
        return sum(expire_overdue(Scoped(con, r['id']), get_settings(con, r['id'])['invite_expiry_days'])
                   for r in con.execute('SELECT id FROM companies').fetchall())
    days = days or get_settings(con)['invite_expiry_days']
    limit = (datetime.now() - timedelta(days=days)).isoformat(timespec='seconds')
    where, args = _scope(con)
    rows = con.execute("SELECT id FROM candidates WHERE assessment_status = 'invited' AND invited_at < ? "
                       'AND archived_at IS NULL' + where, [limit] + args).fetchall()
    for r in rows:
        _set_assessment(con, r['id'], 'expired', 'Assessment invitation expired', f'No response within {days} days.')
    return len(rows)


def invite(con, candidate_id):
    c = _candidate_or_fail(con, candidate_id)
    resend = c['assessment_status'] in ('invited', 'expired', 'cancelled')
    _set_assessment(con, candidate_id, 'invited',
                    'Assessment invitation resent' if resend else 'Assessment invitation sent',
                    f"E-mail: {c.get('email') or 'not on file'}", invited_at=_now())


def start_assessment(con, candidate_id):
    _set_assessment(con, candidate_id, 'in_progress', 'Assessment started')


def save_partial(con, candidate_id, answers):
    c = _candidate_or_fail(con, candidate_id)
    if c['assessment_status'] not in wf.CODE_VALID:
        raise WorkflowError('This assessment is no longer open.')
    con.execute("UPDATE candidates SET partial_responses = ?, assessment_status = 'in_progress', updated_at = ? "
                'WHERE id = ?', (json.dumps(answers), _now(), candidate_id))
    con.commit()


def cancel_assessment(con, candidate_id):
    """HR cancels: saved answers are discarded; the assessment can be requested again later."""
    _set_assessment(con, candidate_id, 'cancelled', 'Assessment cancelled', 'Saved answers discarded.',
                    partial_responses=None)


def save_responses(con, candidate_id, responses):
    """Questionnaire submitted: the assessment is completed."""
    _set_assessment(con, candidate_id, 'completed', 'Assessment completed', '50 answers submitted.',
                    responses=json.dumps(responses), partial_responses=None, assessed_at=_now())


def request_retake(con, candidate_id):
    """Clear a completed (e.g. unreliable) result and invite the candidate again."""
    _set_assessment(con, candidate_id, 'invited', 'Assessment retake requested', 'Previous result removed.',
                    responses=None, partial_responses=None, assessed_at=None, invited_at=_now())


def retention_due(con, months):
    """Archived candidates older than the retention-review period."""
    limit = (datetime.now() - timedelta(days=30 * months)).isoformat(timespec='seconds')
    return [c for c in candidates(con, archived_only=True) if c['archived_at'] < limit]


# ================================================================== sample (practice) records
def is_sample(record):
    return bool(record and record.get('is_sample'))


def real(records):
    """Only real recruitment records: the dashboard figures and the Excel mirror never count sample data."""
    return [r for r in records if not r.get('is_sample')]


def sample_state(con):
    co = _require_company(con)
    r = con.execute('SELECT value FROM company_settings WHERE company_id = ? AND key = ?', (co, SAMPLES_KEY)).fetchone()
    return r['value'] if r else ''


def set_sample_state(con, value):
    co = _require_company(con)
    con.execute('INSERT OR REPLACE INTO company_settings (company_id, key, value) VALUES (?, ?, ?)',
                (co, SAMPLES_KEY, value))
    con.commit()


def remove_samples(con):
    """Deletes this company's sample positions and candidates with their applications and history. Real records
    are never touched: every statement is limited to rows flagged is_sample = 1 in this company."""
    co = _require_company(con)
    cids = [r['id'] for r in con.execute('SELECT id FROM candidates WHERE company_id = ? AND is_sample = 1', (co,))]
    jids = [r['id'] for r in con.execute('SELECT id FROM jobs WHERE company_id = ? AND is_sample = 1', (co,))]
    for col, ids in (('candidate_id', cids), ('job_id', jids)):
        if ids:
            marks = ', '.join('?' * len(ids))
            for table in ('applications', 'decisions', 'history'):
                con.execute(f'DELETE FROM {table} WHERE {col} IN ({marks})', ids)
    con.execute('DELETE FROM candidates WHERE company_id = ? AND is_sample = 1', (co,))
    con.execute('DELETE FROM jobs WHERE company_id = ? AND is_sample = 1', (co,))
    con.execute('INSERT OR REPLACE INTO company_settings (company_id, key, value) VALUES (?, ?, ?)',
                (co, SAMPLES_KEY, 'removed'))
    log(con, 'Sample data removed', f'{len(cids)} sample candidate(s) and {len(jids)} sample position(s)')
    con.commit()
    return len(cids), len(jids)
