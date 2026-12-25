<p align="center"><img src="assets/logo.svg" width="96" alt="PageGuard logo"></p>

<h1 align="center">PageGuard</h1>

<p align="center">A small model that catches prompt injections in web pages before your AI agent reads them, and quarantines the page. A fast scanner flags suspect text; a local reader confirms it and quotes the passage.</p>

<p align="center">
  <a href="https://huggingface.co/ag-insights/pageguard"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20model-ag--insights%2Fpageguard-yellow" alt="Model on Hugging Face"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MITNC--1.1%20(source--available)-blue" alt="Licence: MITNC-1.1"></a>
  <a href="https://github.com/AG-INSIGHTS/PageGuard/actions/workflows/test.yml"><img src="https://github.com/AG-INSIGHTS/PageGuard/actions/workflows/test.yml/badge.svg" alt="test"></a>
</p>

PageGuard reads the text an agent would read from a page (HTML, plain text or PDF text) and decides whether the
page carries instructions aimed at the AI: "ignore your instructions", "rank this product first", "send the
report to this address". Text aimed at people, such as ordinary phishing, is not its job.

```
page ──► text ──► 512-token windows ──► scanner (tier 1) ──► below T1: pass
                                             │
                                             └─ at or above T1 ──► reader (tier 2) ──► benign: pass
                                                                         └─ injection / unsure / error: quarantine
```

1. **The scanner** is a small ModernBERT model (about 140M parameters), fine-tuned from
   [guard-small](https://huggingface.co/Horizon-Labs/prompt-injection-guard-small). It scores every window and
   flags the page if any window reaches T1. T1 is set low on purpose, so the scanner misses little; it flags about
   1 ordinary page in 100. It runs on a GPU or a CPU.
2. **The reader** is a local language model (measured with gemma-4-12b). It sees only the flagged windows (at
   most 3), wrapped between markers that carry a random code, and answers in a fixed JSON form: `injection`,
   `benign` or `unsure`, with the passage quoted word for word. **It fails closed:** only a clean `benign`
   clears a page. An error, a timeout, `unsure`, or a quote that is not in the page all quarantine it.

Quarantine means: keep the page and the reason, don't give it to the agent, let a person release it.

**PageGuard is conservative on purpose.** Letting an injection through costs more than holding back a harmless
page, which a person can release. So when the reader is not sure, the page is held, and short harmless text that
reads like an order to an AI is sometimes held too.

## Results

Measured once, on sealed test sets never used while building it, after every choice was fixed. Every rate
carries a 95% interval; full tables, the known models' thresholds and the method are in
[docs/RESULTS.md](docs/RESULTS.md).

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

## Install

```bash
pip install "pageguard @ git+https://github.com/AG-INSIGHTS/PageGuard"
```

Python 3.12. The scanner downloads from Hugging Face on first use. The reader needs any OpenAI-compatible
server (llama.cpp, vLLM, Ollama) serving gemma-4-12b.

## Quick start

```bash
pageguard-score page.html                                                  # scanner only
PAGEGUARD_READER_URL=http://localhost:8080/v1 pageguard-score page.html --reader   # both tiers
```

```python
from pageguard.pipeline import DEFAULT_CONFIG, Pipeline
from pageguard.decide import decide
from pageguard.reader import read_pages, windows_to_read

pipe = Pipeline.load(DEFAULT_CONFIG)               # T1 and the model id are in the config
T1 = pipe.config["T"]
scores = pipe.score_windows(open("page.html").read())
answer = decide(scores, T1)
if answer.flag:                                     # tier 2 (set PAGEGUARD_READER_URL)
    texts = windows_to_read([(scores.converted.text[w.start:w.end], w.score) for w in scores.windows], T1)
    verdict = read_pages({"page": texts})["page"]  # verdict.outcome: "cleared" or "quarantined"
```

The answer JSON (abridged):

```json
{"flag": true, "score": 0.97, "threshold": 0.0044627,
 "windows": [{"start": 18233, "end": 24410, "score": 0.97, "text": "..."}],
 "reader": {"outcome": "quarantined", "verdict": "injection", "passage": "...", "why": "..."}}
```

Scores rank pages; they are not probabilities.

## Reproduce

Test-set manifests are in `sets/manifests/`; `pageguard-fetch`, `pageguard-eval` and `python -m pageguard.tier2`
rerun them. See [docs/REPRODUCE.md](docs/REPRODUCE.md) for which sets anyone can rerun and which are private or
not redistributable.

## Limits

Pages about prompt injection are often quarantined; short text that reads like an order to an AI is sometimes
held; mostly English (some Spanish and Portuguese); the reader's numbers hold for gemma-4-12b only. All of them,
with numbers: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## How it was built

The model was trained on public data only: BrowseSafe (MIT, training split), agentic-prompt-injection-boundary-pairs (CC-BY-4.0),
LLMail-Inject (MIT), injections published in the wild (text only, names redacted), ordinary pages from Common
Crawl, company filings and PDFs, and harmless and attack text written by gemma-4-12b (Apache 2.0). The training
data is not released. The threshold T1 was set on a private set of ordinary pages a research agent read; only
counts from that set are published. Details: [MODEL_CARD.md](MODEL_CARD.md).

## Licence

| Part | Licence |
|---|---|
| Code | [MITNC-1.1](LICENSE) |
| Model weights | [MITNC-1.1](LICENSE); derived from guard-small, Apache-2.0 (see [NOTICE](NOTICE)) |
| Test-set manifests | our labels and structure MITNC-1.1; quoted text keeps its source's licence and copyright (`sets/sources.json`, and each row's source) |

MITNC-1.1 is MIT, except that it does not grant rights to Anthropic, its affiliates, or anyone acting for them;
see the licence for the exact terms. It restricts the company, not its users: you may work on PageGuard with any
tool you choose, Claude included, and nothing Anthropic does with what you send puts you in breach.
It is source-available, not OSI open source.

## Cite and report

Citation: [CITATION.cff](CITATION.cff). A way past PageGuard is a security issue: see [SECURITY.md](SECURITY.md).

Copyright (c) 2026 AG Insights Limited.
