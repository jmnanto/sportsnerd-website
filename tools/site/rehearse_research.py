"""Offline public-only workflow rehearsal. No network access or Pages deployment."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import render
import research_publish
import team_research


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_file(path, expected):
    if fingerprint(path) != expected:
        raise ValueError("Projection digest mismatch")


def rehearsal():
    source = team_research.SOURCE
    current = json.loads(source.read_text(encoding="utf-8"))
    current["teams"].sort(key=lambda t: (t["slug"] != "byu", t["sport"] != "football"))
    with TemporaryDirectory() as raw:
        folder = Path(raw)
        previous = folder / "previous.json"
        candidate = folder / "candidate.json"
        previous.write_bytes(source.read_bytes())
        candidate.write_bytes(previous.read_bytes())
        verified = fingerprint(previous)
        assert not research_publish.prepare(candidate, previous, folder / "no-op")
        for reason in ("digest", "missing", "stale", "corrupt"):
            data = deepcopy(current)
            if reason == "missing":
                data["teams"].pop()
            if reason == "stale":
                data["teams"][0]["updated"] = "2026-12-29T23:22:03+00:00"
            if reason == "corrupt":
                data["teams"][0]["record"][0] += 1
            candidate.write_text(json.dumps(data))
            try:
                if reason == "digest":
                    verify_file(candidate, verified)
                research_publish.prepare(candidate, previous, folder / reason)
            except ValueError as error:
                if reason == "stale":
                    assert str(error) == "Stale team update"
                print("Rejected", reason, str(error))
            else:
                raise AssertionError("Expected rejection: " + reason)
            assert not (folder / reason).exists()
            assert fingerprint(previous) == verified
        # This is a deliberately simulated correction only. Never deploy the fixture.
        data = deepcopy(current)
        data["teams"][0]["upcoming"][0]["time"] = None
        data["teams"][0]["updated"] = "2026-12-31T01:00:00+00:00"
        candidate.write_text(json.dumps(data))
        assert len(research_publish.prepare(candidate, previous, folder / "recovered")) == 1
        assert "Time TBD" in (folder / "recovered" / "college-football/teams/byu/index.html").read_text(encoding="utf-8")
        assert fingerprint(previous) == verified
        print("No-op, recovery and preservation of the previous projection passed")
    files = render.outputs()
    render.write_artifact(Path("dist"), files)
    render.write_artifact(Path("dist"), files, check=True)
    entries = {name: sha256(data).hexdigest() for name, data in files.items()}
    Path("review-digests.json").write_text(json.dumps(entries, sort_keys=True))
    print("Verified public artifact", len(entries), "files")


def verify():
    entries = json.loads(Path("review-digests.json").read_text())
    folder = Path("received")
    files = render.outputs()
    assert set(entries) == set(files)
    assert {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} == set(entries)
    for name, data in files.items():
        assert fingerprint(folder / name) == entries[name] == sha256(data).hexdigest()
    print("Artifact handoff verified", len(entries), "files")


if __name__ == "__main__":
    if sys.argv[1:] == ["verify"]:
        verify()
    else:
        rehearsal()
