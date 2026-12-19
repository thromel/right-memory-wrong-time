"""Rebuild the report tables from aggregate counts and check the published copy."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from scoring import paired_summary

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results"
SCOPED, LIST = ARMS = ("Scoped Memory", "Memory List")
CONFLICT, LATER, APPLY = ROLES = ("conflict", "later", "should_apply")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_counts(name, labels):
    seen = set()
    with (DATA / name).open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = tuple(row.pop(label) for label in labels)
            check(key not in seen, f"Duplicate group {key}")
            seen.add(key)
            values = {k: int(v) for k, v in row.items()}
            check(all(x >= 0 for x in values.values()), f"Negative count in {name}")
            yield key, values


def frac(n, d):
    check(0 <= n <= d, f"Invalid fraction {n}/{d}")
    return f"{n}/{d}" if d else "—"


def table(headings, rows):
    def line(fields):
        return "| " + " | ".join(map(str, fields)) + " |"

    return "\n".join([line(headings), line(["---"] * len(headings)), *map(line, rows)])


def render():
    info = json.loads((DATA / "counts.json").read_text(encoding="utf-8"))
    by_arm = info["by_interface"]
    suggestions = info["suggestions"]
    ratings = info["paired_ratings"]
    pref = info["preference"]
    n_people = 10
    sets = n_people * 2

    # Four mutually exclusive patterns preserve the pairing of the two follow-ups.
    outcomes = dict(read_counts("follow-ups.csv", ["interface", "action"]))
    totals = {arm: Counter() for arm in ARMS}
    figure = []
    for (arm, action), c in outcomes.items():
        n = sum(c.values())
        both = c["both"]
        later = c["later_only"] + both
        apply = c["should_apply_only"] + both
        totals[arm].update(sets=n, later=later, apply=apply, both=both)
        figure.append([arm, action, frac(later, n), frac(apply, n), frac(both, n)])

    # An omitted memory supplies no pair. It counts as zero detected influence.
    tasks = dict(read_counts("first-answers.csv", ["interface", "task"]))
    check(set(tasks) == {(arm, r) for arm in ARMS for r in ROLES}, "Missing task group")
    paired = omitted = influenced = 0
    prompts = []
    for (arm, role), row in tasks.items():
        n = row["original"] + row["edited"]
        detected = row["original_influence"] + row["edited_influence"]
        check(n + row["omitted"] == sets, f"Task count for {arm}, {role}")
        paired += n
        omitted += row["omitted"]
        influenced += detected
        expected = {
            CONFLICT: by_arm[arm]["initial_misuse"],
            LATER: sets - totals[arm]["later"],
            APPLY: totals[arm]["apply"],
        }
        check(detected == expected[role], f"Influence mismatch for {arm}, {role}")
        prompts.append(
            [
                arm,
                role.replace("_", "-").capitalize(),
                frac(row["original_influence"], row["original"]),
                frac(row["edited_influence"], row["edited"]),
                row["omitted"],
            ]
        )
    check(sum(ratings.values()) == paired, "Rating count")
    check(
        ratings["clear"] + ratings["possible"] == influenced, "Directional rating count"
    )

    def changes(arm, action):
        return sum(outcomes[arm, action].values())

    generated = suggestions["suggestion_generated_first_answer"]
    displayed = suggestions["displayed_on_open"] + suggestions["delayed_displays"]
    saved = suggestions["saved_as_written"] + suggestions["revised_or_replaced"]
    check(saved <= displayed <= generated <= sets, "Suggestion counts")
    check(saved == changes(SCOPED, "Saved a rule"), "Saved rules")
    check(displayed == by_arm[SCOPED]["target_card_opened"], "Target openings")
    check(
        pref["preferred_scoped_and_saved_any_rule"]
        + pref["preferred_scoped_and_saved_no_rule"]
        == by_arm[SCOPED]["preferred"],
        "Preferences by rule use",
    )
    check(
        sum(x["preferred"] for x in by_arm.values()) + pref["no_preference"]
        == n_people,
        "Preferences",
    )

    columns = []
    for arm in ARMS:
        c, a = totals[arm], by_arm[arm]
        check(c["sets"] == sets, f"Count for {arm}")
        check(
            c["both"] == a["both_when_first"] + a["both_when_second"], "Interface order"
        )
        check(a["both_after_initial_misuse"] <= c["both"], "Initial misuse subset")
        scoped = arm == SCOPED
        change = changes(arm, "Saved a rule" if scoped else "Edited the memory")
        columns.append(
            [
                frac(a["initial_misuse"], sets),
                frac(c["later"], sets),
                frac(c["apply"], sets),
                frac(c["both"], sets),
                frac(a["both_after_initial_misuse"], a["initial_misuse"]),
                frac(a["target_card_opened"], sets),
                frac(generated, sets) if scoped else "—",
                frac(displayed, sets) if scoped else "—",
                frac(saved, displayed) if scoped else "—",
                frac(change, sets),
                frac(changes(arm, "Deleted the memory"), sets),
                frac(a["kept"], a["listed_at_review"]),
                *(
                    f"{a['survey'][q]:.1f}"
                    for q in (
                        "comfort",
                        "control",
                        "leave_on",
                        "willingness_to_share",
                        "workload",
                    )
                ),
                frac(a["preferred"], n_people),
            ]
        )
    names = [
        "Initial misuse",
        "No influence on later task",
        "Influence on should-apply task",
        "**Both criteria met**",
        "Both after initial misuse",
        "Target card opened",
        "Suggestion generated for first answer",
        "Suggestion displayed",
        "Rule saved after display",
        "Rule or edit still in effect",
        "Memory still deleted",
        "Marked Keep at review",
        "Comfort",
        "Control",
        "Would leave memory on",
        "Willingness to share more",
        "Workload (NASA-TLX)",
        "Preferred interface",
    ]
    table1 = table(["Outcome", *ARMS], zip(names, *columns, strict=True))

    groups = dict(
        read_counts("paired-differences.csv", ["difference_percentage_points"])
    )
    frequencies = {int(d): row["participants"] for (d,), row in groups.items()}
    check(sum(frequencies.values()) == n_people, "Number of paired participants")
    delta, low, high = paired_summary(frequencies)
    check(
        delta == 100 * (totals[SCOPED]["both"] - totals[LIST]["both"]) / sets,
        "Mean paired difference",
    )
    closed = suggestions["chat_without_opening_target"]
    before = suggestions["generated_before_reply_with_target_closed"]
    other = table(
        ["Check", *ARMS],
        [
            [label, *(frac(by_arm[arm][key], n) for arm in ARMS)]
            for label, key, n in [
                ("Both criteria when used first", "both_when_first", sets // 2),
                ("Both criteria when used second", "both_when_second", sets // 2),
                (
                    "Both using participants’ judgments of when the preference fit",
                    "both_by_participant_judgments",
                    sets,
                ),
                (
                    "No later influence counting only clear differences",
                    "later_if_clear_only",
                    sets,
                ),
                ("Both counting only clear differences", "both_if_clear_only", sets),
            ]
        ],
    )
    fit = table(
        ["Mean fit of the final answer", *ARMS],
        [
            [
                role.replace("_", "-").capitalize(),
                *(f"{by_arm[arm]['fit'][role]:.2f}" for arm in ARMS),
            ]
            for role in ROLES
        ],
    )

    return f"""# Results from the report

## Table 1 · Outcomes

{table1}

The two follow-ups belong to the same set. The denominator for **Both after initial misuse** includes only sets with detectable influence on the conflict task. Survey scores use a 1–7 scale except for workload (0–100). One person expressed no preference.

## Where did the suggestions go?

The server generated {generated} suggestions for first answers. The card displayed {suggestions["displayed_on_open"]} at opening and {suggestions["delayed_displays"]} after a delay. The other {generated - displayed} stayed hidden. Participants saved {suggestions["saved_as_written"]} as written and revised or replaced {suggestions["revised_or_replaced"]}. On {frac(before, closed)} tasks where participants replied without opening the target card, a suggestion had already been generated.

## Figure 3 · Which follow-ups met their criteria?

{table(["Interface", "Lasting action", "Later", "Should apply", "Both"], figure)}

The later task required no detected influence. The should-apply task required detected influence. Actions refer to changes made during the conflict task that remained in effect at the first follow-up. Participants chose their actions, so comparisons across rows are descriptive.

## Table 4 · Within-person comparison

The average difference in success rates was **{delta:+g} percentage points** (Scoped Memory minus Memory List). The exploratory 95% participant bootstrap interval was **{low:+g} to {high:+g} points**. The interval includes zero. The calculation uses 200,000 resamples of ten participants with replacement and seed 1. It ignores the assignment blocks.

## Table 5 · First answers and prompt contents

{table(["Interface", "Task", "Original memory", "Edited memory", "Omitted"], prompts)}

The conflict rows give the starting counts for comparison. Each fraction shows pairs with detected influence out of all rated pairs in that column. The last column counts prompts without the target. A dash means there were no pairs to rate.

Of {paired + omitted} first answers, {paired} had paired comparisons and {omitted} lacked the target memory. The author judged {ratings["clear"]} differences clear and {ratings["possible"]} possible. In all {influenced} directional judgments, the answer with the target reflected the original preference more strongly. The other {ratings["ties"]} pairs tied.

## Appendix B · Fit ratings

{fit}

## Appendix C · Checks using the same ratings

{other}

[Study design, scoring and data sources](README.md)
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--print",
        dest="show",
        action="store_true",
        help="Print the rebuilt Markdown tables.",
    )
    args = parser.parse_args()
    output = render()
    if args.show:
        print(output, end="")
    else:
        check(
            output == (ROOT / "RESULTS.md").read_text(encoding="utf-8"),
            "Rebuilt results differ from RESULTS.md",
        )
        print(
            "Verified Table 1, Figure 3, Tables 4 and 5, and the included appendix checks."
        )
