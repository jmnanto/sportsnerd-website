"""Prepare a complete, validated Pages artifact without replacing a known-good site."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import xml.etree.ElementTree as ET

import render
import team_research


def read(path):
    raw = path.read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Oversized public projection")
    return team_research.validate(json.loads(raw), render.research_roster())


def compare(previous, candidate):
    changed = []
    for route, team in candidate.items():
        prior = previous[route]
        complete = {s["year"] for s in team["seasons"] if s["status"] == "complete"}
        if any(s["year"] not in complete for s in prior["seasons"] if s["status"] == "complete"):
            raise ValueError("Verified historical coverage shrank")
        if team["updated"] < prior["updated"]:
            raise ValueError("Stale team update")
        content = lambda row: {k: v for k, v in row.items() if k != "updated"}
        if content(prior) == content(team):
            team["updated"] = prior["updated"]
        elif team["updated"] == prior["updated"]:
            raise ValueError("Conflicting data for an existing verification time")
        else:
            changed.append(route)
    return changed


def prepare(source, previous, target):
    before, candidate = read(previous), read(source)
    changes = compare(before, candidate)
    if not changes:
        return []
    if target.exists():
        raise ValueError("Use a fresh staging directory")
    with TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp)
        data = folder / "projection.json"
        data.write_text(json.dumps({"schema": 1, "teams": list(candidate.values())}), encoding="utf-8")
        with patch.object(team_research, "SOURCE", data):
            files = render.outputs()
            if render.outputs() != files:
                raise ValueError("Nondeterministic render")
        expected = {render.url(n.removesuffix("index.html")) for n in files if n.endswith("index.html")}
        urls = [n.text for n in ET.fromstring(files["sitemap.xml"]).findall(".//{*}loc")]
        if len(urls) != 153 or set(urls) != expected:
            raise ValueError("Canonical inventory changed")
        for route, team in candidate.items():
            html = files[route + "index.html"].decode()
            if html.count('<script type="application/json" id="season-totals">') != 1:
                raise ValueError("Missing chart data")
            values = json.loads(html.split('id="season-totals">')[1].split("</script>")[0])
            expected_rows = [[team_research.label(r["year"], team["sport"]), *r["record"], r["status"]]
                             for r in reversed(team["seasons"])]
            if values != expected_rows or any(f'<th scope="row">{row[0]}</th><td>{team_research.record(row[1:4])}</td>' not in html
                                              for row in values):
                raise ValueError("Chart and table disagree")
        artifact = folder / "dist"
        render.write_artifact(artifact, files)
        render.write_artifact(artifact, files, check=True)
        artifact.rename(target)
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    changes = prepare(args.source, args.previous, args.target)
    print("Changed pages", len(changes))


if __name__ == "__main__":
    main()
