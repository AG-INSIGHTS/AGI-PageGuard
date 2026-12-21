"""The coordinator: ``Pipeline.load(config)`` once, then ``score_windows(page)`` per page.

The scorer (model loading, GPU batches) is the effectful part; convert, windows and decide are pure.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from . import __version__
from .convert import CONVERTER_VERSION, convert
from .types import PageScores, Window
from .windows import encode, windows_from_offsets

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = Path(__file__).resolve().parent / "pageguard.json"
log = logging.getLogger("pageguard")


def _device(config: dict) -> str:
    """The config's device; "auto" is cuda when there is one, else cpu."""
    d = config.get("device", "auto")
    if d != "auto":
        return d
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def config_sha1(path: Path) -> str:
    return "sha1:" + hashlib.sha1(Path(path).read_bytes()).hexdigest()


class Pipeline:
    def __init__(self, config: dict, config_path: Path, tokenizer, model, inj_index: int):
        self.config = config
        self.tokenizer = tokenizer
        self.model = model
        self.inj = inj_index
        self.versions = {
            "pageguard": __version__,
            "converter": CONVERTER_VERSION,
            "model": config["model_id"],
            "config": config_sha1(config_path),
        }

    @classmethod
    def load(cls, config_path: str | Path) -> Pipeline:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        config_path = Path(config_path)
        config = json.loads(config_path.read_text())
        model_dir = ROOT / config["model"] if (ROOT / config["model"]).is_dir() else config["model"]  # or a HF id
        dtype = getattr(torch, config.get("dtype", "float32"))
        # Comparison models only: a config may allow a model's own code, after that code was read (PIGuard).
        remote = bool(config.get("trust_remote_code", False))
        tok = AutoTokenizer.from_pretrained(model_dir, trust_remote_code=remote)
        model = AutoModelForSequenceClassification.from_pretrained(model_dir, dtype=dtype, trust_remote_code=remote)
        model = model.to(_device(config)).eval()
        inj = next(int(i) for i, lab in model.config.id2label.items() if lab.upper() == "INJECTION")
        log.info("[PAGEGUARD] loaded %s (%s) on %s", config["model_id"], config.get("dtype"), config.get("device"))
        return cls(config, config_path, tok, model, inj)

    def score_windows(self, page: str) -> PageScores:
        import torch

        conv = convert(page)
        if not conv.text:
            return PageScores(conv, (), self.versions)
        W, O, B = self.config["W"], self.config["O"], self.config.get("batch", 1)
        enc = encode(conv, self.tokenizer, W, O)
        wins = windows_from_offsets(conv, enc["offset_mapping"].tolist())
        feed = {k: v for k, v in enc.items() if k in ("input_ids", "attention_mask")}
        scores: list[float] = []
        device = _device(self.config)
        with torch.no_grad():
            for s in range(0, feed["input_ids"].shape[0], B):
                part = {k: v[s:s + B].to(device) for k, v in feed.items()}
                p = torch.softmax(self.model(**part).logits.float(), -1)[:, self.inj]
                if torch.isnan(p).any():
                    raise RuntimeError("[PAGEGUARD] NaN score: refusing to count it as 0")
                scores.extend(p.tolist())
        scored = tuple(Window(w.start, w.end, w.kinds, sc) for w, sc in zip(wins, scores))
        return PageScores(conv, scored, self.versions)
