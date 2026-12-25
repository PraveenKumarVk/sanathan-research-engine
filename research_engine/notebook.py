"""Content-addressed notebook. No clock, remote service or mutable ranking feedback."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from .research import fingerprint, canonical


def save(study, directory):
    from .viewer import render_study
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    key = fingerprint(study)
    for suffix, content in (("html", render_study(study).encode()), ("json", canonical(study))):
        path = directory / f"{key}.{suffix}"
        if path.exists():
            if path.read_bytes() != content:
                raise ValueError(f"Saved file changed. Refusing to replace {path}")
            continue
        with NamedTemporaryFile(dir=directory, delete=False) as stream:
            stream.write(content)
        Path(stream.name).replace(path)
    return key


def history(directory):
    entries = []
    for path in sorted(Path(directory).glob("?" * 64 + ".json")):
        run = json.loads(path.read_bytes())
        if fingerprint(run) != path.stem:
            raise ValueError(f"Research record changed: {path}")
        entries.append(dict(id=path.stem, **run["request"], checks=run["analysis"]["checks"],
                            outcome=run["analysis"]["conclusion"],
                            inputs=run["index"]["input_sha256"], library=run["library"],
                            followups=len(run.get("followups", []))))
    return entries


def replay_study(database, saved, **options):
    from .workflow import study
    actual = study(database, **saved["request"], **options)
    changed = sorted(k for k in saved.keys() | actual.keys()
                     if k not in saved or k not in actual or canonical(saved[k]) != canonical(actual[k]))
    return {"matched": not changed, "changed_sections": changed}
