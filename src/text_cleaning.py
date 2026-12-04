"""Text cleaning identical to data pre-processing stage 03, so uploaded resumes match the training data."""
import re

URL = re.compile(r'(?:https?://\S+|www\.\S+)')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')
PHONE = re.compile(r'\+?\d[\d\s()\-]{8,}\d')
MD = re.compile(r'(\*\*|__|^\s*#{1,6}\s|^\s*[-*•]\s+|\\)', flags=re.M)


def clean_text(t):
    t = str(t).replace('\r\n', '\n').replace('\r', '\n')
    t = URL.sub(' ', t)
    t = EMAIL.sub(' ', t)
    t = PHONE.sub(' ', t)
    t = MD.sub(' ', t)
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r'\n\s*\n+', '\n', t)
    return t.strip()
