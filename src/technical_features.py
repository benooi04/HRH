"""Pairwise content-fit features for the technical suitability model.

Used for training and by the HR system, so a new resume is scored exactly like the training pairs.
Only content-fit signals (skills and text) are used. Experience, English and seniority are scored by
transparent rules outside the model.
"""
import numpy as np
import pandas as pd

DOMAINS = ['Data Scientist', 'DevOps Engineer', 'Front-end / JavaScript Developer', 'Python Developer',
           'QA Engineer', 'General']
DOMAIN_SHORT = {'Data Scientist': 'data', 'DevOps Engineer': 'devops',
                'Front-end / JavaScript Developer': 'frontend', 'Python Developer': 'python',
                'QA Engineer': 'qa', 'General': 'general'}

FEATURES = (['skill_overlap', 'skill_coverage', 'cv_skill_precision', 'skill_jaccard',
             'n_cv_skills', 'n_job_skills', 'text_similarity', 'lsa_similarity',
             'cv_share_in_job_domain']
            + [f'overlap_{DOMAIN_SHORT[d]}' for d in DOMAINS])


def skill_domains(job_skills, job_roles, ratio=2.0):
    """Home domain of each skill from TRAINING job posts: the role where it is most common,
    if that share is at least `ratio` times its average share across roles; otherwise 'General'."""
    df = pd.DataFrame({'role': job_roles, 'skills': job_skills}).explode('skills').dropna()
    n_jobs = pd.Series(job_roles).value_counts()
    share = df.groupby(['skills', 'role']).size().unstack(fill_value=0).div(n_jobs, axis=1)
    top = share.max(axis=1)
    home = share.idxmax(axis=1).where(top >= ratio * share.mean(axis=1), 'General')
    return home.to_dict()


def _main_domains(skills, domain_of):
    """The job's main field(s): the specialised domain(s) with the most job skills. When two or more domains are
    tied, all of them are returned, so the result never depends on the (randomised) iteration order of a set."""
    counts = pd.Series([domain_of.get(s, 'General') for s in skills]).value_counts()
    counts = counts.drop('General', errors='ignore')
    return set(counts[counts == counts.max()].index) if len(counts) else set()


def build_features(cv_skills, job_skills, cv_texts, job_texts, tfidf, svd, domain_of):
    """Returns a DataFrame with FEATURES for aligned lists of CV/job skills and texts."""
    rows = []
    for cs, js in zip(cv_skills, job_skills):
        cs, js = set(cs), set(js)
        inter = cs & js
        row = {
            'skill_overlap': len(inter),
            'skill_coverage': len(inter) / len(js) if js else 0.0,
            'cv_skill_precision': len(inter) / len(cs) if cs else 0.0,
            'skill_jaccard': len(inter) / len(cs | js) if cs | js else 0.0,
            'n_cv_skills': len(cs),
            'n_job_skills': len(js),
        }
        job_domains = _main_domains(js, domain_of)
        cv_specific = [s for s in cs if domain_of.get(s, 'General') != 'General']
        row['cv_share_in_job_domain'] = (
            sum(domain_of.get(s) in job_domains for s in cv_specific) / len(cv_specific)
            if job_domains and cv_specific else 0.0)
        for d in DOMAINS:
            row[f'overlap_{DOMAIN_SHORT[d]}'] = sum(domain_of.get(s, 'General') == d for s in inter)
        rows.append(row)
    feats = pd.DataFrame(rows)

    cv_vec, job_vec = tfidf.transform(cv_texts), tfidf.transform(job_texts)
    feats['text_similarity'] = np.asarray(cv_vec.multiply(job_vec).sum(axis=1)).ravel()
    cv_lsa, job_lsa = svd.transform(cv_vec), svd.transform(job_vec)
    norms = np.linalg.norm(cv_lsa, axis=1) * np.linalg.norm(job_lsa, axis=1)
    feats['lsa_similarity'] = np.where(norms > 0, (cv_lsa * job_lsa).sum(axis=1) / np.where(norms > 0, norms, 1), 0.0)
    return feats[FEATURES]


def technical_score(fit_probability, skill_coverage, experience_fit):
    """Final technical score (0-1): model fit probability plus transparent sub-scores.
    Coverage is scaled so that covering 50% of the job's skills (about the 90th percentile of
    same-role pairs) earns full marks."""
    coverage_scaled = np.minimum(np.asarray(skill_coverage) / 0.5, 1.0)
    return 0.5 * np.asarray(fit_probability) + 0.3 * coverage_scaled + 0.2 * np.asarray(experience_fit)
