"""Sample (practice) workspace for first-time HR users.

A new company starts with one sample position and six fictional candidates, so the dashboard, rankings and
explanations can be explored before any real resume is uploaded. Rules:
  * every sample row is flagged is_sample = 1 and shown with a "Sample" label;
  * sample records are left out of the dashboard figures and the Excel download, and cannot be linked to real
    positions or candidates (db.create_application);
  * scores are NOT stored: they come from the same ML pipeline as real candidates, from the resume text below;
  * "Remove sample data" deletes only flagged rows (db.remove_samples); it can be loaded again from Settings.
The resumes and people are invented for this guide. Questionnaire answers are generated from a stated trait level
per candidate (all 50 IPIP items, reverse-keyed items flipped), so each personality result is predictable.
"""
import db
from personality import ITEM_CODES, REVERSED

POSITION = {
    'title': 'Junior Python Developer',
    'role': 'Python Developer',
    'min_experience': 1.0,
    'english_level': 3,
    'must_have': ['Python', 'SQL'],
    'tech_weight': 0.75,
    'jd_text': (
        'Junior Python Developer (sample position for the HRH guide)\n\n'
        'We are looking for a junior Python developer to join a small product team building internal web services.\n'
        'Responsibilities: develop and maintain REST APIs with Python and Django, write SQL queries for PostgreSQL, '
        'write unit tests with pytest, review code in Git pull requests, and deploy services with Docker.\n'
        'Requirements: at least 1 year of commercial experience with Python; good knowledge of SQL and relational '
        'databases; experience with Django or Flask; Git; understanding of REST API design.\n'
        'Nice to have: Docker, Linux, Celery, Redis, CI/CD, AWS.\n'
        'English: intermediate or better.'),
}

CANDIDATES = [
    {'name': 'Mei Lin Tan', 'title': 'Python Developer', 'email': 'meilin.tan@sample.hrh', 'experience_years': 3.0,
     'english_level': 4, 'education': "Bachelor's", 'state': 'completed',
     'traits': {'EXT': 3.4, 'AGR': 4.0, 'CSN': 4.6, 'EST': 4.0, 'OPN': 4.4},
     'cv': ('Mei Lin Tan - Python Developer\n'
            'Summary: Python developer with 3 years of commercial experience building REST APIs and web services.\n'
            'Experience: Python Developer, 2023-2026. Built REST APIs with Python, Django and Django REST Framework; '
            'designed PostgreSQL schemas and optimised SQL queries; wrote unit tests with pytest; containerised '
            'services with Docker and deployed them through GitLab CI/CD to AWS; background jobs with Celery and Redis.\n'
            'Skills: Python, Django, Flask, SQL, PostgreSQL, REST API, Docker, Git, Linux, pytest, Celery, Redis, AWS.\n'
            'Education: Bachelor of Computer Science.\nEnglish: Upper-intermediate.')},
    {'name': 'Arjun Nair', 'title': 'Full-stack Developer', 'email': 'arjun.nair@sample.hrh', 'experience_years': 1.5,
     'english_level': 4, 'education': "Bachelor's", 'state': 'completed',
     'traits': {'EXT': 3.8, 'AGR': 3.6, 'CSN': 3.2, 'EST': 3.4, 'OPN': 3.8},
     'cv': ('Arjun Nair - Full-stack Developer\n'
            'Summary: full-stack developer, 1.5 years, mostly Node.js with some Python.\n'
            'Experience: Full-stack Developer, 2025-2026. Built Node.js and Express services, React screens, '
            'MongoDB and some SQL queries; small Python scripts and a Flask prototype; Git.\n'
            'Skills: JavaScript, Node.js, Express, React, MongoDB, SQL, Python, Flask, Git.\n'
            'Education: Bachelor of Software Engineering.\nEnglish: Upper-intermediate.')},
    {'name': 'Sofia Haddad', 'title': 'Data Analyst', 'email': 'sofia.haddad@sample.hrh', 'experience_years': 1.5,
     'english_level': 3, 'education': "Bachelor's", 'state': 'completed',
     'traits': {'EXT': 2.6, 'AGR': 3.8, 'CSN': 2.4, 'EST': 2.8, 'OPN': 4.2},
     'cv': ('Sofia Haddad - Data Analyst\n'
            'Summary: data analyst moving into software development.\n'
            'Experience: Data Analyst, 2025-2026. Reporting with Excel and Power BI, data cleaning with Python and '
            'pandas, SQL queries for reports, Jupyter notebooks.\n'
            'Skills: Python, pandas, SQL, Excel, Power BI, Jupyter, statistics.\n'
            'Education: Bachelor of Statistics.\nEnglish: Intermediate.')},
    {'name': 'Daniel Wong', 'title': 'Front-end Developer', 'email': 'daniel.wong@sample.hrh', 'experience_years': 1.0,
     'english_level': 3, 'education': 'Diploma', 'state': 'completed',
     'traits': {'EXT': 4.2, 'AGR': 3.2, 'CSN': 2.6, 'EST': 3.0, 'OPN': 3.4},
     'cv': ('Daniel Wong - Front-end Developer\n'
            'Summary: front-end developer with 1 year of experience in React.\n'
            'Experience: Junior Front-end Developer, 2025-2026. Built user interfaces with React, TypeScript, HTML '
            'and CSS; responsive layouts; integrated REST APIs; Figma handoff.\n'
            'Skills: JavaScript, TypeScript, React, HTML, CSS, Figma, Git.\n'
            'Education: Diploma in Information Technology.\nEnglish: Intermediate.')},
    {'name': 'Nurul Aziz', 'title': 'Junior Python Developer', 'email': 'nurul.aziz@sample.hrh', 'experience_years': 1.5,
     'english_level': 4, 'education': "Bachelor's", 'state': 'invited',
     'cv': ('Nurul Aziz - Junior Python Developer\n'
            'Summary: junior developer, 1.5 years with Python and Django.\n'
            'Experience: Junior Developer, 2025-2026. Django web applications, SQL and PostgreSQL, REST API '
            'endpoints, unit tests, Git, Linux servers.\n'
            'Skills: Python, Django, SQL, PostgreSQL, REST API, Git, Linux.\n'
            'Education: Bachelor of Information Technology.\nEnglish: Upper-intermediate.')},
    {'name': 'Kenji Sato', 'title': 'QA Automation Engineer', 'email': 'kenji.sato@sample.hrh', 'experience_years': 2.0,
     'english_level': 3, 'education': "Bachelor's", 'state': 'not_requested',
     'cv': ('Kenji Sato - QA Automation Engineer\n'
            'Summary: QA engineer with 2 years of test automation.\n'
            'Experience: QA Automation Engineer, 2024-2026. Automated tests with Python, Selenium and pytest; '
            'API testing with Postman; test cases and bug reports in Jira; SQL for test data; CI with Jenkins.\n'
            'Skills: Python, Selenium, pytest, Postman, Jira, SQL, Jenkins, test automation.\n'
            'Education: Bachelor of Computer Science.\nEnglish: Intermediate.')},
]

GUIDE = [
    ('Job positions', 'Open the sample position to see how a job description, must-have skills and the technical '
                  'weight are set. Create your own position the same way.'),
    ('Upload resumes', 'Upload PDF, DOCX or text resumes. Skills, experience and education are read automatically '
                       'and you can correct them before the analysis.'),
    ('Evaluate', 'The resume match appears straight away. For the final evaluation, send the 50-statement '
                 'personality questionnaire or answer it on site with the candidate.'),
    ('Interpret results', 'Rankings & results orders applicants per position. Open a candidate to see why: the '
                          'factors behind the ML score, matched and missing skills, and personality gaps to explore '
                          'in the interview.'),
]

_JITTER = [0.0, 0.4, -0.4, 0.3, -0.3, 0.5, -0.2, 0.2, -0.5, 0.1]


def answers(levels):
    """50 questionnaire answers (1-5) that produce the given keyed trait levels."""
    out = {}
    for code in ITEM_CODES:
        trait, n = code[:3], int(code[3:])
        v = int(round(min(5, max(1, levels[trait] + _JITTER[n - 1]))))
        out[code] = 6 - v if code in REVERSED else v
    return out


def has_real_data(con):
    return bool(db.real(db.jobs(con)) or db.real(db.candidates(con, include_archived=True)))


def load(con, engine=None):
    """Creates the sample position and candidates in the signed-in company. Returns the position id.
    engine: the app's ML engine, so skills are read with the same extractor as uploaded resumes."""
    if any(db.is_sample(j) for j in db.jobs(con)):
        return None
    p = POSITION
    job_id = db.add_job(con, p['title'], p['role'], p['jd_text'], p['min_experience'], p['english_level'],
                        p['must_have'], p['tech_weight'], is_sample=True)
    for c in CANDIDATES:
        cid, _ = db.add_candidate(con, c['name'], c['cv'], 'sample_resume.txt', title=c['title'],
                                  experience_years=c['experience_years'], english_level=c['english_level'],
                                  education=c['education'], skills=engine.skills(c['cv']) if engine else None,
                                  applied_job_id=job_id, email=c['email'], is_sample=True)
        if c['state'] == 'completed':
            db.start_assessment(con, cid)
            db.save_responses(con, cid, answers(c['traits']))
        elif c['state'] == 'invited':
            db.invite(con, cid)
    db.set_sample_state(con, 'loaded')
    db.log(con, 'Sample data loaded', f'1 sample position and {len(CANDIDATES)} sample candidates for practice')
    con.commit()
    return job_id


def ensure_first_run(con, engine=None):
    """A brand-new company (no positions or candidates, samples never offered) gets the sample workspace once."""
    if db.sample_state(con) != '':
        return
    if has_real_data(con):
        db.set_sample_state(con, 'not_needed')
    else:
        load(con, engine)
