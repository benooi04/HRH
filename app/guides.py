"""Plain-language guidance shown inside the HRH workspace: what each page does, what each choice changes,
and how every score is calculated. The wording follows the real rules in src/ (engine, scoring, personality_fit),
so recruiters can understand and explain every recommendation."""
import re

import streamlit as st

import ui

PAGES = {
    'jobs': ('How positions affect the evaluation',
             'Each field of a position changes a specific part of the evaluation:',
             [('IT role template', 'Chooses the personality profile only: which Big Five traits the role needs and '
                                   'the minimum percentile for each. The machine learning model never sees the role '
                                   'name; it reads the job description. Choose "None of these" for other jobs: '
                                   'candidates are then ranked on the technical score only, without a questionnaire.'),
              ('Job description', 'The most important field. HRH finds the job\'s skills in it (344 recognised IT skills, '
                                  'including alternative names such as "k8s" for Kubernetes) and compares its wording and '
                                  'topics with every resume. Write the real requirements and technologies.'),
              ('Minimum experience', 'Used for the experience part of the technical score: full marks when met, one '
                                     'third less for each missing year. More experience than required is never '
                                     'penalised.'),
              ('English level', 'Only raises a flag when a candidate is below it. It does not change the score.'),
              ('Technical weight', 'How much the resume counts against the personality result in the overall score '
                                   '(75% / 25% by default). Personality can never count for more than 40%.')]),
    'add': ('What HRH reads from a resume',
            'After upload, HRH suggests details for you to check before the analysis:',
            [('Skills', 'Matched against 344 IT skills, including alternative names. These skills drive the score, so '
                        'add or remove any that were read wrongly. A sentence such as "no Docker experience" is still '
                        'read as Docker, so check negative statements.'),
             ('Experience', 'Estimated from date ranges or "X years" in the text. It is used in the experience part of '
                            'the technical score, so correct it if needed.'),
             ('English level', 'Read from words such as "fluent" or "B2". Used only for a flag.'),
             ('Name, e-mail, education', 'For your records only. They are never used in any score.'),
             ('Privacy', 'Web links, e-mail addresses and phone numbers are removed from the text before analysis.'),
             ('Duplicates', 'Candidates with the same e-mail, name or identical resume are detected, and you choose '
                            'whether to add, replace or skip.')]),
    'pool': ('What the candidate cards show',
             'Every card shows the candidate\'s best result across the open positions:',
             [('Best resume match', 'Shown before the personality assessment is completed. It is the technical score '
                                    'only.'),
              ('Best overall', 'Shown once the assessment is completed. It combines the technical score and the '
                               'personality fit using the position\'s weight.'),
              ('Progress line', 'Five steps: resume analysed, assessment decision, assessment, final evaluation and '
                                'decision. The line under it says what happens next and who does it.'),
              ('Filters', 'Needs action (HR has the next step), Waiting for candidate (questionnaire sent or started), '
                          'Decided (shortlisted, hired, rejected or withdrawn) and Talent pool (no open application).'),
              ('Statuses', 'In review → Shortlisted → Hired, or Rejected / Withdrawn. Archiving is reversible; '
                           'permanent deletion is only possible from the Archive.')]),
    'ranking': ('How the ranking and bands work',
                'Applicants are ranked by score for the selected position:',
                [('One list, best first', 'Every open application, ranked by its score: the overall score once the '
                                          'final evaluation exists, otherwise the resume (technical) match.'),
                 ('Decided', 'Hired, rejected, withdrawn and closed applications are kept on their own tab.'),
                 ('Bands', 'Strong match ≥ 85%, Good match ≥ 70%, Review ≥ 50%, Low match below 50%. Bands are a '
                           'guide for attention, not a decision.'),
                 ('Weighting', 'Set on the position (Job positions → edit). Changing it re-ranks the candidates. At '
                               '75% (default) the top candidate changes for about one position in five compared with '
                               'technical score alone.')]),
    'profile': ('How this candidate was evaluated',
                'Four tabs: three evaluation parts and the recruitment status:',
                [('① Resume & technical', 'A machine learning model (XGBoost, trained on 48,000 real CV–job pairs) '
                                          'estimates whether the resume belongs to the job\'s field. This is combined '
                                          'with skill coverage and experience into the technical score.'),
                 ('② Personality & role', 'The 50 answers are compared with about 600,000 people (percentiles) and '
                                          'with the role\'s targets. Gaps become interview questions, never '
                                          'rejections.'),
                 ('③ Overall recommendation', 'Technical score × weight + personality fit × (1 − weight), shown only '
                                              'after the assessment is completed.'),
                 ('④ Recruitment status', 'HRH recommends and explains. Shortlisting, hiring or rejecting is always '
                                          'your choice, and every decision stores the scores at that moment. The '
                                          'original resume text is in tab ①.')]),
    'insights': ('How to read these charts',
                 'Charts for planning. They describe; they never change a score or a decision:',
                 [('Our recruitment', 'Your positions, candidates, scores and decisions: which positions attract the '
                                      'strongest candidates, where your talent pool fits best, which required skills are '
                                      'rare among your candidates, and the hiring funnel.'),
                  ('Market availability', 'For each position, the share of market candidates of the same role (sample of 10,000 real IT CVs) whose skills '
                                          "cover at least half of the position's skills. Low values predict a harder "
                                          'search.'),
                  ('Sample records', 'Use the switch to include or leave out the practice records, which are '
                                     'excluded from the dashboard figures.'),
                  ('Salary', 'Not shown: the job posts in the data carry no salary information.')]),
    'archive': ('About archived records',
                'Archiving keeps the record and its history:',
                [('Restore', 'Brings the record back. Closed applications stay closed until you reopen them.'),
                 ('Delete permanently', 'Removes personal data, answers and applications. It cannot be undone.'),
                 ('Retention review', 'Records archived longer than the retention period in Settings are listed for '
                                      'review.')]),
    'settings': ('What these settings change',
                 'Settings apply to your company only:',
                 [('Link validity', 'Days a candidate has to complete the questionnaire before the link expires.'),
                  ('Default technical weight', 'Used for new positions; each position can still be adjusted.'),
                  ('Retention review', 'After how many months archived records are listed for review.'),
                  ('Data and Excel', 'Load or remove the practice data, and import positions and candidates from '
                                     'a template.')]),
}

TECHNICAL = ('**How this score is calculated.** Technical score = 50% × ML field fit + 30% × skills match '
             '(covering half of the job\'s skills gives full marks) + 20% × experience. The ML model looks at 15 '
             'measures of the resume and job (shared skills, skills from the job\'s field, wording and topic '
             'similarity). It recognises alternative names for the same skill and related skills from the same '
             'field (for example Flask for a Django job), but only exact skills count as "matched".')
SHAP = ('**Reading this chart.** Each bar shows how much one measure pushed the ML field-fit score up (green) or '
        'down (red) for this candidate. The bars add up exactly to the model\'s result.')
PERSONALITY = ('**How this score is calculated.** Each trait is shown as a percentile against about 600,000 people '
               '(50 = average). The role sets a minimum only for the traits it needs most; being above a target is '
               'never penalised. Fit = 1 − the average shortfall below the targets. Careless or contradictory '
               'answers are detected and excluded.')
OVERALL = ('**How this score is calculated.** Overall = technical score × weight + personality fit × (1 − weight). '
           'If the personality result is missing or unreliable, the overall score equals the technical score, so '
           'the candidate is not penalised.')

HELP = {
    'role': 'Chooses the personality profile (trait targets) only. "None of these" ranks on the technical score only.',
    'jd': 'Skills and wording are compared with every resume. Include the real technologies and duties.',
    'min_exp': 'Experience part of the technical score: full marks when met, one third less per missing year.',
    'english': 'Raises a flag when a candidate is below this level. It does not change the score.',
    'must': 'Raises a flag when missing. Never used to reject a candidate.',
    'weight': 'Share of the technical score in the overall score. 0.75 = 75% resume, 25% personality.',
    'skills': 'These skills drive the technical score. Add or remove any that were read wrongly.',
    'exp': 'Used in the experience part of the technical score.',
}


def page(key):
    """The collapsible 'how this page works' panel for one page."""
    if key not in PAGES:
        return
    label, intro, points = PAGES[key]
    with st.expander(label, icon=':material/lightbulb:'):
        rows = ''.join(f"<div class='g-row'><b>{ui.esc(t)}</b><span>{ui.esc(d)}</span></div>" for t, d in points)
        st.html(f"<div class='guide'><p>{ui.esc(intro)}</p>{rows}</div>")


def note(text):
    """A short explanation line above a score section."""
    html = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', ui.esc(text))
    st.html(f"<div class='g-note'>{html}</div>")
