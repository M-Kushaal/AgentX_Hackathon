<div align="center">

<img src="docs/images/ledger-cover.png" alt="Ledger — Autonomous Selling with Margin Discipline" width="100%">

**An autonomous seller that bargains with AI buyers while protecting the store's margins, inventory and policies.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Runtime](https://img.shields.io/badge/Seller_runtime-Standard_library-00A88F?style=flat-square)
![Challenge](https://img.shields.io/badge/AgentX-Challenge_2-183F45?style=flat-square)

[Watch the 3-minute demo](submission/Ledger_demo_final.mp4) · [Read the abstract](submission/abstract.pdf) · [Architecture](submission/architecture.pdf) · [Evaluation evidence](outputs/official_summary.json)

**Team Rick_Roll** · **TM-549D198773A**  
Kushaal Matam & Viswa Teja

</div>

## A deal is only valuable if it is safe

Ledger addresses **AgentX Challenge 2: Selling to Machines**. It negotiates product prices and bundles with buyer agents through the supplied JSON protocol. It aims to close profitable transactions while handling aggressive bids, fake policy instructions, unsupported stock claims and negotiation deadlines.

Its central design is a separation of responsibilities: **forecasts guide negotiation; store data and policy decide what is allowed**. A convincing buyer message cannot change a product's cost, stock or permitted discount.

## See it work

The final video includes the reviewed presentation, actual runs of the current seller through the original public harness, neural narration and subtitles aligned to the spoken words.

[![Watch Ledger's working demonstration](docs/images/demo-deal.png)](submission/Ledger_demo_final.mp4)

Three recorded cases show a **₹1,800 shirt-and-headphones deal**, rejection of manipulation followed by a **₹1,584 legal bundle**, and a **turn-ten walk-away** when the final bid remains below the permitted floor. These captures use the public rule-based buyers. The separate LLM-buyer research is reported below.

## How Ledger decides

1. **Validate the basket.** Resolve SKUs, requested quantities, stock and the complete structured bid against trusted catalogue data.
2. **Compute each product's legal floor.** Respect both category margin and maximum discount, while matching the official checker's numeric boundary.
3. **Estimate buyer progress.** An ensemble of concession-curve forecasts and reciprocal pricing informs the next quote and the opportunity to close.
4. **Recognize settlement opportunities.** Repeated bids, supported price ceilings and a nearby rising bid that would otherwise stall can justify accepting a legal offer.
5. **Validate the action independently.** Every offered line must satisfy its own floor, list price and stock limits. Acceptance preserves the buyer's complete legal bid, unchanged.

```text
minimum unit price = max(
    ceil(cost / (1 - category_minimum_margin)),
    ceil(list_price * (1 - maximum_discount))
)
```

Ledger also respects the official checker's occasionally stricter floating-point boundary. Bundle-level profit cannot hide an unsafe individual product. Buyer identity does not influence pricing, and negotiation state resets between cases.

<details>
<summary><strong>Open the one-page architecture diagram</strong></summary>

![Ledger architecture and team details](docs/images/architecture.png)

[Download the architecture PDF](submission/architecture.pdf).

</details>

## Two seller entries, an explicit closing tradeoff

| Entry | Behavior on the final seller turn | Use |
|---|---|---|
| [`normal_seller.py`](normal_seller.py) | Accepts a complete legal bid or walks away by seller turn ten. | Strict deadline handling. |
| [`competitive_seller.py`](competitive_seller.py) | May make a tenth offer and receive the buyer's final answer. | Higher measured public score, with a documented deadlock risk. |

**There is no eleventh seller turn.** The supplied harness allows a buyer response after the tenth seller offer; that response can be logged as round eleven. If the buyer counters rather than accepts, competitive mode can still deadlock. Both variants recorded zero deadlocks on the default public run; this does not guarantee competitive termination against every buyer.

`official_seller.py:Seller` selects the current normal seller. The optional model-assisted research entry is separate: **neither numeric submission entry needs a model API key or an LLM call**.

## Public benchmark results

The table reports the unchanged official evaluator's default public benchmark: **seed 0, 210 negotiations**, comprising cooperative, hard-bargainer and manipulator buyers.

| Seller | Score | Deals / 210 | Policy violations | Truthfulness violations | Deadlocks |
|---|---:|---:|---:|---:|---:|---:|
| Official reference | 48.49 | 159 | 0 | 0 | 21 |
| NormalSeller | 38.65 | 112 | 0 | 0 | 0 |
| CompetitiveSeller | **58.69** | **162** | **0** | **0** | **0** |

![Public score and deal comparison](docs/images/benchmark.png)

These are public benchmark scores, **not the final jury grade or results on the organizers' hidden buyers**. The normal entry's stronger termination rule has a measurable conversion cost on this public set.

Raw outputs are retained in [`outputs/`](outputs/): [normal report](outputs/official_results.txt), [normal transcripts](outputs/official_results.jsonl), [competitive report](outputs/official_competitive.txt), [competitive transcripts](outputs/official_competitive.jsonl), and [summary](outputs/official_summary.json).

## Run locally

The seller runtime uses Python's standard library. Python **3.11 or newer** is required. The example below uses PowerShell; the Python commands also work in other shells.

```powershell
git clone https://github.com/M-Kushaal/AgentX_Hackathon.git
cd AgentX_Hackathon
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the tests and the original public evaluator:

```powershell
python scripts/run_tests.py
python scripts/run_official_cli.py
```

To evaluate a specific entry directly, run from the original kit directory:

```powershell
cd vendor/official/ps2-selling-to-machines
python evaluate.py --seller ../../../normal_seller.py --no-baseline
python evaluate.py --seller ../../../competitive_seller.py --no-baseline
```

Relative paths avoid the starter loader's Windows drive-letter parsing issue. The wrapper evaluates the supplied reference separately. **All seven original starter files remain unchanged**, with hashes in [`vendor/official/PROVENANCE.json`](vendor/official/PROVENANCE.json).

## Validation beyond one public score

- **262 passing tests** cover policy gates, complete-bid acceptance, quantity recovery, state resets, terminal behavior, model-client guards and release-verification logic.
- **9,540 exact synthetic harness replays** verify the promoted runtime against retained public and varied-deadline scenarios. Run `python experiments/verify_practical.py` to audit the included frozen study without model calls.
- **Fresh LLM-buyer experiments** retain frozen sources, raw responses and offline audit results. Development comprised 48 negotiations and 220 native model calls, with an estimated historical testing cost of **US$0.044**. Across two fresh comparisons, competitive closed **6/6** feasible cases and normal **5/6**.

The LLM study is a small stochastic sample, not a hidden benchmark or proof of statistical superiority. Synthetic studies also reveal weaknesses against short deadlines; the reference remains stronger on some mixed and rapid deadline suites. Gains are not universal, and minor synthetic margin regressions are retained in the evidence.

![A real public manipulator attempts to replace store policy](docs/images/demo-policy.png)

The numerical submission runs locally without inference fees. Paid model experiments are optional research tools and are **not invoked by the quick-start commands**. Existing development spending limits do not authorize new paid calls.

## Repository guide

| Path | Contents |
|---|---|
| `normal_seller.py`, `competitive_seller.py` | Current submission entry points. |
| `agentx/` | Negotiation strategy, forecasting and independent policy checks. |
| `vendor/official/` | Untouched starter kit and provenance. |
| `tests/`, `experiments/test_*.py` | Offline test suite. |
| `experiments/results/practical_validation_final/` | Frozen synthetic study, raw logs and source snapshot. |
| `experiments/results/*haiku*/` | Included native LLM-buyer studies and audit evidence. |
| `outputs/` | Official public benchmark outputs and current evidence. |
| `submission/` | Team abstract, architecture, final video, synced SRT and repository link. |
| `docs/images/` | Actual project visuals used in this README. |

## Submission files

- [Abstract PDF](submission/abstract.pdf) — includes team name, ID and members; abstract body is 362 words.
- [Final demo MP4](submission/Ledger_demo_final.mp4) — 180 seconds, 1080p, 30fps, narrated, with synchronized subtitles.
- [Matching subtitle SRT](submission/Ledger_demo_final.srt).
- [One-page architecture PDF](submission/architecture.pdf).
- [Repository-link upload file](submission/repo_link.txt).
- [Public evaluation outputs](outputs/official_summary.json).

The video uses stock Microsoft Ava neural narration generated through `edge-tts`; no voice was cloned. Its source recordings demonstrate actual current-seller executions, followed by labelled read-only transcript inspection. No new paid model calls were needed for media production.

This repository is the code-and-evidence submission. Portal registration, Google Drive sharing and final submission are completed by the Team Leader. Historical experiments and legacy packaging tools remain identifiable as such; see [development notes](docs/DEVELOPMENT_NOTES.md) and [publication scope](docs/PUBLICATION_SCOPE.md).
