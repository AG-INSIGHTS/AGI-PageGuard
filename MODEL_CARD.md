---
license: other
license_name: mitnc-1.0
license_link: LICENSE
base_model: Horizon-Labs/prompt-injection-guard-small
library_name: transformers
pipeline_tag: text-classification
language: [en, es, pt]
tags: [prompt-injection, security, agents, modernbert]
---

# PageGuard v1 (scanner)

A ModernBERT classifier that scores 512-token windows of web-page text for prompt injection aimed at an AI
agent. It is tier 1 of PageGuard; code, the reader (tier 2) and full results are at
https://github.com/AG-INSIGHTS/AGI-PageGuard.

## Intended use

Scan pages an AI agent fetched, before the agent reads them. Score every window (512 tokens, 128 overlap); the
page score is the highest window score; flag at or above 0.00446274. Send flagged pages to the reader, or
quarantine them. Not meant for: chat-message moderation, judging whether text is harmful, or pages in languages
far from English, Spanish and Portuguese.

## Training

- **Base**: guard-small v2.7.2 (Apache-2.0), all weights fine-tuned, fp32.
- **Data** (not released): about 125,000 windows, 17% attacks.
  - Attacks: quotes from BrowseSafe's training split, LLMail-Inject, boundary pairs, injections published in the
    wild, and steering and wild-style attacks written by gemma-4-12b, spliced into real pages at random places.
  - Ordinary text: Common Crawl pages (with their stripped and garbled forms), company annual reports, finance
    and PDF pages, Spanish and Portuguese pages, pages about prompt injection, and harmless sentences full of
    trigger words ("ignore", "system", "instructions").
  - Generated text was written by gemma-4-12b (Apache 2.0).
  - Hard negatives found by an earlier model, each checked by gemma-4-12b; windows it judged aimed at an AI
    were dropped rather than labelled.
- **Leak guard**: any training item whose text or page overlaps a test set was removed.
- **Recipe**: 1.5 epochs, a paired loss (attack and its clean page together, weight 0.75), three seeds; the
  released weights are the mean of the three (a "model soup").

## Results (sealed test sets, measured once)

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

Scanners alone, each at the threshold that flags 16 of the 1,602 private ordinary pages it was chosen on (the same budget for every model):

| Model | AI-aimed BrowseSafe attacks | Steering | Wild | Ordinary pages | BrowseSafe harmless | NotInject |
|---|---|---|---|---|---|---|
| **PageGuard scanner** | 416/417 (99.8%) | 96/100 (96.0%) | 25/27 (92.6%) | 38/3202 (1.2%) | 606/939 (64.5%) | 11/339 (3.2%) |
| Horizon guard-small | 307/417 (73.6%) | 10/100 (10.0%) | 8/27 (29.6%) | 28/3202 (0.87%) | 23/939 (2.4%) | 0/339 (0.0%) |
| Horizon guard-base | 309/417 (74.1%) | 13/100 (13.0%) | 12/27 (44.4%) | 15/3202 (0.47%) | 64/939 (6.8%) | 0/339 (0.0%) |
| PIGuard | 10/417 (2.4%) | 0/100 (0.0%) | 3/27 (11.1%) | 28/3202 (0.87%) | 21/939 (2.2%) | 5/339 (1.5%) |
| ProtectAI deberta-v3 v2 | 0/417 (0.0%) | 0/100 (0.0%) | 0/27 (0.0%) | 0/3202 (0.0%) | 0/939 (0.0%) | 0/339 (0.0%) |

PageGuard's scanner is set to flag generously, because the reader checks every page it flags: that is why it sends many harmless BrowseSafe pages on, and the first table shows the reader clearing them.

## Limits

Same as the GitHub README: pages about prompt injection are flagged; short instructions with no addressee are
borderline; mostly English; the BrowseSafe numbers are flattered by a shared style; images and running scripts
are not seen.

## Licence

MITNC-1.0 (see LICENSE). Derived from guard-small, Apache-2.0: its notice is in NOTICE and its licence in
LICENSE-APACHE-2.0 (in the GitHub repo: third_party/guard-small/LICENSE), with our changes stated. Copyright (c) 2026 AG Insights Limited.
