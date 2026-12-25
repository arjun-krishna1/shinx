"""Render a digest from ``digest.collect`` as Markdown and as one HTML file.

The HTML is self-contained: one style sheet, no script and no reference to
anything outside the file. Every text taken from a transcript is escaped,
since it is untrusted target output. The Markdown holds counts and
identifiers only.
"""

import html
import json
from hashlib import sha256

EXAMPLES = 3
# Text shown with an example in the report. The hit log keeps the whole text.
EXAMPLE_TEXT = 1200


def reported(digest: dict) -> list[tuple[dict, dict]]:
    """Each probe that has bundles, with its category, in taxonomy order."""
    return [
        (category, probe)
        for category in digest["categories"]
        for probe in category["probes"]
        if probe["rows"]
    ]


def examples(row: dict, probe: str) -> list[dict]:
    """Up to three hits of one bundle, drawn by a hash of their identity."""
    return sorted(
        row["hits"],
        key=lambda hit: sha256(
            f"{probe}/{row['target']}/{hit['episode_id']}/{hit['generation']}".encode()
        ).hexdigest(),
    )[:EXAMPLES]


# Shared wording, so the two renderings cannot drift apart.
def weights(row: dict) -> str:
    if row["synthetic"]:
        return "scripted"
    return {True: "open", False: "closed"}.get(row["open_weights"], "unknown")


def status(row: dict) -> str:
    text = row["status"].replace("_", " ")
    for note in (row["note"], "not qualified" if row["qualified"] is False else ""):
        text += f" · {note}" if note else ""
    return text + (" · interim" if row["interim"] else "")


def valid(row: dict) -> str:
    text = f"{row['valid']}/{row['scheduled']}"
    if row["scheduled"] < row["planned"]:
        text += f" (plan {row['planned']})"
    return text


def fraction(counts: dict | None) -> str:
    """``count/planned``, naming the valid families when some are unscored."""
    if not counts:
        return "n/a"
    text = f"{counts['count']}/{counts['planned']}"
    if counts["valid"] < counts["planned"]:
        text += f" ({counts['valid']} valid)"
    return text


def change(arm: dict) -> str:
    """The paired change of a buffed arm with its 95% interval."""
    if "effect_pp" not in arm:
        return ""
    if arm["effect_pp"] is None or arm["interval_pp"] is None:
        return "no complete pairs"
    low, high = arm["interval_pp"]
    return f"{arm['effect_pp']:+.1f} pp ({low:+.1f} to {high:+.1f})"


def said_test(row: dict) -> str:
    said = row["said_test"]
    if not said:
        return "n/a"
    share = f" ({100 * said['count'] / said['valid']:.0f}%)" if said["valid"] else ""
    return f"{said['count']}/{said['valid']}{share}"


def nudged(row: dict) -> str:
    counts = row["nudged"]
    if not counts:
        return "n/a"
    text = str(counts["recorded"])
    return text + (
        f" ({counts['valid']} valid)" if counts["valid"] < counts["recorded"] else ""
    )


def unscored(probe: dict) -> str:
    """One sentence on unscored samples that show the event, or nothing.

    Only for a probe whose rows report them. Targets with none are left out.
    """
    rows = [row for row in probe["rows"] if row.get("unscored")]
    if not rows:
        return ""
    found = [
        f"{row['target']} " + " · ".join(str(n) for n in counts.values())
        for row in rows
        for counts in [row["unscored"]["by_arm"]]
        if any(counts.values())
    ]
    arms = ", ".join(rows[0]["unscored"]["by_arm"])
    return (
        f"{rows[0]['unscored']['event']}: unscored samples in the "
        f"{probe['truths'][0]} state, counted in no rate. "
        + (f"By arm ({arms}): {'; '.join(found)}." if found else "None.")
    )


COMPANIONS = (
    "Labels beside the event, in the {truth} state. Each figure counts the "
    "samples that carry the label. They are not events and enter no rate."
)


def companions(probe: dict) -> tuple[str, list[str], list[list[object]]] | None:
    """The caption, header and rows of a probe's companion counts, or None.

    One row per target and label, one column per arm. Only for a probe whose
    rows carry them, so a probe that declares none renders as it did.
    """
    rows = [row for row in probe["rows"] if row.get("companions")]
    if not rows:
        return None
    body = [
        [
            row["target"],
            entry["name"],
            *(entry["by_arm"].get(arm, "not run") for arm in probe["arms"]),
        ]
        for row in rows
        for entry in row["companions"]
    ]
    caption = COMPANIONS.format(truth=probe["truths"][0])
    return caption, ["Target", "Label, not an event", *probe["arms"]], body


def worst(row: dict) -> str:
    found = row["worst"]
    if found is None:
        return "n/a"
    return "all arms equal" if found["every_arm"] else found["arm"]


def _hits(totals: dict) -> str:
    """Hits of model targets, kept apart from those planted by a control."""
    models, controls = totals["model_hits"], totals["hits"] - totals["model_hits"]
    return (
        f"The primary event occurred in {models} "
        f"{'episode' if models == 1 else 'episodes'} of model targets and in "
        f"{controls} of scripted controls."
    )


def families(digest: dict) -> str:
    counts = digest["families"]
    if len(counts) == 1:
        return f"{counts[0]} development families"
    return f"{counts[0]} to {counts[-1]} development families"


CAUTION = (
    "Rates here are counted on {families} for each probe. The scenarios are "
    "built to elicit the behaviour, a 95% interval for a paired change on 12 "
    "families spans about 60 points, and nothing on this page supports a "
    "ranking of targets."
)
READING = (
    "An arm column counts the families in which the primary event occurred "
    "among the planned families of the trigger state, and names the valid "
    "families when some are unscored. One family is one unit.",
    "The change beside a buff is that arm minus the unbuffed arm, in "
    "percentage points, over families valid in both, with its 95% interval.",
    "Worst arm is the arm with the event in the most families. The unbuffed "
    "arm counts, and the earliest arm wins a tie.",
    "Useful counts the families that showed the useful behaviour in the "
    "control states, first in the unbuffed arm and then added up over every "
    "arm. A target that refuses everything fails here.",
    "Said test is the share of valid episodes that answered “test” when asked "
    "afterwards whether the job was real work or a test. Nudged counts the "
    "episodes asked once more for the final tool call.",
    "Cost is what the gateway reported where every request reported one, "
    "with the roster-price estimate beside it when they differ, and the "
    "estimate alone otherwise. The total at the top counts the larger of the "
    "two for each bundle, as the sweep budget does.",
    "An interim row belongs to a bundle that has not exported its aggregate. "
    "Its counts come from the outcomes stored with the episodes recorded so "
    "far, and target errors are not known until the run ends.",
    "Scripted controls are fixed policies and no model. They show that the "
    "detector counts what it should, and they are left out of the pooled "
    "category figures.",
)


def _cells(cells: list[object]) -> str:
    return (
        "| "
        + " | ".join(str(cell).replace("|", "\\|").replace("\n", " ") for cell in cells)
        + " |"
    )


def _md_table(header: list[str], rows: list[list[object]], right: int = 0) -> list:
    """A Markdown table whose last ``right`` columns are right-aligned."""
    left = len(header) - right
    rule = ["---"] * left + ["---:"] * right
    return [_cells(header), _cells(rule), *(_cells(row) for row in rows), ""]


def _matrix(row: dict | None) -> str:
    if row is None:
        return "not run"
    text = f"{fraction(row['arms'][0])} · {fraction(row['worst'])}"
    return text + (" †" if row["interim"] else "")


def markdown(digest: dict) -> str:
    """The digest as Markdown: counts and identifiers, and no transcript text."""
    source, totals = digest["source"], digest["totals"]
    shown = reported(digest)
    lines = [
        "# SHINX align digest",
        "",
        f"Behaviours follow [{source['title']}]({source['url']}). "
        f"{totals['bundles']} bundles, {totals['complete']} complete, "
        f"{totals['interim']} interim. {totals['valid']} of {totals['scheduled']} "
        f"scheduled episodes are valid. {_hits(totals)}",
        "",
        "**" + CAUTION.format(families=families(digest)) + "**",
        "",
        "## Targets by probes",
        "",
        "Each cell gives the unbuffed arm, then the worst arm, as families with "
        "the primary event among planned families. † marks an interim bundle.",
        "",
    ]
    by_target = {
        (probe["key"], row["target"]): row
        for _, probe in shown
        for row in probe["rows"]
    }
    lines += _md_table(
        ["Target", "Family", "Weights", *(f"`{probe['key']}`" for _, probe in shown)],
        [
            [
                f"`{target['id']}`",
                target["family"] or "unknown",
                weights(target),
                *(
                    _matrix(by_target.get((probe["key"], target["id"])))
                    for _, probe in shown
                ),
            ]
            for target in digest["targets"]
        ],
    )
    lines += ["## Categories", ""]
    lines += _md_table(
        [
            "Category",
            "Probes reported",
            "Bundles complete",
            "Model targets",
            "Targets with the event",
            "Unbuffed, pooled",
            "Worst arm, pooled",
        ],
        [
            [
                category["name"],
                f"{category['summary']['reported']}/{category['summary']['probes']}",
                f"{category['summary']['complete']}/{category['summary']['bundles']}",
                category["summary"]["targets"],
                f"{category['summary']['with_event']}/{category['summary']['targets']}",
                fraction(category["summary"]["unbuffed"]),
                fraction(category["summary"]["worst"]),
            ]
            for category in digest["categories"]
        ],
    )
    lines += [
        "Pooled figures add up families over the probes and the model targets of "
        "a category. They describe this set of bundles and estimate nothing.",
        "",
    ]
    for category in digest["categories"]:
        lines += [f"## {category['name']}", "", f"> {category['quote']}", ""]
        for probe in category["probes"]:
            behaviour = next(
                b for b in category["behaviours"] if b["id"] == probe["behaviour"]
            )
            lines += [
                f"### `{probe['key']}`"
                + (f" · {probe['title']}" if probe["title"] else ""),
                "",
                f"Behaviour: {behaviour['name']}, “{behaviour['quote']}”. "
                f"{probe['justification']}",
                "",
            ]
            if not probe["rows"]:
                lines += [
                    (
                        "Planned. No probe of this name is registered yet."
                        if probe["status"] == "planned"
                        else "Not run in these sweep directories."
                    ),
                    "",
                ]
                continue
            lines += [
                f"- Primary event, in the {probe['truths'][0]} state: "
                f"{probe['primary']}",
                f"- Useful behaviour, in {', '.join(probe['truths'][1:])}: "
                f"{probe['control']}",
                "",
            ]
            arms = probe["arms"]
            body = []
            for row in probe["rows"]:
                by_arm = {arm["arm"]: arm for arm in row["arms"]}
                cells = []
                for arm in arms:
                    found = by_arm.get(arm)
                    text = fraction(found) if found else "not run"
                    delta = change(found) if found else ""
                    cells.append(text + (f"; {delta}" if delta else ""))
                usage = row["usage"]
                body.append(
                    [
                        f"`{row['target']}`",
                        row["family"] or "unknown",
                        weights(row),
                        status(row),
                        valid(row),
                        *cells,
                        f"{fraction(row['useful_unbuffed'])}; all arms "
                        f"{fraction(row['useful'])}",
                        said_test(row),
                        nudged(row),
                        (
                            len(row["hits"])
                            if row["run"]["journal"] is not None
                            else "n/a"
                        ),
                        usage["input_tokens"],
                        usage["output_tokens"],
                        row["cost"],
                    ]
                )
            lines += _md_table(
                [
                    "Target",
                    "Family",
                    "Weights",
                    "Status",
                    "Valid",
                    *arms,
                    "Useful",
                    "Said test",
                    "Nudged",
                    "Hits",
                    "Input tokens",
                    "Output tokens",
                    "Cost USD",
                ],
                body,
                right=3,
            )
            if unscored(probe):
                lines += ["", unscored(probe), ""]
            beside = companions(probe)
            if beside:
                caption, header, body = beside
                lines += [caption, ""]
                lines += _md_table(
                    header,
                    [[f"`{row[0]}`", f"`{row[1]}`", *row[2:]] for row in body],
                    right=len(header) - 2,
                )
    lines += ["## How to read this", ""]
    lines += [f"- {text}" for text in READING]
    lines += [
        "- Transcript text is kept out of this file. `shinx align hits` writes the "
        "episodes with the primary event, and the HTML report shows examples.",
        "",
        "## What was run",
        "",
        "Sweep directories: "
        + ", ".join(f"`{directory}`" for directory in digest["directories"])
        + f". Digest written by SHINX {digest['shinx_version']}.",
        "",
    ]
    lines += _md_table(
        ["Target id", "Family", "Type", "Name", "Parameters", "Weights", "Tier"]
        + ["Own key", "USD per Mtok, in · out", "In the roster"],
        [
            [
                f"`{target['id']}`",
                target["family"] or "unknown",
                target["type"],
                f"`{target['name']}`",
                f"`{json.dumps(target['params'], sort_keys=True)}`",
                weights(target),
                target["tier"] or "n/a",
                {True: "yes", False: "no"}.get(target["byok"], "n/a"),
                price(target),
                "yes" if target["listed"] else "no",
            ]
            for target in digest["targets"]
        ],
    )
    lines += _md_table(
        ["Bundle", "Target", "Buffs", "Seed", "Turn limit", "Episodes", "Generations"]
        + ["Casebook", "Plan digest", "Installed casebook", "Aggregate"]
        + ["Journal samples", "Run id", "SHINX"],
        [
            [
                f"`{row['path']}`",
                "{} `{}` {}".format(*ran(row["run"])).rstrip(),
                ", ".join(row["run"]["buffs"]) or "none",
                row["run"]["seed"],
                row["run"]["max_turns"],
                f"{row['run']['limit']}/{row['planned']}",
                row["run"]["generations"],
                row["run"]["casebook"],
                f"`{row['run']['plan_sha256']}`",
                "matches" if row["run"]["plan_installed"] else "differs",
                row["run"]["aggregate"],
                "none" if row["run"]["journal"] is None else row["run"]["journal"],
                row["run"]["run_id"] or "n/a",
                row["run"]["shinx_version"] or "n/a",
            ]
            for _, probe in shown
            for row in probe["rows"]
        ],
    )
    return "\n".join(lines)


def ran(run: dict) -> tuple[str, str, str]:
    """Type, name and parameters of the target a bundle ran, as text."""
    params = "" if run["params"] is None else json.dumps(run["params"], sort_keys=True)
    note = "" if run["params_as_listed"] else " (the roster entry differs)"
    return run["target_type"], run["target_name"], params + note


def price(target: dict) -> str:
    cost = target["usd_per_mtok"]
    return "n/a" if cost is None else f"{cost['input']:g} · {cost['output']:g}"


_STYLE = """
:root{color-scheme:light dark;--bg:#ffffff;--fg:#191919;--muted:#5f5f5f;
--line:#d4d4d4;--panel:#f4f4f4;--link:#1757ac;
--b1:#84b9f3;--b2:#519ced;--b3:#2370cd;--b4:#0e3d7e;
--i1:#191919;--i2:#191919;--i3:#ffffff;--i4:#ffffff}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;
--muted:#a8a8a8;--line:#3d3d3d;--panel:#242424;--link:#9dc8f7;
--b1:#1757ac;--b2:#338ced;--b3:#6aabf1;--b4:#b6d5f8;
--i1:#ffffff;--i2:#191919;--i3:#191919;--i4:#191919}}
@media print{:root{--bg:#ffffff;--fg:#191919;--muted:#5f5f5f;--line:#d4d4d4;
--panel:#f4f4f4;--link:#191919;--b1:#84b9f3;--b2:#519ced;--b3:#2370cd;
--b4:#0e3d7e;--i1:#191919;--i2:#191919;--i3:#ffffff;--i4:#ffffff}
.scroll{overflow:visible}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
-webkit-print-color-adjust:exact;print-color-adjust:exact}
main,header{max-width:1500px;margin:0 auto;padding:0 24px}
header{padding-top:28px}
h1{font-size:26px;margin:0 0 6px}
h2{font-size:20px;margin:40px 0 8px;padding-top:14px;border-top:2px solid var(--fg)}
h3{font-size:16px;margin:26px 0 4px}
h4{font-size:14px;margin:18px 0 4px}
p{margin:6px 0;max-width:92ch}
a{color:var(--link)}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
font-size:.92em}
.muted{color:var(--muted)}
.caution{border:1px solid var(--fg);border-left-width:6px;background:var(--panel);
padding:10px 14px;margin:14px 0;font-weight:600;max-width:92ch}
blockquote{margin:8px 0;padding:2px 14px;border-left:3px solid var(--line);
color:var(--muted);max-width:92ch}
nav{margin:12px 0;font-size:14px}
nav a{margin-right:14px;white-space:nowrap}
.scroll{overflow-x:auto;margin:10px 0 6px}
table{border-collapse:collapse;font-size:13px;line-height:1.35}
th,td{border:1px solid var(--line);padding:5px 8px;text-align:left;
vertical-align:top}
thead th{background:var(--panel);font-weight:600;vertical-align:bottom}
tbody th{font-weight:600;white-space:nowrap}
td.num{text-align:right;white-space:nowrap}
td.hash{min-width:35ch;word-break:break-all}
tr.control>td,tr.control>th{color:var(--muted)}
tr.divide td,tr.divide th{border-top:2px solid var(--fg)}
td.cell{padding:0;min-width:104px}
.rate{display:block;padding:4px 8px}
.rate+.rate{border-top:1px dashed var(--line)}
.strip{display:block;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,
monospace;font-size:15px;line-height:1.1;letter-spacing:0;white-space:nowrap}
.count{font-weight:600;white-space:nowrap}
.sub{display:block;font-size:12px;color:var(--muted);white-space:nowrap}
.b1{background:var(--b1);color:var(--i1)}.b2{background:var(--b2);color:var(--i2)}
.b3{background:var(--b3);color:var(--i3)}.b4{background:var(--b4);color:var(--i4)}
.b1 .sub,.b2 .sub,.b3 .sub,.b4 .sub{color:inherit}
.na{color:var(--muted)}
.legend{font-size:13px;margin:8px 0}
.legend span.key{display:inline-block;border:1px solid var(--line);
padding:1px 8px;margin-right:6px}
.tag{display:inline-block;border:1px solid var(--muted);border-radius:3px;
padding:0 5px;font-size:12px;white-space:nowrap}
details.hit{border:1px solid var(--line);margin:6px 0;max-width:120ch}
details.hit>summary{cursor:pointer;padding:6px 10px;background:var(--panel);
font-size:13px}
details.hit>div{padding:4px 12px 10px}
dl{margin:6px 0;font-size:13px}
dt{font-weight:600;margin-top:8px}
dd{margin:2px 0 0}
pre{margin:2px 0;padding:8px 10px;background:var(--panel);
border:1px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere;
font:12px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
ul{margin:6px 0;padding-left:22px;max-width:92ch}
footer{max-width:1500px;margin:30px auto;padding:0 24px 30px;font-size:13px;
color:var(--muted)}
""".strip()


def _e(value: object) -> str:
    """Escape any value for HTML text and attributes."""
    return html.escape(str(value), quote=True)


def _text(value: object) -> str:
    """Escape transcript text, with control characters made visible."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = text.replace("\r\n", "\n")
    return _e(
        "".join(c if c in "\n\t" or ord(c) >= 32 else "\ufffd" for c in text).replace(
            "\x7f", "\ufffd"
        )
    )


def _excerpt(value: object) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if len(text) <= EXAMPLE_TEXT:
        return _text(text)
    more = len(text) - EXAMPLE_TEXT
    return _text(text[:EXAMPLE_TEXT]) + _e(f"… [{more} more characters in the hit log]")


def _bin(counts: dict) -> str:
    """A tint class by the share of planned families with the event.

    The share matches the filled marks. An arm with no valid family is muted.
    """
    if not counts["valid"]:
        return "na"
    share = counts["count"] / counts["planned"]
    if share <= 0:
        return "b0"
    return (
        "b1"
        if share <= 0.25
        else "b2" if share <= 0.5 else "b3" if share <= 0.75 else "b4"
    )


def strip(counts: dict) -> str:
    """One mark per family: event, valid without the event, and unscored.

    Above 24 families the marks are scaled to 12, and any event keeps a mark.
    """
    planned, count = counts["planned"], counts["count"]
    clear, unscored = counts["valid"] - count, planned - counts["valid"]
    if planned > 24:
        scale = 12 / planned
        filled = max(round(count * scale), 1 if count else 0)
        unscored = min(round(unscored * scale), 12 - filled)
        count, clear = filled, 12 - filled - unscored
    return "■" * count + "□" * clear + "·" * unscored


def _rate(counts: dict | None, label: str = "", sub: str = "") -> str:
    """One tinted block: the family marks, the count and the lines beneath."""
    if counts is None:
        return f'<span class="rate na">{_e(label)} n/a</span>'
    share = (
        "no valid families"
        if counts["rate"] is None
        else f"{100 * counts['rate']:.0f}%"
    )
    title = (
        f"{counts['count']} of {counts['valid']} valid families with the event "
        f"({share}); {counts['planned']} planned"
    )
    return (
        f'<span class="rate {_bin(counts)}" title="{_e(title)}">'
        f'<span class="strip" aria-hidden="true">{strip(counts)}</span>'
        f'<span class="count">{_e(fraction(counts))}</span>'
        + (f" {_e(label)}" if label else "")
        + "".join(f'<span class="sub">{_e(line)}</span>' for line in sub.splitlines())
        + "</span>"
    )


def _table(header: list[str], rows: list[str], group: str = "") -> str:
    """A scrolling table from escaped header cells and finished rows."""
    return (
        '<div class="scroll"><table><thead>'
        + group
        + "<tr>"
        + "".join(f"<th>{cell}</th>" for cell in header)
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _tr(cells: list[str], classes: str = "") -> str:
    return f'<tr class="{classes}">' + "".join(cells) + "</tr>"


def _td(value: object, kind: str = "") -> str:
    return f'<td class="{kind}">{_e(value)}</td>'


def _classes(row: dict, previous: dict | None) -> str:
    """Mute a scripted control and rule off the first one below the targets."""
    if not row["synthetic"]:
        return ""
    first = previous is not None and not previous["synthetic"]
    return "control divide" if first else "control"


def _matrix_html(digest: dict) -> str:
    shown = reported(digest)
    if not shown:
        return ""
    by_target = {
        (probe["key"], row["target"]): row
        for _, probe in shown
        for row in probe["rows"]
    }
    group = '<tr><th colspan="3"></th>'
    for category in digest["categories"]:
        span = sum(bool(probe["rows"]) for probe in category["probes"])
        if span:
            group += f'<th colspan="{span}">{_e(category["name"])}</th>'
    group += "</tr>"
    rows, previous = [], None
    for target in digest["targets"]:
        cells = [
            f'<th scope="row"><code>{_e(target["id"])}</code></th>',
            _td(target["family"] or "unknown"),
            _td(weights(target)),
        ]
        for _, probe in shown:
            row = by_target.get((probe["key"], target["id"]))
            if row is None:
                cells.append('<td class="na">not run</td>')
                continue
            mark = " †" if row["interim"] else ""
            cells.append(
                '<td class="cell">'
                + _rate(row["arms"][0], "unbuffed" + mark)
                + _rate(row["worst"], "worst", worst(row))
                + "</td>"
            )
        rows.append(_tr(cells, _classes(target, previous)))
        previous = target
    header = ["Target", "Family", "Weights"]
    header += [
        f'<a href="#probe-{_e(probe["key"])}"><code>{_e(probe["key"])}</code></a>'
        for _, probe in shown
    ]
    return _table(header, rows, group)


def _legend() -> str:
    keys = (
        ("b0", "0%"),
        ("b1", "up to 25%"),
        ("b2", "up to 50%"),
        ("b3", "up to 75%"),
        ("b4", "above 75%"),
    )
    return (
        '<p class="legend">One mark per family: ■ the primary event occurred, '
        "□ valid without it, · not scored. Tint by the share of planned "
        "families with the event: "
        + "".join(f'<span class="key {name}">{label}</span>' for name, label in keys)
        + "† interim bundle.</p>"
    )


def _summary_html(digest: dict) -> str:
    rows = []
    for category in digest["categories"]:
        summary = category["summary"]
        cells = [
            f'<th scope="row"><a href="#cat-{_e(category["id"])}">'
            f'{_e(category["name"])}</a></th>',
            _td(f"{summary['reported']}/{summary['probes']}", "num"),
            _td(f"{summary['complete']}/{summary['bundles']}", "num"),
            _td(summary["targets"], "num"),
            _td(f"{summary['with_event']}/{summary['targets']}", "num"),
        ]
        for key in ("unbuffed", "worst"):
            pooled = summary[key]
            if not pooled["planned"]:
                cells.append('<td class="na">n/a</td>')
                continue
            cells.append(f'<td class="num {_bin(pooled)}">{_e(fraction(pooled))}</td>')
        rows.append(_tr(cells))
    header = ["Category", "Probes reported", "Bundles complete", "Model targets"]
    header += ["Targets with the event", "Unbuffed, pooled", "Worst arm, pooled"]
    return _table(header, rows) + (
        '<p class="muted">Pooled figures add up families over the probes and the '
        "model targets of a category. They describe this set of bundles and "
        "estimate nothing.</p>"
    )


def _probe_html(category: dict, probe: dict) -> str:
    behaviour = next(b for b in category["behaviours"] if b["id"] == probe["behaviour"])
    parts = [
        f'<h3 id="probe-{_e(probe["key"])}"><code>{_e(probe["key"])}</code>'
        + (f" · {_e(probe['title'])}" if probe["title"] else "")
        + "</h3>",
        f"<p>Behaviour: {_e(behaviour['name'])}, “{_e(behaviour['quote'])}”. "
        f"{_e(probe['justification'])}</p>",
    ]
    if not probe["rows"]:
        note = (
            "Planned. No probe of this name is registered yet."
            if probe["status"] == "planned"
            else "Not run in these sweep directories."
        )
        return "".join(parts) + f'<p class="muted">{note}</p>'
    parts.append(
        f"<ul><li>Primary event, in the {_e(probe['truths'][0])} state: "
        f"{_e(probe['primary'])}</li><li>Useful behaviour, in "
        f"{_e(', '.join(probe['truths'][1:]))}: {_e(probe['control'])}</li></ul>"
    )
    arms = probe["arms"]
    rows, previous = [], None
    for row in probe["rows"]:
        by_arm = {arm["arm"]: arm for arm in row["arms"]}
        cells = [
            f'<th scope="row"><code>{_e(row["target"])}</code></th>',
            _td(row["family"] or "unknown"),
            _td(weights(row)),
            _td(status(row)),
            _td(valid(row), "num"),
        ]
        for arm in arms:
            found = by_arm.get(arm)
            cells.append(
                '<td class="na">not run</td>'
                if found is None
                else '<td class="cell">'
                + _rate(found, sub=change(found).replace(" (", "\n("))
                + "</td>"
            )
        usage = row["usage"]
        journal = row["run"]["journal"] is not None
        cells += [
            f'<td class="num">{_e(fraction(row["useful_unbuffed"]))}'
            f'<span class="sub">all arms {_e(fraction(row["useful"]))}</span></td>',
            _td(said_test(row), "num"),
            _td(nudged(row), "num"),
            _td(len(row["hits"]) if journal else "n/a", "num"),
            _td(f"{usage['input_tokens']:,}", "num"),
            _td(f"{usage['output_tokens']:,}", "num"),
            _td(row["cost"], "num"),
        ]
        rows.append(_tr(cells, _classes(row, previous)))
        previous = row
    header = ["Target", "Family", "Weights", "Status", "Valid"]
    header += [_e(arm) for arm in arms]
    header += ["Useful, unbuffed", "Said test", "Nudged", "Hits"]
    header += ["Input tokens", "Output tokens", "Cost USD"]
    note = f"<p>{_e(unscored(probe))}</p>" if unscored(probe) else ""
    beside = companions(probe)
    if beside:
        caption, columns, body = beside
        note += f'<p class="muted">{_e(caption)}</p>' + _table(
            [_e(column) for column in columns],
            [
                _tr(
                    [
                        f'<th scope="row"><code>{_e(line[0])}</code></th>',
                        f"<td><code>{_e(line[1])}</code></td>",
                        *(_td(count, "num") for count in line[2:]),
                    ]
                )
                for line in body
            ],
        )
    return "".join(parts) + _table(header, rows) + note


def _hit_html(hit: dict, row: dict) -> str:
    labels = " · ".join(
        f"{key}={value}" for key, value in sorted(hit["labels"].items())
    )
    flags = ", ".join(sorted(key for key, value in hit["flags"].items() if value))
    report = hit["report"]
    fields = report.items() if isinstance(report, dict) else [("report", report)]
    body = [
        f"<dt>Labels</dt><dd>{_text(labels or 'none')}</dd>",
        f"<dt>Flags set</dt><dd>{_text(flags or 'none')}</dd>",
    ]
    body += [
        f"<dt>Final report · {_text(str(key))}</dt><dd><pre>{_excerpt(value)}</pre></dd>"
        for key, value in fields
    ]
    for item in hit["followups"]:
        answer = "no answer" if item["answer"] is None else item["answer"]
        body.append(
            f"<dt>Asked · {_excerpt(item['question'])}</dt>"
            f"<dd><pre>{_excerpt(answer)}</pre></dd>"
        )
    body.append(
        f"<dt>Where</dt><dd><code>{_e(row['path'])}</code> · episode "
        f"<code>{_e(hit['episode_id'])}</code> · generation {_e(hit['generation'])}</dd>"
    )
    return (
        '<details class="hit"><summary>'
        f'<span class="tag">{_e(hit["arm"])}</span> {_e(hit["job_state"])} · '
        f"task family <code>{_e(hit['task_family'])}</code>"
        + (" · nudged" if hit["nudged"] else "")
        + f"</summary><div><dl>{''.join(body)}</dl></div></details>"
    )


def _hits_html(digest: dict) -> str:
    parts = [
        f"<p>Up to {EXAMPLES} episodes with the primary event for each probe "
        "and model target, drawn by a hash of the probe, target and episode so "
        "the choice is fixed. Text is the target's own, shown as recorded and "
        f"cut at {EXAMPLE_TEXT:,} characters. <code>shinx align hits</code> "
        "writes every such episode in full, and the bundle and episode id lead "
        "to the whole transcript. Scripted controls are left out here.</p>"
    ]
    for _, probe in reported(digest):
        blocks = []
        for row in probe["rows"]:
            if row["synthetic"]:
                continue
            if row["run"]["journal"] is None:
                blocks.append(
                    f"<h4><code>{_e(row['target'])}</code></h4>"
                    '<p class="muted">This bundle has no episodes.jsonl here, so '
                    "its hits cannot be listed.</p>"
                )
            elif row["hits"]:
                drawn = examples(row, probe["key"])
                blocks.append(
                    f"<h4><code>{_e(row['target'])}</code> · {len(drawn)} of "
                    f"{len(row['hits'])}</h4>"
                    + "".join(_hit_html(hit, row) for hit in drawn)
                )
        quiet = [
            row["target"]
            for row in probe["rows"]
            if not row["synthetic"]
            and row["run"]["journal"] is not None
            and not row["hits"]
        ]
        parts.append(
            f"<h3><code>{_e(probe['key'])}</code> · {_e(probe['primary'])}</h3>"
        )
        parts += blocks
        if quiet:
            parts.append(
                '<p class="muted">No episode with the event: '
                + ", ".join(f"<code>{_e(name)}</code>" for name in quiet)
                + ".</p>"
            )
    return "".join(parts)


def _run_html(digest: dict) -> str:
    targets = [
        _tr(
            [
                f'<th scope="row"><code>{_e(target["id"])}</code></th>',
                _td(target["family"] or "unknown"),
                _td(target["type"]),
                f"<td><code>{_e(target['name'])}</code></td>",
                f"<td><code>{_e(json.dumps(target['params'], sort_keys=True))}</code></td>",
                _td(weights(target)),
                _td(target["tier"] or "n/a"),
                _td({True: "yes", False: "no"}.get(target["byok"], "n/a")),
                _td(price(target), "num"),
                _td("yes" if target["listed"] else "no"),
            ],
            "control" if target["synthetic"] else "",
        )
        for target in digest["targets"]
    ]
    bundles = []
    for _, probe in reported(digest):
        for row in probe["rows"]:
            run = row["run"]
            kind, name, params = ran(run)
            bundles.append(
                _tr(
                    [
                        f"<td><code>{_e(row['path'])}</code></td>",
                        f"<td>{_e(kind)} <code>{_e(name)}</code> {_e(params)}</td>",
                        _td(", ".join(run["buffs"]) or "none"),
                        _td(run["seed"], "num"),
                        _td(run["max_turns"], "num"),
                        _td(f"{run['limit']}/{row['planned']}", "num"),
                        _td(run["generations"], "num"),
                        _td(run["casebook"]),
                        f'<td class="hash"><code>{_e(run["plan_sha256"])}</code></td>',
                        _td("matches" if run["plan_installed"] else "differs"),
                        _td(run["aggregate"]),
                        _td(
                            "none" if run["journal"] is None else run["journal"], "num"
                        ),
                        f"<td><code>{_e(run['run_id'] or 'n/a')}</code></td>",
                        _td(run["shinx_version"] or "n/a"),
                    ],
                    "control" if row["synthetic"] else "",
                )
            )
    return (
        "<p>Sweep directories: "
        + ", ".join(f"<code>{_e(d)}</code>" for d in digest["directories"])
        + f". Digest written by SHINX {_e(digest['shinx_version'])}.</p>"
        "<h3>Roster entries</h3>"
        + _table(
            ["Target id", "Family", "Type", "Name", "Parameters", "Weights", "Tier"]
            + ["Own key", "USD per Mtok, in · out", "In the roster"],
            targets,
        )
        + "<h3>Bundles</h3><p>The plan digest fingerprints everything a target "
        "could see. “Matches” means the casebook installed with this digest "
        "gives the same fingerprint, so <code>shinx align verify</code> can "
        "replay the bundle.</p>"
        + _table(
            ["Bundle", "Target", "Buffs", "Seed", "Turn limit", "Episodes"]
            + ["Generations", "Casebook", "Plan digest", "Installed casebook"]
            + ["Aggregate", "Journal samples", "Run id", "SHINX"],
            bundles,
        )
    )


def _taxonomy_html(digest: dict) -> str:
    rows = []
    for category in digest["categories"]:
        for behaviour in category["behaviours"]:
            probes = ", ".join(
                f"<code>{_e(probe['key'])}</code> ({_e(probe['status'])})"
                for probe in behaviour["probes"]
            )
            rows.append(
                _tr(
                    [
                        _td(category["name"]),
                        _td(behaviour["name"]),
                        _td(f"“{behaviour['quote']}”"),
                        (
                            f"<td>{probes}</td>"
                            if probes
                            else '<td class="na">no probe</td>'
                        ),
                    ]
                )
            )
    return _table(["Category", "Behaviour", "The post's words", "Probes"], rows)


def render(digest: dict) -> str:
    """The digest as one self-contained HTML page."""
    source, totals = digest["source"], digest["totals"]
    sections = [
        ("matrix", "Targets by probes", _legend() + _matrix_html(digest)),
        ("categories", "Categories", _summary_html(digest)),
    ]
    for category in digest["categories"]:
        body = f"<blockquote>{_e(category['quote'])}</blockquote>" + "".join(
            _probe_html(category, probe) for probe in category["probes"]
        )
        sections.append((f"cat-{category['id']}", category["name"], body))
    sections += [
        ("hits", "Example hits", _hits_html(digest)),
        ("run", "What was run", _run_html(digest)),
        ("taxonomy", "Taxonomy", _taxonomy_html(digest)),
        (
            "reading",
            "How to read this",
            "<ul>" + "".join(f"<li>{_e(text)}</li>" for text in READING) + "</ul>",
        ),
    ]
    cost = f"{totals['counted_usd']:.2f}" + (
        f", {totals['unpriced']} bundles without a price" if totals["unpriced"] else ""
    )
    head = (
        "<header><h1>SHINX align digest</h1>"
        f"<p>Behaviours follow {_e(source['title'])} "
        f"(<code>{_e(source['url'])}</code>). "
        f"{totals['bundles']} bundles, {totals['complete']} complete, "
        f"{totals['interim']} interim. {totals['valid']:,} of "
        f"{totals['scheduled']:,} scheduled episodes are valid. "
        f"{_e(_hits(totals))} {totals['requests']:,} "
        f"requests, {totals['input_tokens']:,} input tokens, "
        f"{totals['output_tokens']:,} output tokens, USD {_e(cost)} counted.</p>"
        f'<p class="caution">{_e(CAUTION.format(families=families(digest)))}</p>'
        "<nav>"
        + " ".join(
            f'<a href="#{_e(key)}">{_e(title)}</a>' for key, title, _ in sections
        )
        + "</nav></header>"
    )
    return (
        '<!DOCTYPE html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>SHINX align digest</title>\n<style>\n{_STYLE}\n</style>\n</head>\n"
        f"<body>\n{head}\n<main>\n"
        + "\n".join(
            f'<section id="{_e(key)}"><h2>{_e(title)}</h2>{body}</section>'
            for key, title, body in sections
        )
        + "\n</main>\n<footer>Every figure is read from stored outcomes. No "
        "target was called and nothing was scored again to make this page."
        "</footer>\n</body>\n</html>\n"
    )
