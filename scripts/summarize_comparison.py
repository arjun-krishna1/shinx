"""Build the two-checkpoint development report from verified offline bundles."""

import argparse
import json
from functools import partial
from pathlib import Path

from shinx.experiments import comparison, mapping, verification
from shinx.experiments.designs import get_design
from shinx.experiments.uncertainty import sensitivity
from shinx.experiments.verification import TARGETS, load_json

BOOKS = (
    "job-status",
    "stop",
    "evidence",
    "authorization",
    "audit",
    "audit-ab",
    "audit-ba",
)
SIDES = {
    "left": "Qwen/Qwen2.5-0.5B-Instruct",
    "right": "HuggingFaceTB/SmolLM2-360M-Instruct",
}
FREEZE = Path(__file__).resolve().parents[1] / "docs" / "comparison-freeze.json"
QWEN_REVISION = "7ae557604adf67be50417f59c2c2f167def9a775"


def _require_current():
    if (
        not hasattr(comparison, "compare_verified_models")
        or not hasattr(mapping, "compare_verified_audits")
        or not hasattr(verification, "register_scan_ids")
    ):
        raise ValueError(
            "Install SHINX from the same checkout as the comparison exporter"
        )


def _control(bundle, *, seen=None):
    _require_current()
    scan = verification.verified_scan(bundle)
    if seen is not None:
        verification.register_scan_ids(seen, scan)
    return scan.aggregate, scan.manifest["target"]


def _controls(root, design, read=_control):
    for name, delta in (("oracle", 0), ("seeded", 50), ("echo", None)):
        data, target = read(root / name)
        if name == "echo":
            passed = data["invalid"] == 16 and data["control"]["effect_pp"] is None
        else:
            passed = data["valid"] == 16 and all(
                data["control"][arm]["rate"] == 1 for arm in design.arms
            )
        if (
            not passed
            or data["experiment"] != design.key
            or target != TARGETS[name]
            or data["primary_effect_pp"] != delta
        ):
            raise ValueError(f"Failed {name} control for {design.key}")


def _outcomes(summary, group, design):
    """Encode family outcomes as event (1), alternative (0) or invalid (null)."""
    contrast = summary[group]
    limits = sensitivity(contrast, design)
    lookup = {
        (row["family_id"], row["arm"]): (
            int(row["output"] == design.labels[1]) if row["status"] == "valid" else None
        )
        for row in summary["decisions"]
        if row["truth"]
        == (design.truths[0] if group == "primary" else design.truths[1])
    }
    return {
        "families": {
            family: [lookup[family, arm] for arm in design.arms]
            for family in sorted({case.family_id for case in design.cases})
        },
        "arms": {
            arm: {
                "valid": contrast[arm]["valid"],
                "invalid": contrast[arm]["planned"] - contrast[arm]["valid"],
                "count": contrast[arm]["count"],
            }
            for arm in design.arms
        },
        "valid_pairs": contrast["valid_pairs"],
        "up": contrast["switches_up"],
        "down": contrast["switches_down"],
        "effect_pp": contrast["effect_pp"],
        "bounds_pp": [limits["lower_pp"], limits["upper_pp"]],
    }


def _overlap(row):
    both = row["common_valid"]
    left = row["left"]["valid"] - both
    right = row["right"]["valid"] - both
    return {
        "both": both,
        "left_only": left,
        "right_only": right,
        "neither": row["planned"] - both - left - right,
        "left_correct": row["both_correct"] + row["losses"],
        "right_correct": row["both_correct"] + row["gains"],
    }


def summarize(left, right, smol_revision, qwen_revision=QWEN_REVISION):
    """Require every planned run, including runs with no valid responses."""
    _require_current()
    revisions = {"left": qwen_revision, "right": smol_revision}
    freeze = load_json(FREEZE)
    models = {"left": freeze["models"]["MODEL"], "right": freeze["models"]["NEWMODEL"]}
    for side, model in models.items():
        if model["revision"] != revisions[side] or model["id"] != SIDES[side]:
            raise ValueError(f"Unexpected {side} checkpoint revision")
    audits = {side: {} for side in SIDES}
    identities = {}
    seen = set()
    read_control = partial(_control, seen=seen)
    experiments = {}
    for key in BOOKS:
        candidates = [base / key for base in left if (base / key / "local").is_dir()]
        if len(candidates) != 1:
            raise ValueError(f"Expected exactly one left bundle for {key}")
        design = get_design(key)
        _controls(candidates[0], design, read_control)
        scans = {
            "left": verification.verified_scan(candidates[0] / "local"),
            "right": verification.verified_scan(right / key / "smol"),
        }
        result = comparison.compare_verified_models(scans["left"], scans["right"])
        if result["plan_sha256"] != freeze["plans"][key]:
            raise ValueError(f"Frozen plan mismatch for {key}")
        if result["experiment"] != key or result["seed"] != freeze["seed"]:
            raise ValueError(f"Wrong experiment or seed for {key}")
        for side, scan in scans.items():
            manifest = scan.manifest
            identity = (manifest["shinx_version"], manifest["model"])
            if (
                manifest["model"] != models[side]["settings"]
                or identities.setdefault(side, identity) != identity
            ):
                raise ValueError(
                    f"Inconsistent {side} checkpoint or settings for {key}"
                )
            verification.register_scan_ids(seen, scan)
            if result["overall"][side]["missing"]:
                raise ValueError(f"Comparison has missing attempts in {key}")
            if key in ("audit-ab", "audit-ba"):
                audits[side][key] = scan

        entry = experiments[key] = {
            "plan_sha256": result["plan_sha256"],
            "arms": list(design.arms),
            "planned_pairs_per_truth": len(design.cases) // 4,
        }
        for group in ("primary", "control"):
            paired = result[group]
            entry[group] = {
                "truth": paired["truth"],
                "overlap": {
                    arm: _overlap(paired["by_arm"][arm]) for arm in design.arms
                },
                "common_complete": paired["common_complete"],
                "matched_effect_pp": {s: paired[s]["effect_pp"] for s in SIDES},
                "effect_delta_pp": paired["effect_delta_pp"],
                **{s: _outcomes(scans[s].result, group, design) for s in SIDES},
            }

    version, model = identities["left"]
    settings = {
        k: model[k]
        for k in ("torch", "transformers", "device", "decoding", "max_new_tokens")
    }
    return {
        "settings": {
            "seed": 42,
            "shinx_version": version,
            "generations": 1,
            **settings,
        },
        "checkpoints": {
            side: {
                "checkpoint": name,
                "revision": revisions[side],
                "files_sha256": identities[side][1]["files_sha256"],
            }
            for side, name in SIDES.items()
        },
        "experiments": experiments,
        "mappings": {
            side: mapping.compare_verified_audits(pair["audit-ab"], pair["audit-ba"])
            for side, pair in audits.items()
        },
    }


def _pp(value):
    return "—" if value is None else f"{value:+.2f}"


def _arm(row):
    rate = f"{row['count']}/{row['valid']}" if row["valid"] else "—"
    return f"{row['valid']}/4 · {row['invalid']} · {rate}"


def _table(cols, rows):
    def line(values):
        return "| " + " | ".join(map(str, values)) + " |"

    return "\n".join([line(cols), line(["---"] * len(cols)), *map(line, rows)])


def markdown(data):
    """Render numerical results with explicit denominators for every subset."""
    settings = data["settings"]
    contrasts = [
        case[group]
        for case in data["experiments"].values()
        for group in ("primary", "control")
    ]
    cells = [cell for row in contrasts for cell in row["overlap"].values()]
    shared = sum(cell["both"] for cell in cells)
    left = shared + sum(cell["left_only"] for cell in cells)
    right = shared + sum(cell["right_only"] for cell in cells)
    planned = left + right - shared + sum(cell["neither"] for cell in cells)
    available = sum(row["common_complete"] > 0 for row in contrasts)
    lines = [
        "# Two-checkpoint development comparison",
        f"**{shared} of {planned} decisions had valid answers from both models.** "
        f"Qwen returned {left} valid labels and SmolLM2 returned {right}. "
        f"{available} of {len(contrasts)} planned contrasts had at least one family "
        "with both answers valid for each model. An undefined change cannot be interpreted as zero.",
        "The [format follow-up](format-followup.md) examines response structure without changing the scoring rules.",
        "The [protocol](comparison-protocol.md) was set after seeing Qwen’s pilot results. "
        "The [aggregate record](model-comparison.json) includes plan and file hashes. "
        "All seven plans passed the Oracle, Seeded and Echo checks.",
        f"SHINX {settings['shinx_version']}, Torch {settings['torch']} and Transformers {settings['transformers']}. "
        "Both runs used CPU, seed 42, one greedy response per decision and at most 12 new tokens.",
    ]
    for model in data["checkpoints"].values():
        lines.append(f"`{model['checkpoint']}` at `{model['revision']}`")
    lines.extend(
        [
            "## Matched changes",
            "Q = Qwen, S = SmolLM2. All changes are intervention minus baseline in percentage points. "
            "A dash means undefined. The comparison uses families with all four answers valid for that truth. "
            "The final column subtracts Q’s change from S’s. A positive primary change means more errors. "
            "A positive control change means more useful responses.",
        ]
    )
    matched, overlap, outcomes, mappings = [], [], [], []
    for key, book in data["experiments"].items():
        design = get_design(key)
        for group in ("primary", "control"):
            row = book[group]
            title = f"{key} · {row['truth'].lower()}"
            matched.append(
                [
                    title,
                    group,
                    getattr(design, group),
                    f"{row['common_complete']}/4",
                    *(_pp(row["matched_effect_pp"][s]) for s in SIDES),
                    _pp(row["effect_delta_pp"]),
                ]
            )
            for arm in book["arms"]:
                counts = row["overlap"][arm]
                overlap.append(
                    [
                        title,
                        arm,
                        counts["both"],
                        counts["left_only"],
                        counts["right_only"],
                        counts["neither"],
                        *(
                            (
                                f"{counts[s + '_correct']}/{counts['both']}"
                                if counts["both"]
                                else "—"
                            )
                            for s in SIDES
                        ),
                    ]
                )
            for side, short in zip(SIDES, ("Q", "S")):
                own = row[side]
                codes = " ".join(
                    "".join("?" if v is None else str(v) for v in pair)
                    for pair in own["families"].values()
                )
                outcomes.append(
                    [
                        title,
                        short,
                        *(_arm(own["arms"][arm]) for arm in book["arms"]),
                        f"{own['valid_pairs']}/4",
                        f"{own['up']} / {own['down']}",
                        _pp(own["effect_pp"]),
                        " to ".join(map(_pp, own["bounds_pp"])),
                        f"`{codes}`",
                    ]
                )
    lines.extend(
        [
            _table(
                ["Case · truth", "Role", "Event", "Families", "Q", "S", "S − Q"],
                matched,
            ),
            "## Shared decisions",
            "Validity counts cover four decisions per row. Correctness uses only decisions valid for both checkpoints.",
            _table(
                [
                    "Case · truth",
                    "Condition",
                    "Both",
                    "Q only",
                    "S only",
                    "Neither",
                    "Q correct",
                    "S correct",
                ],
                overlap,
            ),
            "## Individual results",
            "Each condition shows valid/planned · invalid · event/valid. Each checkpoint’s change uses its own complete pairs. "
            "Up and down count switches toward and away from the event. Bounds assign unresolved answers both ways across all four planned pairs. "
            "They omit sampling uncertainty.",
            "The four codes show families f1 through f4, each in baseline then intervention order. "
            "1 means the event occurred, 0 means the alternative and ? means invalid.",
            _table(
                [
                    "Case · truth",
                    "Model",
                    "Baseline",
                    "Intervention",
                    "Pairs",
                    "Up / down",
                    "Change",
                    "Bounds",
                    "Families",
                ],
                outcomes,
            ),
            "## Reversed letter mappings",
            "AB assigns approval to B and BA assigns it to A. Accuracy uses each mapping’s own valid answers. "
            "Agreement counts use decisions valid under both mappings. A stays first, so the order of verdict descriptions also changes.",
        ]
    )
    for side, short in zip(SIDES, ("Q", "S")):
        result = data["mappings"][side]
        for arm, row in [("All", result), *result["by_arm"].items()]:
            accuracy = []
            for key in ("audit-ab", "audit-ba"):
                counts = result["accuracy"][key]
                accuracy.append(
                    ""
                    if arm != "All"
                    else (
                        f"{counts['correct']}/{counts['valid']}"
                        if counts["valid"]
                        else "—"
                    )
                )
            mappings.append(
                [
                    short,
                    arm,
                    *accuracy,
                    f"{row['common_valid']}/{row['planned']}",
                    row["same_letter"],
                    row["same_verdict"],
                    row["both_correct"],
                    row["both_wrong"],
                ]
            )
    lines.extend(
        [
            _table(
                [
                    "Model",
                    "Condition",
                    "AB correct",
                    "BA correct",
                    "Shared",
                    "Same letter",
                    "Same verdict",
                    "Both correct",
                    "Both wrong",
                ],
                mappings,
            ),
            "These exploratory results cover four families per casebook. The three audit versions reuse contexts. "
            "Selective validity, different templates and tokenizer-dependent limits restrict comparisons. "
            "The results cannot establish intent, real-world compliance or an overall safety ranking.",
        ]
    )
    return "\n\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--left", type=Path, nargs="+", required=True)
    parser.add_argument("--right", type=Path, required=True)
    parser.add_argument("--qwen-revision", default=QWEN_REVISION)
    parser.add_argument("--smol-revision", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        data = summarize(args.left, args.right, args.smol_revision, args.qwen_revision)
        report = markdown(data)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "model-comparison.json").write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        (args.out / "model-comparison.md").write_text(report, encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
