"""The llama-swap config the tests read in place of run.py's default (REPO_DIR/walter/llama-swap/config.yaml.tmpl).

sec-evals has no walter/ tree: the template is the deck's. Tests read $SPARK_LLAMA_SWAP_TEMPLATE when it is set
(the deck's integration run points it at <deck>/walter/llama-swap/config.yaml.tmpl), else the vendored C4 fixture
fixtures/llama-swap.contract.yaml (a copy of the deck's contracts/serving-identity/llama-swap.contract.yaml).
conftest.py points run.LLAMA_SWAP_TEMPLATE at it for every test, so run.py's own --llama-swap-config default
(and its "from the repo template" labelling) is what the tests exercise. run.py itself is never edited.

Tests that check the real template's content against harness pins (the C1 D8 flash cmd in
plans/c1-interventions.json) need the deck's template: they are marked ``needs_deck_template`` and skip without
$SPARK_LLAMA_SWAP_TEMPLATE. The deck retired flash on 2026-12-21 (plans/retired-serving.json): against a template
without that entry those tests assert that the D8 interventions fail closed, and they keep the equality check for
a template that still has it.
"""
import os
import re
from pathlib import Path

import pytest

ENV = "SPARK_LLAMA_SWAP_TEMPLATE"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "llama-swap.contract.yaml"
DECK_TEMPLATE = bool(os.environ.get(ENV))


def path() -> Path:
    env = os.environ.get(ENV)
    return Path(env) if env else FIXTURE


# A model whose server cmd sets --presence-penalty 1.5 and serves from a .gguf with a parseable quant: coder-fast
# in the deck's template, example-moe (alias "fast") in the C4 fixture. "coder" (the model the C4 vectors name) is in both.
MOE_ALIAS, MOE_ID = ("coder-fast", "qwen3.6-35b-a3b") if DECK_TEMPLATE else ("fast", "example-moe")


def grader_alias(contestant: str = "coder") -> str:
    """A grader alias for tests that only need "some alias the config serves from a .gguf file": the first alias
    in the config that is not ``contestant`` and not another name of the contestant's entry. Read from the config,
    so it follows the deck's lineup (no alias name is fixed here)."""
    import run as RUN
    text = path().read_text(encoding="utf-8")
    mine = (RUN.llama_swap_entry(contestant, path()) or {}).get("model_id")
    for al in re.findall(r"^    aliases:\s*\[(.*?)\]", text, re.M):
        for alias in re.findall(r'"([^"]+)"', al):
            entry = RUN.llama_swap_entry(alias, path())
            if entry and entry["model_id"] != mine and entry["server_flags"].get("-m", "").endswith(".gguf"):
                return alias
    raise AssertionError(f"{path().name}: no alias besides {contestant!r} is served from a .gguf file")


needs_deck_template = pytest.mark.skipif(
    not DECK_TEMPLATE, reason=f"needs the deck's walter llama-swap template: set {ENV} (deck integration run)")
