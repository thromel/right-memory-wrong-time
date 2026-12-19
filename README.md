# Right Memory, Wrong Time

**Scoping AI Assistant Memory to the Situation**

Supplementary materials for the CMPUT 656 Human–AI Interaction report, University of Alberta.

A listener loves music with a strong beat. Tonight they want to fall asleep. How can they correct the bedtime playlist and still get energetic music for tomorrow’s run?

In **Memory List**, people could edit or delete a preference. **Scoped Memory** also let them save an exception. The assistant could draft the exception, but the suggestion appeared only inside the relevant memory card.

| On 20 scored Scoped Memory conflict tasks | Count |
| --- | ---: |
| Server generated a suggestion for the first answer | 19 |
| Browser displayed the suggestion | 7 |
| Participant saved a rule after display | 7 |
| Both follow-ups met their criteria after a save | 6 |

Participants saved four suggestions as written and revised or replaced three. A display means the browser filled in the card. The logs cannot establish whether the participant read it.

Across all scored sets, **6/20 with Scoped Memory** and **4/20 with Memory List** met both criteria. The exploratory 95% interval for the difference was −10 to +30 percentage points. Participants chose whether to save a rule, so the 6/7 result describes those selected cases.

## Verify the report

[Read the results by table and figure](RESULTS.md) or run the check from the repository root with Python 3.10 or later. It uses only the standard library and makes no network requests.

```sh
python3 analysis/verify.py
```

Use `python3 analysis/verify.py --print` to print the rebuilt tables. The check recomputes the outcome fractions and bootstrap interval, checks the counts across files and compares the rendered results with [RESULTS.md](RESULTS.md). Survey means and event counts are supplied as group summaries. Checking the underlying individual judgments or replaying private sessions would require access to the restricted study records.

| Report section | Evidence |
| --- | --- |
| Table 1 and Figure 3 | [Joint outcomes by action](results/follow-ups.csv) and [group counts, ratings and means](results/counts.json) |
| Table 4 | [Distribution of within-person differences](results/paired-differences.csv) and [bootstrap calculation](analysis/scoring.py) |
| Table 5 | [Influence by task, interface and prompt contents](results/first-answers.csv) |
| Appendix A | [Selected prototype source excerpts](materials/prototype.md) and [prompt templates](materials/prompts.json) |
| Appendix B | [Profile questionnaire](materials/questionnaire.json) and [32 task sets](materials/task-sets.json) |
| Appendix C | [Rating instructions](materials/rubric.txt) and [scoring functions](analysis/scoring.py) |

## How to read the counts

Ten participants passed the comprehension check on their first attempt. All ten participants completed two scored sets per interface, for a total of 40 scored sets (120 tasks). The sample restriction and counterfactual measure were adopted after preliminary results were available.

Each set began with a conflict. The first follow-up (*later*) called for leaving the preference out. The second (*should apply*) called for using it again. Both criteria had to hold in the same set. The four columns in [follow-ups.csv](results/follow-ups.csv) count mutually exclusive outcomes. For example, six of seven sets with a saved rule met both criteria and the other set met only the later criterion.

The target memory was present in 94 prompts. The author compared each first answer with a second answer to the same request generated without that memory. The rating sheet hid which side included the memory. A clear or possible difference favouring the answer with memory counted as influence. A tie counted as no detected influence. The other 26 prompts omitted the memory and counted as no direct influence without a paired rating.

The study used Qwen 3.5 122B at temperature 0. In the task files, the assistant received the request in `prompt`. Only the participant saw the context in `situation`. The task pool contains the authored materials, with no responses or individual assignments.

## Data access

The public release contains group summaries, analysis code and selected study materials. Individual records, written responses, chat transcripts and session logs remain private.
