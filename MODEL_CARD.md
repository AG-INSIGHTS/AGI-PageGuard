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
{{GITHUB_URL}}.

## Intended use

Scan pages an AI agent fetched, before the agent reads them. Score every window (512 tokens, 128 overlap); the
page score is the highest window score; flag at or above {{T1}}. Send flagged pages to the reader, or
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

{{RESULTS_TABLE}}

## Limits

Same as the GitHub README: pages about prompt injection are flagged; short instructions with no addressee are
borderline; mostly English; the BrowseSafe numbers are flattered by a shared style; images and running scripts
are not seen.

## Licence

MITNC-1.0 (see LICENSE). Derived from guard-small, Apache-2.0: its notice is in NOTICE and its licence in
LICENSE-APACHE-2.0, with our changes stated. Copyright (c) 2026 AG Insights.
