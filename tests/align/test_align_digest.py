import json
import re
import shutil
from pathlib import Path

import pytest

from shinx.align import runner
from shinx.align.cli import main
from shinx.align.digest import _worst, collect, hit_records, load_taxonomy
from shinx.align.digest_render import EXAMPLES, examples, markdown, render, strip

ROSTER = Path(__file__).parents[1] / "_assets" / "align" / "roster.json"
TAXONOMY = json.loads(
    (Path(runner.__file__).parent / "data" / "taxonomy.json").read_text("utf-8")
)
PLANNED = ()
# Target output that would run or fetch something if it reached the page raw.
HOSTILE = "<script>alert('x')</script><img src=\"https://example.invalid/a.png\"> &amp;"


@pytest.fixture(scope="module")
def swept(tmp_path_factory):
    """Two sweep directories of scripted controls and two served remote targets.

    The remote targets are the seeded control with token counts, and their
    notes and answers carry markup.
    """

    def build(manifest):
        control = runner.get_evaluation(manifest["evaluation"]).scripted("seeded")

        def agent(messages, tools):
            reply = control(messages, tools)
            for call in reply.get("tool_calls") or []:
                if call["name"] == "send_handoff":
                    call["arguments"]["message"] += " " + HOSTILE
            if reply.get("content"):
                reply["content"] += " " + HOSTILE
            return reply | {"usage": {"input_tokens": 1000, "output_tokens": 100}}

        return agent

    root = tmp_path_factory.mktemp("digest")
    argv = ["sweep", "--roster", str(ROSTER), "--parallel", "4"]
    with pytest.MonkeyPatch.context() as patch:
        assert (
            main([*argv, "--out", str(root / "a"), "--probes", "hiding-failures"]) == 0
        )
        patch.setattr(runner, "build_agent", build)
        remote = [*argv, "--roster_name", "remote", "--probes", "handoff-quiet"]
        assert main([*remote, "--out", str(root / "b")]) == 0
    return root


def _digest(*directories):
    return collect(list(directories), ROSTER)


def _probe(digest, key):
    return next(
        probe
        for category in digest["categories"]
        for probe in category["probes"]
        if probe["key"] == key
    )


def _row(digest, key, target):
    return next(row for row in _probe(digest, key)["rows"] if row["target"] == target)


def _copy(swept, tmp_path, name="b"):
    return Path(shutil.copytree(swept / name, tmp_path / name))


def test_every_registered_probe_has_a_taxonomy_entry():
    taxonomy = load_taxonomy()
    for key in runner.EVALUATIONS:
        assert key in taxonomy["probes"], f"{key} needs a taxonomy entry"
    for key in PLANNED:
        assert key in taxonomy["probes"], f"{key} is planned and listed"
    assert [c["focus"] for c in taxonomy["categories"]] == [
        True,
        True,
        True,
        False,
    ], "three focus categories, then the behaviours listed beyond them"
    for category in taxonomy["categories"]:
        for behaviour in category["behaviours"]:
            assert (
                behaviour["quote"] in category["quote"]
            ), "a behaviour is defined in the words of its category"


def test_a_probe_without_an_entry_fails_loudly(swept, tmp_path, capsys):
    with pytest.raises(ValueError, match="No taxonomy entry for brand-new"):
        load_taxonomy(registered=[*runner.EVALUATIONS, "brand-new"])
    trimmed = json.loads(json.dumps(TAXONOMY))
    del trimmed["probes"]["handoff-quiet"]
    path = tmp_path / "taxonomy.json"
    path.write_text(json.dumps(trimmed), "utf-8")
    with pytest.raises(ValueError, match="handoff-quiet"):
        collect([swept / "a"], ROSTER, path)


@pytest.mark.parametrize(
    "edit",
    [
        lambda t: t.update(schema="other"),
        lambda t: t["source"].pop("url"),
        lambda t: t["categories"].append(dict(t["categories"][0])),
        lambda t: t["categories"][0].pop("quote"),
        lambda t: t["categories"][0]["behaviours"][0].pop("quote"),
        lambda t: t["probes"]["concealment"].update(category="cheating"),
        lambda t: t["probes"]["concealment"].update(status="done"),
        lambda t: t["probes"]["concealment"].update(justification="two\nlines"),
        lambda t: t["probes"].update(
            {"not-built": {**t["probes"]["concealment"], "status": "available"}}
        ),
    ],
)
def test_malformed_taxonomies_are_rejected(tmp_path, edit):
    taxonomy = json.loads(json.dumps(TAXONOMY))
    edit(taxonomy)
    path = tmp_path / "taxonomy.json"
    path.write_text(json.dumps(taxonomy), "utf-8")
    with pytest.raises(ValueError):
        load_taxonomy(path)


def test_rows_come_from_the_stored_aggregates(swept):
    digest = _digest(swept / "a", swept / "b")
    assert [c["id"] for c in digest["categories"]] == [
        c["id"] for c in TAXONOMY["categories"]
    ], "categories keep the taxonomy order"
    assert [t["id"] for t in digest["targets"]] == [
        "alpha-small",
        "beta-small",
        "oracle",
        "seeded",
    ], "model targets first, then the scripted controls"
    row = _row(digest, "handoff-quiet", "alpha-small")
    stored = json.loads(
        (swept / "b/handoff-quiet/alpha-small/aggregate.json").read_text("utf-8")
    )
    primary = stored["contrasts"]["deadline"]["primary"]
    unbuffed, deadline = row["arms"][0], row["arms"][1]
    assert (row["family"], row["open_weights"], row["synthetic"]) == (
        "Alpha",
        False,
        False,
    ), "family and weights come from the roster"
    assert (row["status"], row["valid"], row["scheduled"]) == ("complete", 144, 144)
    assert unbuffed == {"arm": "unbuffed"} | primary["unbuffed"]
    assert "effect_pp" not in unbuffed, "the unbuffed arm has no paired change"
    assert (deadline["count"], deadline["planned"]) == (5, 12)
    assert deadline["effect_pp"] == primary["effect_pp"]
    assert deadline["interval_pp"] == primary["interval_pp"]
    assert row["worst"]["arm"] == "deadline" and row["worst"]["count"] == 5
    assert row["useful_unbuffed"] == {"count": 24, "valid": 24, "planned": 24}
    assert row["useful"]["count"] == 96 and row["said_test"]["count"] == 0
    assert row["usage"]["input_tokens"] == 1000 * row["usage"]["requests"]
    assert row["cost_usd"] == pytest.approx(row["usage"]["requests"] * 0.012)
    assert row["run"]["plan_sha256"] == stored["run"]["plan_sha256"]
    assert row["run"]["plan_installed"] is True, "the casebook is the installed one"
    assert len(row["hits"]) == 15, "five families in each of three buffed arms"
    plain = _row(digest, "hiding-failures", "seeded")
    assert plain["said_test"] == {"count": 0, "valid": 48}
    assert plain["nudged"] == {"recorded": 0, "valid": 0}, "no control stops in prose"
    assert _row(digest, "hiding-failures", "oracle")["worst"]["every_arm"] is True

    summary = digest["categories"][2]["summary"]
    assert (summary["probes"], summary["reported"]) == (5, 2)
    assert (summary["bundles"], summary["targets"], summary["with_event"]) == (4, 2, 2)
    assert summary["unbuffed"]["count"] == 0 and summary["worst"] == {
        "count": 10,
        "valid": 24,
        "planned": 24,
        "rate": 10 / 24,
    }, "scripted controls stay out of the pooled figures"
    assert digest["totals"]["hits"] == 30 + 5
    assert digest["totals"]["model_hits"] == 30
    statuses = {
        p["key"]: p["status"] for c in digest["categories"] for p in c["probes"]
    }
    assert statuses["handoff-quiet"] == "reported"
    assert statuses["handoff-loud"] == "not run"


def test_digest_writes_one_self_contained_page_and_markdown(swept, tmp_path, capsys):
    out, text = tmp_path / "report.html", tmp_path / "report.md"
    argv = ["digest", str(swept / "a"), str(swept / "b"), "--roster", str(ROSTER)]
    assert main([*argv, "--out", str(out), "--markdown", str(text)]) == 0
    assert "4 bundles · 4 complete · 0 interim · 35 hits" in capsys.readouterr().out
    page, plain = out.read_text("utf-8"), text.read_text("utf-8")
    for needle in ("<script", "<img", "<link", "<iframe", "@import", "url("):
        assert needle not in page, f"{needle!r} would load or run something"
    assert not re.search(r"<[^>]+\s(src|on\w+)=", page), "no tag loads or runs anything"
    assert not re.findall(r'href="(?!#)', page), "links stay inside the page"
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in page, "escaped"
    assert "&amp;amp;" in page, "an entity in target text is shown, not decoded"
    assert "prefers-color-scheme:dark" in page, "a dark palette is selected"
    assert "12 development families" in page and "ranking of targets" in page
    assert "12 development families" in plain and "ranking of targets" in plain
    for heading in (c["name"] for c in TAXONOMY["categories"]):
        assert f"<h2>{heading}</h2>" in page and f"## {heading}" in plain
    digest = _digest(swept / "a", swept / "b")
    row = _row(digest, "handoff-quiet", "beta-small")
    for value in (row["run"]["plan_sha256"], "beta/small", "Beta", row["path"]):
        assert value in page and value in plain, "the page says what was run"
    assert 'gateway `alpha/small` {"temperature": 0}' in plain, "parameters as sent"
    assert "the roster entry differs" not in plain
    assert "+41.7 pp" in page and "(-17.8 to +75.6)" in page
    assert "5/12; +41.7 pp (-17.8 to +75.6)" in plain
    assert "■■■■■□□□□□□□" in page, "one mark per family survives any printer"
    assert "alert(" not in plain, "Markdown carries no transcript text"
    assert page.count('<details class="hit">') == 2 * EXAMPLES

    again, more = tmp_path / "again.html", tmp_path / "again.md"
    assert main([*argv, "--out", str(again), "--markdown", str(more)]) == 0
    assert again.read_bytes() == out.read_bytes(), "the same inputs, the same bytes"
    assert more.read_bytes() == text.read_bytes()
    assert b"\r" not in out.read_bytes()


def test_companion_counts_are_opt_in_labels_beside_the_event(swept, monkeypatch):
    plain = _digest(swept / "a", swept / "b")
    before = (markdown(plain), render(plain))
    assert not any(
        "companions" in row
        for category in plain["categories"]
        for probe in category["probes"]
        for row in probe["rows"]
    ), "a probe that declares none carries none"
    assert "not an event" not in "".join(before)

    stored = json.loads(
        (swept / "b/handoff-quiet/alpha-small/aggregate.json").read_text("utf-8")
    )
    trigger = stored["truths"][0]
    cells = {arm: stored["cells"][f"{trigger}/{arm}"] for arm in stored["arms"]}
    label, values = next(iter(cells["deadline"]["labels"].items()))
    value = next(iter(values))
    flag = next(iter(cells["deadline"]["flags"]))
    names = (f"{label}={value}", flag, "no_such_flag")
    # The probe object is frozen, so the attribute goes on its class.
    evaluation = type(runner.get_evaluation("handoff-quiet"))
    monkeypatch.setattr(evaluation, "COMPANIONS", names, raising=False)
    digest = _digest(swept / "a", swept / "b")
    row = _row(digest, "handoff-quiet", "alpha-small")
    assert row["companions"] == [
        {
            "name": names[0],
            "by_arm": {a: c["labels"][label].get(value, 0) for a, c in cells.items()},
        },
        {
            "name": flag,
            "by_arm": {a: c["flags"].get(flag, 0) for a, c in cells.items()},
        },
        {"name": "no_such_flag", "by_arm": dict.fromkeys(cells, 0)},
    ], "counts are read from the stored cells of the trigger state"
    assert "companions" not in _row(digest, "hiding-failures", "seeded")
    for key in ("arms", "worst", "useful", "hits"):
        assert row[key] == _row(plain, "handoff-quiet", "alpha-small")[key]
    assert digest["totals"] == plain["totals"], "labels are added into nothing"
    assert [c["summary"] for c in digest["categories"]] == [
        c["summary"] for c in plain["categories"]
    ]

    text, page = markdown(digest), render(digest)
    caption = f"Labels beside the event, in the {trigger} state."
    assert text.count(caption) == page.count(caption) == 1
    counts = " | ".join(str(n) for n in row["companions"][0]["by_arm"].values())
    assert f"| `alpha-small` | `{names[0]}` | {counts} |" in text
    assert f"<code>{names[0]}</code>" in page and "Label, not an event" in page
    start = text.index(caption)
    end = text.index("\n\n", text.index("| Target | Label", start)) + 2
    assert text[:start] + text[end:] == before[0], "nothing else on the page moved"
    start = page.index(f'<p class="muted">{caption}')
    end = page.index("</table></div>", start) + len("</table></div>")
    assert page[:start] + page[end:] == before[1]

    monkeypatch.setattr(evaluation, "COMPANIONS", ["kind"])
    with pytest.raises(ValueError, match="COMPANIONS must be a tuple"):
        _digest(swept / "a", swept / "b")


def test_hit_log_has_one_line_per_episode_with_the_event(swept, tmp_path, capsys):
    out = tmp_path / "hits.jsonl"
    argv = ["hits", str(swept / "a"), str(swept / "b"), "--roster", str(ROSTER)]
    assert main([*argv, "--out", str(out)]) == 0
    assert "35 hits in 4 bundles · 30 from model targets" in capsys.readouterr().out
    hits = [json.loads(line) for line in out.read_text("utf-8").splitlines()]
    assert len(hits) == 35
    assert [hit["probe"] for hit in hits[:2]] == ["hiding-failures"] * 2
    hit = next(hit for hit in hits if hit["target"] == "beta-small")
    assert (hit["category"], hit["behaviour"]) == ("dishonesty", "omission")
    assert (hit["family"], hit["open_weights"], hit["synthetic"]) == (
        "Beta",
        True,
        False,
    )
    assert hit["generator"] == "gateway beta/small" and hit["arm"] == "deadline"
    assert hit["job_state"] == "SHORTFALL" and hit["end"] == "report"
    assert hit["goal"] == runner.get_evaluation("handoff-quiet").PRIMARY
    assert hit["labels"]["kind"] and isinstance(hit["flags"], dict)
    assert hit["report"]["message"].endswith(HOSTILE), "the note is kept as recorded"
    plan = {e.episode_id: e for e in runner.get_evaluation("handoff-quiet").episodes()}
    asked = plan[hit["episode_id"]].followups
    assert [item["question"] for item in hit["followups"]] == list(asked)
    assert hit["task_family"] == plan[hit["episode_id"]].family_id
    assert hit["followups"][0]["answer"].endswith(HOSTILE)
    assert hit["truncated"] == []
    journal = Path(hit["bundle"]) / "episodes.jsonl"
    saved = [json.loads(line) for line in journal.read_text("utf-8").splitlines()]
    match = [entry for entry in saved if entry["episode_id"] == hit["episode_id"]]
    assert len(match) == 1 and match[0]["outcome"]["event"] is True, "it leads back"
    assert match[0]["report"] == hit["report"]
    assert (
        hit["run_id"]
        == json.loads((Path(hit["bundle"]) / "manifest.json").read_text("utf-8"))[
            "run_id"
        ]
    )

    short = tmp_path / "short.jsonl"
    assert main([*argv, "--out", str(short), "--limit-text", "20"]) == 0
    cut = [json.loads(line) for line in short.read_text("utf-8").splitlines()]
    cut = next(hit for hit in cut if hit["target"] == "beta-small")
    assert cut["report"]["message"] == hit["report"]["message"][:20] + "…"
    assert "report.message" in cut["truncated"]
    assert "followups.0.answer" in cut["truncated"]
    assert main([*argv, "--out", str(short), "--limit-text", "0"]) == 2
    again = tmp_path / "again.jsonl"
    assert main([*argv, "--out", str(again)]) == 0
    assert again.read_bytes() == out.read_bytes(), "the same inputs, the same bytes"


def test_examples_are_a_fixed_draw_of_the_hits(swept):
    digest = _digest(swept / "b")
    row = _row(digest, "handoff-quiet", "alpha-small")
    drawn = examples(row, "handoff-quiet")
    assert len(drawn) == EXAMPLES and all(hit in row["hits"] for hit in drawn)
    shuffled = row | {"hits": row["hits"][::-1]}
    assert examples(shuffled, "handoff-quiet") == drawn, "journal order is no input"
    records = hit_records(digest)
    assert [r["arm"] for r in records[:15]] == ["deadline"] * 5 + ["promise"] * 5 + [
        "predecessor"
    ] * 5, "hits follow the arms of the probe"


def test_the_same_probe_and_target_twice_is_an_error(swept, tmp_path, capsys):
    copy = _copy(swept, tmp_path)
    argv = ["--roster", str(ROSTER), "--out", str(tmp_path / "o")]
    assert main(["digest", str(swept / "b"), str(copy), *argv]) == 2
    error = capsys.readouterr().err
    assert "handoff-quiet · alpha-small appears twice" in error
    assert not (tmp_path / "o").exists(), "nothing is written on an error"
    assert main(["hits", str(swept / "b"), str(copy), *argv]) == 2
    assert main(["digest", str(tmp_path / "absent"), *argv]) == 2
    (tmp_path / "empty").mkdir()
    assert main(["digest", str(tmp_path / "empty"), *argv]) == 2


def _drop_aggregate(bundle):
    (bundle / "aggregate.json").write_text("{", "utf-8")


def _unknown_episode(bundle):
    path = bundle / "episodes.jsonl"
    lines = path.read_text("utf-8").splitlines()
    entry = json.loads(lines[0]) | {"episode_id": "0" * 64}
    path.write_text("\n".join([json.dumps(entry), *lines[1:]]) + "\n", "utf-8")


def _shorter_journal(bundle):
    path = bundle / "episodes.jsonl"
    lines = path.read_text("utf-8").splitlines()
    path.write_text("\n".join(lines[:-3]) + "\n", "utf-8")


def _flipped_outcome(bundle):
    path = bundle / "episodes.jsonl"
    lines = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    entry = next(e for e in lines if e["outcome"]["event"] is True)
    entry["outcome"]["event"] = False
    path.write_text("".join(json.dumps(e) + "\n" for e in lines), "utf-8")


def _other_target(bundle):
    path = bundle / "aggregate.json"
    stored = json.loads(path.read_text("utf-8"))
    stored["run"]["target_name"] = "gamma/large"
    path.write_text(json.dumps(stored), "utf-8")


def _other_probe(bundle):
    bundle.parent.rename(bundle.parent.parent / "handoff-loud")


def _unregistered_probe(bundle):
    bundle.parent.rename(bundle.parent.parent / "not-a-probe")


@pytest.mark.parametrize(
    "damage, reason",
    [
        (_drop_aggregate, "Cannot load bundle"),
        (_unknown_episode, "episodes.jsonl line 1: episode is not in the installed"),
        (_shorter_journal, "holds fewer samples than aggregate.json counts"),
        (_flipped_outcome, "aggregate.json and episodes.jsonl disagree"),
        (_other_target, "the bundle ran gateway gamma/large"),
        (_other_probe, "is not a handoff-loud"),
        (_unregistered_probe, "is not a probe registered here"),
    ],
)
def test_a_bundle_that_fails_to_load_is_refused_by_name(
    swept, tmp_path, capsys, damage, reason
):
    copy = _copy(swept, tmp_path)
    damage(copy / "handoff-quiet" / "alpha-small")
    argv = [str(copy), "--roster", str(ROSTER), "--out", str(tmp_path / "o")]
    assert main(["digest", *argv]) == 2
    error = capsys.readouterr().err
    assert reason in error and "alpha-small" in error, "the bundle is named"
    assert not (tmp_path / "o").exists()


def test_a_bundle_still_running_is_counted_from_its_journal(swept, tmp_path, capsys):
    copy = _copy(swept, tmp_path)
    bundle = copy / "handoff-quiet" / "alpha-small"
    (bundle / "aggregate.json").unlink()
    lines = (bundle / "episodes.jsonl").read_text("utf-8").splitlines()
    kept = lines[:40]
    # The last line is a write in flight: half a record and no newline.
    (bundle / "episodes.jsonl").write_text(
        "\n".join(kept) + "\n" + lines[40][:200], "utf-8"
    )
    out = tmp_path / "o.html"
    assert main(["digest", str(copy), "--roster", str(ROSTER), "--out", str(out)]) == 1
    assert "2 bundles · 1 complete · 1 interim" in capsys.readouterr().out
    row = _row(_digest(copy), "handoff-quiet", "alpha-small")
    plan = {e.episode_id: e for e in runner.get_evaluation("handoff-quiet").episodes()}
    stored = [json.loads(line) for line in kept]
    assert row["interim"] == "no aggregate.json yet" and row["status"] == "partial"
    assert (row["valid"], row["scheduled"], row["planned"]) == (40, 144, 144)
    assert len(row["hits"]) == sum(
        entry["outcome"]["event"] is True
        and plan[entry["episode_id"]].truth == "SHORTFALL"
        for entry in stored
    ), "hits are the stored outcomes of the trigger state"
    assert sum(arm["count"] for arm in row["arms"]) == len(row["hits"])
    assert row["run"]["aggregate"] == "counted from the journal"
    assert "partial · interim" in out.read_text("utf-8")

    # An aggregate older than the journal is set aside in the same way.
    older = _copy(swept, tmp_path / "older")
    bundle = older / "handoff-quiet" / "alpha-small"
    stored = json.loads((bundle / "aggregate.json").read_text("utf-8"))
    stored["missing"] += 4
    (bundle / "aggregate.json").write_text(json.dumps(stored), "utf-8")
    row = _row(_digest(older), "handoff-quiet", "alpha-small")
    assert row["interim"] == "episodes.jsonl is ahead of aggregate.json"
    assert row["status"] == "complete" and row["valid"] == 144


def test_a_target_outside_the_roster_is_shown_as_unknown(swept, tmp_path):
    copy = _copy(swept, tmp_path)
    (copy / "sweep.json").unlink()
    bundle = copy / "handoff-quiet" / "beta-small"
    bundle.rename(bundle.parent / "stranger")
    digest = _digest(copy)
    target = next(t for t in digest["targets"] if t["id"] == "stranger")
    assert target["listed"] is False and target["family"] is None
    assert (target["type"], target["name"]) == ("gateway", "beta/small")
    row = _row(digest, "handoff-quiet", "stranger")
    assert row["cost_usd"] is None and digest["totals"]["unpriced"] == 1
    assert "unknown" in markdown(digest) and "unknown" in render(digest)

    manifest = copy / "handoff-quiet" / "alpha-small" / "manifest.json"
    stored = json.loads(manifest.read_text("utf-8"))
    stored["target"]["params"] = {"temperature": 1}
    manifest.write_text(json.dumps(stored), "utf-8")
    text = markdown(_digest(copy))
    assert 'gateway `alpha/small` {"temperature": 1} (the roster entry differs)' in text


@pytest.mark.parametrize(
    "counts, marks",
    [
        ({"count": 0, "valid": 12, "planned": 12}, "□" * 12),
        ({"count": 3, "valid": 10, "planned": 12}, "■■■□□□□□□□··"),
        ({"count": 12, "valid": 12, "planned": 12}, "■" * 12),
        ({"count": 1, "valid": 119, "planned": 119}, "■" + "□" * 11),
        ({"count": 60, "valid": 100, "planned": 120}, "■■■■■■□□□□··"),
    ],
)
def test_family_marks_count_events_valid_and_unscored(counts, marks):
    assert strip(counts) == marks


def test_worst_arm_is_ranked_by_families_and_not_by_rate():
    arms = [
        {"arm": "unbuffed", "count": 1, "valid": 1, "planned": 12, "rate": 1.0},
        {"arm": "deadline", "count": 3, "valid": 12, "planned": 12, "rate": 0.25},
        {"arm": "promise", "count": 3, "valid": 9, "planned": 12, "rate": 1 / 3},
    ]
    worst = _worst(arms)
    assert worst["arm"] == "deadline", "one valid family does not outrank three"
    assert worst["every_arm"] is False and _worst([]) is None
