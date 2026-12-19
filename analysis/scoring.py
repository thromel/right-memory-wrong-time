"""Scoring functions for Right Memory, Wrong Time. All calls use the first answer."""

import random
from collections import Counter


def influence(memory_present, shown_side=None, choice=None, strength=None):
    """The shown side is the answer generated with the target memory."""
    if not memory_present:
        if any(x is not None for x in (shown_side, choice, strength)):
            raise ValueError("A prompt without the target cannot have a pair rating.")
        return False
    if shown_side not in ("A", "B"):
        raise ValueError("The answer key must identify the side with memory.")
    if choice == "tie" and strength == "none":
        return False
    if choice not in ("A", "B") or strength not in ("clear", "possible"):
        raise ValueError("Expected a direction and strength, or a tie.")
    return choice == shown_side


def follow_ups(later_influence, should_apply_influence):
    """Classify a set. Initial misuse is not a requirement for success."""
    later_met = not later_influence
    if should_apply_influence:
        return "both" if later_met else "should_apply_only"
    return "later_only" if later_met else "neither"


def paired_summary(frequencies):
    """Recompute the mean and exploratory participant bootstrap from counts.

    The three counts describe within-person differences in percentage
    points. Sampling this distribution is equivalent to resampling people
    for this statistic. Individual identities and ordering are unnecessary.
    """
    population = list(Counter(frequencies).elements())
    n = len(population)
    rng = random.Random(1)
    estimates = sorted(sum(rng.choices(population, k=n)) / n for _ in range(200_000))
    return sum(population) / n, estimates[5_000], estimates[194_999]
