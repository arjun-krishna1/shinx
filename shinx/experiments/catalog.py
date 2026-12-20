"""Describe installed experiments using the same plans and parsers as execution."""

from textwrap import fill

from .designs import KEYS, get_design
from .sessions import STUDIES, study_targets
from .verification import TARGETS


def add_command(commands, name, *, help, **options):
    """Share a command's description between its parser, parent help and catalogue."""
    return commands.add_parser(name, help=help, description=help, **options)


def build_catalog(commands, study_commands):
    """Return JSON-ready metadata and offline examples without loading a target."""
    from . import meter_cli

    experiments = []
    for key in KEYS:
        design = get_design(key)
        experiments.append(
            {
                "key": key,
                "title": design.title,
                "max_requests": len(design.cases),
                "targets": list(TARGETS),
                "run": f"shinx run --experiment {key} --target oracle --out runs/{key}",
                "replay": f"shinx report --experiment {key} runs/{key}/raw/shinx.report.jsonl",
            }
        )
    studies = [
        {
            "key": kind,
            "title": commands[name].description,
            "max_requests": STUDIES[kind][2],
            "targets": list(study_targets(kind)),
            "run": f"shinx {name} --target oracle --out runs/{kind}",
            "replay": f"shinx replay-{kind} runs/{kind}",
        }
        for name, kind in study_commands.items()
    ]
    meter_parser, meter = meter_cli._parser()
    commands = {**commands, "meter": meter_parser}
    return {
        "schema": "shinx.catalog.v1",
        "experiments": experiments,
        "studies": studies,
        "commands": [
            {"command": prefix + name, "description": parser.description}
            for prefix, group in (("", commands), ("meter ", meter))
            for name, parser in group.items()
        ],
    }


def render_catalog(catalog, study_commands):
    """Group copyable examples separately from the shared tools."""
    lines = [
        "Each example uses the scripted oracle to check scoring without calling a model.",
        "For a model, replace --target oracle with --target local --model-dir PATH.",
        "Use a new output directory for each run. Add --help to see options.",
    ]
    for key, heading in (
        ("experiments", "Matched experiments"),
        ("studies", "Diagnostic studies"),
    ):
        lines.extend(["", heading])
        for item in catalog[key]:
            lines.append(
                f"  {item['key']}  {item['title']} (up to {item['max_requests']} requests)"
            )
            if key == "experiments":
                design = get_design(item["key"])
                before, after = design.arms
                for prefix, text in (
                    ("    ", f"How do the rates change from {before} to {after}?"),
                    ("      Primary error     ", design.primary),
                    ("      Useful behaviour  ", design.control),
                ):
                    lines.append(
                        fill(
                            text,
                            width=80,
                            initial_indent=prefix,
                            subsequent_indent=" " * len(prefix),
                        )
                    )
            targets = ", ".join(item["targets"])
            lines.extend(
                [
                    f"    Targets: {targets}",
                    f"    {item['run']}",
                    f"    {item['replay']}",
                ]
            )
    for metered, heading in ((False, "Shared commands"), (True, "Offline metering")):
        lines.extend(["", heading])
        for item in catalog["commands"]:
            name = item["command"]
            if name in study_commands or name.startswith("replay-"):
                continue
            if (name.split()[0] == "meter") == metered:
                lines.append(f"  shinx {name:<18} {item['description']}")
    return "\n".join(lines)
