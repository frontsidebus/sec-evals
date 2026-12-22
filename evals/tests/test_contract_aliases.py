"""C3 consumer (sec-evals): the gateway aliases this harness relies on are the deck's contract.

Reads the vendored fixtures/contracts/aliases.json (a copy of the deck's contracts/aliases.json; refresh with
`scripts/vendor-contracts.sh <deck checkout at a tag>`) and run.py's constants. run.py,
comparisons-C1.json and the gate manifests are only READ here, never edited (run.py and comparisons-C1.json are
harness files). No network.

The frozen C1 plan and run.py's SWAPPING_ALIASES still name aliases the deck retired on 2026-12-21. They are not
edited (harness files); plans/retired-serving.json records the retirement and what it blocks, and the tests below
tie the three together: a name the plan or run.py uses is either a current alias or a recorded retirement, a
recorded retirement is really absent from the contract, and the blocked comparisons listed there are exactly the
ones the plan files imply.
"""
import json
from pathlib import Path

import pytest

import run as RUN

FIX = Path(__file__).resolve().parent / "fixtures" / "contracts"
CONTRACT = json.loads((FIX / "aliases.json").read_text())
ALIASES = CONTRACT["aliases"]
PLANS = RUN.EVALS_DIR / "plans"
ACCEPTS = "2."
RETIRED_DOC = json.loads((PLANS / "retired-serving.json").read_text())
RETIRED = RETIRED_DOC["retired"]
RETIRED_ALIASES = {r["alias"] for r in RETIRED}
RETIRED_IDS = {r["model_id"] for r in RETIRED}
C1 = json.loads((PLANS / "comparisons-C1.json").read_text())


def test_contract_version_is_accepted():
    assert CONTRACT["contract"] == "gateway" and CONTRACT["contract_version"].startswith(ACCEPTS)


def test_swapping_aliases_are_the_ones_that_evict_the_coding_pair():
    """Every alias the contract marks as evicting is one run.py warns about; a name run.py still warns about that
    is no longer an alias must be a recorded retirement (run.py is a harness file and keeps the old set)."""
    evicting = {n for n, a in ALIASES.items() if a["evicts_coding_pair"]}
    assert evicting <= RUN.SWAPPING_ALIASES
    live = RUN.SWAPPING_ALIASES & set(ALIASES)
    assert live == evicting                      # a current alias run.py calls swapping really evicts
    assert RUN.SWAPPING_ALIASES - set(ALIASES) <= RETIRED_ALIASES


def test_retired_names_are_not_served():
    """retired-serving.json cannot mask a typo of a live alias: nothing it lists is in the contract, as an alias
    or as a model id used as a name, and the lab prefix is not involved."""
    assert RETIRED and len(RETIRED_ALIASES) == len(RETIRED) == len(RETIRED_IDS)
    for r in RETIRED:
        assert set(r) == {"alias", "model_id"}
        for name in r.values():
            assert name not in ALIASES, name
            assert not name.startswith(CONTRACT["lab_prefix"]), name


def test_frontier_prefix_never_names_a_gateway_alias():
    """run.py sends any model starting with FRONTIER_PREFIX to the frontier CLI; the gateway answers claude-* with
    coder (its safety net). Neither may shadow a real alias."""
    assert CONTRACT["frontier_safety_net"].startswith(RUN.FRONTIER_PREFIX)
    assert not any(n.startswith(RUN.FRONTIER_PREFIX) for n in ALIASES)


def test_output_cap_covers_every_alias():
    assert RUN.HARD_MAX_TOKENS >= max(a["max_output_tokens"] for a in ALIASES.values())


@pytest.mark.parametrize("path", sorted(PLANS.glob("gate-v1-*.json")), ids=lambda p: p.name)
def test_gate_manifests_name_aliases(path):
    m = json.loads(path.read_text())
    if m.get("schema") != "gate-manifest-v1":
        pytest.skip("not a gate manifest")
    assert m["model"] in ALIASES


def test_c1_contestants_are_aliases_or_local_ids():
    """A C1 contestant is a current alias, a local/<model id>, or an alias retired from serving on record."""
    for c in C1["contestants"]:
        assert c in ALIASES or c.startswith("local/") or c in RETIRED_ALIASES, c
        assert not (c in ALIASES and c in RETIRED_ALIASES), c
        assert not c.startswith("local/" + CONTRACT["lab_prefix"]), c


def _retired_run_tokens():
    """How a retired contestant appears in a C1 run dir name: the alias, or local_<model id> (run.py's dir name
    for local/<model id>). Only contestants the plan names count."""
    names = {c for c in C1["contestants"] if c in RETIRED_ALIASES or
             (c.startswith("local/") and c[len("local/"):] in RETIRED_IDS)}
    return {n.replace("/", "_") for n in names}


def _names_retired(run_dir: str) -> bool:
    model = run_dir.split("-", 1)[1]             # c1-<model>[-think-seed<N>], c1sys-<model>, c1pre-<model>
    return any(model == t or model.startswith(t + "-think-") for t in _retired_run_tokens())


def _c1_comparisons():
    for key, kind in (("families", "confirmatory"), ("exploratory_families", "exploratory")):
        for fam in C1[key]:
            for c in fam["comparisons"]:
                sides = [r for k in ("a", "b") for r in ([c[k]] if isinstance(c[k], str) else c[k])]
                yield kind, c, sides


def test_retired_file_lists_exactly_the_c1_comparisons_that_cannot_run():
    """The consequence stated in retired-serving.json is derived here from the two plan files, so it cannot drift:
    which pinned interventions need a retired llama-swap entry, which comparisons have a retired contestant on a
    side, and which of the rest are blocked because the plan requires such an intervention on their runs."""
    table = json.loads((PLANS / "c1-interventions.json").read_text())["interventions"]
    dead = {n for n, iv in table.items() if iv["kind"] == "server_cmd" and iv["llama_swap_alias"] in RETIRED_ALIASES}
    doc = RETIRED_DOC["c1"]
    assert set(doc["interventions_unservable"]) == dead and dead
    naming = {"confirmatory": [], "exploratory": []}
    blocked = {"confirmatory": [], "exploratory": []}
    for kind, c, sides in _c1_comparisons():
        if any(_names_retired(r) for r in sides):
            naming[kind].append(c["id"])
        elif dead & {i for side in c["interventions"].values() for i in side}:
            blocked[kind].append(c["id"])
        else:
            raise AssertionError(f"{c['id']} is still runnable: retired-serving.json says no C1 comparison is")
    assert doc["comparisons_naming_retired"] == naming
    assert doc["comparisons_blocked_by_run_interventions"] == blocked
    # the per-comparison interventions are the plan's run_interventions, so every run name is covered
    assert all(dead & set(v) for v in C1["run_interventions"].values())
