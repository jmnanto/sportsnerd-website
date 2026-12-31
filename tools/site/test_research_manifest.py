import copy
from base64 import b64encode
from hashlib import md5, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
import os
import json
import unittest
from unittest.mock import patch

import research_manifest as receiver
import research_publish
import render
import team_research


def pack(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def object_metadata(raw, generation="92"):
    checksum = b64encode(md5(raw, usedforsecurity=False).digest()).decode("ascii")
    return pack(dict(name=receiver.OBJECT, size=str(len(raw)), generation=generation, md5Hash=checksum))


def fixture(data):
    raw = pack(dict(version="fixture", generation="71", projection=data, digest=sha256(pack(data)).hexdigest()))
    manifest = dict(schema=1, object=receiver.OBJECT, storage_generation="92",
                    snapshot_generation="71", snapshot_version="fixture", size=len(raw), sha256=sha256(raw).hexdigest())
    metadata = object_metadata(raw)
    return manifest, raw, metadata


class HandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(team_research.SOURCE.read_bytes())

    def test_capacity_and_pinned_fetch(self):
        for count in (100, 250, 503):
            teams = []
            for index in range(count):
                team = copy.deepcopy(self.data["teams"][index % 100])
                if index >= 100:
                    team["slug"] = f"sample-{index}"
                    team["name"] = f"School {index}"
                teams.append(team)
            data = dict(schema=1, teams=teams)
            manifest, raw, metadata = fixture(data)
            self.assertLess(len(pack(manifest)), 1024)
            self.assertLess(len(raw), receiver.LIMIT)
            print(count, len(raw), len(pack(manifest)))
            with patch.object(receiver, "read", side_effect=[metadata, raw, metadata]) as read:
                if count != 100:
                    with self.assertRaises(ValueError):
                        receiver.retrieve(manifest, "fixture")
                    continue
                result = receiver.retrieve(manifest, "fixture")
                self.assertEqual(result, pack(data))
                self.assertEqual(read.call_args_list[1].args[0], receiver.URL + "?alt=media&generation=92")
            self.assertEqual(len(team_research.validate(json.loads(result), render.research_roster())), 100)

    def test_scheduled_poll_pins_one_read_and_skips_unchanged_output(self):
        manifest, raw, metadata = fixture(self.data)
        with TemporaryDirectory() as folder, patch.object(receiver, "Path", side_effect=lambda p: Path(folder, p)):
            outputs = Path(folder, "outputs")
            with patch.dict(os.environ, {"STORAGE_READ_TOKEN": "fixture", "GITHUB_OUTPUT": str(outputs)}, clear=True), \
                    patch("sys.argv", ["research_manifest.py"]), \
                    patch.object(receiver, "read", side_effect=[metadata, raw, metadata]) as reader:
                receiver.main()
                self.assertEqual(json.loads(outputs.read_text().split("=", 1)[1]), manifest)
                self.assertEqual([c.args[0] for c in reader.call_args_list], [
                    receiver.URL + "?fields=name,generation,size,md5Hash",
                    receiver.URL + "?alt=media&generation=92",
                    receiver.URL + "?fields=name,generation,size,md5Hash"])
            destination = Path(folder, "dist")
            with patch.object(render, "outputs") as render_site:
                self.assertEqual(research_publish.prepare(Path(folder, "candidate.json"), team_research.SOURCE,
                                                          destination), [])
                render_site.assert_not_called()
            self.assertFalse(destination.exists())

    def test_approval_rechecks_exact_manifest_and_bytes(self):
        manifest, raw, metadata = fixture(self.data)
        with patch.dict(os.environ, {"STORAGE_READ_TOKEN": "fixture", "MANIFEST": json.dumps(manifest)}, clear=True), \
                patch("sys.argv", ["research_manifest.py", "--check-current"]):
            with patch.object(receiver, "read", side_effect=[metadata, raw, metadata]):
                receiver.main()
            with patch.object(receiver, "read", return_value=object_metadata(raw, "93")):
                with self.assertRaisesRegex(ValueError, "Stale"):
                    receiver.main()
            changed = raw.replace(b'"fixture"', b'"altered"', 1)
            with patch.object(receiver, "read", side_effect=[object_metadata(changed), changed]):
                with self.assertRaisesRegex(ValueError, "integrity"):
                    receiver.main()

    def test_missing_denied_and_corrupted_object_fail_closed(self):
        _, raw, metadata = fixture(self.data)
        for code, reason in ((404, "unavailable"), (403, "denied")):
            with patch.object(receiver, "read", side_effect=HTTPError(receiver.URL, code, "", {}, None)):
                with self.assertRaisesRegex(ValueError, reason):
                    receiver.discover("fixture")
        for payload in (raw[:-1], raw[:-1] + b"!"):
            with patch.object(receiver, "read", side_effect=[metadata, payload]):
                with self.assertRaisesRegex(ValueError, "checksum"):
                    receiver.discover("fixture")
        for change in (dict(name="other"), dict(size=str(receiver.LIMIT + 1)), dict(generation="0")):
            with patch.object(receiver, "read", return_value=pack(dict(json.loads(metadata), **change))) as read:
                with self.assertRaisesRegex(ValueError, "metadata"):
                    receiver.discover("fixture")
                read.assert_called_once()

    def test_reject_unapproved_location_before_network(self):
        manifest, _, _ = fixture(self.data)
        with patch.object(receiver, "read") as read:
            for change in (dict(object="refresh/control.json"), dict(storage_generation="92&alt=media"),
                           dict(size=receiver.LIMIT+1), dict(schema=2), dict(url="https://example.org/")):
                with self.assertRaises(ValueError):
                    receiver.retrieve(dict(manifest, **change), "fixture")
            read.assert_not_called()

    def test_reject_incomplete_projection_and_corrupt_inner_digest(self):
        for item in (dict(self.data, teams=self.data["teams"][:-1]), self.data):
            manifest, raw, metadata = fixture(item)
            if item is self.data:
                envelope = json.loads(raw)
                envelope["digest"] = "0" * 64
                raw = pack(envelope)
                manifest["sha256"] = sha256(raw).hexdigest()
                metadata = object_metadata(raw)
            with patch.object(receiver, "read", side_effect=[metadata, raw, metadata]), self.assertRaises(ValueError):
                receiver.retrieve(manifest, "fixture")

    def test_reject_stale_or_inconsistent_handoffs(self):
        manifest, raw, metadata = fixture(self.data)
        newer = object_metadata(raw, "93")
        for payload, end in ((raw[:-1], metadata), (raw[:-1]+b"!", metadata), (raw, newer)):
            with patch.object(receiver, "read", side_effect=[metadata, payload, end]), self.assertRaises(ValueError):
                receiver.retrieve(manifest, "fixture")
        with patch.object(receiver, "read", side_effect=[metadata, raw]), self.assertRaises(ValueError):
            receiver.retrieve(dict(manifest, snapshot_generation="70"), "fixture")
        with patch.object(receiver, "read", side_effect=[metadata, raw]), self.assertRaises(ValueError):
            receiver.retrieve(dict(manifest, snapshot_version="other"), "fixture")
        with patch.object(receiver, "read", return_value=newer), self.assertRaises(ValueError):
            receiver.current(manifest, "fixture")


if __name__ == "__main__":
    unittest.main()
