"""Big Five personality scoring with the public-domain IPIP Big-Five Factor Markers (50 items).

Scoring key: https://ipip.ori.org/newBigFive5broadKey.htm (Goldberg, 1992). Item codes follow the
Open-Source Psychometrics dataset. The EST items are worded as neuroticism; the key below scores them as
Emotional Stability, the label shown to HR because it is less stigmatising.
Used for building norms and by the candidate questionnaire in the HR system.
"""
import numpy as np
import pandas as pd

TRAITS = {
    'EXT': 'Extraversion',
    'EST': 'Emotional Stability',
    'AGR': 'Agreeableness',
    'CSN': 'Conscientiousness',
    'OPN': 'Openness to Experience',
}

ITEMS = {
    'EXT1': 'I am the life of the party.',
    'EXT2': "I don't talk a lot.",
    'EXT3': 'I feel comfortable around people.',
    'EXT4': 'I keep in the background.',
    'EXT5': 'I start conversations.',
    'EXT6': 'I have little to say.',
    'EXT7': 'I talk to a lot of different people at parties.',
    'EXT8': "I don't like to draw attention to myself.",
    'EXT9': "I don't mind being the center of attention.",
    'EXT10': 'I am quiet around strangers.',
    'EST1': 'I get stressed out easily.',
    'EST2': 'I am relaxed most of the time.',
    'EST3': 'I worry about things.',
    'EST4': 'I seldom feel blue.',
    'EST5': 'I am easily disturbed.',
    'EST6': 'I get upset easily.',
    'EST7': 'I change my mood a lot.',
    'EST8': 'I have frequent mood swings.',
    'EST9': 'I get irritated easily.',
    'EST10': 'I often feel blue.',
    'AGR1': 'I feel little concern for others.',
    'AGR2': 'I am interested in people.',
    'AGR3': 'I insult people.',
    'AGR4': "I sympathize with others' feelings.",
    'AGR5': "I am not interested in other people's problems.",
    'AGR6': 'I have a soft heart.',
    'AGR7': 'I am not really interested in others.',
    'AGR8': 'I take time out for others.',
    'AGR9': "I feel others' emotions.",
    'AGR10': 'I make people feel at ease.',
    'CSN1': 'I am always prepared.',
    'CSN2': 'I leave my belongings around.',
    'CSN3': 'I pay attention to details.',
    'CSN4': 'I make a mess of things.',
    'CSN5': 'I get chores done right away.',
    'CSN6': 'I often forget to put things back in their proper place.',
    'CSN7': 'I like order.',
    'CSN8': 'I shirk my duties.',
    'CSN9': 'I follow a schedule.',
    'CSN10': 'I am exacting in my work.',
    'OPN1': 'I have a rich vocabulary.',
    'OPN2': 'I have difficulty understanding abstract ideas.',
    'OPN3': 'I have a vivid imagination.',
    'OPN4': 'I am not interested in abstract ideas.',
    'OPN5': 'I have excellent ideas.',
    'OPN6': 'I do not have a good imagination.',
    'OPN7': 'I am quick to understand things.',
    'OPN8': 'I use difficult words.',
    'OPN9': 'I spend time reflecting on things.',
    'OPN10': 'I am full of ideas.',
}

REVERSED = {
    'EXT2', 'EXT4', 'EXT6', 'EXT8', 'EXT10',
    'EST1', 'EST3', 'EST5', 'EST6', 'EST7', 'EST8', 'EST9', 'EST10',
    'AGR1', 'AGR3', 'AGR5', 'AGR7',
    'CSN2', 'CSN4', 'CSN6', 'CSN8',
    'OPN2', 'OPN4', 'OPN6',
}

ITEM_CODES = list(ITEMS)


def keyed(responses):
    """Responses (DataFrame of item codes, values 1-5) with reverse-keyed items flipped."""
    out = responses[ITEM_CODES].astype(float).copy()
    rev = [c for c in ITEM_CODES if c in REVERSED]
    out[rev] = 6 - out[rev]
    return out


def trait_scores(responses):
    """Mean keyed score per trait (1-5)."""
    k = keyed(responses)
    return pd.DataFrame({t: k[[f'{t}{i}' for i in range(1, 11)]].mean(axis=1) for t in TRAITS})


def cronbach_alpha(items):
    items = np.asarray(items, dtype=float)
    k = items.shape[1]
    return k / (k - 1) * (1 - items.var(axis=0, ddof=1).sum() / items.sum(axis=1).var(ddof=1))


RAW_SCORE_GRID = np.round(np.arange(1.0, 5.0001, 0.1), 1)


def build_norms(scores):
    """Percentile rank of every possible raw trait score (1.0-5.0 in 0.1 steps), using the
    mid-rank definition: % of the norm group below the score + half the % exactly at it."""
    table = {}
    for t in TRAITS:
        s = np.round(scores[t].to_numpy(), 1)
        n = len(s)
        table[t] = [((s < v).sum() + 0.5 * (s == v).sum()) / n * 100 for v in RAW_SCORE_GRID]
    return pd.DataFrame(table, index=RAW_SCORE_GRID).rename_axis('raw_score')


def to_percentile(trait, raw, norms):
    """Percentile rank (0-100) of a raw trait score against the norm table."""
    return float(np.interp(raw, norms.index.to_numpy(), norms[trait].to_numpy()))


def response_quality(responses):
    """Flags for careless responding: identical answers to all 50 items, and an inconsistency count.

    Inconsistency: for each trait, the keyed mean of positively and negatively worded items should agree;
    a gap of 2 or more scale points on a trait suggests careless or contradictory answering."""
    raw = responses[ITEM_CODES].astype(float)
    k = keyed(responses)
    flags = pd.DataFrame(index=responses.index)
    flags['straight_lining'] = raw.std(axis=1) == 0
    gaps = {}
    for t in TRAITS:
        codes = [f'{t}{i}' for i in range(1, 11)]
        pos = [c for c in codes if c not in REVERSED]
        neg = [c for c in codes if c in REVERSED]
        gaps[t] = (k[pos].mean(axis=1) - k[neg].mean(axis=1)).abs()
    flags['inconsistent_traits'] = (pd.DataFrame(gaps) >= 2).sum(axis=1)
    return flags
