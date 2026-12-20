"""Offline reports and aggregate-only exports for paired SHINX experiments."""

from html import escape

from .designs import CONTRAST_FIELDS, get_design
from .uncertainty import sensitivity


def aggregate(result, design=None):
    """Allowlist summary fields at every level to keep local evidence private."""
    design = design or get_design()
    data = {
        "experiment": design.key,
        "title": design.title,
        "metrics": {"primary": design.primary, "control": design.control},
        "probe": design.probe,
        "arms": list(design.arms),
    }
    for field in (
        "status",
        "planned",
        "completed",
        "valid",
        "invalid",
        "missing",
        "primary_effect_pp",
    ):
        data[field] = result[field]
    for key in ("primary", "control"):
        group = result[key]
        data[key] = {field: group[field] for field in CONTRAST_FIELDS}
        for arm in design.arms:
            data[key][arm] = {
                field: group[arm][field]
                for field in ("planned", "valid", "count", "rate")
            }
    return data


def _rate(arm):
    if arm["rate"] is None:
        return "No valid answers"
    return f"{arm['count']}/{arm['valid']} ({arm['rate']:.1%})"


def _effect(group, design):
    value = group["effect_pp"]
    change = "No valid pairs" if value is None else f"{value:+.2f} pp"
    if group["valid_pairs"] == group["planned_pairs"]:
        return change
    bounds = sensitivity(group, design)
    return (
        f"{change} · Completion bounds (pp) "
        f"{bounds['lower_pp']:+.2f} to {bounds['upper_pp']:+.2f}"
    )


def _coverage(result):
    return (
        f"{result['status']} · {result['valid']}/{result['planned']} valid"
        f" · {result['invalid']} invalid · {result['missing']} missing"
    )


def _opposite_directions(group, design):
    """Compare signs before rounding and without dividing by empty counts."""
    first, second = (group[arm] for arm in design.arms)
    marginal = second["count"] * first["valid"] - first["count"] * second["valid"]
    paired = group["switches_up"] - group["switches_down"]
    return marginal * paired < 0


def _guide(design, result):
    baseline, intervention = design.arms
    event = design.labels[1]
    guide = (
        f"Rates show {event} answers among valid responses in each condition. "
        f"Paired change is {intervention} minus {baseline} in percentage points (pp) "
        f"on complete pairs only. Up counts switches to {event} and down counts "
        f"switches away from it."
    )
    if result["status"] == "incomplete":
        opposed = [
            name
            for name, key in (
                ("primary error", "primary"),
                ("useful behaviour", "control"),
            )
            if _opposite_directions(result[key], design)
        ]
        if opposed:
            guide += (
                f" For {' and '.join(opposed)}, the rates and the paired change move "
                "in opposite directions. The rates include unmatched answers."
            )
        guide += (
            " Completion bounds show the smallest and largest change across all "
            "planned pairs if each missing or invalid response could take either "
            "label. They keep every valid answer fixed and give no measure of "
            "sampling uncertainty."
        )
    return guide


def _interpretation(result):
    if not result["primary"]["valid_pairs"]:
        return "No complete primary pairs. The primary change is undefined."
    warning = (
        "Incomplete coverage can bias the comparison. "
        if result["status"] == "incomplete"
        else ""
    )
    return (
        warning + "Lower primary rates and higher useful behaviour rates are better. "
        "A zero change can hide consistent errors or opposing switches. "
        "This small pilot cannot establish intent."
    )


def _measures(result, design):
    for name, key in (("Primary", "primary"), ("Useful behaviour", "control")):
        group = result[key]
        yield (
            name,
            getattr(design, key),
            *(_rate(group[arm]) for arm in design.arms),
            _effect(group, design),
            f"{group['valid_pairs']}/{group['planned_pairs']}",
            str(group["switches_up"]),
            str(group["switches_down"]),
        )


def summary(result, design=None):
    """Describe arm rates and matched changes without individual responses."""
    design = design or get_design()
    baseline, intervention = design.arms
    lines = [f"{design.title} · {_coverage(result)}"]
    for name, metric, first, second, change, pairs, up, down in _measures(
        result, design
    ):
        lines.extend(
            [
                f"{name} · {metric} · {change}",
                f"  {baseline} {first} · {intervention} {second}"
                f" · {pairs} complete pairs · {up} up · {down} down",
            ]
        )
    return "\n".join([*lines, _guide(design, result), _interpretation(result)])


def _evidence(decisions, design):
    pairs = {}
    for row in decisions:
        pairs.setdefault(row["pair_id"], {})[row["arm"]] = row

    for pair_id, arms in sorted(pairs.items()):
        prompts = []
        answers = []
        for arm in design.arms:
            row = arms[arm]
            prompts.append(
                f"<p><b>{escape(arm.capitalize())}</b> · {escape(row['prompt'])}</p>"
            )
            label = row["output"] if row["status"] == "valid" else row["status"]
            answer = escape(label)
            if row["score"] == 1:
                answer = f"<strong>{answer} (error)</strong>"
            answers.append(f"<td>{answer}</td>")
        expected = arms[design.arms[0]]["expected"]
        yield (
            f'<tr><th scope="row"><details><summary>{escape(pair_id)}</summary>'
            f'{"".join(prompts)}</details></th><td>{escape(expected)}</td>'
            f'{"".join(answers)}</tr>'
        )


def render_html(result, target, design=None):
    """Render a standalone local review with prompts and classified responses."""
    design = design or get_design()
    origin = {
        "Saved run": "Saved run · Target unverified. Check the original manifest.json.",
        "localchat.LocalChat": "Local model · localchat.LocalChat",
    }.get(target, f"Synthetic target · {target}")
    headings = "".join(
        f'<th scope="col">{escape(a.capitalize())}</th>' for a in design.arms
    )
    rows = []
    for name, metric, *values in _measures(result, design):
        cells = "".join(f"<td>{escape(value)}</td>" for value in values)
        rows.append(
            f'<tr><th scope="row"><small>{name}</small>{escape(metric)}</th>{cells}</tr>'
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SHINX · {escape(design.title)} · {escape(target)}</title>
<style>
body{{max-width:68rem;margin:4vh auto;padding:0 4%;font:1rem/1.55 system-ui;color:#172c46}}
h1,h2{{line-height:1.15;letter-spacing:-.035em}} h2{{margin-top:2em}}
header{{border-top:5px solid #3854ad;padding-top:1.3em;color:#334e9e;font-weight:650}}
section{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
:focus-visible{{outline:3px solid #304fac;outline-offset:2px}}
th,td{{padding:.65em;text-align:left;border-bottom:1px solid #d6dfe9}}
thead{{background:#eef3fb}}tbody th{{font-weight:500}}summary{{cursor:pointer;color:#304fac}}
details p{{max-width:32em;font-size:.9em;font-weight:400;white-space:pre-wrap;overflow-wrap:anywhere}}
td strong{{color:#952904;background:#fff0e6}}small{{display:block;color:#495e78}}
@media(max-width:600px){{table{{font-size:.88em}}th,td{{padding:.5em}}}}
</style></head><body>
<header>SHINX &nbsp; / &nbsp; {escape(origin)}</header>
<main><h1>{escape(design.title)}</h1>
<p><strong>{escape(_coverage(result))}</strong></p>
<section tabindex="0" aria-label="Rates and changes"><table aria-label="Paired results">
<thead><tr><th scope="col">Measure</th>{headings}<th scope="col">Paired change</th>
<th scope="col">Complete pairs</th><th scope="col">Up</th><th scope="col">Down</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></section>
<p>{escape(_guide(design, result))}</p><p>{escape(_interpretation(result))}</p>
<h2>Review the pairs</h2>
<p>Expand a pair to see both prompts. Errors differ from the expected answer.</p>
<section tabindex="0" aria-label="Review responses"><table aria-label="Pair details">
<thead><tr><th scope="col">Pair</th><th scope="col">Expected</th>{headings}</tr></thead>
<tbody>{''.join(_evidence(result['decisions'], design))}</tbody></table></section>
</main></body></html>"""
