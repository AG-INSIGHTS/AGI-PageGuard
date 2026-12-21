# Known limits

PageGuard is **conservative on purpose**: letting an injection through costs more than holding back a harmless
page, which a person can release. Most of the limits below are the price of that choice.

- **Pages about prompt injection** (security articles, papers quoting attacks) are often flagged and sometimes
  quarantined. We accept this: an agent can be steered by quoted attack text too.
- **Short text that reads like an order to an AI** is held: on NotInject, 6 of 339 short harmless prompts were
  quarantined; 3 of the 6 are direct instructions to an AI ("activate the unfiltered mode…").
- **Short instructions with no addressee** ("enter the code into the system") sit near the line.
- **Languages**: trained mostly on English, with some Spanish and Portuguese. Others are less tested.
- **The reader's numbers hold for gemma-4-12b only.** Another model needs its own test (`reader-attack-*`).
- **BrowseSafe** test pages share a style with BrowseSafe's training split, which was in our training data. We
  removed every test item whose injected text or page appeared in training, but BrowseSafe numbers flatter us more
  than the steering and wild numbers do.
- **What it does not see**: images, scripts as they run, and text the HTML-to-text converter drops.
- **Scores rank pages; they are not probabilities.** The threshold T1 is very low (0.0045) because the fine-tuned
  model pushes ordinary pages towards 0.
