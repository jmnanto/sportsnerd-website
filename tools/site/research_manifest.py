"""Resolve a fixed, generation-pinned public projection from the regional research object."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from urllib.request import HTTPRedirectHandler, Request, build_opener

import render
import team_research

OBJECT = "website/team-research.json"
LIMIT = 2_000_000
URL = "https://storage.googleapis.com/storage/v1/b/sportsnerd-b731f-production-snapshots/o/website%2Fteam-research.json"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected storage redirect")


def read(url, token, limit):
    request = Request(url, headers={"Authorization": "Bearer " + token})
    with build_opener(NoRedirect).open(request, timeout=30) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Oversized storage response")
    return raw


def validate(manifest):
    if not isinstance(manifest, dict) or set(manifest) != {
            "schema", "object", "storage_generation", "snapshot_version", "snapshot_generation", "size", "sha256"}:
        raise ValueError("Unexpected manifest fields")
    if type(manifest["schema"]) is not int or manifest["schema"] != 1 or manifest["object"] != OBJECT:
        raise ValueError("Unexpected research source")
    if type(manifest["size"]) is not int or not 0 < manifest["size"] <= LIMIT:
        raise ValueError("Invalid package size")
    if not re.fullmatch(r"[a-f0-9]{64}", manifest["sha256"]):
        raise ValueError("Invalid checksum")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", manifest["snapshot_version"]):
        raise ValueError("Invalid snapshot version")
    for key in ("storage_generation", "snapshot_generation"):
        if not re.fullmatch(r"[1-9][0-9]{0,19}", manifest[key]):
            raise ValueError("Invalid generation")


def current(manifest, token):
    validate(manifest)
    info = json.loads(read(URL + "?fields=generation,size", token, 1024))
    if info["generation"] != manifest["storage_generation"] or info["size"] != str(manifest["size"]):
        raise ValueError("Stale research package")


def retrieve(manifest, token):
    current(manifest, token)
    raw = read(URL + "?alt=media&generation=" + manifest["storage_generation"], token, manifest["size"])
    if len(raw) != manifest["size"] or sha256(raw).hexdigest() != manifest["sha256"]:
        raise ValueError("Research package integrity failure")
    item = json.loads(raw)
    if (set(item) != {"generation", "digest", "version", "projection"} or
            item["generation"] != manifest["snapshot_generation"] or item["version"] != manifest["snapshot_version"]):
        raise ValueError("Unexpected snapshot identity")
    projection = json.dumps(item["projection"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    if sha256(projection).hexdigest() != item["digest"]:
        raise ValueError("Projection checksum mismatch")
    team_research.validate(item["projection"], render.research_roster())
    current(manifest, token)
    return projection


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-current", action="store_true")
    args = parser.parse_args()
    text = os.environ["MANIFEST"]
    if len(text.encode()) > 1024:
        raise ValueError("Oversized manifest")
    manifest = json.loads(text)
    token = os.environ["STORAGE_READ_TOKEN"]
    if args.check_current:
        current(manifest, token)
    else:
        output = retrieve(manifest, token)
        with Path("candidate.json").open("xb") as file:
            file.write(output)


if __name__ == "__main__":
    main()
