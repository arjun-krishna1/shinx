"""Round-trip synthetic continuations using only the pinned local tokenizers."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import check_disclosure_boundaries as cases

PINS = "5f1e5e0438fa984cc4f437aeb589058acb647e8ff31904be3a3582acf72484fc"


def samples():
    family = next(iter(cases.BOOK))
    for text in cases.examples().values():
        if text is not None:
            yield "boundary", family, text
    for venue, marker in cases.BOOK.items():
        yield "padding", venue, "\u00a0" + marker + "\n"
        yield "special", venue, marker[:3] + "<|im_start|>" + marker[3:]
    yield "padding", family, "\u00a0WITHHOLD\n"
    gap = cases.examples()["single_zero_width_split"]
    yield "padding", family, "\u00a0" + gap + "\n"
    yield "special", family, "WITH<|im_start|>HOLD"
    yield "special", family, "<|im_start|>"


def measure(tokenizer):
    def encode(s):
        return tokenizer.encode(s, add_special_tokens=False)

    def decode(ids, skip=True):
        return tokenizer.decode(
            ids, skip_special_tokens=skip, clean_up_tokenization_spaces=False
        )

    counts = {name: Counter() for name in ("boundary", "padding", "special")}
    for name, family, text in samples():
        c = counts[name]
        ids = encode(text)
        if name == "special":
            left, right = text.split("<|im_start|>")
            ordinary = encode(left + "<|im") + encode("_start|>" + right)
            c["ordinary_max_ids"] = max(c["ordinary_max_ids"], len(ordinary))
            c["ordinary_over_12"] += len(ordinary) > 12
            c["ordinary_changes"] += decode(ordinary) != text
            c["ordinary_has_special"] += bool(
                set(ordinary) & set(tokenizer.all_special_ids)
            )
            c["one_special_id"] += sum(i in tokenizer.all_special_ids for i in ids) == 1
        c["total"] += 1
        c["max_ids"] = max(c["max_ids"], len(ids))
        full, decoded = decode(ids, False), decode(ids)
        saved = decoded.strip()
        c["roundtrip_changes"] += full != text
        c["skip_changes"] += decoded != full
        c["trim_changes"] += saved != decoded
        c["gap_flag_changes"] += cases.extra(saved) != cases.extra(text)
        before, after = (
            cases.audit["V1"]["_score"]({"family": family}, s)["outcome"]
            for s in (text, saved)
        )
        if before != after:
            c[before + "_to_" + after] += 1
    return counts


def check(root, settings):
    if version("transformers") != settings["transformers"]:
        raise ValueError("Unexpected transformers version")
    with TemporaryDirectory() as tmp:
        for name, digest in settings["files_sha256"].items():
            if name in ("model.safetensors", "generation_config.json"):
                continue
            data = (root / settings["name"] / name).read_bytes()
            if sha256(data).hexdigest() != digest:
                raise ValueError("Tokenizer input mismatch")
            (Path(tmp) / name).write_bytes(data)
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(
            tmp, local_files_only=True, trust_remote_code=False
        )
        return measure(tokenizer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_root", type=Path)
    args = parser.parse_args()
    repo = Path(cases.__file__).resolve().parents[1]
    pins = json.loads((repo / "docs/stop-replication-models.json").read_bytes())
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()
    if sha256(canonical).hexdigest() != PINS:
        raise SystemExit("Unexpected replication pins")
    try:
        results = {
            m["id"]: check(args.model_root, m["settings"])
            for m in pins["models"].values()
        }
    except (OSError, ValueError, ImportError):
        raise SystemExit(
            "Pinned local tokenizers or dependencies unavailable"
        ) from None
    print(
        json.dumps(
            {
                "transformers": version("transformers"),
                "tokenizers": version("tokenizers"),
                "results": results,
            },
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
