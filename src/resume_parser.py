"""Reads an uploaded resume (PDF, DOCX or plain text) and estimates years of experience.

Experience is a suggestion that HR can correct in the system before scoring.
"""
import io
import re
from datetime import date

import docx
import pdfplumber

MONTHS = {m: i for i, m in enumerate(
    ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], start=1)}

_YEARS_STATED = re.compile(r'(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b', re.I)
_DATE = r'(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?((?:19|20)\d{2})'
_RANGE = re.compile(_DATE + r'\s*(?:-|–|—|to)\s*(?:' + _DATE + r'|(present|current|now))', re.I)


def read_resume(filename, data):
    """Text from uploaded bytes, chosen by file extension."""
    name = filename.lower()
    if name.endswith('.pdf'):
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return '\n'.join(page.extract_text() or '' for page in pdf.pages)
    if name.endswith('.docx'):
        document = docx.Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(' '.join(cell.text for cell in row.cells))
        return '\n'.join(parts)
    return data.decode('utf-8', errors='replace')


def _month_index(month, year):
    return int(year) * 12 + (MONTHS[month[:3].lower()] if month else 1) - 1


def estimate_experience(text, today=None):
    """Years of experience: total of employment date ranges (overlaps merged); if no ranges are found,
    the largest 'N years' statement (capped at 40). Returns None when nothing is found."""
    today = today or date.today()
    spans = []
    for m in _RANGE.finditer(text):
        start = _month_index(m.group(1), m.group(2))
        if m.group(5):
            end = today.year * 12 + today.month - 1
        else:
            end = _month_index(m.group(3), m.group(4))
        if start <= end <= today.year * 12 + today.month:
            spans.append((start, end))
    if spans:
        spans.sort()
        merged = [list(spans[0])]
        for s, e in spans[1:]:
            if s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        return round(sum(e - s for s, e in merged) / 12, 1)
    stated = [float(x) for x in _YEARS_STATED.findall(text) if float(x) <= 40]
    return max(stated) if stated else None


_SENIORITY = [(4, r'\b(lead|head|principal|architect)\b'), (3, r'\b(senior|sr)\b'),
              (2, r'\b(middle|mid)\b'), (1, r'\b(junior|jr)\b'), (0, r'\b(intern|trainee)\b')]


def seniority(title):
    """Same rule as the data pre-processing stage: 0 intern ... 4 lead+, -1 unknown."""
    t = str(title).lower()
    return next((level for level, pat in _SENIORITY if re.search(pat, t)), -1)


# ---------------- profile details shown to HR (editable before saving) ----------------
_NOT_NAME = {'resume', 'cv', 'curriculum', 'vitae', 'profile', 'summary', 'contact', 'page', 'personal',
             'developer', 'engineer', 'scientist', 'analyst', 'tester', 'manager', 'designer', 'intern',
             'experience', 'education', 'skills', 'objective', 'about', 'me', 'information', 'details',
             'final', 'updated', 'new', 'version', 'copy', 'my'}
_ROLE_WORDS = re.compile(r'\b(developer|engineer|scientist|analyst|tester|qa|devops|programmer|architect|'
                         r'administrator|consultant|specialist|lead|intern)\b', re.I)
_SEGMENT_SPLIT = re.compile(r'\s[-–—|•]\s|,|\|')
_ENGLISH = [(5, r'\b(native|fluent|proficient|advanced|c1|c2)\b'), (4, r'\b(upper[\s-]?intermediate|b2)\b'),
            (2, r'\b(pre[\s-]?intermediate|a2)\b'), (3, r'\b(intermediate|b1)\b'), (1, r'\b(basic|beginner|elementary|a1)\b')]
_EDUCATION = [('PhD', r'\b(ph\.?\s?d|doctor of philosophy|doctorate)\b'),
              ("Master's", r'\b(master\'?s?|msc|m\.sc|mba|m\.eng)\b'),
              ("Bachelor's", r'\b(bachelor\'?s?|bsc|b\.sc|b\.eng|bs|ba|degree in)\b'),
              ('Diploma', r'\bdiploma\b')]


def _looks_like_name(segment):
    words = segment.split()
    if not 2 <= len(words) <= 4 or len(segment) > 40:
        return False
    for w in words:
        core = w.strip('.').replace('-', '').replace("'", '')
        if not core.isalpha() or not (w[0].isupper()) or core.lower() in _NOT_NAME:
            return False
    return True


def guess_name(text, filename=None):
    """Candidate name: first short line of 2-4 capitalised words near the top of the resume;
    otherwise from the file name (e.g. 'Alex_Tan_CV.pdf'). Empty string if nothing reliable is found.
    The name is only displayed; it is never used in scoring."""
    for line in [l.strip() for l in str(text).splitlines() if l.strip()][:8]:
        segment = _SEGMENT_SPLIT.split(line)[0].strip()
        if _looks_like_name(segment):
            return segment.title() if segment.isupper() else segment
    if filename:
        stem = re.sub(r'\.[a-z0-9]+$', '', filename, flags=re.I)
        tokens = [t for t in re.split(r'[\s_\-.]+', stem) if t.isalpha() and t.lower() not in _NOT_NAME]
        if 2 <= len(tokens) <= 4:
            return ' '.join(t.capitalize() for t in tokens)
    return ''


def guess_title(text):
    """Most recent / headline job title: the first line segment near the top that contains a role word."""
    for line in [l.strip() for l in str(text).splitlines() if l.strip()][:12]:
        for segment in _SEGMENT_SPLIT.split(line):
            segment = segment.split('(')[0].strip(' :)')
            if _ROLE_WORDS.search(segment) and len(segment) <= 60:
                return segment
    return ''


def guess_english(text):
    """English level code (0-5) from statements such as 'English: B2' or 'fluent English'; -1 if not stated."""
    for m in re.finditer(r'english[^\n]{0,40}|[^\n]{0,40}english', str(text), re.I):
        for level, pat in _ENGLISH:
            if re.search(pat, m.group(0), re.I):
                return level
    return -1


def guess_education(text):
    """Highest education level mentioned (display only; not used in scoring)."""
    for name, pat in _EDUCATION:
        if re.search(pat, str(text), re.I):
            return name
    return ''


def guess_email(text):
    """Contact e-mail for sending the assessment invitation (display only; removed from text before scoring)."""
    m = re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', str(text))
    return m.group(0).rstrip('.') if m else ''


def extract_profile(text, filename=None, today=None):
    """Editable details suggested to HR after upload."""
    return {
        'name': guess_name(text, filename),
        'title': guess_title(text),
        'experience_years': estimate_experience(text, today),
        'english_level': guess_english(text),
        'education': guess_education(text),
        'email': guess_email(text),
    }
