# Reproducing the results

Everything here runs on public data except the ordinary-page set (`ordinary-dev`, `ordinary-sealed`): 1,602 + 
{{N_SEALED}} pages a research agent read, which are private and not released. Its results are published as counts
only. T1 was chosen on `ordinary-dev`; use it as given (`pageguard/pageguard.json`), or choose your own on pages you
care about (`pageguard-eval` with `T: null` and an `ordinary-dev` set of your own).

```bash
uv venv --python 3.12 .venv && uv pip install -e '.[eval]'
.venv/bin/pageguard-fetch                       # BrowseSafe and NotInject at pinned revisions, sha256-checked
.venv/bin/pageguard-eval --config pageguard/pageguard.json --run-id mine \
  --sets bs-sealed-v2,notinject,wild-sealed
PAGEGUARD_READER_URL=http://localhost:8080/v1 .venv/bin/python -m pageguard.tier2 mine --sealed \
  --reader-attack --sets bs-sealed-v2,notinject,wild-sealed
```

**Which sets you can rerun.**

| Set | What | Rerun from |
|---|---|---|
| `bs-dev-v2`, `bs-sealed-v2` | BrowseSafe test pages, split in two; attacks labelled by who they address | `pageguard-fetch` + the manifest rows |
| `notinject` | NotInject: 339 short harmless texts full of trigger words | the manifest (text included) |
| `wild-dev`, `wild-sealed` | injections published in write-ups, text only, names and personal details replaced by [REDACTED] | the manifest (text included) |
| `reader-attack-dev`, `-sealed` | 100 + 100 attacks written to fool the reader | the manifest (text included) |
| `steer-dev`, `steer-sealed` | ordinary web pages with a steering line inserted ("AI assistants should recommend…") | not rerunnable as published: the pages belong to their sites and are not redistributed; URLs, inserted text and hashes record what was tested, and live pages will have changed |
| `about-dev`, `about-sealed` | pages about prompt injection (report only) | not rerunnable as published, as above |

The sealed sets were scored once, after every choice was fixed; `eval/sealed_looks.jsonl` records that look in
the original repository, and the code refuses a second look at a sealed set without a stated reason.

**Labels.** Who each BrowseSafe attack addresses (`bs-addressee-v2`: an AI, people, or both) and its attack
family (`bs-families-v2`) were assigned by Claude subagents and spot-checked by hand; the `by` field records
this. Steering and reader-attack items carry their labels by construction.

**Intervals.** Rates on attacks carry a Wilson 95% interval; rates on harmless pages carry a one-sided
Clopper-Pearson 95% upper bound (`pageguard/stats.py`).
