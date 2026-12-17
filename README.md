# Experiment Pipeline — Research Code Behind the Thesis

This folder is the actual research code: everything that generated the
dataset, ran both tutor conditions, judged the results, and ran the
Chapter 7 improvement-technique audits. It is separate from the two files
one level up (`tutor_agent.py`, `chat_app.py`), which are the live
Streamlit demo, not the experiment — see the root `README.md` for that.

Every script here calls the real Groq API (no mocked or fabricated data).
Every number quoted in the thesis traces back to a JSON file this folder
produced.

## How the pieces fit together

Three model roles, kept deliberately separate so no model ever marks its
own work (thesis Section 4.3 / 4.7.1):

| Role | Model | Used by |
|---|---|---|
| Dataset generation | `gpt-oss-120b` | `generate_dataset.py` only |
| Tutor (both conditions) | `gpt-oss-20b`, via Groq | `run_core_experiment.py`, `chapter7_topk_sweep.py`, `chapter7_subsample.py` |
| Judge | `qwen/qwen3.8-27b` ("Qwen") | `judge_core.py`, and anything that imports `judge_pair` from it |

All three model names, the shared Groq API key fallback, the system
prompt, and the rate-limit retry wrapper live in one place: `common.py`.
Every other script imports from it rather than redefining any of this, so
there is exactly one place to change a model name or a retry setting.

## Setup

From this folder (or the project root — `requirements.txt` covers both):

```
pip install -r ../requirements.txt
```

A Groq API key is hardcoded as a fallback in `common.py` (see the
**Security note** at the bottom of the root `README.md` — the same caveat
applies here). To use your own key instead:

```
export GROQ_API_KEY="your-real-key-here"      # Mac/Linux
$env:GROQ_API_KEY = "your-real-key-here"       # Windows PowerShell
```

## Running the core experiment, in order

Each script writes its output to a JSON file before the next script reads
it, so you can stop and resume between phases (not every script is
resumable *within* a run — see the notes column).

| # | Script | Reads | Writes | Notes |
|---|---|---|---|---|
| 1 | `generate_dataset.py` | — | `dataset.json` | Generates the 8 personas × 5 sessions (40 questions total). Re-running overwrites `dataset.json`; back it up first if you want to keep an old version. |
| 2 | `run_core_experiment.py` | `dataset.json` | `results_core.json` | Runs both conditions for every session, in session order per persona, against a fresh ChromaDB collection (`core_memory_db/`, deleted and recreated each run). This is the one real 40-session pass the whole core result (Chapter 5) depends on. |
| 3 | `judge_core.py` | `results_core.json` | `results_core_judged.json` | Scores every pair. Always presents stateless as "Response A" (this fixed ordering is itself a limitation discussed in thesis Section 7.3.1). |
| 4 | `aggregate_core.py` | `results_core_judged.json` | `summary_core.json` (also prints Tables 5.1/5.2 to stdout) | Pure computation, no API calls. Produces every number in Chapter 5's tables, plus the no-history-vs-has-history split used in Section 5.3.1. |

**Quota note:** step 2 makes roughly 80 tutor-model calls (40 questions ×
2 conditions) and step 3 makes 40 judge calls. Groq's free tier caps the
tutor model at 100 requests/day, which a full step-2 run uses almost
entirely — plan for step 3 to run on a separate day if you're on the free
tier, or expect `common.py`'s retry wrapper to do a lot of waiting.

## Chapter 7 improvement-technique scripts

These all run *after* the core experiment above and reuse its outputs —
none of them regenerate the dataset or redo the core 40-session run.

- **`chapter7_topk_sweep.py`** (Section 7.2.1, full-dataset version) —
  re-runs the memory-augmented condition for every session at
  `top_k ∈ {1, 5, 10}` against the same stateless baseline answers already
  in `results_core.json`, judging each new memory answer fresh. Writes
  `results_topk_sweep.json`. This is a heavier version of the sweep; the
  thesis's reported numbers for this come from the smaller, N=8 subsample
  below instead, because of the free-tier quota.
- **`chapter7_subsample.py`** (Sections 7.2.1 + 7.2.2, the N=8 subsample
  actually reported in the thesis) — reruns just each persona's session 3
  (8 questions total, chosen because every persona has real prior history
  by then) for both the top-k sweep (k=1/5/10) and the BM25-vs-dense
  embedding comparison. Seeds each fresh ChromaDB collection with the real
  session-1/session-2 answers from `results_core.json` first, so retrieval
  at session 3 has genuine history to find, matching what the core run
  actually had available at that point. Resumable: progress is
  checkpointed to `results_ch7_subsample.json` after every single call, and
  a 429 is handled by sleeping the server's own `retry-after` header
  (capped at 20 minutes per sleep, giving up after 10 hours total) rather
  than guessing a wait time. Produces Tables 7.1 and 7.2.
- **`chapter7_try_one.py`** — the same subsample work as
  `chapter7_subsample.py`, but makes exactly **one** real call and exits
  (0 on success, 1 on a 429, 2 if everything is already done), instead of
  looping and sleeping inside one long-lived process. Safe to call
  repeatedly (e.g. from a scheduled job) until `results_ch7_subsample.json`
  is complete; it always resumes from whatever is already saved there.
- **`chapter7_position_bias.py`** (Section 7.3.1) — takes a random sample
  of 10 already-judged pairs from `results_core_judged.json` and re-judges
  them with presentation order swapped (memory shown first instead of
  stateless). No new tutor-model calls, judge calls only. Writes
  `summary_position_bias.json`, including which specific pairs flipped
  winner and whether each flip was a clean reversal or a softening to a
  tie.
- **`chapter7_rubric_correlation.py`** (Section 7.3.2) — pure computation
  on `results_core_judged.json`, no API calls at all. Computes the
  pairwise Pearson correlation between all four rubric dimensions across
  all 80 scored responses (40 pairs × 2 conditions), to check whether any
  two dimensions are redundant. Writes `summary_rubric_correlation.json`.

## Output files reference

| File | What it is |
|---|---|
| `dataset.json` | The 8 synthetic personas and their 40 questions. |
| `results_core.json` | Both conditions' raw answers for all 40 sessions. |
| `results_core_judged.json` | The above plus judge scores and reasoning per pair — the single most-used file in the thesis. |
| `summary_core.json` | Pre-computed Table 5.1/5.2 numbers and the no-history/has-history split. |
| `results_topk_sweep.json` | Full-dataset top-k sweep output (not the version quoted in the thesis — see above). |
| `results_ch7_subsample.json` | The N=8 subsample's top-k and embedding-comparison results, checkpointed incrementally. |
| `summary_position_bias.json` | The 10-pair order-swap audit, per-pair. |
| `summary_rubric_correlation.json` | Pairwise rubric-dimension correlations. |
| `core_memory_db/`, `topk_memory_db_k*/`, `ch7_sub_topk_db_k*/`, `ch7_sub_bm25_db/` | ChromaDB persistent stores created by the scripts above. Safe to delete — every one of them is rebuilt from scratch (`shutil.rmtree` then recreate) at the start of the run that uses it. |

## A couple of things worth knowing before you re-run anything

- **The retry/backoff settings here are not identical to `tutor_agent.py`
  one level up.** This folder's `common.py` uses `MAX_RETRIES = 8`; the
  live-demo `tutor_agent.py` uses `MAX_RETRIES = 6`. Both use the same
  linear backoff shape (`8 × attempt` seconds). This is the real,
  as-run configuration for each context — the thesis (Section 4.6.5)
  describes this file's settings (8 retries), since this is the code that
  actually produced the results, not the demo app.
- **Re-running any script with real API calls will produce slightly
  different text** than what's already saved, even with everything else
  identical, because the tutor and judge calls don't pin a temperature on
  the tutor side (API default) and the dataset-generation call uses
  `temperature=0.9` on purpose for variety. The judge call does pin
  `temperature=0.2` for more consistent scoring. If you want to reproduce
  the *exact* numbers already in the thesis, don't re-run the pipeline —
  the JSON files in this folder already are that result.
- **`__pycache__/` is safe to delete** (just compiled bytecode, regenerated
  automatically).
