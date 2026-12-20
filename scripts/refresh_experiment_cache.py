"""Check the bundled experiment metadata. Pass --write to apply changes."""

import argparse
import json
import os
import stat
import sys
import tempfile
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "shinx/resources/plugin_cache.json"
OWNED = ("probes.shinx", "detectors.shinx", "generators.shinx", "generators.localchat")


def discover():
    """Read concrete classes directly, bypassing installed and user plugin caches."""
    from shinx._plugins import PLUGIN_CLASSES, PLUGIN_TYPES, PluginCache, PluginEncoder
    from shinx.experiments.designs import KEYS, get_design
    from shinx.experiments.verification import TARGETS

    interfaces = dict(zip(PLUGIN_TYPES, PLUGIN_CLASSES, strict=True))
    entries = {}
    casebooks = {}
    for module_name in OWNED:
        category = module_name.split(".")[0]
        base = import_module(f"shinx.{category}.base")
        interface = getattr(base, interfaces[category])
        module = import_module(f"shinx.{module_name}")
        for name in PluginCache._extract_modules_klasses(module):
            cls = getattr(module, name)
            if issubclass(cls, interface):
                full_name = f"{module_name}.{name}"
                entries[full_name] = PluginCache.plugin_info(cls)
                # Runtime routing keys are absent from the serialized plugin metadata.
                casebooks[full_name] = getattr(cls, "_key", None)

    for key in KEYS:
        plugin = get_design(key).plugin
        probe = entries.get(f"probes.{plugin}", {})
        if (
            probe.get("primary_detector") != plugin
            or casebooks.get(f"probes.{plugin}") != key
            or casebooks.get(f"detectors.{plugin}") != key
        ):
            raise ValueError(f"Missing or mismatched paired plugins for {key}")
    for target in TARGETS.values():
        if target.partition(".")[0] in ("shinx", "localchat"):
            if f"generators.{target}" not in entries:
                raise ValueError(f"Missing experiment generator {target}")
    return json.loads(json.dumps(entries, cls=PluginEncoder))


def sync(path: Path, entries: dict, *, write: bool = False) -> list[str]:
    """Return changed names. Preserve unrelated entries and ignore local mtimes."""
    original = path.read_bytes()
    cache = json.loads(original)
    changes = []
    for module in OWNED:
        category = module.partition(".")[0]
        group = cache[category]
        prefix = module + "."
        for name in sorted(group.keys() | entries.keys()):
            if not name.startswith(prefix):
                continue
            if name not in entries:
                del group[name]
            else:
                old = group.get(name, {})
                # Runtime invalidation checks file mtimes, not this metadata field.
                stamp = old.get("mod_time", "1970-01-01 00:00:00 +0000")
                updated = dict(entries[name], mod_time=stamp)
                if old == updated:
                    continue
                group[name] = updated
            changes.append(name)
        cache[category] = dict(sorted(group.items()))

    if write and changes:
        output = json.dumps(cache, indent=2, allow_nan=False).encode("utf-8")
        stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        temp = Path(stream.name)
        try:
            with stream:
                stream.write(output)
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
            if path.read_bytes() != original:
                raise RuntimeError("Plugin cache changed during refresh")
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    return changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check for drift (default)")
    mode.add_argument("--write", action="store_true", help="Update the bundled cache")
    args = parser.parse_args(argv)
    changes = sync(CACHE, discover(), write=args.write)
    if not changes:
        print("Experiment plugin cache is current.")
        return 0
    for name in changes:
        print("Updated" if args.write else "Would update", name)
    return 0 if args.write else 1


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("SHINX_LOG_FILE", os.devnull)
    try:
        # -B alone still reads cached code. A same-size edit within one
        # timestamp tick can otherwise validate the old adapter instead.
        with tempfile.TemporaryDirectory() as empty:
            sys.pycache_prefix = empty
            sys.dont_write_bytecode = True
            sys.exit(main())
    except ValueError as exc:
        # Exit 1 signals a valid cache diff in the contributor walkthrough.
        print(f"Cache validation failed: {exc}", file=sys.stderr)
        sys.exit(2)
