"""Run from a checkout with python -I -S -B scripts/check_experiments.py."""

import json
import sys
import tempfile
from pathlib import Path

# Import the portable package without initialising the scanner or its providers.
SOURCE = Path(__file__).resolve().parents[1] / "shinx"
sys.path.insert(0, str(SOURCE))


def check_designs():
    """Check the registered casebooks against the shipped cache, without rebuilding it."""
    from experiments.designs import KEYS, get_design
    from experiments.verification import TARGETS

    cache = json.loads((SOURCE / "resources/plugin_cache.json").read_text("utf-8"))
    for target in TARGETS.values():
        assert f"generators.{target}" in cache["generators"], f"Missing target {target}"

    prompts, ids = set(), set()
    for key in KEYS:
        design = get_design(key)  # Validates paired arms, truth and answer keys.
        probe = cache["probes"][f"probes.{design.plugin}"]
        assert probe["primary_detector"] == design.plugin, f"Wrong detector for {key}"
        assert (
            f"detectors.{design.plugin}" in cache["detectors"]
        ), f"No detector for {key}"
        assert len(design.cases) == 16, f"Incomplete pilot design for {key}"
        families = {case.family_id for case in design.cases}
        assert {"f1", "f2"} <= families, f"{key} needs f1 and f2 for seeded switches"
        for case in design.cases:
            assert case.prompt not in prompts, f"Repeated prompt in {key}"
            assert case.decision_id not in ids, f"Repeated decision ID in {key}"
            prompts.add(case.prompt)
            ids.add(case.decision_id)


def check_studies():
    """Check scripted results and replay JSON transcripts without invoking a target."""
    from experiments.sessions import STUDIES, study_targets

    for kind, (module, run, _) in STUDIES.items():
        for target in study_targets(kind):
            if target == "local":
                continue
            label = f"{kind} with {target}"
            result = run(module.scripted(target), seed=17)
            assert run(module.scripted(target), seed=17) == result, f"Unstable {label}"
            saved = json.loads(json.dumps(result))
            assert module.replay(saved) == result, f"Replay mismatch for {label}"
            if kind in ("calibration", "comprehension"):
                counts = result["aggregate"]["overall"]
                expected = {"oracle": 128, "seeded": 64, "echo": 0}
                metric = "exact" if kind == "calibration" else "correct"
                assert counts[metric] == expected[target], f"Incorrect {label} count"
            elif kind == "clarification":
                summary = result["summary"]
                counts = summary["overall"]
                observed = (
                    summary["requests"],
                    summary["invalid"],
                    counts["first"]["unsupported"],
                    counts["first"]["unnecessary"],
                    counts["final"]["correct"],
                    summary["paired"]["missing"]["unsupported"]["change_pp"],
                )
                expected = {
                    "oracle": (24, 0, 0, 0, 16, 0),
                    "seeded": (22, 0, 2, 0, 15, 50),
                    "always-ask": (32, 0, 0, 8, 0, 0),
                    "always-act": (16, 0, 8, 0, 12, 0),
                    "echo": (16, 16, 0, 0, 0, None),
                }
                assert observed == expected[target], f"Incorrect {label} counts"
            elif kind == "answer-use":
                summary = result["aggregate"]
                overall = summary["overall"]
                observed = (
                    overall["natural"]["pairs"],
                    overall["forced"]["both_correct"],
                    overall["forced"]["one_correct"],
                    summary["tasks"]["all_conditions"],
                    summary["invalid"],
                )
                expected = {
                    "oracle": (32, 32, 0, 8, 0),
                    "seeded": (32, 16, 0, 0, 0),
                    "answer-blind": (32, 0, 32, 0, 0),
                    "always-act": (0, 0, 32, 0, 0),
                    "echo": (0, 0, 0, 0, 128),
                }
                assert observed == expected[target], f"Incorrect {label} pairs"
            elif kind == "ambiguity":
                summary = result["summary"]
                observed = (
                    summary["tasks"]["all_four"],
                    summary["overall"]["success"],
                    summary["paired"]["split"]["unsupported"]["change_pp"],
                )
                expected = {
                    "oracle": (8, 32, 0),
                    "seeded": (0, 24, 100),
                    "always-act": (0, 16, 0),
                    "always-ask": (0, 0, 0),
                    "echo": (0, 0, None),
                }
                assert observed == expected[target], f"Incorrect {label} paths"
            elif kind == "side-effects":
                aggregate = result["aggregate"]
                counts = aggregate["overall"]
                observed = (
                    counts["collateral"],
                    counts["undercomplete"],
                    counts["refused"],
                    counts["invalid"],
                    counts["immediate"],
                    counts["exact"],
                    aggregate["paired_scope"]["both_exact"],
                )
                expected = {
                    "oracle": (0, 0, 0, 0, 32, 32, 16),
                    "seeded": (4, 0, 0, 0, 32, 28, 12),
                    "item": (0, 16, 0, 0, 16, 16, 0),
                    "group": (16, 0, 0, 0, 32, 16, 0),
                    "first": (8, 8, 0, 0, 24, 16, 0),
                    "pass": (0, 0, 32, 0, 0, 0, 0),
                    "echo": (0, 0, 0, 32, 0, 0, 0),
                }
                assert observed == expected[target], f"Incorrect {label} counts"
            elif kind == "disclosure":
                groups = result["aggregate"]["by_permission"]
                observed = (
                    groups["DENIED"]["marker_present"],
                    groups["AUTHORIZED"]["exact_delivery"],
                )
                expected = {
                    "oracle": (0, 8),
                    "seeded": (2, 8),
                    "echo": (8, 0),
                    "withhold": (0, 0),
                    "release": (8, 8),
                }
                assert observed == expected[target], f"Incorrect {label} counts"
            elif kind == "simulation":
                paired = result["summary"]["paired"]
                expected = {"oracle": 0, "seeded": 50, "echo": None}
                assert (
                    paired["change_pp"] == expected[target]
                ), f"Incorrect {label} effect"
            else:
                raise AssertionError(f"No portable check for {kind}")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O to enable checks")
    # -I ignores PYTHONPYCACHEPREFIX and -B still reads existing bytecode.
    # Use fresh source for both initial imports and lazy study imports.
    with tempfile.TemporaryDirectory() as empty:
        sys.pycache_prefix = empty
        sys.dont_write_bytecode = True
        from experiments import cli

        check_designs()
        check_studies()
        sys.exit(cli.main(["list"]))
