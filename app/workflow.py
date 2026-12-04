"""Status definitions and valid transitions for positions, applications and personality assessments.

The database layer enforces these rules, so the interface cannot skip stages.
"""

# ---------------- positions ----------------
JOB_STATUS = {
    'draft': ('Draft', '#78909C'),
    'active': ('Active', '#2E7D32'),
    'on_hold': ('On hold', '#EF8F00'),
    'closed': ('Closed', '#546E7A'),
    'archived': ('Archived', '#455A64'),
}
JOB_TRANSITIONS = {
    'draft': {'active'},
    'active': {'on_hold', 'closed'},
    'on_hold': {'active', 'closed'},
    'closed': {'active', 'archived'},
    'archived': {'closed'},
}
JOB_ACTIONS = {
    ('draft', 'active'): 'Publish', ('active', 'on_hold'): 'Put on hold', ('on_hold', 'active'): 'Resume',
    ('active', 'closed'): 'Close', ('on_hold', 'closed'): 'Close', ('closed', 'active'): 'Reopen',
    ('closed', 'archived'): 'Archive', ('archived', 'closed'): 'Restore',
}

# ---------------- applications (candidate x position) ----------------
APP_STATUS = {
    'active': ('In review', '#1565C0'),
    'shortlisted': ('Shortlisted', '#6A1B9A'),
    'hired': ('Hired', '#2E7D32'),
    'rejected': ('Rejected', '#C62828'),
    'withdrawn': ('Withdrawn', '#78909C'),
    'closed': ('Position closed', '#546E7A'),
}
OPEN_APP = {'active', 'shortlisted'}
APP_TRANSITIONS = {
    'active': {'shortlisted', 'rejected', 'withdrawn'},
    'shortlisted': {'hired', 'rejected', 'withdrawn', 'active'},
    'hired': {'shortlisted'},
    'rejected': {'active'},
    'withdrawn': {'active'},
    'closed': {'active'},
}
APP_ACTIONS = {
    ('active', 'shortlisted'): 'Shortlist', ('active', 'rejected'): 'Reject', ('active', 'withdrawn'): 'Mark withdrawn',
    ('shortlisted', 'hired'): 'Hire', ('shortlisted', 'rejected'): 'Reject',
    ('shortlisted', 'withdrawn'): 'Mark withdrawn', ('shortlisted', 'active'): 'Move back to review',
    ('hired', 'shortlisted'): 'Undo hire', ('rejected', 'active'): 'Reopen', ('withdrawn', 'active'): 'Reopen',
    ('closed', 'active'): 'Reopen',
}
NEEDS_FINAL = {'shortlisted', 'hired'}
NEEDS_REASON = {('hired', 'shortlisted'), ('rejected', 'active'), ('withdrawn', 'active'), ('closed', 'active')}
APP_CONSEQUENCE = {
    'shortlisted': 'The candidate moves to the shortlist for this position.',
    'hired': 'The application is completed as Hired. Other open applications of this candidate are listed so you '
             'can withdraw them.',
    'rejected': 'The application is closed as Rejected. Evaluation results are kept and it can be reopened later.',
    'withdrawn': 'The application is closed as Withdrawn (the candidate is no longer available).',
    'active': 'The application returns to review.',
}

# ---------------- personality assessment (per candidate) ----------------
ASSESSMENT_STATUS = {
    'not_requested': ('Not requested', '#78909C'),
    'invited': ('Link sent', '#EF8F00'),
    'in_progress': ('In progress', '#1565C0'),
    'completed': ('Completed', '#2E7D32'),
    'expired': ('Expired', '#C62828'),
    'cancelled': ('Cancelled', '#6D4C41'),
}
ASSESSMENT_TRANSITIONS = {
    'not_requested': {'invited', 'in_progress'},
    'invited': {'invited', 'in_progress', 'completed', 'expired', 'cancelled'},
    'in_progress': {'in_progress', 'completed', 'cancelled'},
    'completed': {'invited'},
    'expired': {'invited', 'in_progress'},
    'cancelled': {'invited', 'in_progress'},
}
CODE_VALID = {'invited', 'in_progress'}


def app_stage(app_status, assessment_status):
    """Human-readable stage of an application, combining its status with the assessment."""
    if app_status != 'active':
        return APP_STATUS[app_status][0]
    return {
        'not_requested': 'Resume analysed · assessment not requested',
        'invited': 'Assessment pending',
        'in_progress': 'Assessment in progress',
        'expired': 'Questionnaire link expired',
        'cancelled': 'Assessment cancelled',
        'completed': 'Evaluation completed · awaiting decision',
    }[assessment_status]


def candidate_status(archived, app_statuses):
    """Overall recruitment status of a candidate, derived from their applications (never stored, never stale)."""
    if archived:
        return 'Archived'
    for status, label in [('hired', 'Hired'), ('shortlisted', 'Shortlisted'), ('active', 'In review')]:
        if status in app_statuses:
            return label
    return 'Talent pool' if not app_statuses else 'No open application'
