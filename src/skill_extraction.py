"""Skill extraction shared by the data pipeline and the HR system.

Text and skill aliases go through the same normalisation, then skills are found
by longest-match n-gram lookup (faster and more predictable than one large regex).
"""
import re
from pathlib import Path

import pandas as pd

_SEPARATORS = re.compile(r"[/,;:()\[\]{}|\"'!?*•·–—<>=~`]")
_SPACES = re.compile(r"\s+")


def normalize_tokens(text):
    """Lowercase, split on separators, keep tech symbols such as . # + inside tokens."""
    t = _SEPARATORS.sub(" ", str(text).lower())
    t = t.replace("-", " ").replace("_", " ")
    tokens = []
    for tok in _SPACES.split(t):
        tok = tok.rstrip(".")
        if tok and tok != ".":
            tokens.append(tok)
    return tokens


def normalize_alias(alias):
    return " ".join(normalize_tokens(alias))


class SkillExtractor:
    """Maps free text to a sorted list of canonical skill names."""

    def __init__(self, taxonomy):
        """taxonomy: DataFrame with columns `skill` and `aliases` (aliases separated by '|')."""
        self.alias_to_skill = {}
        for skill, aliases in zip(taxonomy["skill"], taxonomy["aliases"]):
            for alias in str(aliases).split("|"):
                key = normalize_alias(alias)
                if key:
                    self.alias_to_skill[key] = skill
        self.max_n = max(len(a.split()) for a in self.alias_to_skill)

    @classmethod
    def from_csv(cls, path):
        return cls(pd.read_csv(Path(path)))

    def extract(self, text):
        tokens = normalize_tokens(text)
        found = set()
        i = 0
        while i < len(tokens):
            for n in range(min(self.max_n, len(tokens) - i), 0, -1):
                skill = self.alias_to_skill.get(" ".join(tokens[i:i + n]))
                if skill:
                    found.add(skill)
                    i += n
                    break
            else:
                i += 1
        return sorted(found)
