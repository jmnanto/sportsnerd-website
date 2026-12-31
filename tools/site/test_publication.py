import json
import re
import unittest
from unittest.mock import patch
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlparse
from xml.etree import ElementTree
from pathlib import Path
from tempfile import TemporaryDirectory
from fractions import Fraction

from pilot_discoveries import longest_run, margins

import render
from team_colors import contrast, palette_tokens, team_colors, team_tokens


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.ids = []
        self.canonical = []
        self.headings = 0
        self.schema = []
        self.in_schema = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if "id" in attr:
            self.ids.append(attr["id"])
        if tag == "h1":
            self.headings += 1
        if tag == "link" and attr.get("rel") == "canonical":
            self.canonical.append(attr["href"])
        if tag == "meta" and attr.get("property") == "og:image":
            self.refs.append(attr["content"])
        self.refs.extend(attr[k] for k in ("href", "src") if k in attr)
        self.in_schema = tag == "script" and attr.get("type") == "application/ld+json"

    def handle_data(self, data):
        if self.in_schema:
            self.schema.append(json.loads(data))

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_schema = False


SECRET = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----|Authorization:\s*Bearer\s+[A-Z0-9._-]+|'
                    r'"(?:game_id|player_id|team_id|provider_id|semantic_key|game_ids|player_ids|installation_id|'
                    r'api_key|access_token|private_key)"\s*:', re.I)


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = render.outputs()
        cls.pages = {}
        for name, body in cls.files.items():
            if name.endswith(".html"):
                page = Page()
                page.feed(body.decode())
                cls.pages["/"+name.removesuffix("index.html")] = page

    def test_apple_campaign_links(self):
        examples = {"": "website-general", "features/matchups/": "website-general",
                    "college-football/teams/byu/": "website-football",
                    "college-basketball/teams/duke/": "website-basketball",
                    "college-football/rivalries/michigan-vs-ohio-state/": "website-rivalries",
                    "college-basketball/rivalries/villanova-vs-marquette/": "website-rivalries"}
        with patch.dict(render.CONFIG, apple_provider_token=None):
            for route in examples:
                self.assertEqual(render.app_store_url(route), render.STORE)
        # Synthetic test input only. Production requires the account's actual provider token.
        with patch.dict(render.CONFIG, apple_provider_token="12345"):
            files = render.outputs()
            for route, campaign in examples.items():
                url = render.app_store_url(route)
                self.assertEqual(url.split("?")[0], render.STORE)
                self.assertEqual(parse_qs(urlparse(url).query), {"pt": ["12345"], "ct": [campaign], "mt": ["8"]})
                page = Page()
                page.feed(files[route + "index.html"].decode())
                self.assertTrue([ref for ref in page.refs if ref.startswith(render.STORE)])
                self.assertTrue(all(ref == url for ref in page.refs if ref.startswith(render.STORE)))
        with patch.dict(render.CONFIG, apple_provider_token="invalid"):
            with self.assertRaises(ValueError):
                render.app_store_url("")

    def test_history_discovery_and_metadata(self):
        titles, descriptions = set(), set()
        for route in self.pages:
            html = self.files[route.lstrip("/") + "index.html"].decode()
            titles.add(re.search(r"<title>(.*?)</title>", html)[1])
            descriptions.add(re.search(r'<meta name="description" content="([^"]+)">', html)[1])
        self.assertEqual(len(titles), len(self.pages))
        self.assertEqual(len(descriptions), len(self.pages))
        for group in ("teams", "rivalries"):
            for route, card in render.HISTORY[group].items():
                with self.subTest(route=route):
                    html = self.files[route + "index.html"].decode()
                    self.assertIn("Nerd Notes", html)
                    self.assertIn("December 28, 2026", html)
                    self.assertIn(render.STORE, html)
                    self.assertIn("Article", [schema["@type"] for schema in self.pages["/" + route].schema])
                    parent = "college-" + card["sport"] + "/"
                    links = {urljoin(render.url(parent), ref) for ref in self.pages["/" + parent].refs}
                    self.assertIn(render.url(route), links)
                    if group == "rivalries":
                        directory = dict(render.directory_entries(parent))
                        for name in card["names"]:
                            team = directory[name]
                            self.assertIn(render.link(route, team, name + " " + card["sport"] + " records"), html)
                            self.assertIn(render.relative(team, route), self.pages["/" + team].refs)

    def test_history_aggregate_consistency(self):
        for route, card in render.HISTORY["teams"].items():
            with self.subTest(route=route):
                seasons = card["seasons"]
                self.assertEqual([row["year"] for row in seasons], list(range(2017, 2027 + (card["sport"] == "basketball"))))
                for row in seasons:
                    self.assertEqual([sum(row[k][i] for k in ("home", "away", "neutral", "unknown")) for i in range(3)],
                                     row["record"])
                    if row["gaps"]:
                        self.assertIsNone(row["first_ten"])
                    if row["first_ten"]:
                        self.assertEqual(sum(row["first_ten"]), 10)
        for route, card in render.HISTORY["rivalries"].items():
            with self.subTest(route=route):
                for i in range(3):
                    self.assertEqual(sum(v[i] for v in card["venues"].values()), card["record"][i])
                    self.assertEqual(sum(period[1][i] for period in card["periods"]), card["record"][i])
        self.assertEqual(render.HISTORY["rivalries"]["college-basketball/rivalries/villanova-vs-marquette/"]["record"], [11, 11, 0])
        self.assertEqual(render.HISTORY["rivalries"]["college-football/rivalries/clemson-vs-south-carolina/"]["venues"]["away"], [5, 0, 0])

    def test_migration_and_redirects(self):
        mapping = json.loads((render.SOURCE/"migration.json").read_text())
        self.assertEqual(len(mapping), 33)
        self.assertEqual(len(set(r["destination"] for r in mapping.values())), 33)
        redirects = dict(render.redirect_templates())
        self.assertEqual(len(redirects), 30)
        self.assertEqual({r["destination"] for r in mapping.values() if r["legacy"] == "retain"},
                         {"/privacy/", "/terms/", "/support/"})
        for old, entry in mapping.items():
            with self.subTest(old=old):
                self.assertEqual(old, "/sportsnerd"+entry["destination"])
                self.assertIn(entry["destination"], self.pages)
                if entry["legacy"] == "redirect":
                    target = (render.ORIGIN+entry["destination"]).encode()
                    self.assertIn(b'content="0; url='+target+b'"', redirects[old.lstrip("/")+"index.html"])

    def test_canonicals_links_assets_and_markup(self):
        for route, page in self.pages.items():
            with self.subTest(route=route):
                canonical = render.ORIGIN + route
                self.assertEqual(page.canonical, [canonical])
                self.assertEqual(page.headings, 1)
                self.assertEqual(len(set(page.ids)), len(page.ids))
                self.assertTrue(page.schema)
                for ref in page.refs:
                    if not ref or ref.startswith(("mailto:", "tel:")):
                        continue
                    target = urlparse(urljoin(canonical,ref))
                    self.assertIn(target.scheme, ("https", "http"))
                    if target.netloc != urlparse(render.ORIGIN).netloc:
                        continue
                    local = target.path.lstrip("/")
                    if target.path.endswith("/"):
                        local += "index.html"
                    self.assertIn(local, self.files.keys(), ref)
                    if target.fragment and target.path in self.pages:
                        self.assertIn(target.fragment, self.pages[target.path].ids, ref)

    def test_public_boundary_and_sitemap(self):
        sitemap = ElementTree.fromstring(self.files["sitemap.xml"])
        self.assertEqual({loc.text for loc in sitemap.findall(".//{*}loc")},
                         {render.ORIGIN+r for r in self.pages})
        approved = {"CNAME", ".nojekyll", "sitemap.xml", "robots.txt", "assets/team-research.json"} | {
            "assets/"+n for n in render.ASSETS} | {r.lstrip("/")+"index.html" for r in self.pages}
        self.assertEqual(set(self.files), approved)
        for path,data in self.files.items():
            if path.endswith((".html",".css",".js",".xml",".json")):
                self.assertIsNone(SECRET.search(data.decode()), path)
        for path in (render.SITE/"content").glob("*.json"):
            self.assertIsNone(SECRET.search(path.read_text(encoding="utf-8-sig")), path.name)
        self.assertNotIn(b"noindex", b"".join(self.files[r.lstrip("/")+"index.html"] for r in self.pages))

    def test_pilot_evidence_and_accessible_output(self):
        home, away = margins(render.PILOTS["byu"])
        self.assertEqual((home[1], away[1]), (6, 6))
        self.assertEqual((home[2], away[2], home[2] - away[2]),
                         (Fraction(161, 6), Fraction(34, 6), Fraction(127, 6)))
        byu = self.files["college-football/teams/byu/index.html"].decode()
        for text in ("+26.8", "+5.7", "21.2", "Neutral sites excluded", "Regular-season scoring margin by site"):
            self.assertIn(text, byu)
        alabama = self.files["college-football/teams/alabama/index.html"].decode()
        self.assertIn('class="pilot-reference"', alabama)
        self.assertIn("Wins by season", alabama)
        self.assertIn("shortened 2020", alabama)
        self.assertEqual(longest_run(render.PILOTS["duke"]["outcomes"]), (7, 22))
        duke = self.files["college-basketball/teams/duke/index.html"].decode()
        for text in ("game 7 against Seattle U", "game 22 against Syracuse", "Games 7–22",
                     "Chronological results", "including postseason"):
            self.assertIn(text, duke)
        self.assertEqual(duke.count('class="pilot-streak"'), 16)
        for body in (byu, alabama, duke):
            self.assertIn("Evidence checked December 16, 2026.", body)
            self.assertIn(render.STORE, body)

    def test_team_palette_contrast_and_route_tokens(self):
        for sport in render.DIRECTORY_LABELS:
            for _, route in render.directory_entries(sport):
                slug = route.split("/")[2]
                with self.subTest(route=route):
                    primary, _, foreground, ink = team_colors(slug)
                    self.assertGreaterEqual(contrast(primary, foreground), 4.5)
                    self.assertGreaterEqual(contrast(ink, "#F7F9FD"), 4.5)
                    self.assertIn(team_tokens(route).encode(), self.files[route + "index.html"])

    def test_team_directories_sorted_scoped_and_available_without_script(self):
        home = self.files["index.html"].decode()
        expected_counts = {"college-football/": 44, "college-basketball/": 56}
        for sport, count in expected_counts.items():
            # The same statically rendered rows power homepage, sport and standalone directories.
            urls = set()
            for route in ("", sport, sport + "teams/"):
                with self.subTest(sport=sport, route=route):
                    body = self.files[route + "index.html"].decode()
                    self.assertRegex(body, r'<script defer src="[^"]*assets/team-search\.js"></script>')
                    self.assertIn('<div class="team-search-control" hidden>', body)
                    self.assertIn('<div class="team-search-groups" id="team-results">', body)
                    self.assertIn('<button type="button" class="team-search-clear">Clear</button>', body)
                    block = re.search(r'<div class="team-search-groups" id="team-results">(.*?)</div>', body)[1]
                    rows = re.findall(r'<li data-team="([^"]+)"><a href="([^"]+)">([^<]+)</a></li>', block)
                    sport_rows = [(unescape(label), urljoin(render.url(route), href), unescape(terms))
                                  for terms, href, label in rows
                                  if urljoin(render.url(route), href).startswith(render.url(sport))]
                    self.assertEqual(len(rows), 100 if not route else count)
                    self.assertEqual(len(sport_rows), count)
                    names = [name for name, _, _ in sport_rows]
                    self.assertEqual(names, sorted(names, key=str.casefold))
                    current_urls = {url for _, url, _ in sport_rows}
                    if route:
                        self.assertEqual(current_urls, urls)
                    else:
                        urls = current_urls
                    alias = "Nittany Lions" if sport == "college-football/" else "Huskers"
                    self.assertTrue(any(alias in terms for _, _, terms in sport_rows))
                    if not route:
                        self.assertLess(home.index("College football</h3>"), home.index("Men’s college basketball</h3>"))

    def test_new_team_entries_sort_by_display_name_in_shared_directory(self):
        future = {"name": "Cedar State", "route": "college-football/teams/cedar-state/"}
        with patch.dict(render.FOOTBALL_EDITORIAL["teams"], {"cedar-state": future}):
            entries = render.directory_entries("college-football/")
            index = entries.index(("Cedar State", future["route"]))
            self.assertEqual([name for name, _ in entries[index - 1:index + 2]], ["BYU", "Cedar State", "Clemson"])
            self.assertIn("Cedar State", render.team_search("college-football/", ("college-football/",)))
            self.assertNotIn("Cedar State", render.team_search("college-basketball/", ("college-basketball/",)))

    def test_byu_royal_palette_is_readable_on_hero_and_charts(self):
        primary, secondary, foreground, ink = team_colors("byu")
        self.assertEqual((primary, secondary), ("#003DA5", "#002E5D"))
        self.assertGreaterEqual(contrast(primary, foreground), 4.5)
        for background in ("#FFFFFF", "#F7F9FD", "#D7DBDF"):
            self.assertGreaterEqual(contrast(ink, background), 3)

    def test_brand_wordmarks(self):
        wordmark = '<span class="sn-wordmark">SPORTS<span>NERD</span></span>'
        for route in self.pages:
            html = self.files[route.lstrip("/") + "index.html"].decode()
            self.assertIn(wordmark, html.split("</header>")[0])
            self.assertIn(wordmark, html.split('<footer class="site-footer">')[1])
            if 'class="research-download-identity"' in html:
                self.assertIn(wordmark + " for iPhone", html)
            if 'class="team-promo"' in html:
                self.assertIn("Go deeper with " + wordmark, html)

    def test_homepage_uses_approved_app_image_and_search_anchor(self):
        home = self.files["index.html"]
        self.assertIn(b'src="assets/my-teams-screen.webp"', home)
        self.assertIn(b'href="#teams"', home)
        self.assertIn(render.STORE.encode(), home)
        self.assertIn(b"For fans who do their homework.", home)
        self.assertIn(b"Take SportsNerd to game day.", home)

    def test_approved_sport_photos_are_responsive_and_reused(self):
        home = self.files["index.html"].decode()
        for sport in ("football", "basketball"):
            with self.subTest(sport=sport):
                route = f"college-{sport}/"
                body = self.files[route + "index.html"].decode()
                masthead = re.search(r'<section class="sport-masthead [^"]+">(.*?)</section>', body)[1]
                tile = re.search(rf'<a class="sport-tile sport-{sport}" href="{route}">(.*?)</a>', home)[1]
                for surface, prefix in ((tile, ""), (masthead, "../")):
                    photo = re.search(r'<img class="sport-photo" [^>]+>', surface)[0]
                    self.assertIn(f'src="{prefix}assets/{sport}-stadium-704.webp"', photo)
                    self.assertIn(f'srcset="{prefix}assets/{sport}-stadium-704.webp 704w, '
                                  f'{prefix}assets/{sport}-stadium-1536.webp 1536w"', photo)
                    self.assertIn(f'width="1536" height="{render.SPORT_PHOTO_HEIGHTS[sport]}" alt=""', photo)
                    self.assertNotIn('loading="lazy"', photo)
                self.assertIn('fetchpriority="high"', masthead)
                self.assertIn('<h1>', masthead)
                self.assertIn(f'<strong>College <span class="sport-tile-name">{sport} ', tile)
                for width in (704, 1536):
                    self.assertEqual(self.files[f"assets/{sport}-stadium-{width}.webp"][8:12], b"WEBP")
        self.assertFalse(any("-onboarding-" in name for name in self.files))

    def test_release_screenshots_and_social_art(self):
        screenshots = {
            "index.html": "my-teams-screen.webp",
            "features/season-comparisons/index.html": "trends.webp",
            "features/matchups/index.html": "matchups.webp",
            "features/time-machine/index.html": "time-machine.webp",
        }
        for page, name in screenshots.items():
            with self.subTest(page=page):
                body = self.files[page].decode()
                height = 1298 if page == "index.html" else 1304
                self.assertRegex(body, rf'<img src="[^"]*{re.escape(name)}" alt="[^"]+" width="600" height="{height}"')
                self.assertRegex(body, rf'<a href="[^"]*{re.escape(name)}" aria-label="View full-size screenshot:')
                self.assertEqual(self.files["assets/" + name][8:12], b"WEBP")
        self.assertNotIn(b'class="app-screenshot"', self.files["features/stats-lab/index.html"])
        self.assertNotIn("assets/stats-lab.jpg", self.files)
        self.assertIn(render.DEFAULT_SOCIAL.encode(), self.files["index.html"])
        self.assertIn(render.TIME_MACHINE_SOCIAL.encode(), self.files[render.ARTICLE + "index.html"])

    def test_research_pilot_scopes_and_evidence(self):
        self.assertEqual(len(self.pages), 153)
        rivalry = self.files[render.RIVALRY + "index.html"].decode()
        for text in ("62–54–6", "53–62–6", "14 credited wins to Michigan’s 5",
                     "eight straight from 2012 through 2019", "101", "45–0",
                     "Michigan wins in Columbus", "0 of 6", "2 of 3", "37–7",
                     "Vacated", "the 2020 game was canceled"):
            self.assertIn(text, rivalry)
        self.assertIn('<th scope="row">2026</th><td>Columbus</td><td>45</td><td>0</td>', rivalry)
        gonzaga = self.files[render.GONZAGA + "index.html"].decode()
        for year, first, last in (("2012–13", "18–2", "11–0"), ("2014–15", "19–1", "10–1"),
                                  ("2018–19", "18–2", "11–0"), ("2019–20", "19–1", "10–1")):
            self.assertIn(f'<th scope="row">{year}</th><td>{first}</td><td>{last}</td><td>29–2</td>', gonzaga)
        for text in ("4 of 18 eligible regular seasons", "unresolved coverage", "2016–17, 2020–21 and 2021–22",
                     "16–2", "79–68", "31–4", "27th consecutive", "NCAA tournament was canceled"):
            self.assertIn(text, gonzaga)
        for body in (rivalry, gonzaga):
            self.assertIn("Evidence checked December 16, 2026.", body)
            self.assertIn(render.STORE, body)

    def test_michigan_palette_in_team_and_rivalry_charts(self):
        primary, secondary, foreground, ink = team_colors("michigan")
        self.assertEqual((primary, secondary), ("#00274C", "#FFCB05"))
        self.assertGreaterEqual(contrast(primary, foreground), 4.5)
        self.assertGreaterEqual(contrast(ink, "#F7F9FD"), 4.5)
        for background in (secondary, "#D7DBDF", "#ECECEA"):
            self.assertGreaterEqual(contrast(primary, background), 3)
        rivalry = self.files[render.RIVALRY + "index.html"]
        self.assertIn(palette_tokens("michigan", "michigan").encode(), rivalry)
        self.assertIn(b"rivalry-michigan", rivalry)
        self.assertIn(b"rivalry-scarlet", rivalry)
        chart_css = self.files["assets/research.css"]
        self.assertNotIn(b"#735427", chart_css)
        self.assertIn(b"background: var(--michigan-secondary);", chart_css)
        self.assertIn(b"box-shadow: inset 0 0 0 2px var(--michigan-primary);", chart_css)

    def test_research_expansion_public_pages(self):
        sports = {
            "college-football/": ("ohio-state", "tennessee"),
            "college-basketball/": ("duke", "kentucky", "kansas", "uconn", "north-carolina"),
        }
        for sport, teams in sports.items():
            for name in teams:
                with self.subTest(team=name):
                    page = self.files[f"{sport}teams/{name}/index.html"]
                    self.assertIn(b'class="discovery"', page)
                    self.assertIn(b"More Nerd Notes", page)
                    self.assertIn(b"regular-season records", page)
                    self.assertIn(render.STORE.encode(), page)
                    self.assertGreaterEqual(len(render.EXPANSION["teams"][name]["notes"]), 3)
        for route, phrases in (
            (render.ALABAMA_TENNESSEE, ("16 of 19", "52–49", "Tuscaloosa", "61–40–8")),
            (render.DUKE_UNC, ("22 of 42", "13 of 22", "8 of 20", "98–96", "146–120")),
            (render.KENTUCKY_LOUISVILLE, ("9 of 12", "68–66", "41–18", "2021–22 meeting was canceled")),
        ):
            body = self.files[route + "index.html"].decode()
            for phrase in phrases:
                self.assertIn(phrase, body)
            self.assertIn("Evidence checked December 16, 2026.", body)
            self.assertIn(render.STORE, body)
        for private in ("research-expansion.json", "research-expansion-editorial.json", "research-expansion.md"):
            self.assertFalse(any(path.endswith(private) for path in self.files))

    def test_expansion_venue_charts_pair_host_cities_with_first_team_wins(self):
        for route, title, expected in (
            (render.ALABAMA_TENNESSEE, "Alabama wins by site", [
                ("Tuscaloosa", "100.0000%", "9/9"), ("Knoxville", "70.0000%", "7/10"),
            ]),
            (render.KENTUCKY_LOUISVILLE, "Kentucky wins by site", [
                ("Lexington", "100.0000%", "6/6"), ("Louisville", "50.0000%", "3/6"),
            ]),
        ):
            with self.subTest(route=route):
                body = self.files[route + "index.html"].decode()
                chart = re.search(rf'<figcaption><strong>{title}</strong>[^<]*</figcaption><ol>(.*?)</ol>', body)
                self.assertIsNotNone(chart)
                rows = re.findall(
                    r'<li><strong>([^<]+)</strong>.*?--bar-size:([\d.]+%)".*?<span>(\d+/\d+)</span></li>',
                    chart[1],
                )
                self.assertEqual(rows, expected)

    def test_football_expansion_routes_notes_and_neutral_venues(self):
        football = "/college-football/"
        directory = self.pages[football + "teams/"]
        for slug in ("texas", "oklahoma", "usc", "ucla", "lsu", "texas-am"):
            card = render.FOOTBALL_EDITORIAL["teams"][slug]
            with self.subTest(team=slug):
                path = card["route"]
                self.assertIn(path, {urlparse(urljoin(render.ORIGIN + football + "teams/", ref)).path.lstrip("/")
                                     for ref in directory.refs})
                body = self.files[path + "index.html"]
                self.assertIn(b'class="discovery"', body)
                self.assertIn(b"More Nerd Notes", body)
                seasons = render.FOOTBALL_RESULTS["teams"][slug]["seasons"]
                self.assertEqual([row["year"] for row in seasons], list(range(2016, 2026)))
                self.assertIn(render.STORE.encode(), body)
        for slug, venues in (
            ("red-river", [("Cotton Bowl (neutral)", "9", "12", "0", "21", "42.9%")]),
            ("usc-ucla", [("USC hosted", "7", "3", "0", "10", "70.0%"), ("UCLA hosted", "7", "4", "0", "11", "63.6%")]),
            ("alabama-texas-am", [("Tuscaloosa", "6", "1", "0", "7", "85.7%"), ("College Station", "5", "1", "0", "6", "83.3%")]),
            ("alabama-lsu", [("Tuscaloosa", "4", "1", "0", "5", "80.0%"), ("Baton Rouge", "5", "1", "0", "6", "83.3%")]),
        ):
            card = next(card for card in render.FOOTBALL_EDITORIAL["rivalries"] if card["key"] == slug)
            body = self.files[card["route"] + "index.html"].decode()
            chart = re.search(r"<caption>Results by venue</caption>.*?<tbody>(.*?)</tbody>", body)
            self.assertIsNotNone(chart, slug)
            actual = [tuple(re.findall(r"<t[hd][^>]*>([^<]+)</t[hd]>", row))
                      for row in re.findall(r"<tr>(.*?)</tr>", chart[1])]
            self.assertEqual(actual, venues, slug)
            for team, _ in card["links"]:
                team_links = self.pages["/" + team].refs
                self.assertIn(render.ORIGIN + "/" + card["route"],
                              {urljoin(render.ORIGIN + "/" + team, href) for href in team_links})
            self.assertNotIn("football-research-results.json", body)
        self.assertNotIn("assets/football-research-results.json", self.files)

    def test_basketball_team_research_coverage_and_checkpoint(self):
        original = {"illinois", "texas", "houston", "michigan-state", "lsu", "florida", "vanderbilt", "ucla"}
        cards = {slug: render.BASKETBALL_EDITORIAL["teams"][slug] for slug in original}
        self.assertEqual(sum("/teams/" in route and route != "/college-football/teams/"
                             and route != "/college-basketball/teams/" for route in self.pages), 100)
        directory = "/college-basketball/teams/"
        links = {urljoin(render.ORIGIN + directory, href) for href in self.pages[directory].refs}
        last_seasons = {"illinois": [24, 7], "texas": [18, 13], "houston": [26, 5], "michigan-state": [25, 6],
                        "lsu": [15, 16], "florida": [25, 6], "vanderbilt": [24, 7], "ucla": [21, 10]}
        for slug, card in cards.items():
            with self.subTest(slug=slug):
                self.assertIn(render.ORIGIN + "/" + card["route"], links)
                stats = render.BASKETBALL_RESULTS["teams"][slug]
                self.assertEqual([row["year"] for row in stats["seasons"]], list(range(2006, 2027)))
                self.assertEqual(stats["seasons"][-1]["record"][:2], last_seasons[slug])
                self.assertIn("2020 NCAA tournament canceled", stats["seasons"][14]["note"])
                self.assertTrue(3 <= len(stats["notes"]) <= 5)
                body = self.files[card["route"] + "index.html"].decode()
                self.assertIn("Observed regular-season records", body)
                self.assertIn("December 14, 2026", body)
                self.assertIn(render.STORE, body)
        lsu = self.files[cards["lsu"]["route"] + "index.html"].decode()
        self.assertIn("10–0 in its first 10 credited games", lsu)
        self.assertIn("vacated ULM game", lsu)
        self.assertEqual(render.BASKETBALL_RESULTS["teams"]["florida"]["seasons"][7]["record"], [24, 6, 0])
        self.assertNotIn("assets/basketball-research-results.json", self.files)

    def test_basketball_rivalry_tournament_venue_and_research_links(self):
        expected = {
            "kentucky-tennessee": ([40, 4, 1], [("Lexington", "15", "5", "20", "75.0%"),
                                                ("Knoxville", "11", "9", "20", "55.0%"),
                                                ("Neutral site", "2", "3", "5", "40.0%")]),
            "michigan-michigan-state": ([38, 3, 0], [("Ann Arbor", "12", "7", "19", "63.2%"),
                                                   ("East Lansing", "4", "15", "19", "21.1%"),
                                                   ("Neutral site", "1", "2", "3", "33.3%")]),
        }
        for card in render.BASKETBALL_EDITORIAL["rivalries"]:
            key, route = card["key"], card["route"]
            if key not in expected:
                continue
            games, venues = expected[key]
            data = render.BASKETBALL_RESULTS["rivalries"][key]
            phases = ("Regular season", "Conference tournament", "NCAA tournament")
            self.assertEqual([sum(row["stage"] == phase for row in data) for phase in phases], games)
            self.assertTrue(all(row["site"] == "neutral" for row in data if row["stage"] != "Regular season"))
            body = self.files[route + "index.html"].decode()
            table = re.search(r"<caption>Results by venue</caption>.*?<tbody>(.*?)</tbody>", body)
            self.assertIsNotNone(table)
            self.assertEqual([tuple(re.findall(r"<t[hd][^>]*>([^<]+)</t[hd]>", row))
                              for row in re.findall(r"<tr>(.*?)</tr>", table[1])], venues)
            for phase, count in zip(phases, games, strict=True):
                self.assertEqual(f"<caption>{phase} scores</caption>" in body, count > 0)
            team = card["links"][0][0]
            self.assertIn(render.ORIGIN + "/" + route,
                          {urljoin(render.ORIGIN + "/" + team, href) for href in self.pages["/" + team].refs})
            self.assertIn('class="bar phase2-bar series-right series-hatch"', body)
            self.assertIn("School-reported all-time series", body)
        state_games = render.BASKETBALL_RESULTS["rivalries"]["michigan-michigan-state"]
        self.assertEqual([(r["year"], r["score"]) for r in state_games if r.get("overtime")], [(2015, [66, 76])])

    def test_batch_4e_team_history_and_exclusions(self):
        expected = {
            "virginia": ([27, 4], []), "arizona": ([29, 2], [2008, 2017, 2018]),
            "indiana": ([18, 13], []), "st-johns": ([25, 6], []),
            "michigan": ([29, 2], []), "purdue": ([23, 8], []),
            "missouri": ([20, 11], [2014]), "tennessee": ([21, 10], []),
        }
        directory = "/college-basketball/teams/"
        targets = {urljoin(render.ORIGIN + directory, link) for link in self.pages[directory].refs}
        for slug, (latest, vacated) in expected.items():
            with self.subTest(school=slug):
                route = f"{directory}{slug}/"
                self.assertIn(render.ORIGIN + route, targets)
                body = self.files[route.lstrip("/") + "index.html"].decode()
                stats = render.BASKETBALL_RESULTS["teams"][slug]
                rows = stats["seasons"]
                self.assertEqual([row["year"] for row in rows], list(range(2006, 2027)))
                self.assertEqual(rows[-1]["record"][:2], latest)
                self.assertEqual([row["year"] for row in rows if row["record"] is None], vacated)
                self.assertEqual(body.count("Vacated wins. Excluded from comparisons."), len(vacated))
                self.assertTrue(all(not render.reviewed(row) for row in rows if row["year"] in vacated))
                self.assertIn("2020 NCAA tournament canceled", rows[14]["note"])
                self.assertTrue(3 <= len(stats["notes"]) <= 5)
                self.assertIn("Observed regular-season records", body)
                self.assertIn(render.STORE, body)
                primary, _, foreground, ink = team_colors(slug)
                self.assertGreaterEqual(contrast(primary, foreground), 4.5)
                self.assertGreaterEqual(contrast(ink, "#F7F9FD"), 4.5)
        self.assertEqual(render.BASKETBALL_RESULTS["teams"]["missouri"]["seasons"][6]["record"], [26, 4, 0])
        self.assertTrue(render.BASKETBALL_RESULTS["teams"]["missouri"]["seasons"][6]["partial"])

    def test_batch_4e_rivalry_splits_and_links(self):
        expected = {
            "indiana-purdue": ([("Regular season", 37)],
                [("Bloomington", "10", "9", "19", "52.6%"), ("West Lafayette", "4", "14", "18", "22.2%")]),
            "kansas-missouri": ([("Big 12 regular season", 14), ("Nonconference regular season", 6)],
                [("Lawrence", "9", "0", "9", "100.0%"), ("Columbia", "5", "4", "9", "55.6%"),
                 ("Kansas City (neutral)", "2", "0", "2", "100.0%")]),
        }
        for card in render.BASKETBALL_EDITORIAL["rivalries"]:
            key, route = card["key"], card["route"]
            if key not in expected:
                continue
            with self.subTest(series=key):
                phases, venue_rows = expected[key]
                data = render.BASKETBALL_RESULTS["rivalries"][key]
                self.assertEqual([(phase, sum(row["stage"] == phase for row in data)) for phase, _ in phases], phases)
                body = self.files[route + "index.html"].decode()
                table = re.search(r"<caption>Results by venue</caption>.*?<tbody>(.*?)</tbody>", body)
                self.assertIsNotNone(table)
                self.assertEqual([tuple(re.findall(r"<t[hd][^>]*>([^<]+)</t[hd]>", row))
                                  for row in re.findall(r"<tr>(.*?)</tr>", table[1])], venue_rows)
                for phase, _ in phases:
                    self.assertIn(f"<caption>{phase} scores</caption>", body)
                for team, _ in card["links"]:
                    self.assertIn(render.ORIGIN + "/" + route,
                                  {urljoin(render.ORIGIN + "/" + team, href) for href in self.pages["/" + team].refs})
                self.assertIn("School-reported all-time series", body)
        border = render.BASKETBALL_RESULTS["rivalries"]["kansas-missouri"]
        self.assertEqual([r["year"] for r in border if r["year"]>2012], list(range(2022,2028)))
        self.assertEqual([(r["year"], r["score"]) for r in border if r.get("overtime")],
                         [(2006, [86, 89]), (2012, [87, 86])])
        for key, slug in (("michigan-vs-michigan-state", "michigan"), ("kentucky-vs-tennessee", "tennessee")):
            route = f"/college-basketball/rivalries/{key}/"
            self.assertIn(f"{render.ORIGIN}/college-basketball/teams/{slug}/",
                          {urljoin(render.ORIGIN + route, href) for href in self.pages[route].refs})

    def test_batch_4f_football_team_history(self):
        expected = {"utah": [12, 0], "wake-forest": [11, 1], "miami": [11, 1], "indiana": [10, 2],
                    "texas-tech": [11, 1], "iowa": [10, 2], "boise-state": [10, 2], "oregon": [8, 4]}
        directory = "/college-football/teams/"
        targets = {urljoin(render.ORIGIN + directory, ref) for ref in self.pages[directory].refs}
        for slug, record in expected.items():
            with self.subTest(team=slug):
                route = f"{directory}{slug}/"
                self.assertIn(render.ORIGIN + route, targets)
                stats = render.FOOTBALL_RESULTS["teams"][slug]
                rows = stats["seasons"]
                self.assertEqual([row["year"] for row in rows], list(range(2006, 2027)))
                self.assertEqual(rows[-1]["record"][:2], record)
                self.assertIn("Shortened 2020 schedule", rows[14]["note"])
                self.assertEqual(len(stats["notes"]), 4)
                body = self.files[route.lstrip("/") + "index.html"].decode()
                self.assertIn("Observed regular-season records", body)
                self.assertIn(render.STORE, body)
                primary, _, foreground, ink = team_colors(slug)
                self.assertGreaterEqual(contrast(primary, foreground), 4.5)
                self.assertGreaterEqual(contrast(ink, "#F7F9FD"), 4.5)
        teams = render.FOOTBALL_RESULTS["teams"]
        self.assertEqual(teams["indiana"]["seasons"][-2]["record"], [12, 0, 0])
        self.assertEqual(teams["iowa"]["seasons"][9]["record"], [12, 0, 0])
        self.assertEqual(teams["miami"]["seasons"][11]["record"], [10, 1, 0])
        self.assertIn("canceled", teams["miami"]["seasons"][11]["note"])
        self.assertEqual(teams["boise-state"]["seasons"][3]["record"], [13, 0, 0])
        self.assertEqual(teams["boise-state"]["seasons"][17]["record"], [7, 5, 0])
        self.assertIn("final three regular-season games", teams["boise-state"]["notes"][1][1])
        holy_war = "/college-football/rivalries/byu-vs-utah/"
        self.assertIn(render.ORIGIN + directory + "utah/",
                      {urljoin(render.ORIGIN + holy_war, link) for link in self.pages[holy_war].refs})

    def test_batch_4f_football_rivalries_credit_and_phases(self):
        expected = {
            "alabama-georgia": ([("Regular season", 7), ("SEC Championship", 5), ("CFP national championship", 2)],
                [("Tuscaloosa", "2", "2", "0", "4", "50.0%"), ("Athens", "3", "0", "0", "3", "100.0%"),
                 ("Neutral site", "5", "2", "0", "7", "71.4%")], []),
            "notre-dame-usc": ([("Regular season", 19)],
                [("South Bend", "6", "3", "0", "9", "66.7%"), ("Los Angeles", "3", "5", "0", "8", "37.5%")], [2012, 2013]),
        }
        for key, (phases, venues, vacated) in expected.items():
            with self.subTest(series=key):
                card = next(card for card in render.FOOTBALL_EDITORIAL["rivalries"] if card["key"] == key)
                data = render.FOOTBALL_RESULTS["rivalries"][key]
                self.assertEqual([(phase, sum(row["stage"] == phase for row in data)) for phase, _ in phases], phases)
                self.assertEqual([row["year"] for row in data if row.get("vacated")], vacated)
                self.assertTrue(all(row["site"] == "neutral" for row in data if row["stage"] != "Regular season"))
                body = self.files[card["route"] + "index.html"].decode()
                table = re.search(r"<caption>Results by venue</caption>.*?<tbody>(.*?)</tbody>", body)
                self.assertIsNotNone(table)
                self.assertEqual([tuple(re.findall(r"<t[hd][^>]*>([^<]+)</t[hd]>", row))
                                  for row in re.findall(r"<tr>(.*?)</tr>", table[1])], venues)
                for phase, _ in phases:
                    self.assertIn(f"<caption>{phase} scores</caption>", body)
                self.assertEqual(body.count("<td>Win vacated</td>"), len(vacated))
                self.assertIn("School-reported all-time series", body)
                for team, _ in card["links"]:
                    self.assertIn(render.ORIGIN + "/" + card["route"],
                                  {urljoin(render.ORIGIN + "/" + team, href) for href in self.pages["/" + team].refs})

    def test_batch_4g_team_records_notes_and_search(self):
        series = {
            "football": (render.FOOTBALL_RESULTS, {
                "penn-state": (2016, [10, 2, 0], "24–21"),
                "clemson": (2018, [12, 0, 0], "15–0"),
                "auburn": (2010, [12, 0, 0], "109 yards"),
            }),
            "basketball": (render.BASKETBALL_RESULTS, {
                "texas-tech": (2019, [26, 5, 0], "31.9%"),
                "usc": (2021, [21, 6, 0], "85–51"),
                "nebraska": (2026, [26, 5, 0], "76–47"),
            }),
        }
        for sport, (results, schools) in series.items():
            directory = f"/college-{sport}/teams/"
            for school, (year, record, headline_fact) in schools.items():
                with self.subTest(sport=sport, school=school):
                    route = f"{directory}{school}/"
                    stats = results["teams"][school]
                    rows = stats["seasons"]
                    self.assertEqual([row["year"] for row in rows], list(range(2006, 2027)))
                    self.assertEqual(rows[year - 2006]["record"], record)
                    self.assertTrue(3 <= len(stats["notes"]) <= 5)
                    body = self.files[route.lstrip("/") + "index.html"].decode()
                    self.assertIn(headline_fact, body)
                    self.assertIn("Observed regular-season records", body)
                    self.assertIn(render.STORE, body)
                    for parent in ("/", directory):
                        self.assertIn(render.ORIGIN + route,
                                      {urljoin(render.ORIGIN + parent, ref) for ref in self.pages[parent].refs})
        usc = render.BASKETBALL_RESULTS["teams"]["usc"]["seasons"]
        self.assertIsNone(usc[2]["record"])
        self.assertTrue(usc[2]["partial"])
        iron_bowl = "/college-football/rivalries/alabama-vs-auburn/"
        self.assertIn(render.ORIGIN + "/college-football/teams/auburn/",
                      {urljoin(render.ORIGIN + iron_bowl, ref) for ref in self.pages[iron_bowl].refs})

    def test_batch_4g_rivalry_played_credit_venues_and_links(self):
        expected = {
            "oregon-washington": ("football", [20, 1], 21, 0, [
                ("Eugene", "7", "3", "0", "10", "70.0%"), ("Seattle", "8", "2", "0", "10", "80.0%"),
                ("Las Vegas (neutral)", "0", "1", "0", "1", "0.0%")]),
            "florida-georgia": ("football", [21], 21, 0, [
                ("Jacksonville (neutral)", "8", "12", "0", "20", "40.0%"),
                ("Atlanta (neutral)", "0", "1", "0", "1", "0.0%")]),
            "arizona-ucla": ("basketball", [37, 10], 47, 5, [
                ("Arizona home", "9", "6", "15", "60.0%"), ("UCLA home", "3", "13", "16", "18.8%"),
                ("Neutral site", "5", "6", "11", "45.5%")]),
            "gonzaga-saint-marys": ("basketball", [42, 15], 57, 0, [
                ("Spokane", "16", "5", "21", "76.2%"), ("Moraga", "13", "8", "21", "61.9%"),
                ("Las Vegas (neutral)", "11", "4", "15", "73.3%")]),
        }
        for key, (sport, phases, played, vacated, venues) in expected.items():
            with self.subTest(series=key):
                editorial, results = ((render.FOOTBALL_EDITORIAL, render.FOOTBALL_RESULTS)
                                      if sport == "football" else (render.BASKETBALL_EDITORIAL, render.BASKETBALL_RESULTS))
                card = next(card for card in editorial["rivalries"] if card["key"] == key)
                rows = results["rivalries"][key]
                self.assertEqual(len(rows), played)
                self.assertEqual(sum(bool(row.get("vacated")) for row in rows), vacated)
                self.assertEqual([sum(row["stage"] == phase for row in rows) for phase in card["stages"]], phases)
                body = self.files[card["route"] + "index.html"].decode()
                table = re.search(r"<caption>Results by venue</caption>.*?<tbody>(.*?)</tbody>", body)
                self.assertIsNotNone(table)
                self.assertEqual([tuple(re.findall(r"<t[hd][^>]*>([^<]+)</t[hd]>", row))
                                  for row in re.findall(r"<tr>(.*?)</tr>", table[1])], venues)
                self.assertEqual(body.count("<td>Vacated result</td>"), vacated)
                for destination, _ in card["links"]:
                    if destination.endswith("/teams/"):
                        continue
                    self.assertIn(render.ORIGIN + "/" + card["route"],
                                  {urljoin(render.ORIGIN + "/" + destination, ref)
                                   for ref in self.pages["/" + destination].refs})
        arizona = render.BASKETBALL_RESULTS["rivalries"]["arizona-ucla"]
        self.assertEqual([(row["year"], row["score"]) for row in arizona if row.get("vacated")],
                         [(2017, [96, 85]), (2017, [72, 77]), (2017, [86, 75]), (2018, [74, 82]), (2018, [78, 67])])
        pac12 = render.FOOTBALL_RESULTS["rivalries"]["oregon-washington"]
        self.assertTrue(all(row["year"] != 2020 for row in pac12))
        self.assertIn({"year": 2023, "site": "neutral", "score": [31, 34], "stage": "Pac-12 Championship"}, pac12)

    def test_determinism_and_unexpected_file(self):
        self.assertEqual(self.files, render.outputs())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            render.write_artifact(root, self.files)
            render.write_artifact(root, self.files, check=True)
            (root/"unexpected.sqlite").write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "Unexpected artifact"):
                render.write_artifact(root,self.files,check=True)


if __name__ == "__main__":
    unittest.main()
