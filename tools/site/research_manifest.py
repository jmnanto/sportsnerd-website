"""Resolve a fixed, generation-pinned public projection from the regional research object."""
import argparse
from base64 import b64encode
from hashlib import md5, sha256
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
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


def metadata(token):
    """Only the approved object is addressable, even on the initial poll."""
    try:
        info = json.loads(read(URL + "?fields=name,generation,size,md5Hash", token, 1024))
    except HTTPError as error:
        if error.code == 404:
            raise ValueError("Research object unavailable at the approved path") from error
        if error.code == 403:
            raise ValueError("Research reader denied exact-object access") from error
        raise
    if (info.get("name") != OBJECT or not re.fullmatch(r"[1-9][0-9]{0,19}", info.get("generation", ""))
            or not re.fullmatch(r"[1-9][0-9]{0,7}", info.get("size", "")) or int(info["size"]) > LIMIT):
        raise ValueError("Invalid research object metadata")
    return info


def current(manifest, token):
    validate(manifest)
    info = metadata(token)
    if info["generation"] != manifest["storage_generation"] or info["size"] != str(manifest["size"]):
        raise ValueError("Stale research package")
    return info


def pinned_bytes(info, token):
    size = int(info["size"])
    raw = read(URL + "?alt=media&generation=" + info["generation"], token, size)
    # The existing writer uploads a single media object. Verify its transport checksum
    # independently of the projection SHA-256 and the manifest recorded for approval.
    checksum = b64encode(md5(raw, usedforsecurity=False).digest()).decode("ascii")
    if len(raw) != size or checksum != info.get("md5Hash"):
        raise ValueError("Research object size or storage checksum mismatch")
    return raw


def discover(token):
    info = metadata(token)
    raw = pinned_bytes(info, token)
    item = json.loads(raw)
    manifest = dict(schema=1, object=OBJECT, storage_generation=info["generation"],
                    snapshot_version=item["version"], snapshot_generation=item["generation"],
                    size=len(raw), sha256=sha256(raw).hexdigest())
    validate(manifest)
    return manifest, raw


def retrieve(manifest, token, raw=None):
    if raw is None:
        raw = pinned_bytes(current(manifest, token), token)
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
    token = os.environ["STORAGE_READ_TOKEN"]
    if args.check_current:
        text = os.environ["MANIFEST"]
        if len(text.encode()) > 1024:
            raise ValueError("Oversized manifest")
        retrieve(json.loads(text), token)
        return
    manifest, raw = discover(token)
    output = retrieve(manifest, token, raw)
    with Path("candidate.json").open("xb") as file:
        file.write(output)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
            print("manifest=" + json.dumps(manifest, separators=(",", ":")), file=file)


if __name__ == "__main__":
    main()
