"""Creates demo data for testing and UAT: one job per role from TEST-split Djinni job posts, and test-split
Djinni CVs as candidates (pseudonyms only). Questionnaire answers are real anonymous IPIP responses, so the
personality results are realistic; the CV-to-personality pairing is random (no dataset has both).

Run from the project folder:  python app/seed_demo.py --reset
"""
import argparse
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'app'))

import auth
import db
from personality import ITEM_CODES, response_quality

KEY_SKILLS = {
    'Python Developer': ['Python', 'Django', 'SQL'],
    'Front-end / JavaScript Developer': ['JavaScript', 'React', 'CSS'],
    'QA Engineer': ['Test cases', 'Manual testing', 'Test automation'],
    'DevOps Engineer': ['Docker', 'Kubernetes', 'AWS'],
    'Data Scientist': ['Python', 'Machine learning', 'SQL'],
}


def ipip_sample(n, rng):
    z = zipfile.ZipFile(ROOT / 'data' / 'raw' / 'IPIP-FFM-data-8Nov2018.zip')
    d = pd.read_csv(z.open('IPIP-FFM-data-8Nov2018/data-final.csv'), sep='\t', nrows=30000,
                    usecols=ITEM_CODES + ['testelapse', 'IPC'])
    d = d.dropna(subset=ITEM_CODES)
    d = d[(d[ITEM_CODES] != 0).all(axis=1) & (d['IPC'] == 1) & (d['testelapse'] >= 50)]
    q = response_quality(d)
    d = d[~q['straight_lining'] & (q['inconsistent_traits'] < 2)]
    return d.sample(n, random_state=int(rng.integers(1e9)))[ITEM_CODES].astype(int)


DEMO_PASSWORD = 'Compass-Demo-2026'
DEMO_COMPANIES = [
    ({'name': 'Northbridge Digital', 'email': 'talent@northbridge.test', 'phone': '+60 3-2711 0000',
      'industry': 'Software and SaaS', 'address': 'Level 12, Menara Contoh, Kuala Lumpur'},
     {'full_name': 'Demo HR Manager', 'username': 'demo.hr', 'email': 'demo.hr@northbridge.test',
      'phone': '+60 12-000 0001', 'job_title': 'HR Manager'},
     [{'full_name': 'Demo Recruiter', 'username': 'demo.recruiter', 'email': 'demo.recruiter@northbridge.test',
       'phone': '+60 12-000 0002', 'job_title': 'Technical Recruiter'}]),
    ({'name': 'Kestrel Analytics', 'email': 'people@kestrel.test', 'phone': '+60 4-555 0000',
      'industry': 'Consulting', 'address': '8 Lebuh Contoh, George Town, Penang'},
     {'full_name': 'Kestrel HR Lead', 'username': 'kestrel.hr', 'email': 'hr@kestrel.test',
      'phone': '+60 12-000 0003', 'job_title': 'HR Lead'}, []),
]
TABLES = ['sessions', 'decisions', 'applications', 'history', 'candidates', 'jobs',
          'company_settings', 'users', 'companies']


def demo_accounts(con):
    """Creates the demo companies and HR users; returns a scoped connection per company."""
    scopes = []
    for company, admin, members in DEMO_COMPANIES:
        cred = {'password': DEMO_PASSWORD, 'confirm': DEMO_PASSWORD}
        uid = auth.register_company(con, company, {**admin, **cred})
        u = auth.user(con, uid)
        code = auth.company(con, u['company_id'])['join_code']
        for m in members:
            auth.register_member(con, code, {**m, **cred})
        scopes.append(db.Scoped(con, u['company_id'], u['full_name']))
        print(f"Company {company['name']}: users {[admin['username']] + [m['username'] for m in members]}")
    return scopes


def main(reset, per_job_same, per_job_other):
    rng = np.random.default_rng(7)
    raw = db.connect()
    if reset:
        for table in TABLES:
            raw.execute(f'DELETE FROM {table}')
        raw.execute('DELETE FROM sqlite_sequence WHERE name IN (' + ', '.join(f"'{t}'" for t in TABLES) + ')')
        raw.commit()
    con, kestrel = demo_accounts(raw)
    proc = ROOT / 'data' / 'processed'
    pairs = pd.read_parquet(proc / 'pairs.parquet')
    test_cvs = pairs.loc[pairs['split'] == 'test', ['cv_id', 'cv_role']].drop_duplicates()
    test_jobs = pairs.loc[pairs['split'] == 'test', ['job_id', 'job_role']].drop_duplicates()
    cvs = pd.read_parquet(proc / 'cvs_clean.parquet').set_index('cv_id')
    jobs = pd.read_parquet(proc / 'jobs_clean.parquet').set_index('job_id')
    job_skills = pd.read_parquet(proc / 'job_skills.parquet').set_index('job_id')['skills']
    cv_skills = pd.read_parquet(proc / 'cv_skills.parquet').set_index('cv_id')['skills']

    n_cands = 5 * (per_job_same + per_job_other)
    answers = ipip_sample(n_cands, rng)
    a_iter = iter(answers.to_dict('records'))
    counter = 1
    for role in KEY_SKILLS:
        options = test_jobs[test_jobs['job_role'] == role]['job_id']
        options = [j for j in options if len(job_skills[j]) >= 8 and len(jobs.loc[j, 'jd_raw']) < 3000]
        jid = options[int(rng.integers(len(options)))]
        jr = jobs.loc[jid]
        must = [s for s in KEY_SKILLS[role] if s in set(job_skills[jid])][:2]
        job_id = db.add_job(con, jr['position'][:80], role, jr['jd_raw'], float(jr['exp_min_years']),
                            int(jr['english_level']), must, 0.75)
        same = test_cvs[test_cvs['cv_role'] == role].sample(per_job_same, random_state=int(rng.integers(1e9)))
        other = test_cvs[test_cvs['cv_role'] != role].sample(per_job_other, random_state=int(rng.integers(1e9)))
        for k, cv_id in enumerate(pd.concat([same, other])['cv_id']):
            c = cvs.loc[cv_id]
            cid, _ = db.add_candidate(con, f'Candidate {counter:02d}', c['cv_raw'], None, title=c['position'][:60],
                                      experience_years=float(c['exp_years']), english_level=int(c['english_level']),
                                      skills=list(cv_skills[cv_id]), applied_job_id=job_id)
            resp = next(a_iter)
            app_id = db.application(con, cid, job_id)['id']
            if k == 1:
                db.start_assessment(con, cid)
                db.save_responses(con, cid, {item: 3 for item in ITEM_CODES})
            elif k == 2:
                db.invite(con, cid)
            elif k == 3:
                pass
            elif k == 4:
                db.invite(con, cid)
                con.execute('UPDATE candidates SET invited_at = ? WHERE id = ?', ('2026-10-01T09:00:00', cid))
                con.commit()
            else:
                db.start_assessment(con, cid)
                db.save_responses(con, cid, {item: int(v) for item, v in resp.items()})
                if k == 0:
                    db.set_application_status(con, app_id, 'shortlisted', 'Demo: strong technical match',
                                              final_ready=True)
                elif k == 7:
                    db.set_application_status(con, app_id, 'rejected', 'Demo: different specialisation')
            counter += 1
        print(f'Job #{job_id} {role}: {jr["position"][:60]!r}, {per_job_same + per_job_other} candidates')
    db.add_job(con, 'Junior Data Analyst (draft)', 'Data Scientist', 'Draft posting: SQL, Excel, Power BI, Python '
               'basics, statistics. Not published yet.', 0.0, 3, ['SQL'], 0.75, status='draft')
    role = 'DevOps Engineer'
    options = [j for j in test_jobs[test_jobs['job_role'] == role]['job_id'] if len(jobs.loc[j, 'jd_raw']) < 3000]
    jr = jobs.loc[options[-1]]
    kjob = db.add_job(kestrel, jr['position'][:80], role, jr['jd_raw'], float(jr['exp_min_years']),
                      int(jr['english_level']), ['Docker'], 0.75)
    for k, cv_id in enumerate(test_cvs[test_cvs['cv_role'] == role].sample(3, random_state=11)['cv_id']):
        c = cvs.loc[cv_id]
        db.add_candidate(kestrel, f'Kestrel Candidate {k + 1}', c['cv_raw'], None, title=c['position'][:60],
                         experience_years=float(c['exp_years']), english_level=int(c['english_level']),
                         skills=list(cv_skills[cv_id]), applied_job_id=kjob)
    print('Kestrel Analytics: 1 position, 3 candidates')
    print('Database:', db.DB_PATH)
    write_demo_resumes()


DEMO_RESUMES = {
    'Alex_Tan_CV': """Alex Tan
Python Developer | Kuala Lumpur
English: Upper-Intermediate (B2)
Experience
Python Developer, Example Tech Sdn Bhd, Jan 2021 - Present
- Django REST Framework APIs, Celery, PostgreSQL, Redis; Docker and GitHub Actions CI/CD
Junior Developer, Sample Solutions, Mar 2019 - Dec 2020
- Flask services, SQL reporting, unit tests with pytest
Education: Bachelor of Computer Science
Skills: Python, Django, Flask, PostgreSQL, Docker, Git, Linux, Agile""",
    'Priya_Raman_Resume': """PRIYA RAMAN
QA Automation Engineer
Fluent English
Work history
QA Engineer, Demo Fintech, Feb 2020 - Present: test cases, regression testing, API testing with Postman,
Selenium WebDriver with Java, TestNG, Jenkins, Jira, bug reports, Agile/Scrum
Manual QA, Placeholder Apps, Jun 2018 - Jan 2020: checklists, smoke testing, mobile testing
Education: BSc Software Engineering
ISTQB Foundation""",
    'Daniel_Wong_CV': """Daniel Wong - DevOps Engineer
English: C1
Senior DevOps Engineer, Sample Cloud Co, 2019 - present
AWS (EC2, S3, Lambda), Terraform, Kubernetes, Helm, Docker, Jenkins and GitLab CI, Prometheus, Grafana, Linux, Bash
System Administrator, Example Hosting, 2016 - 2019: Linux administration, Nginx, networking, monitoring
Education: Bachelor's degree in Information Technology""",
    'Nur_Aina_CV': """Nur Aina Binti Ahmad
Data Scientist
English - Advanced
Data Scientist, Demo Analytics, Aug 2022 - Present: machine learning models with scikit-learn, XGBoost and
pandas; NLP; A/B testing; SQL; dashboards in Power BI; statistics
Research Assistant, Example University, Jan 2021 - Jul 2022: Python, R, deep learning with PyTorch
Education: Master of Data Science""",
}


def write_demo_resumes():
    """Fictional resumes (DOCX and PDF) for trying the bulk upload and for UAT. Not real people."""
    import docx
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    folder = ROOT / 'app' / 'demo_resumes'
    folder.mkdir(exist_ok=True)
    for i, (stem, text) in enumerate(DEMO_RESUMES.items()):
        if i % 2 == 0:
            d = docx.Document()
            for line in text.splitlines():
                d.add_paragraph(line)
            d.save(folder / f'{stem}.docx')
        else:
            fig = plt.figure(figsize=(8.27, 11.69))
            for k, line in enumerate(text.splitlines()):
                fig.text(0.05, 0.95 - k * 0.03, line, fontsize=8)
            fig.savefig(folder / f'{stem}.pdf')
            plt.close(fig)
    print('Demo resumes:', folder)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--reset', action='store_true')
    p.add_argument('--same', type=int, default=6)
    p.add_argument('--other', type=int, default=2)
    a = p.parse_args()
    main(a.reset, a.same, a.other)
