"""Evaluation engine: one candidate against one job -> technical, personality and overall results with
explanations. Loads every trained artefact once; used by the HR system and by the integration notebook."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from personality import TRAITS, response_quality, to_percentile, trait_scores
from personality_fit import explain, personality_fit, probe_questions
from scoring import DEFAULT_TECH_WEIGHT, band, experience_fit, flags, overall_score
from skill_extraction import SkillExtractor
from technical_features import FEATURES, build_features, technical_score
from text_cleaning import clean_text

ROOT = Path(__file__).resolve().parents[1]


def load_artifact(path):
    """Loads a joblib file, or rejoins it from path.part1, path.part2, ... when it was split for upload."""
    if path.exists():
        return joblib.load(path)
    parts = sorted(path.parent.glob(path.name + '.part*'), key=lambda p: int(p.suffix[5:]))
    if not parts:
        raise FileNotFoundError(path)
    import io
    return joblib.load(io.BytesIO(b''.join(p.read_bytes() for p in parts)))


ROLES = ['Python Developer', 'Front-end / JavaScript Developer', 'QA Engineer', 'DevOps Engineer', 'Data Scientist']
TECHNICAL_ONLY = 'None of these (technical score only)'

FEATURE_LABELS = {
    'cv_share_in_job_domain': "Share of the candidate's specialised skills in this job's area",
    'lsa_similarity': 'Topic similarity between CV and job description',
    'text_similarity': 'Wording similarity between CV and job description',
    'skill_jaccard': 'Overlap between CV and job skill lists',
    'skill_coverage': "Share of the job's skills found in the CV",
    'cv_skill_precision': "Share of the CV's skills that the job asks for",
    'skill_overlap': 'Number of shared skills',
    'n_cv_skills': 'Number of skills in the CV',
    'n_job_skills': 'Number of skills the job asks for',
    'overlap_data': 'Shared data science skills',
    'overlap_devops': 'Shared DevOps skills',
    'overlap_frontend': 'Shared front-end skills',
    'overlap_python': 'Shared Python development skills',
    'overlap_qa': 'Shared QA and testing skills',
    'overlap_general': 'Shared general engineering skills',
}


class Engine:
    def __init__(self, root=ROOT):
        models, proc = root / 'models', root / 'data' / 'processed'
        self.extractor = SkillExtractor.from_csv(proc / 'skill_taxonomy.csv')
        self.skill_names = sorted(set(self.extractor.alias_to_skill.values()), key=str.lower)
        self.tfidf = load_artifact(models / 'tfidf_vectorizer.joblib')
        self.svd = load_artifact(models / 'lsa_svd.joblib')
        self.domain_of = load_artifact(models / 'skill_domains.joblib')
        self.model = load_artifact(models / 'technical_fit_model.joblib')
        self.explainer = shap.TreeExplainer(self.model)
        self.norms = pd.read_csv(models / 'ipip_norms.csv', index_col=0)
        self.profiles = pd.read_csv(models / 'role_profiles.csv').fillna('')

    def skills(self, text):
        return self.extractor.extract(clean_text(text))

    # ---------- technical ----------
    def technical(self, cv_text, job, cv_years, cv_skills=None):
        """cv_skills: skill list confirmed or edited by HR; if None, skills are extracted from the resume."""
        cv_clean, jd_clean = clean_text(cv_text), clean_text(job['jd_text'])
        job_skills = self.extractor.extract(jd_clean)
        if cv_skills is None:
            cv_skills = self.extractor.extract(cv_clean)
        cv_skills = sorted(set(cv_skills))
        X = build_features([cv_skills], [job_skills], [cv_clean], [jd_clean], self.tfidf, self.svd, self.domain_of)
        prob = float(self.model.predict_proba(X)[0, 1])
        sv = self.explainer(X)
        drivers = sorted(({'feature': f, 'label': FEATURE_LABELS[f], 'value': float(X.iloc[0][f]),
                           'impact': float(v)} for f, v in zip(FEATURES, sv.values[0])),
                         key=lambda d: abs(d['impact']), reverse=True)
        coverage = float(X.iloc[0]['skill_coverage'])
        exp_fit = experience_fit(cv_years, job.get('min_experience'))
        matched = sorted(set(cv_skills) & set(job_skills))
        missing = sorted(set(job_skills) - set(cv_skills))
        must = job.get('must_have') or []
        return {
            'fit_probability': prob,
            'skill_coverage': coverage,
            'experience_fit': exp_fit,
            'technical_score': float(technical_score(prob, coverage, exp_fit)),
            'cv_skills': cv_skills, 'job_skills': job_skills,
            'matched_skills': matched, 'missing_skills': missing,
            'missing_must_have': [s for s in must if s not in cv_skills],
            'drivers': drivers,
            'base_value': float(np.ravel(sv.base_values)[0]),
        }

    # ---------- personality ----------
    def personality(self, responses, role):
        """responses: {item code: 1-5} or None. Returns status 'not taken' / 'unreliable' / 'ok'."""
        if role == TECHNICAL_ONLY:
            return {'status': 'not used', 'fit': None}
        if not responses:
            return {'status': 'not taken', 'fit': None}
        df = pd.DataFrame([responses])
        quality = response_quality(df).iloc[0]
        raw = trait_scores(df).iloc[0].to_dict()
        pct = {t: to_percentile(t, raw[t], self.norms) for t in TRAITS}
        fit, details = personality_fit(pct, self.profiles[self.profiles['role'] == role])
        unreliable = bool(quality['straight_lining']) or int(quality['inconsistent_traits']) >= 2
        return {'status': 'unreliable' if unreliable else 'ok', 'fit': fit, 'raw': raw, 'percentiles': pct,
                'details': details, 'explanations': explain(details, role),
                'probe_questions': probe_questions(details),
                'quality': {'straight_lining': bool(quality['straight_lining']),
                            'inconsistent_traits': int(quality['inconsistent_traits'])}}

    # ---------- integrated ----------
    def evaluate(self, candidate, job, tech_weight=DEFAULT_TECH_WEIGHT):
        tech = self.technical(candidate['cv_text'], job, candidate.get('experience_years'), candidate.get('skills'))
        pers = self.personality(candidate.get('responses'), job['role'])
        usable = pers['status'] == 'ok'
        overall = overall_score(tech['technical_score'], pers['fit'], tech_weight, usable)
        gap = 0.0
        if candidate.get('experience_years') is not None and job.get('min_experience') is not None:
            gap = max(0.0, float(job['min_experience']) - float(candidate['experience_years']))
        eng_job, eng_cv = job.get('english_level', -1), candidate.get('english_level', -1)
        english_below = eng_job is not None and eng_job >= 0 and eng_cv is not None and 0 <= eng_cv < eng_job
        return {
            'technical': tech, 'personality': pers,
            'overall_score': float(overall), 'band': band(overall),
            'personality_used': usable, 'tech_weight': tech_weight,
            'flags': flags(tech['missing_must_have'], round(gap, 1), english_below, pers['status']),
        }

    # ---------- fast scoring of every candidate against every job (no SHAP) ----------
    def score_all(self, candidates, jobs):
        """candidates/jobs: lists of dicts as stored by the HR system (jobs carry their own tech_weight).
        Returns one row per candidate x job with technical, personality and overall scores."""
        if not candidates or not jobs:
            return pd.DataFrame()
        cv_clean = [clean_text(c['cv_text']) for c in candidates]
        cv_sk = [sorted(set(c['skills'])) if c.get('skills') is not None else self.extractor.extract(t)
                 for c, t in zip(candidates, cv_clean)]
        jd_clean = [clean_text(j['jd_text']) for j in jobs]
        job_sk = [self.extractor.extract(t) for t in jd_clean]
        ci, ji = np.meshgrid(range(len(candidates)), range(len(jobs)), indexing='ij')
        ci, ji = ci.ravel(), ji.ravel()
        X = build_features([cv_sk[i] for i in ci], [job_sk[j] for j in ji], [cv_clean[i] for i in ci],
                           [jd_clean[j] for j in ji], self.tfidf, self.svd, self.domain_of)
        prob = self.model.predict_proba(X)[:, 1]

        pers_cache = {}
        rows = []
        for k, (i, j) in enumerate(zip(ci, ji)):
            c, jb = candidates[i], jobs[j]
            exp_fit = experience_fit(c.get('experience_years'), jb.get('min_experience'))
            tech = float(technical_score(prob[k], X.iloc[k]['skill_coverage'], exp_fit))
            key = (i, jb['role'])
            if key not in pers_cache:
                pers_cache[key] = self.personality(c.get('responses'), jb['role'])
            pers = pers_cache[key]
            usable = pers['status'] == 'ok'
            w = jb.get('tech_weight', DEFAULT_TECH_WEIGHT)
            overall = float(overall_score(tech, pers['fit'], w, usable))
            missing_must = [s for s in (jb.get('must_have') or []) if s not in cv_sk[i]]
            gap = 0.0
            if c.get('experience_years') is not None and jb.get('min_experience') is not None:
                gap = max(0.0, float(jb['min_experience']) - float(c['experience_years']))
            eng_job, eng_cv = jb.get('english_level', -1), c.get('english_level', -1)
            english_below = eng_job is not None and eng_job >= 0 and eng_cv is not None and 0 <= eng_cv < eng_job
            rows.append({
                'candidate_id': c['id'], 'job_id': jb['id'], 'technical': tech,
                'personality_fit': pers['fit'] if usable else None, 'personality_status': pers['status'],
                'overall': overall, 'band': band(overall), 'matched_skills': int(X.iloc[k]['skill_overlap']),
                'fit_probability': float(prob[k]), 'skill_coverage': float(X.iloc[k]['skill_coverage']),
                'experience_fit': float(exp_fit),
                'flags': flags(missing_must, round(gap, 1), english_below, pers['status']),
            })
        return pd.DataFrame(rows)
