# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = ["transformer-lens==2.15.4", "transformers==4.51.3", "huggingface-hub>=0.30,<1", "torch>=2.6,<2.9"]
# ///
"""Prepare a small replay of real transformer interventions on repeated-token prompts.

Source model and terminology: Olsson et al., https://transformer-circuits.pub/2022/in-context-learning-and-induction-heads/
Library forward pass and hook contract: https://github.com/TransformerLensOrg/TransformerLens/tree/v2.15.4 .
Head selection uses attention on disjoint random-token calibration sequences.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

# Place the checkpoint and tokenizer on the explicitly designated bulk drive.
if os.name == "nt":
    os.environ.setdefault("HF_HOME", "D:/AI/knowledge-atlas-20261101/lessons/huggingface")
os.environ.setdefault("WANDB_MODE", "disabled")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
import torch
from transformers import AutoTokenizer
from transformer_lens import HookedTransformer

MODEL = "NeelNanda/Attn_Only_2L512W_C4_Code"
REV = "4fb5f8490562081b69a0139e0469f36e88fdb160"
TOKENIZER = "NeelNanda/gpt-neox-tokenizer-digits"
TOKEN_REV = "0f6671571a20be9756b9991d978047c03b75e749"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public/data/lessons/induction.json"


def calibrate(model, bos, device):
    """Rank final-block heads by mean attention on the induction diagonal."""
    rng = torch.Generator().manual_seed(1847)
    length = 24
    # Each example repeats a distinct set of IDs. BOS is separately prepended.
    patterns = torch.stack([torch.randperm(19000, generator=rng)[:length] + 20000 for _ in range(16)])
    tokens = torch.cat([torch.full((len(patterns), 1), bos), patterns, patterns], dim=1).to(device)
    _, cache = model.run_with_cache(tokens, names_filter=lambda name: name == "blocks.1.attn.hook_pattern")
    weights = cache["pattern", 1]
    # Query at L+1+i matches token 1+i. A continuation head reads its follower 2+i.
    scores = torch.stack([weights[:, :, length + 1 + i, 2 + i] for i in range(length - 1)]).mean((0, 1))
    return int(scores.argmax()), int(scores.argmin()), scores.tolist()


def condition(model, tokens, target, head):
    """Ablate the final query's z vector, keeping the rest of the forward pass intact."""
    def silence(z, hook):
        edited = z.clone()
        edited[:, -1, head, :] = 0
        return edited
    hooks = [] if head is None else [("blocks.1.attn.hook_z", silence)]
    logits = model.run_with_hooks(tokens, fwd_hooks=hooks)[0, -1]
    probs = torch.softmax(logits.float(), -1)
    best = int(probs.argmax())
    return {"targetProbability": float(probs[target]), "winningToken": best, "winningProbability": float(probs[best])}


@torch.inference_mode()
def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(1847)
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    tokenizer = AutoTokenizer.from_pretrained(TOKENIZER, revision=TOKEN_REV)
    model = HookedTransformer.from_pretrained_no_processing(MODEL, revision=REV, device=device, tokenizer=tokenizer)
    model.eval()
    selected, control, scores = calibrate(model, tokenizer.bos_token_id, device)
    cases = []
    # Test inputs are explicit human-readable tokens, disjoint from calibration IDs.
    for labels, query_index in [([" red", " green", " blue", " gold", " pink", " black"], 1),
                                ([" cat", " dog", " fox", " bird", " fish", " bear"], 2),
                                ([" one", " two", " five", " nine", " four", " six"], 1)]:
        encoded = [tokenizer.encode(word, add_special_tokens=False) for word in labels]
        if any(len(ids) != 1 for ids in encoded):
            raise ValueError(f"Expected single-token symbols: {encoded}")
        ids = [term[0] for term in encoded]
        if any(20000 <= token < 39000 for token in ids):
            # The calibration distribution above has this range. Exclude test IDs
            # from it explicitly if a future tokenizer revision changes the keys.
            raise ValueError("A test symbol overlaps the calibration vocabulary.")
        prompt = [tokenizer.bos_token_id, *ids, *ids[:query_index+1]]
        tensor = torch.tensor([prompt], device=device)
        target = ids[query_index+1]
        responses = {}
        for key, head in [("intact", None), ("induction", selected), ("control", control)]:
            responses[key] = condition(model, tensor, target, head)
            responses[key]["winningText"] = tokenizer.decode([responses[key]["winningToken"]])
        case = {"sequence": [s.strip() for s in labels], "query": query_index,
                "target": labels[query_index+1].strip(), "promptTokenIds": prompt, "responses": responses}
        logging.info("Full prompt and outputs %s", json.dumps(case, ensure_ascii=False))
        cases.append(case)
    data = {"model":MODEL, "revision":REV, "tokenizer":TOKENIZER, "tokenizerRevision":TOKEN_REV,
            "selectionHead":selected, "controlHead":control, "calibrationScores":scores, "layer":1, "cases":cases,
            "selectionSeed":1847, "calibrationExamples":16, "calibrationPatternLength":24,
            "device":device, "torchVersion":torch.__version__}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"))+"\n", encoding="utf-8")


if __name__ == "__main__":
    (ROOT / "logs").mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(ROOT / "logs" / f"induction-{stamp}.log", encoding="utf-8")])
    main()
