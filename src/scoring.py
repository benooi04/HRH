"""Integrated evaluation: technical score + personality fit -> overall score, recommendation band, flags.

The output supports HR decisions; it never accepts or rejects a candidate by itself.
"""

DEFAULT_TECH_WEIGHT = 0.75
TECH_WEIGHT_RANGE = (0.6, 0.9)

BANDS = [(0.85, 'Strong match'), (0.70, 'Good match'), (0.50, 'Review'), (0.0, 'Low match')]


def experience_fit(cv_years, min_years):
    """1 if the requirement is met, otherwise 1 - gap/3 (0 at a 3-year gap). Over-qualification is not penalised."""
    if cv_years is None or min_years is None:
        return 0.5
    gap = max(0.0, float(min_years) - float(cv_years))
    return max(0.0, 1 - gap / 3)


def band(score):
    return next(name for threshold, name in BANDS if score >= threshold)


def overall_score(technical, personality_fit, tech_weight=DEFAULT_TECH_WEIGHT, personality_usable=True):
    """Weighted combination. Without a usable personality result, the overall score is the technical score."""
    lo, hi = TECH_WEIGHT_RANGE
    w = min(max(tech_weight, lo), hi)
    if personality_fit is None or not personality_usable:
        return technical
    return w * technical + (1 - w) * personality_fit


def flags(missing_must_have, experience_gap_years, english_below, personality_status):
    """Points for HR to check; flags inform, they do not filter."""
    out = []
    if missing_must_have:
        out.append('Missing must-have skill(s): ' + ', '.join(missing_must_have))
    if experience_gap_years > 0:
        out.append(f'Experience {experience_gap_years:g} year(s) below the stated minimum')
    if english_below:
        out.append('English level below the job requirement')
    if personality_status == 'not taken':
        out.append('Personality assessment not completed (technical score only)')
    elif personality_status == 'unreliable':
        out.append('Personality answers look careless or contradictory; result excluded from the overall score')
    return out
