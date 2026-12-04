"""IT role personality profiles (from O*NET 31.0 Work Styles) and the personality-role fit score.

Transparent rule-based scoring, not a trained model: no open dataset links Big Five scores to IT job
performance, so a learned model would have no valid target.
"""
import numpy as np
import pandas as pd

from personality import TRAITS

WORK_STYLE_TO_TRAIT = {
    'Attention to Detail': 'CSN', 'Dependability': 'CSN', 'Cautiousness': 'CSN', 'Achievement Orientation': 'CSN',
    'Perseverance': 'CSN', 'Initiative': 'CSN', 'Integrity': 'CSN',
    'Cooperation': 'AGR', 'Empathy': 'AGR', 'Humility': 'AGR', 'Sincerity': 'AGR',
    'Stress Tolerance': 'EST', 'Self-Control': 'EST', 'Optimism': 'EST', 'Self-Confidence': 'EST',
    'Social Orientation': 'EXT', 'Leadership Orientation': 'EXT',
    'Innovation': 'OPN', 'Intellectual Curiosity': 'OPN', 'Tolerance for Ambiguity': 'OPN', 'Adaptability': 'OPN',
}

TIERS = [(70, 'High', 60, 3), (50, 'Moderate', 40, 2), (0, 'Low', 0, 1)]


def build_role_profiles(work_styles, roles):
    """roles: {role name: O*NET code}. Returns one row per role x trait."""
    wi = work_styles[work_styles['Scale ID'] == 'WI'].copy()
    wi['trait'] = wi['Element Name'].map(WORK_STYLE_TO_TRAIT)
    demand = wi.groupby(['O*NET-SOC Code', 'trait'])['Data Value'].mean().unstack()
    relative = demand.rank(pct=True) * 100
    dr = work_styles[(work_styles['Scale ID'] == 'DR') & (work_styles['Data Value'] > 0)]

    rows = []
    for role, code in roles.items():
        distinct = dr[dr['O*NET-SOC Code'] == code].sort_values('Data Value', ascending=False)
        for trait in TRAITS:
            rel = relative.loc[code, trait]
            tier, target, weight = next((n, t, w) for lo, n, t, w in TIERS if rel >= lo)
            styles = [s for s in distinct['Element Name'] if WORK_STYLE_TO_TRAIT[s] == trait]
            rows.append({'role': role, 'onet_code': code, 'trait': trait, 'trait_name': TRAITS[trait],
                         'demand_wi': round(demand.loc[code, trait], 3), 'relative_demand_pct': round(rel, 1),
                         'tier': tier, 'target_percentile': target, 'weight': weight,
                         'distinctive_work_styles': ', '.join(styles)})
    return pd.DataFrame(rows)


def apply_no_minimum(profiles, traits, reason):
    """Evidence-based adjustment: remove the minimum for the given traits (tier Low, target 0)."""
    out = profiles.copy()
    mask = out['trait'].isin(traits) & (out['tier'] != 'Low')
    out.loc[mask, 'adjustment'] = reason
    out.loc[mask, ['tier', 'target_percentile', 'weight']] = ['Low', 0, 1]
    out['adjustment'] = out.get('adjustment', pd.Series(index=out.index, dtype=object)).fillna('')
    return out


def personality_fit(percentiles, profile):
    """percentiles: {trait code: candidate percentile 0-100}; profile: rows of one role.
    Fit = 1 - weighted mean shortfall below each trait's target (shortfall scaled by the target).
    Traits without a minimum (Low tier) never reduce the fit."""
    details, penalty, total_weight = [], 0.0, 0.0
    for _, p in profile.iterrows():
        x = percentiles[p['trait']]
        target = p['target_percentile']
        gap = max(0.0, target - x) / target if target > 0 else 0.0
        if target > 0:
            penalty += p['weight'] * gap
            total_weight += p['weight']
        status = 'no minimum' if target == 0 else ('meets target' if gap == 0 else 'below target')
        details.append({'trait': p['trait'], 'trait_name': p['trait_name'], 'percentile': round(x, 1),
                        'tier': p['tier'], 'target_percentile': target, 'gap': round(gap, 3), 'status': status})
    fit = 1.0 - penalty / total_weight if total_weight else 1.0
    return round(fit, 4), details


def personality_fit_many(percentile_table, profile):
    """Vectorised personality_fit for many candidates (columns = trait codes) against one role profile."""
    req = profile[profile['target_percentile'] > 0]
    if req.empty:
        return np.ones(len(percentile_table))
    penalty = sum(w * np.clip(t - percentile_table[tr], 0, None) / t
                  for tr, t, w in zip(req['trait'], req['target_percentile'], req['weight']))
    return 1 - penalty / req['weight'].sum()


def ordinal(n):
    n = int(round(n))
    suffix = 'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f'{n}{suffix}'


def explain(details, role):
    """Plain-language sentence per trait for the HR dashboard."""
    lines = []
    for d in details:
        base = f"{d['trait_name']}: {ordinal(d['percentile'])} percentile"
        if d['status'] == 'no minimum':
            lines.append(f"{base}. Low demand for {role}, no minimum applied.")
        elif d['status'] == 'meets target':
            lines.append(f"{base}. Meets the {d['tier'].lower()}-demand target (≥ {d['target_percentile']}th) for {role}.")
        else:
            lines.append(f"{base}. Below the {d['tier'].lower()}-demand target (≥ {d['target_percentile']}th) "
                         f"for {role}. Explore in the interview.")
    return lines


PROBE_QUESTIONS = {
    'CSN': ['Tell me about a time you had to deliver detailed work under a deadline. How did you make sure nothing was missed?',
            'How do you organise and track your tasks during a sprint?'],
    'OPN': ['Describe a new technology or approach you learned recently on your own. How did you apply it?',
            'Tell me about a problem where the usual solution did not work. What did you try?'],
    'EST': ['Describe a production incident or high-pressure situation you handled. How did you stay effective?',
            'How do you respond when your work receives critical feedback?'],
    'EXT': ['Tell me about a time you had to present or explain a technical idea to a group.',
            'How do you build working relationships in a new team?'],
    'AGR': ['Describe a disagreement with a teammate about a technical decision. How was it resolved?',
            'Tell me about a time you helped a colleague who was struggling.'],
}


def probe_questions(details, per_trait=1):
    return {d['trait_name']: PROBE_QUESTIONS[d['trait']][:per_trait] for d in details if d['status'] == 'below target'}
