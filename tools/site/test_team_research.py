import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
import render
import research_publish
import team_research


class ResearchTests(unittest.TestCase):
    def setUp(self):
        fixture = render.SITE / "content" / "team-research.json"
        self.data = json.loads(fixture.read_text(encoding="utf-8"))
        self.data["teams"].sort(key=lambda t: (t["slug"] != "byu", t["sport"] != "football"))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.previous = self.root / "previous.json"
        self.previous.write_text(json.dumps(self.data))
        self.source = self.root / "candidate.json"

    def prepare(self, data):
        self.source.write_text(json.dumps(data))
        return research_publish.prepare(self.source, self.previous, self.root / "staging")

    def test_invalid_batches_never_replace_last_good(self):
        original = self.previous.read_bytes()
        for reason in ("wrong_team", "duplicate", "next", "coverage", "record", "stale", "private", "partial"):
            data = copy.deepcopy(self.data)
            team = data["teams"][0]
            if reason == "wrong_team":
                team["sport"] = "basketball"
            if reason == "duplicate":
                team["notes"].append(team["notes"][0])
            if reason == "next":
                team["upcoming"][0]["date"] = "2010-01-01"
            if reason == "coverage":
                team["seasons"][-1]["status"] = "complete"
            if reason == "record":
                team["record"][0] += 1
            if reason == "stale":
                team["updated"] = "2026-12-01T01:00:00+00:00"
            if reason == "private":
                team["provider_id"] = 99
            if reason == "partial":
                data["teams"].pop()
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                self.prepare(data)
            self.assertFalse((self.root / "staging").exists())
            self.assertEqual(original, self.previous.read_bytes())

    def test_unchanged_data_skips_publication_and_date_churn(self):
        data = copy.deepcopy(self.data)
        data["teams"][0]["updated"] = "2026-12-31T01:00:00+00:00"
        self.assertEqual(self.prepare(data), [])
        self.assertFalse((self.root / "staging").exists())

    def test_one_change_is_atomic_and_updates_only_affected_lastmod(self):
        data = copy.deepcopy(self.data)
        team = data["teams"][0]
        team["updated"] = "2026-12-31T01:00:00+00:00"
        team["upcoming"][0]["time"] = None
        route = render.research_roster()["football", "byu"][1]
        self.assertEqual(self.prepare(data), [route])
        root = self.root / "staging"
        self.assertIn("Time TBD", (root / route / "index.html").read_text(encoding="utf-8"))
        sitemap = ElementTree.parse(root / "sitemap.xml")
        pages = {r[0].text: r[1].text for r in sitemap.getroot() if len(r) > 1}
        self.assertEqual(pages[render.url(route)], "2026-12-31")
        self.assertEqual(pages[render.url(render.research_roster()["basketball", "byu"][1])],
                         data["teams"][1]["updated"][:10])
        self.assertEqual(len(sitemap.getroot()), 153)

    def test_identical_render_and_campaign_links(self):
        files = render.outputs()
        self.assertEqual(files, render.outputs())
        count = 0
        for file, raw in files.items():
            if not file.endswith("index.html"):
                continue
            route = file.removesuffix("index.html")
            html = raw.decode()
            href = render.escape(render.app_store_url(route))
            self.assertEqual(html.count(render.STORE), html.count(href))
            count += html.count(href)
            self.assertNotIn('content="noindex', html)
        self.assertEqual(count, 296)

    def test_team_pages_show_verified_discoveries_and_complete_history(self):
        files = render.outputs()
        self.assertEqual(len(render.research_teams()), 100)
        for route, team in render.research_teams().items():
            html = files[route + "index.html"].decode()
            self.assertIn(team["updated"], html)
            self.assertIn(team_research.record(team["record"]), html)
            self.assertEqual(html.count('<a class="nav-download"'), 1)
            self.assertEqual(html.count('class="store-badge"'), 1)
            self.assertEqual(html.count('<article>'), len(team["notes"]))
            for note in team["notes"]:
                for field in ("title", "text", "scope"):
                    self.assertIn(render.escape(note[field]), html)
            history = html.split('class="season-history"')[1].split("</section>")[0]
            self.assertEqual(history.count('<th scope="row">'), len(team["seasons"]))
            for game in team["recent"] + team["upcoming"]:
                self.assertIn(team_research.date_label(game["date"]), html)
                self.assertIn(render.escape(game["opponent"]), html)
            self.assertIn("download-on-the-app-store.svg", html)
            self.assertIn('class="research-article research-team archive-study"', html)
            self.assertIn('class="research-table"', html)
            for note in team["notes"]:
                if "unit" in note:
                    self.assertIn(f'{note["highlight"]}<span>{note["unit"]}</span>', html)

    def test_conference_and_headline_states(self):
        from team_page_layout import overview, notes
        team = self.data["teams"][1]
        sample = dict(kind="home", title="Home court", text="A verified margin", scope="Home games",
                      highlight="+222", unit="home scoring margin")
        self.assertIn("+222<span>home scoring margin</span>", notes(dict(team, notes=[sample])))
        self.assertIn("0–0", overview(dict(team, conference_record=[0, 0, 0]), "Basketball"))
        self.assertIn("Conference record unavailable", overview(dict(team, conference_record=None), "Basketball"))
        self.assertEqual(notes(dict(team, notes=[])), "")

    def test_partial_seasons_and_ties(self):
        team = copy.deepcopy(self.data["teams"][0])
        team["seasons"][0]["record"] = [3, 1, 2]
        team["seasons"][0]["status"] = "partial"
        table = team_research.explorer(team)
        self.assertIn("3–1–2</td><td>66.7%</td><td>Partial", table)
        self.assertIn("In progress", table)
        self.assertIn("verified full seasons", table)

    def test_failed_build_preserves_previous_and_recovers(self):
        data = copy.deepcopy(self.data)
        data["teams"][0]["updated"] = "2026-12-31T01:00:00+00:00"
        data["teams"][0]["upcoming"] = []
        with patch.object(render, "write_artifact", side_effect=OSError("Fixture failure")):
            with self.assertRaises(OSError):
                self.prepare(data)
        self.assertFalse((self.root / "staging").exists())
        self.assertEqual(len(self.prepare(data)), 1)
        self.assertTrue((self.root / "staging" / "sitemap.xml").is_file())


if __name__ == "__main__":
    unittest.main()
