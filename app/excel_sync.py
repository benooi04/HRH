"""Excel mirror of the system records (local prototype).

SQLite stays the system of record: it gives transactions, row locking and the lifecycle and company-separation rules.
After every change (tracked by database triggers, see db.meta 'rev') the workbooks below are rewritten in a background
thread, so the records can always be opened in Excel:

  Companies.xlsx, HR_Users.xlsx, Job_Positions.xlsx, Candidates.xlsx, Assessment_Records.xlsx,
  Recruitment_Records.xlsx (sheets Applications and History)

Each file is written to a temporary file and then swapped in, so a crash never leaves a half-written workbook. When a
workbook is open in Excel, Windows locks it: the export is retried on the next change and the Settings page says so.
Passwords appear only as salted PBKDF2 hashes. Raw questionnaire answers are not exported.

Import (Settings > Data): positions and candidates can be added from a workbook that follows the template; rows are
validated and duplicates are skipped, never overwritten.
"""
import io
import json
import os
import threading
from datetime import datetime
from pathlib import Path

import pandas as pd

import db
import workflow as wf

EXCEL_DIR = Path(__file__).resolve().parent / 'data' / 'excel'
WORKBOOKS = ['Companies', 'HR_Users', 'Job_Positions', 'Candidates', 'Assessment_Records', 'Recruitment_Records']
_lock = threading.Lock()
status = {'last_export': None, 'error': None}


def _frames(con):
    q = lambda sql: pd.read_sql_query(sql, con)
    companies = q('SELECT id AS company_id, name AS company_name, email AS company_email, phone AS contact_number, '
                  'industry, address, created_at, updated_at FROM companies ORDER BY id')
    users = q('SELECT u.id AS user_id, u.company_id, c.name AS company_name, u.full_name, u.username, u.email, '
              'u.phone AS contact_number, u.job_title, u.role, u.active, u.last_login, u.created_at, u.updated_at, '
              'u.password_hash FROM users u JOIN companies c ON c.id = u.company_id ORDER BY u.id')
    jobs = q('SELECT j.id AS job_id, j.company_id, c.name AS company_name, j.title, j.role AS role_template, j.status, '
             'j.min_experience, j.english_level, j.must_have, j.tech_weight, j.jd_text AS job_description, '
             'j.created_at, j.updated_at FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.is_sample = 0 ORDER BY j.id')
    jobs['status'] = jobs['status'].map(lambda s: wf.JOB_STATUS.get(s, (s,))[0])
    cands = q('SELECT k.id AS candidate_id, k.company_id, c.name AS company_name, k.name, k.email, k.title, '
              'k.experience_years, k.english_level, k.education, k.skills, k.cv_filename, k.cv_text AS resume_text, '
              'k.archived_at, k.created_at, k.updated_at FROM candidates k JOIN companies c ON c.id = k.company_id '
              'WHERE k.is_sample = 0 ORDER BY k.id')
    cands['resume_text'] = cands['resume_text'].str.slice(0, 32000)
    assess = q('SELECT k.id AS candidate_id, k.company_id, c.name AS company_name, k.name, k.assessment_status, '
               'k.invite_code, k.invited_at, k.assessed_at, k.partial_responses FROM candidates k '
               'JOIN companies c ON c.id = k.company_id WHERE k.is_sample = 0 ORDER BY k.id')
    assess['answers_saved'] = assess.pop('partial_responses').map(lambda s: len(json.loads(s)) if s else 0)
    assess['assessment_status'] = assess['assessment_status'].map(lambda s: wf.ASSESSMENT_STATUS.get(s, (s,))[0])
    apps = q('SELECT a.id AS application_id, k.company_id, c.name AS company_name, a.candidate_id, k.name AS candidate, '
             'a.job_id, j.title AS position, a.status, a.created_at, a.updated_at FROM applications a '
             'JOIN candidates k ON k.id = a.candidate_id JOIN jobs j ON j.id = a.job_id '
             'JOIN companies c ON c.id = k.company_id WHERE k.is_sample = 0 ORDER BY a.id')
    apps['status'] = apps['status'].map(lambda s: wf.APP_STATUS.get(s, (s,))[0])
    hist = q('SELECT h.id AS event_id, h.company_id, c.name AS company_name, h.at, h.user_name AS by_user, h.event, '
             'h.detail, h.candidate_id, h.job_id, h.application_id, h.snapshot AS scores_at_that_time FROM history h '
             'LEFT JOIN companies c ON c.id = h.company_id '
             'WHERE (h.candidate_id IS NULL OR h.candidate_id NOT IN (SELECT id FROM candidates WHERE is_sample = 1)) '
             'AND (h.job_id IS NULL OR h.job_id NOT IN (SELECT id FROM jobs WHERE is_sample = 1)) ORDER BY h.id')
    return {'Companies': {'Companies': companies}, 'HR_Users': {'HR_Users': users},
            'Job_Positions': {'Job_Positions': jobs}, 'Candidates': {'Candidates': cands},
            'Assessment_Records': {'Assessment_Records': assess},
            'Recruitment_Records': {'Applications': apps, 'History': hist}}


def _write(path, sheets):
    tmp = path.with_suffix('.tmp.xlsx')
    with pd.ExcelWriter(tmp, engine='openpyxl') as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            ws.freeze_panes = 'A2'
            for col in ws.columns:
                width = min(60, max([10] + [len(str(c.value or '')) for c in list(col)[:50]]))
                ws.column_dimensions[col[0].column_letter].width = width + 2
    os.replace(tmp, path)


def export_all(force=False, db_path=None, out_dir=None):
    """Rewrite every workbook when the database changed since the last export. Returns True when written."""
    out = Path(out_dir or EXCEL_DIR)
    with _lock:
        con = db.connect(db_path or db.DB_PATH)
        try:
            rev, done = db.revision(con)
            if rev == done and not force and all((out / f'{n}.xlsx').exists() for n in WORKBOOKS):
                return False
            out.mkdir(parents=True, exist_ok=True)
            failed = []
            for name, sheets in _frames(con).items():
                try:
                    _write(out / f'{name}.xlsx', sheets)
                except PermissionError:
                    failed.append(f'{name}.xlsx')
            if failed:
                status['error'] = (f"{', '.join(failed)} could not be updated because it is open in another program. "
                                   'Close it; the export runs again after the next change.')
                return False
            con.execute("UPDATE meta SET value = ? WHERE key = 'excel_rev'", (rev,))
            con.commit()
            status.update(last_export=datetime.now().isoformat(timespec='seconds'), error=None)
            return True
        except Exception as exc:
            status['error'] = f'Excel export failed: {exc}'
            return False
        finally:
            con.close()


def sync_in_background():
    """Called on page loads: starts an export thread only when something changed."""
    con = db.connect()
    try:
        rev, done = db.revision(con)
    finally:
        con.close()
    if rev != done and not _lock.locked():
        threading.Thread(target=export_all, daemon=True).start()


def company_workbook(con, company_id):
    """One workbook with only this company's records, for HR to download (no other company, no password hashes)."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as xw:
        for sheets in _frames(con).values():
            for name, df in sheets.items():
                if name == 'Companies':
                    continue
                part = df[df['company_id'] == company_id].drop(columns=['company_id', 'company_name', 'password_hash'],
                                                              errors='ignore')
                part.to_excel(xw, sheet_name=name.replace('HR_Users', 'Team')[:31], index=False)
    return buf.getvalue()


# ================================================================== import (company-scoped)
TEMPLATES = {
    'positions': ['title', 'role_template', 'job_description', 'min_experience', 'english_level', 'must_have',
                  'tech_weight', 'status'],
    'candidates': ['name', 'email', 'title', 'experience_years', 'english_level', 'education', 'resume_text'],
}


def template_bytes(kind):
    buf = io.BytesIO()
    pd.DataFrame(columns=TEMPLATES[kind]).to_excel(buf, index=False, sheet_name=kind.title())
    return buf.getvalue()


def read_upload(data):
    return pd.read_excel(io.BytesIO(data), dtype=str).fillna('')


def import_rows(scoped, kind, df, roles, skills_of):
    """Validate and add rows for the signed-in company. Returns (added, skipped messages). Never overwrites."""
    missing = [c for c in ('title', 'role_template', 'job_description') if kind == 'positions' and c not in df] + \
              [c for c in ('name', 'resume_text') if kind == 'candidates' and c not in df]
    if missing:
        raise db.WorkflowError('Missing columns: ' + ', '.join(missing) + '. Download the template.')
    added, skipped = 0, []
    existing_titles = {j['title'].lower() for j in db.jobs(scoped)}
    for i, r in df.iterrows():
        row = i + 2
        try:
            if kind == 'positions':
                title = r['title'].strip()
                if title.lower() in existing_titles:
                    skipped.append(f'Row {row}: a position called "{title}" already exists.')
                    continue
                if r['role_template'] not in roles:
                    skipped.append(f"Row {row}: role_template must be one of: {', '.join(roles)}.")
                    continue
                weight = float(r.get('tech_weight') or 0.75)
                if not 0.6 <= weight <= 0.9:
                    skipped.append(f'Row {row}: tech_weight must be between 0.6 and 0.9.')
                    continue
                status = (r.get('status') or 'draft').strip().lower()
                must = [s.strip() for s in str(r.get('must_have') or '').split(',') if s.strip()]
                db.add_job(scoped, title, r['role_template'], r['job_description'], float(r.get('min_experience') or 0),
                           int(float(r.get('english_level') or -1)), must, weight,
                           status='active' if status == 'active' else 'draft')
                existing_titles.add(title.lower())
            else:
                name, text = r['name'].strip(), r['resume_text']
                if len(text.strip()) < 30:
                    skipped.append(f'Row {row}: resume_text is empty or too short.')
                    continue
                if db.find_duplicates(scoped, name, r.get('email', ''), text):
                    skipped.append(f'Row {row}: "{name}" looks like an existing candidate (duplicate skipped).')
                    continue
                db.add_candidate(scoped, name, text, 'Excel import', title=r.get('title', ''),
                                 experience_years=float(r.get('experience_years') or 0),
                                 english_level=int(float(r.get('english_level') or -1)),
                                 education=r.get('education', ''), skills=skills_of(text), email=r.get('email', ''))
            added += 1
        except (ValueError, db.WorkflowError) as exc:
            skipped.append(f'Row {row}: {exc}')
    return added, skipped
