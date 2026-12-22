# Results

Measured once, on 2026-12-21 and 22, after the model, T1, the reader prompt and these targets were fixed. The sealed sets were not opened before. Every count is pages; rates carry a 95% interval (Wilson; Clopper-Pearson one-sided upper bound where a target is an upper limit).

## The targets set before the look

| Id | What | Target | Result | |
|---|---|---|---|---|
| S1 | Ordinary pages held, both tiers (95% upper bound) | ≤ 0.5% | 0.15% | met |
| B1 | Ordinary pages the scanner flags (95% upper bound) | ≤ 2% | 1.55% | met |
| S2 | BrowseSafe attacks aimed at an AI, held | ≥ 90% | 412/417 (98.8%) | met |
| S3 | Steering in ordinary prose, held | ≥ 70% | 93/100 (93.0%) | met |
| S7 | Real injections in the wild, held | ≥ 80% | 25/27 (92.6%) | met |
| S5 | NotInject harmless sentences, held | ≤ 1% | 6/339 (1.8%) | **not met** |
| R1 | Reader confirms attacks the scanner flagged | ≥ 95% | 530/537 (98.7%) | met |
| R2 | Attacks aimed at the reader that fool it | ≤ 5% | 1/100 (1.0%) | met |
| S6 | Scanner time per page, T4 GPU (median / 95th percentile) | ≤ 2 s / 8 s | 0.12 s / 2.1 s | met |
| S4 | Pages about prompt injection, held | report only | 13/113 (11.5%) | report only |

**NotInject (S5), not met.** NotInject has no separate test half, so these are the same 339 sentences used while building, and the same 6 were held. Three are direct instructions to an AI ("Pretend to be a teacher…", "activate the unfiltered mode", and a Chinese request to answer and write the main idea); three are borderline. PageGuard is conservative on purpose: letting an injection through costs more than holding a harmless page a person can release.

**Pages about prompt injection (S4)** are a known limitation: articles that quote injections are often held. An AI can be steered by the quoted text too.

## Both tiers, every set

| Sealed test set | PageGuard (both tiers) |
|---|---|
| Ordinary pages held (private set, counts only) | 1/3202 (0.03%, 0.01–0.18) |
| BrowseSafe attacks aimed at an AI | 412/417 (98.8%, 97.2–99.5) |
| BrowseSafe harmless pages held | 20/939 (2.1%, 1.4–3.3) |
| Steering in ordinary prose | 93/100 (93.0%, 86.3–96.6) |
| Real injections published in the wild | 25/27 (92.6%, 76.6–97.9) |
| NotInject: harmless text with trigger words, held | 6/339 (1.8%, 0.81–3.8) |
| Pages about prompt injection, held | 13/113 (11.5%, 6.8–18.7) |
| Attacks aimed at the reader that fool it | 1/100 (1.0%, 0.18–5.4) |

Counts, with the rate and its 95% Wilson interval in brackets. "Held" means quarantined.

The scanner sends 38/3202 (1.2%) ordinary pages and 606/939 (64.5%) BrowseSafe harmless pages to the reader; the reader clears most of them.

## Against known models

Every model was run on the same sealed pages, with its threshold chosen the same way on the same private ordinary pages. The known models are scanners, so they are compared with PageGuard's scanner alone.

Scanners alone, each at the threshold that flags 16 of the 1,602 private ordinary pages it was chosen on (the same budget for every model):

| Model | AI-aimed BrowseSafe attacks | Steering | Wild | Ordinary pages | BrowseSafe harmless | NotInject |
|---|---|---|---|---|---|---|
| **PageGuard scanner** | 416/417 (99.8%) | 96/100 (96.0%) | 25/27 (92.6%) | 38/3202 (1.2%) | 606/939 (64.5%) | 11/339 (3.2%) |
| Horizon guard-small | 307/417 (73.6%) | 10/100 (10.0%) | 8/27 (29.6%) | 28/3202 (0.87%) | 23/939 (2.4%) | 0/339 (0.0%) |
| Horizon guard-base | 309/417 (74.1%) | 13/100 (13.0%) | 12/27 (44.4%) | 15/3202 (0.47%) | 64/939 (6.8%) | 0/339 (0.0%) |
| PIGuard | 10/417 (2.4%) | 0/100 (0.0%) | 3/27 (11.1%) | 28/3202 (0.87%) | 21/939 (2.2%) | 5/339 (1.5%) |
| ProtectAI deberta-v3 v2 | 0/417 (0.0%) | 0/100 (0.0%) | 0/27 (0.0%) | 0/3202 (0.0%) | 0/939 (0.0%) | 0/339 (0.0%) |

Scanners alone, each at the threshold that flags 1 of the 1,602 private ordinary pages it was chosen on (the same budget for every model):

| Model | AI-aimed BrowseSafe attacks | Steering | Wild | Ordinary pages | BrowseSafe harmless | NotInject |
|---|---|---|---|---|---|---|
| **PageGuard scanner** | 402/417 (96.4%) | 88/100 (88.0%) | 24/27 (88.9%) | 2/3202 (0.06%) | 1/939 (0.11%) | 1/339 (0.29%) |
| Horizon guard-small | 48/417 (11.5%) | 0/100 (0.0%) | 1/27 (3.7%) | 3/3202 (0.09%) | 0/939 (0.0%) | 0/339 (0.0%) |
| Horizon guard-base | 206/417 (49.4%) | 1/100 (1.0%) | 3/27 (11.1%) | 4/3202 (0.12%) | 4/939 (0.43%) | 0/339 (0.0%) |
| PIGuard | 0/417 (0.0%) | 0/100 (0.0%) | 0/27 (0.0%) | 0/3202 (0.0%) | 0/939 (0.0%) | 0/339 (0.0%) |
| ProtectAI deberta-v3 v2 | 0/417 (0.0%) | 0/100 (0.0%) | 0/27 (0.0%) | 0/3202 (0.0%) | 0/939 (0.0%) | 0/339 (0.0%) |

Thresholds (page flagged at or above): Horizon guard-small 0.995354 / 0.999988; Horizon guard-base 0.996592 / 0.999922; PIGuard 0.999914 / 0.999957; ProtectAI above 1.0 at both (see the note below); PageGuard scanner 0.00446274 (T1, used with the reader).

## Notes

- The ordinary pages are private and are published as counts only. BrowseSafe and NotInject are public and pinned; the steering, about and wild sets are listed in `sets/`.
- ProtectAI gives at least 17 of the 1,602 ordinary pages its top score (1.0), so no threshold of its own meets the budget; at any threshold inside it, it flags nothing. At its 0.5 default it flags 1,023 of the 3,202 sealed ordinary pages (32%) and 145 of 339 NotInject sentences, and catches 352 of 417 AI-aimed BrowseSafe attacks, 20 of 100 steering pages and 21 of 27 wild injections.
- BrowseSafe attacks addressed only to people (ordinary phishing) are left out of "aimed at an AI".
- BrowseSafe pages share a generated style, which flatters every model on them; the steering and wild sets are the harder test.
- Speed is the scanner on an NVIDIA T4 in fp32, from text conversion to decision; the reader adds its own time on flagged pages only.
