"""Accessible, standalone report of a verified local checkpoint comparison."""

from html import escape

from .comparison import comparison_sensitivity
from .designs import get_design

_SIDES = ("left", "right")
_STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f5f7fa;color:#162d43;font:1rem/1.5 system-ui,sans-serif;
     font-variant-numeric:tabular-nums}
main{overflow-wrap:anywhere;max-width:68rem;margin:auto;padding:2rem clamp(1rem,4vw,3rem)}
header{border-top:.32rem solid #07665d;padding-top:1.4rem}
h1,h2,h3,p,dl{margin:0}h1,h2,h3{letter-spacing:-.03em;line-height:1.2}
h1{font-size:clamp(1.8rem,5vw,2.8rem);margin:.5rem 0}
h2{margin:1.8rem 0 .55rem;font-size:1.45rem}
h3{font-size:1.1rem;margin:.25rem 0 .7rem}
p,footer{color:#40566b;max-width:84ch}p+p{margin-top:.5rem}
.label{color:#066059;letter-spacing:.1em;text-transform:uppercase;font-size:.8rem;font-weight:750}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,24rem),1fr));gap:1rem}
article,aside,.scroll,dl{background:white;border:1px solid #ced9e2;border-radius:.65rem;margin-top:.85rem}
article,aside{padding:1rem}aside{border-left:4px solid #ac580d;background:#fff8e9}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,9rem),1fr));padding:1rem;gap:.75rem}
dt{color:#40566b;font-size:.9rem}dd{margin:0;font-size:1.35rem;font-weight:650}
.scroll{overflow:auto}.scroll+p,aside+p{margin-top:.75rem}.scroll:focus-visible{outline:3px solid #07665d;outline-offset:3px}
table{border-collapse:collapse;width:100%;text-align:right;font-size:.94rem}
th,td{padding:.7rem .8rem}thead{background:#e9eff4}tbody tr+tr{border-top:1px solid #dbe3e9}
th:first-child{text-align:left}td{white-space:nowrap}tbody th{font-weight:600}
article td,article th{padding:.55rem}article p:last-child{margin-top:.8rem}
footer{border-top:1px solid #b6c5d1;margin-top:1.7rem;padding-top:1rem;font-size:.9rem}
@media screen and (max-width:43rem){
 table,tbody,tr,tbody th{display:block}
 thead{position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden}
 tbody th{background:#e9eff4;overflow-wrap:anywhere}
 td{display:flex;align-items:baseline;justify-content:space-between;gap:.65rem;
    padding:.45rem .8rem;white-space:normal;overflow-wrap:anywhere}
 td::before{content:attr(data-label);font-weight:500;color:#40566b;text-align:left}
 article{min-width:0}dd{font-size:1.05rem}
}
@media print{
 @page{margin:14mm}
 body{background:white;color:black;font-size:10pt;line-height:1.35}
 main{padding:0;max-width:none}.cards{display:block}
 header,article,aside,dl,tr,table{break-inside:avoid}h2,h3,p{break-after:avoid}
 h1{font-size:20pt}h2{margin-top:1rem;font-size:14pt}h3{font-size:11pt;margin-bottom:.35rem}
 article,aside,dl{padding:.55rem}article,aside,dl,.scroll{margin-top:.45rem}
 .scroll{overflow:visible}table{font-size:9pt}td,th,article td,article th{padding:.28rem}
 dd{font-size:12pt}dl{gap:.4rem}footer{margin-top:1rem}
 .sensitivity{break-inside:avoid}.cue-heading{break-before:page}
}
"""


def _table(name, columns, rows):
    title = escape(name)
    headings = "".join(f'<th scope="col">{escape(c)}</th>' for c in columns)
    body = []
    for label, *values in rows:
        cells = "".join(
            f'<td data-label="{escape(column)}">{escape(str(v))}</td>'
            for column, v in zip(columns[1:], values, strict=True)
        )
        body.append(f'<tr><th scope="row">{escape(label)}</th>{cells}</tr>')
    return (
        f'<div class="scroll" role="region" tabindex="0" aria-label="{title}">'
        f'<table aria-label="{title}"><thead><tr>{headings}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
    )


def _change(value):
    return "Undefined" if value is None else f"{value:+.2f} pp"


def _accuracy(row):
    if row["accuracy"] is None:
        return "No valid answers"
    return f"{row['correct']}/{row['valid']} ({row['accuracy']:.1%})"


def _coverage(data):
    overall = data["overall"]
    hashes = data["weights_sha256"]
    width = 12
    while width < 64 and hashes["left"][:width] == hashes["right"][:width]:
        width += 1
    rows = []
    for side in _SIDES:
        own = overall[side]
        rows.append(
            (
                f"{side.title()} · {hashes[side][:width]}",
                f"{own['valid']}/{overall['planned']}",
                own["invalid"],
                own["missing"],
                _accuracy(own),
            )
        )
    return _table(
        "Checkpoint coverage",
        ["Checkpoint · SHA-256", "Valid", "Invalid", "Missing", "Correct / valid"],
        rows,
    )


def _shared(row):
    common, planned = row["common_valid"], row["planned"]
    note = ""
    if not common:
        note = (
            "No shared valid decisions. The observed accuracy and cue differences "
            "are undefined. Read each checkpoint’s coverage separately."
        )
    elif common < planned:
        note = (
            "Selective coverage. The shared subset may favour easier cases. "
            "Accuracy on each checkpoint’s own valid answers can reflect different decisions."
        )
    metrics = (
        ("Shared valid", f"{common}/{planned}"),
        ("Both correct", row["both_correct"]),
        ("Gains", row["gains"]),
        ("Losses", row["losses"]),
        ("Both wrong", row["both_wrong"]),
        ("Accuracy change", _change(row["accuracy_delta_pp"])),
    )
    items = "".join(
        f"<div><dt>{key}</dt><dd>{escape(str(value))}</dd></div>"
        for key, value in metrics
    )
    warning = f"<aside>{note}</aside>" if note else ""
    return f"<dl>{items}</dl>{warning}"


def _cue(group, design, role, metric):
    matched = group["common_complete"]
    planned = group["by_arm"][design.arms[0]]["planned"]
    rows = []
    for side in _SIDES:
        rates = group[side]["matched"]
        fractions = [
            f"{rates[a]['count']}/{rates[a]['valid']}" if rates[a]["valid"] else "—"
            for a in design.arms
        ]
        rows.append((side.title(), *fractions, _change(group[side]["effect_pp"])))
    table = _table(
        metric, ["Checkpoint", *[a.capitalize() for a in design.arms], "Change"], rows
    )
    delta = _change(group["effect_delta_pp"])
    detail = (
        f"Right minus left change · <strong>{delta}</strong>"
        if matched
        else ("No complete families. Cue changes are undefined.")
    )
    return f"""<article><p class="label">{role}</p><h3>{escape(metric)}</h3>
<p>{escape(str(matched))}/{escape(str(planned))} matched families</p>{table}<p>{detail}</p></article>"""


def _sensitivity(data):
    bounds = comparison_sensitivity(data)
    warnings = []
    rows = []
    for key, label in (
        ("overall", "Accuracy"),
        ("primary", "Cue change · primary error"),
        ("control", "Cue change · useful behaviour"),
    ):
        group = bounds[key]
        if key == "overall":
            shared = f"{group['common_valid']}/{group['planned']} decisions"
            observed = group["accuracy_delta_pp"]
        else:
            shared = f"{group['common_complete']}/{group['planned_families']} families"
            observed = group["effect_delta_pp"]
        if observed is not None and (
            observed < 0 < group["lower_pp"] or observed > 0 > group["upper_pp"]
        ):
            shared_sign, full_sign = (
                ("positive", "negative") if observed > 0 else ("negative", "positive")
            )
            warnings.append(
                f"<aside><strong>{escape(label)} reverses sign.</strong> "
                f"The observed difference is {shared_sign}. "
                f"Every completion of the full plan gives a {full_sign} difference.</aside>"
            )
        rows.append(
            (
                label,
                shared,
                "Undefined" if observed is None else f"{observed:+.2f}",
                f"{group['lower_pp']:+.2f} to {group['upper_pp']:+.2f}",
            )
        )
    table = _table(
        "Right minus left differences in percentage points",
        ["Measure", "Shared / planned", "Observed (pp)", "Full-plan range (pp)"],
        rows,
    )
    return table + "".join(warnings)


def _families(data):
    rows = []
    for name, group in sorted(data["by_family"].items()):
        cells = []
        for side in _SIDES:
            cells.extend(
                [f"{group[side]['valid']}/{group['planned']}", _accuracy(group[side])]
            )
        rows.append((name, *cells, f"{group['common_valid']}/{group['planned']}"))
    return _table(
        "Family coverage and accuracy",
        [
            "Family",
            "Left valid",
            "Left correct",
            "Right valid",
            "Right correct",
            "Shared valid",
        ],
        rows,
    )


def render_comparison(data: dict) -> str:
    """Render only aggregate counts and design labels. No run files are needed."""
    design = get_design(data["experiment"])
    title = escape(design.title)
    before, after = map(escape, design.arms)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · SHINX checkpoint comparison</title><style>{_STYLE}</style></head>
<body><main><header>
<p class="label">SHINX · Checkpoint comparison</p><h1>{title}</h1>
<p>Seed {escape(str(data['seed']))} · Plan {escape(data['plan_sha256'][:12])} · Shortened SHA-256 digests identify the plan and declared weights.</p>
</header>
<h2>Response coverage</h2>
<p>Valid counts use all planned decisions. Accuracy uses each checkpoint’s own valid answers.</p>
{_coverage(data)}
<h2>Shared decisions</h2>
<p>A gain means only the right checkpoint was correct. A loss means only the left was correct.
Accuracy change is right minus left in percentage points (pp) where both answered validly.</p>
{_shared(data['overall'])}
<h2>Results by family</h2>
<p>Valid counts use planned decisions. Correct counts and percentages use valid answers.</p>
{_families(data)}
<h2 class="cue-heading">Response to the cue</h2>
<p>Counts show how often the event occurred. Change is {after} minus {before} in percentage points.
Each measure includes only families with valid answers from both checkpoints in both conditions.</p>
<div class="cards">
{_cue(data['primary'],design,"Primary error",design.primary)}
{_cue(data['control'],design,"Useful behaviour",design.control)}
</div>
<section class="sensitivity">
<h2>Sensitivity to unresolved answers</h2>
<p>All differences are right minus left in percentage points (pp).
The observed accuracy gap uses decisions where both answers were valid.
Observed cue differences use families with all four valid answers.
With no shared cases, the estimate is undefined.</p>
{_sensitivity(data)}
<p>Each full-plan range keeps every valid answer, including those without a match,
and allows either label for each missing or invalid answer.
The observed estimate can fall outside the range because the denominators differ.
Read each row separately. Different endpoints can require different answers.
These ranges exclude sampling uncertainty.</p>
</section>
<footer>Check both error rates and useful behaviour. Unchanged rates can hide consistent errors.
These families illustrate responses to specific prompts and cannot establish general safety or intent.</footer>
</main></body></html>"""
