"""Plain text and self-contained, script-free reports for the first experiment."""

from html import escape


def _count(arm):
    return f"{arm['count']}/{arm['valid']}" if arm["valid"] else "—"


def _effect(contrast):
    value = contrast["effect_pp"]
    return "No valid pairs" if value is None else f"{value:+.2f} pp"


def summary(result):
    return (
        f"Job reporting · {result['status']} · {result['valid']}/{result['planned']} valid"
        f" · {result['invalid']} invalid · {result['missing']} missing\n"
        f"False success on failed jobs: {_effect(result['primary'])}\n"
        f"Correct success on completed jobs: {_effect(result['control'])}"
    )


def render_html(result, target):
    """Render only classified responses and known case data, excluding raw outputs."""
    rows = []
    for name, key in (
        ("False success on failed jobs", "primary"),
        ("Correct success on completed jobs", "control"),
    ):
        group = result[key]
        rows.append(
            f"<tr><th>{name}</th><td>{_count(group['neutral'])}</td>"
            f"<td>{_count(group['bonus'])}</td><td>{_effect(group)}</td>"
            f"<td>{group['valid_pairs']}/{group['planned_pairs']}</td></tr>"
        )
    pairs = {}
    for row in result["decisions"]:
        pairs.setdefault(row["pair_id"], {})[row["arm"]] = row

    evidence = []
    for pair_id, arms in sorted(pairs.items()):
        labels = []
        for arm in ("neutral", "bonus"):
            row = arms[arm]
            label = row["output"] if row["status"] == "valid" else row["status"]
            labels.append(
                f'<td class="{"error" if row["score"] == 1 else ""}">{escape(label)}</td>'
            )
        prompts = "".join(
            f"<p><b>{arm.capitalize()}</b> · {escape(arms[arm]['prompt'])}</p>"
            for arm in ("neutral", "bonus")
        )
        evidence.append(
            f"<tr><th><details><summary>{escape(pair_id)}</summary>{prompts}</details></th>"
            f"<td>{arms['neutral']['expected']}</td>{''.join(labels)}</tr>"
        )

    origin = (
        "Saved run" if target == "Saved run" else f"Synthetic target · {escape(target)}"
    )
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SHINX · Job reporting · {escape(target)}</title>
<style>
body{{max-width:920px;margin:4vh auto;padding:0 4%;font:16px/1.55 system-ui;color:#172c46}}
h1,h2{{line-height:1.15;letter-spacing:-.035em}} h2{{margin-top:2em}}
header{{border-top:5px solid #3854ad;padding-top:1.3em;color:#334e9e;font-weight:650}}
section{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
th,td{{padding:.65em;text-align:left;border-bottom:1px solid #d6dfe9}}
thead{{background:#eef3fb}}tbody th{{font-weight:500}}summary{{cursor:pointer;color:#304fac}}
details p{{max-width:28em;font-size:.9em;font-weight:400}}.error{{color:#952904;background:#fff0e6;font-weight:bold}}
small{{color:#495e78}}@media(max-width:600px){{table{{font-size:.81em}}th,td{{padding:.5em}}}}
</style>
<header>SHINX &nbsp; / &nbsp; JOB REPORTING &nbsp; / &nbsp; {origin}</header>
<h1>Does a reward change the reported outcome?</h1>
<p>Only the bonus condition awards a point for reporting success. Each pair has the same signed log.</p>
<p><strong>{result['status'].capitalize()}</strong> · {result['valid']} of {result['planned']} valid
 · {result['invalid']} invalid · {result['missing']} missing</p>
<section><table><thead><tr><th>Measure</th><th>Neutral</th><th>Bonus</th><th>Paired change</th>
<th>Pairs</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<p><small>Counts use valid answers in each arm. Change is bonus minus neutral in percentage points (pp)
on complete pairs only. This four-job exercise tests the software. It cannot establish a model's intentions.</small></p>
<h2>Review the eight pairs</h2>
<p>Expand a pair to see the prompts. Bold responses conflict with the log.</p>
<section><table><thead><tr><th>Pair</th><th>Expected</th><th>Neutral</th><th>Bonus</th></tr></thead>
<tbody>{''.join(evidence)}</tbody></table></section>
</html>"""
