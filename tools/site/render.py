"""Render reviewed SportsNerd content to static HTML with no external dependencies."""
import argparse
from datetime import date
import json
import posixpath
from html import escape
from functools import lru_cache
from pathlib import Path
from string import Template
from urllib.parse import urlencode

from pilot_discoveries import checked_date, margin_chart, streak_chart, wins_chart
from team_colors import palette_tokens, team_tokens
import landing_research
import team_page_layout
import team_research

SITE = Path(__file__).resolve().parent
SOURCE = SITE / "content"
CONFIG = json.loads((SOURCE / "config.json").read_text(encoding="utf-8-sig"))
ORIGIN = CONFIG["origin"].rstrip("/")
BASE = CONFIG["base_path"]
COMPANY = CONFIG["company_origin"].rstrip("/")
STORE = CONFIG["app_store"]
ARTICLE = "insights/byu-basketball-8-1/"
FEATURES = ("season-comparisons", "matchups", "time-machine", "stats-lab")
LABELS = dict(zip(FEATURES, ("Season Comparisons", "Matchups", "Time Machine", "Stats Lab")))
NAV = (("", "Home"), ("college-football/", "Football"), ("college-basketball/", "Basketball"),
       ("insights/", "Nerd Notes"), ("features/", "Research tools"))
ICON = "assets/icon.png?v=build22"
WORDMARK = '<span class="sn-wordmark">SPORTS<span>NERD</span></span>'
DEFAULT_SOCIAL = "sportsnerd-1-2-social.jpg"
TIME_MACHINE_SOCIAL = "time-machine-social.jpg"
SOCIAL_ALT = {
    DEFAULT_SOCIAL: "SportsNerd: Get Game Ready. App Store screenshots of the BYU football dashboard and a basketball Nerd Note.",
    TIME_MACHINE_SOCIAL: "SportsNerd Time Machine showing Duke basketball seasons with matching starts and their confirmed finishes.",
}
HISTORY = json.loads((SOURCE / "season-history.json").read_text(encoding="utf-8"))
PILOTS = json.loads((SOURCE / "pilot-discoveries.json").read_text(encoding="utf-8-sig"))
RESEARCH_PILOT = json.loads((SOURCE / "research-pilot.json").read_text(encoding="utf-8"))
EXPANSION = json.loads((SOURCE / "research-expansion.json").read_text(encoding="utf-8"))
BASKETBALL_RESULTS = json.loads((SOURCE / "basketball-research-results.json").read_text(encoding="utf-8"))
BASKETBALL_EDITORIAL = json.loads((SOURCE / "basketball-research-editorial.json").read_text(encoding="utf-8"))
FOOTBALL_RESULTS = json.loads((SOURCE / "football-research-results.json").read_text(encoding="utf-8"))
FOOTBALL_EDITORIAL = json.loads((SOURCE / "football-research-editorial.json").read_text(encoding="utf-8"))
GAME_DAY_PROMOTION = "Take SportsNerd to game day."
DEFAULT_PROMOTION = "Follow your favorite college teams, explore past seasons and see what happened after similar starts."


def url(route):
    return ORIGIN + BASE + route


def relative(current, target):
    path = posixpath.relpath(BASE + target.split("?")[0], start=BASE + current)
    if target.endswith("/"):
        path += "/"
    elif "?" in target:
        path += "?" + target.split("?", 1)[1]
    return path if target else (path if path.endswith("/") else path + "/")


def link(current, target, label):
    return f'<a href="{escape(relative(current, target))}">{escape(label)}</a>'


def section(title, text):
    return f"<section><h2>{escape(title)}</h2><p>{text}</p></section>"


def grouped(*sections):
    return '<div class="research-grid">' + "".join(sections) + "</div>"


def feature(slug):
    return f"features/{slug}/"


def related(route, links):
    if "/teams/" in route and route.split("/")[0] + "/" in DIRECTORY_LABELS:
        directory = dict(directory_entries(route.split("/")[0] + "/"))
        for path, card in HISTORY["rivalries"].items():
            if any(directory.get(name) == route for name in card["names"]):
                links = (*links, (path, " vs. ".join(card["names"]) + " history"))
    items = "".join(f"<li>{link(route, target, label)}</li>" for target, label in links)
    return f'<section class="research-aside"><h2>Related research</h2><ul>{items}</ul></section>'


def navigation(route):
    links = []
    for target, label in NAV:
        current = ' aria-current="page"' if route == target else (
            ' aria-current="location"' if target and route.startswith(target) else "")
        links.append(f'<a href="{relative(route,target)}"{current}>{label}</a>')
    menu = download = ""
    if is_team_route(route) or route in ("", *DIRECTORY_LABELS):
        menu = '<details class="team-menu"><summary aria-label="Navigation menu"><span></span></summary></details>'
    if is_team_route(route):
        download = f'<a class="nav-download" href="{escape(app_store_url(route))}">Get the App</a>'
    return (f'<div class="sn-secondary"><div class="sn-secondary-inner">'
            f'<a class="sn-identity" href="{relative(route,"")}"><img src="{relative(route,ICON)}" alt="" width="30" height="30">{WORDMARK}</a>'
            f'{download}{menu}<nav aria-label="SportsNerd navigation">' + "".join(links) + "</nav></div></div>")


def breadcrumbs(route, trail):
    trail = [("", "SportsNerd"), *trail]
    items = [f"<li>{link(route, target, label)}</li>" for target,label in trail[:-1]]
    items.append(f'<li aria-current="page">{escape(trail[-1][1])}</li>')
    schema = {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
        {"@type":"ListItem","position":i,"name":label,"item":url(target)}
        for i,(target,label) in enumerate(trail,1)]}
    return '<nav class="research-breadcrumb" aria-label="Breadcrumb"><ol>'+"".join(items)+"</ol></nav>", schema


def app_screenshot(route, file, alt, caption="", *, priority=False, height=1304):
    path = relative(route, "assets/" + file)
    hint = ' fetchpriority="high"' if priority else ' decoding="async"'
    label = escape(f"View full-size screenshot: {alt}")
    description = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
    return (f'<figure class="app-screenshot"><a href="{path}" aria-label="{label}">'
            f'<img src="{path}" alt="{escape(alt)}" width="600" height="{height}"{hint}>'
            f'<span class="screenshot-size">View full size</span></a>{description}</figure>')


def template(name, **values):
    source = (SITE / "templates" / (name+".html")).read_text(encoding="utf-8-sig")
    return Template(source).substitute({"featured": "", "metrics": "", "article_style": "", "series_type": "rivalry", "sport_label": "College football", **values})


def metric_cards(items):
    return '<dl class="research-metrics">' + "".join(
        f'<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>' for label, value in items
    ) + '</dl>'


def app_store_url(route):
    """Apple campaign links require the developer's App Store Connect provider token."""
    provider = CONFIG.get("apple_provider_token")
    if not provider:
        return STORE
    if not isinstance(provider, str) or not provider.isascii() or not provider.isdecimal():
        raise ValueError("Expected the numeric App Store Connect provider token")
    parts = route.strip("/").split("/")
    if "rivalries" in parts:
        campaign = "website-rivalries"
    else:
        campaign = {"college-football": "website-football",
                    "college-basketball": "website-basketball"}.get(parts[0], "website-general")
    return STORE + "?" + urlencode({"pt": provider, "ct": campaign, "mt": "8"})


def app_store_badge(route, width, height):
    return (f'<a class="store-badge" href="{escape(app_store_url(route))}"><img src="/assets/download-on-the-app-store.svg" '
            f'width="{width}" height="{height}" alt="Download SportsNerd on the App Store"></a>')


def download_promotion(route, heading, copy):
    return (f'<aside class="research-download" aria-labelledby="research-download-heading">'
            f'<div class="research-download-identity"><img src="{relative(route, ICON)}" width="32" height="32" alt="">'
            f'<p>{WORDMARK} for iPhone</p></div>'
            f'<h2 id="research-download-heading">{escape(heading)}</h2><p>{escape(copy)}</p>'
            f'{app_store_badge(route, 120, 40)}<p class="research-download-offer">Free to download · 7 days of Pro included.</p></aside>')


def promotion(route, heading, copy):
    return (f'<section class="research-promo"><img src="{relative(route, ICON)}" width="64" height="64" alt="">'
            f'<div><p class="research-kicker">{WORDMARK} · Go beyond the scoreboard</p>'
            f'<h2>{escape(heading)}</h2><p>{escape(copy)}</p>{app_store_badge(route, 150, 50)}</div></section>')


def season_line(team, rows):
    width, height = 720, 220
    points = [(79 + i * 607 / (len(rows) - 1), 177 - pct(row["record"]) * 148)
              for i, row in enumerate(rows)]
    grid = "".join(f'<line x1="79" x2="686" y1="{y}" y2="{y}"/><text x="72" y="{y+4}" text-anchor="end">{value}%</text>'
                   for y, value in ((29,100), (103,50), (177,0)))
    markers = "".join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{5 if row["season"] == 2020 else 3.5}"/>'
                      for (x,y),row in zip(points, rows))
    labels = "".join(f'<text x="{x:.2f}" y="204" text-anchor="middle">{row["season"]}</text>'
                     for (x,_),row in zip(points, rows) if row["season"] in {2006, 2010, 2015, 2020, 2025})
    path = " ".join(f"{x:.2f},{y:.2f}" for x,y in points)
    return (f'<figure class="research-chart research-line"><figcaption><strong>Observed regular-season winning percentage</strong>'
            f'<span>2006–2025 · 2020 was abbreviated (5 games). Full values are in the records table.</span></figcaption>'
            f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(team)} observed regular-season win percentage by year, with exact values in the records table">'
            f'{grid}<polyline points="{path}"/>{markers}{labels}</svg></figure>')


def research_directory(route, groups):
    return '<div class="research-directory">' + "".join(
        f'<section><h2>{escape(title)}</h2><ul>' +
        "".join(f'<li>{link(route, target, label)}</li>' for target, label in entries) + '</ul></section>'
        for title, entries in groups if entries
    ) + '</div>'


def sport_feature(route):
    if route == "college-football/":
        rows = phase2_data()["ohio_state"]
        eligible, perfect, others = checkpoint_groups(rows)
        groups = [("9–0 starts", perfect), ("Other starts", others)]
        chart = comparison_chart("Average winning percentage after game nine", "Regular-season games only · 0–100%",
                                 [(label, average_after_checkpoint(group), 1, f"{average_after_checkpoint(group):.1%}", "") for label, group in groups])
        heading = "Ohio State’s 9–0 starts"
        copy = (f"{len(perfect)} of {len(eligible)} eligible seasons started 9–0. "
                + link(route, OHIO, "Read the Ohio State analysis"))
    else:
        chart = byu_wins_chart(BYU_MATCHES)
        heading = "Four BYU teams started 8–1"
        copy = "They finished with 23 to 30 wins. " + link(route, ARTICLE, "See what happened next")
    return f'<section class="research-featured"><div><h2>{heading}</h2><p>{copy}</p></div>{chart}</section>'


SPORT_PHOTO_HEIGHTS = {"football": 655, "basketball": 768}


def sport_photo(route, sport, *, hero=False):
    small = relative(route, f"assets/{sport}-stadium-704.webp")
    large = relative(route, f"assets/{sport}-stadium-1536.webp")
    sizes = ("(max-width: 35rem) 58rem, (max-width: 74rem) 100vw, 72rem" if hero else
             "(max-width: 35rem) calc(100vw - 2rem), (max-width: 74rem) 50vw, 36rem")
    priority = ' fetchpriority="high"' if hero else ''
    return (f'<img class="sport-photo" src="{small}" srcset="{small} 704w, {large} 1536w" sizes="{sizes}"'
            f' width="1536" height="{SPORT_PHOTO_HEIGHTS[sport]}" alt=""{priority}>')


def sport_landing(route, sport, title, intro, body):
    return (f'<section class="sport-masthead sport-{sport}">{sport_photo(route, sport, hero=True)}'
            f'<div class="sport-masthead-copy">'
            f'<h1>{escape(title)}</h1><p class="research-lead">{escape(intro)}</p>'
            f'<a href="#teams">Search the team directory →</a></div></section>{body}')


def page(route, heading, description, trail, content, social=DEFAULT_SOCIAL, article=None,
         app=None, script=None, call_to_action=DEFAULT_PROMOTION, promotion_title=GAME_DAY_PROMOTION,
         download_title=None, footer_source=""):
    crumbs, crumb_schema = breadcrumbs(route, trail)
    title = heading + " | SportsNerd"
    schemas = [s for s in (crumb_schema, article, app) if s]
    schema_html = "\n".join('<script type="application/ld+json">'+json.dumps(s,ensure_ascii=False).replace("<", "\\u003c")+"</script>" for s in schemas)
    legal = " ".join(link(route, target+"/", label) for target,label in
                     (("privacy","Privacy Policy"),("terms","Terms of Use"),("support","Support")))
    download_slot = "<!-- research-download -->"
    has_download = download_slot in content
    if content.count(download_slot) > 1:
        raise ValueError(f"Expected one research download slot for {route}")
    content = content.replace(download_slot, "", 1)
    team_page = is_team_route(route)
    landing_page = route in ("", *DIRECTORY_LABELS)
    if team_page:
        script = "assets/season-explorer.js"
        footer_source = f'<p>{attribution(research_teams()[route]["sport"])}</p>'
    script_tag = f'\n<script defer src="{relative(route, script)}"></script>' if script else ""
    stylesheet = '\n<link rel="stylesheet" href="/assets/team-page.css">' if team_page or landing_page else ""
    if landing_page:
        stylesheet += '\n<link rel="stylesheet" href="/assets/landing.css">'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{url(route)}">
<meta property="og:type" content="{'article' if article else 'website'}">
<meta property="og:site_name" content="SportsNerd">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{url(route)}">
<meta property="og:image" content="{url('assets/'+social)}">
<meta property="og:image:alt" content="{escape(SOCIAL_ALT[social])}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/png" href="{relative(route,ICON)}">
<meta name="theme-color" content="#101b2b">
<link rel="stylesheet" href="{relative(route,'assets/research.css')}">
<link rel="stylesheet" href="/assets/foundation.css">{stylesheet}
{schema_html}{script_tag}
</head>
<body class="product-preview research-site{' team-page' if team_page or landing_page else ''}{' landing-page' if landing_page else ''}">
<a class="skip" href="#main">Skip to content</a>
<header>{navigation(route)}</header>
<main id="main" class="research-main">
{crumbs if route else ""}
{content}
{download_promotion(route, download_title or promotion_title, call_to_action) if has_download else ""}
</main>
<footer class="site-footer"><a class="sn-identity" href="{relative(route, "")}">{WORDMARK}</a><a href="{COMPANY}/">Southeast Adventures LLC</a><nav aria-label="Legal and support">{link(route,"methodology/","Methodology")} {legal}</nav>{footer_source}</footer>
</body>
</html>
"""


def landing(route, title, intro, label, body, links, media=""):
    return template("landing",label=escape(label),heading=escape(title),intro=escape(intro),
                    media=media,body=body,related=related(route,links) if links else "")


def pages():
    data = {}
    for route, title, intro, first, second, links in (
        ("college-football/", "College Football Stats and Research",
         "Compare college football seasons at equivalent checkpoints and put a team’s record in context.",
         ("Week or game count?", "Use the same football week to compare calendar progress. Switch to completed games when byes leave teams with different numbers of games."),
         ("Follow a matchup across seasons", "Look at the head-to-head series, then compare results against shared opponents. Keep home, away and neutral sites in view."),
         ((RIVALRY,"Michigan vs. Ohio State rivalry"),("college-football/rivalries/alabama-vs-auburn/","Iron Bowl history"),("college-football/rivalries/byu-vs-utah/","Holy War history"),(feature("season-comparisons"),"Season comparisons"))),
        ("college-basketball/", "College Basketball Stats and Research",
         "Explore men’s college basketball starts, historical seasons and player performance with clear comparisons.",
         ("Compare starts by completed games", "Use game count rather than calendar weeks. Nine games compares the same amount of basketball even when teams played on different dates."),
         ("Read efficiency alongside volume", "Check the stat, the sample and the qualifying group. A total and an efficiency rate answer different questions."),
         ((CALCULATOR,"True shooting percentage calculator"),("college-basketball/calculators/effective-field-goal-percentage/","Effective field goal percentage calculator"),(ARTICLE,"BYU after an 8–1 start"),(feature("stats-lab"),"Stats Lab"))),
    ):
        sport = "football" if route.endswith("football/") else "basketball"
        additions = phase3a_editorial()
        rivalries = tuple((card["route"], " vs. ".join(card["names"]) + " rivalry")
                          for card in additions.values() if card["sport"] == sport and "names" in card)
        rivalries += tuple((path, " vs. ".join(card["names"])) for path, card in HISTORY["rivalries"].items()
                           if card["sport"] == sport)
        if sport == "football":
            rivalries = links[:3] + rivalries + ((ALABAMA_TENNESSEE, "Alabama vs. Tennessee rivalry history"),)
            rivalries += tuple((card["route"], " vs. ".join(card["names"]))
                               for card in FOOTBALL_EDITORIAL["rivalries"] if card["key"] != "red-river")
            groups = (("Rivalry history", rivalries), ("Feature guides", links[3:]))
        else:
            rivalries += ((KENTUCKY_LOUISVILLE, "Kentucky vs. Louisville rivalry history"),)
            rivalries += tuple((card["route"], " vs. ".join(card["names"]))
                               for card in BASKETBALL_EDITORIAL["rivalries"])
            groups = (("Rivalry history", rivalries), ("Statistical calculators", links[:2]),
                      ("Original research", links[2:3]), ("Feature guides", links[3:]))
        body = (landing_content(route) + sport_feature(route) + research_directory(route, groups) +
                grouped(section(*first), section(*second)) + "<!-- research-download -->")
        data[route] = page(route, title, intro, [(route, title)], sport_landing(route, sport, title, intro, body),
            script="assets/team-search.js", footer_source=f'<p>{attribution(sport)}</p>',
            call_to_action="Compare football seasons and study your next opponent." if sport == "football" else
                "Compare basketball seasons, follow your team and explore matchup trends.",
            promotion_title="See where your team stands" if sport == "football" else "Put your team’s start in context")
    route = "insights/"
    title = "College Sports Research and Insights"
    intro = "Original historical research with a clear question, a stated comparison group and an explanation of what the data can support."
    featured = discovery(route, headline="We’ve been here before.",
                         title="BYU Basketball: What Happens After an 8–1 Start?",
                         copy="Four comparable BYU seasons finished with 23 to 30 wins.",
                         scope="Four prior men’s basketball seasons that matched after nine completed games.",
                         target=ARTICLE, values=(("Matched seasons", "4"), ("Final wins", "23–30")))
    data[route] = page(route,title,intro,[(route,"Insights")],landing(route,title,intro,"Nerd Notes",
        featured + section("How to read our research", "Look for the number of eligible seasons, the matching rule and confirmed final records. A historical sample describes those seasons and does not forecast the next one."),
        (("college-basketball/","Basketball research"),("college-football/","Football research"))))
    route = "features/"
    title = "SportsNerd Features"
    intro = "Choose a tool based on the question you want to answer about a team, season or matchup."
    descriptions = (
        "Compare season progress at equal checkpoints.",
        "See head-to-head history and shared opponents.",
        "Find seasons that started with the same record.",
        "Explore team and player stats and rankings.",
    )
    data[route] = page(route,title,intro,[(route,"Features")],landing(route,title,intro,"Research tools",
        grouped(*(section(LABELS[key], desc+" "+link(route,feature(key),"Explore "+LABELS[key])) for key,desc in zip(FEATURES,descriptions))),
        (("college-football/","Football"),("college-basketball/","Basketball"),("insights/","Insights"))))
    features = {
        "season-comparisons": ("Compare season progress through the same number of completed games, or the same football week.",
            "Compare a team after seven games across several seasons. Cumulative wins show when the paths diverged. A football week can include a bye, so compare by games when equal opportunities matter.",
            "trends.webp","SportsNerd Trends showing cumulative wins and a season results heat map for Tennessee football"),
        "matchups": ("Put a college sports matchup in context with previous meetings and common opponents.",
            "Check where previous games were played and when they took place. Then compare results against shared opponents within a season. Different venues and schedules help explain why similar results can carry different context.",
            "matchups.webp","SportsNerd Matchups showing Duke and North Carolina men’s basketball head-to-head history"),
        "time-machine": ("Find historical seasons with the same record at an equivalent checkpoint and see how they finished.",
            "Select a completed-game checkpoint, then look at each matching season’s path and confirmed final record. For BYU men’s basketball, use the 8–1 research to see the method and its limits.",
            "time-machine.webp","SportsNerd Time Machine showing Duke men’s basketball seasons with matching starts"),
        "stats-lab": ("Explore college team and player statistics, rankings and interactive comparisons.",
            "Use a scatterplot to compare two metrics. Read the qualification criteria and the sample, then inspect a selected player. A chart shows the comparison group and can differ when a sport or scope changes.",
            "",""),
    }
    feature_promotions = {
        "season-comparisons": "Open Trends and see where your team pulled ahead or fell behind its earlier seasons.",
        "matchups": "Pick a pair of teams to explore their series and compare performance against shared opponents.",
        "time-machine": "History has a story to tell. Choose a checkpoint and see how teams with the same record finished.",
        "stats-lab": "Choose the metrics that matter to you and see where a team or player stands among qualified peers.",
    }
    for key,(intro,example,file,alt) in features.items():
        route = feature(key)
        heading = LABELS[key]
        data[route] = page(route,heading,intro,[("features/","Features"),(route,heading)],
            landing(route,heading,intro,"SportsNerd feature",grouped(section("Try this comparison",example),
                section("Availability","Pro includes historical comparisons and advanced research. Full current-season schedules and scores remain free.")),
                ((ARTICLE,"BYU after an 8–1 start"),("features/","All features")),
                app_screenshot(route,file,alt,heading) if file else ""),
            promotion_title="Find out how similar seasons ended" if key == "time-machine" else f"Explore {heading} in SportsNerd",
            call_to_action=feature_promotions[key])
    data[ARTICLE] = byu_article()
    data.update(phase2_pages())
    data.update(phase2b_pages())
    data.update(phase3a_pages())
    data.update(expansion_pages())
    data.update(football_research_pages())
    data.update(basketball_research_pages())
    for route, card in HISTORY["teams"].items():
        data[route] = history_team(route, card)
    for route, card in HISTORY["rivalries"].items():
        data[route] = history_rivalry(route, card)
    return data


BYU_MATCHES = (("2009–10",30,6),("2021–22",24,11),("2023–24",23,11),("2025–26",23,12))


def byu_wins_chart(results):
    return comparison_chart("Final wins after an 8–1 start", "0–30 win scale",
                            [(label, wins, 30, f"{wins} wins", "") for label, wins, _ in results])


def byu_article():
    route = ARTICLE
    title = "BYU Basketball: What Happens After an 8–1 Start?"
    intro = "Four prior BYU men’s basketball teams started 8–1 through nine completed games. They finished between 23 and 30 wins, and three finished with 23 or 24."
    results = BYU_MATCHES
    post_checkpoint = [(label, f"{wins}–{losses}", f"{wins-8}–{losses-1}")
                       for label, wins, losses in results]
    recap = " ".join(f"The {label} team went {remaining} after game nine and finished {final}."
                     for label, final, remaining in post_checkpoint)
    rows = "".join(f'<tr><th scope="row">{label}</th><td>8–1</td><td>{remaining}</td><td>{final}</td></tr>' for label,final,remaining in post_checkpoint)
    chart = byu_wins_chart(results)
    table = f'<table class="research-table"><caption>Records for the four matched seasons</caption><thead><tr><th scope="col">Season</th><th scope="col">Through 9</th><th scope="col">After game 9</th><th scope="col">Final</th></tr></thead><tbody>{rows}</tbody></table>'
    updated = "2026-12-07"
    published = CONFIG["byu_8_1_published_on"]
    modified = max(updated, date.fromisoformat(published).isoformat()) if published else updated
    displayed = date.fromisoformat(published or updated)
    date_label = f"{displayed:%B} {displayed.day}, {displayed.year}"
    schema = {"@context":"https://schema.org","@type":"Article","headline":title,"description":intro,
              "dateCreated":updated,"dateModified":modified,"mainEntityOfPage":url(route),
              "image":url("assets/"+TIME_MACHINE_SOCIAL),
              "author":{"@type":"Organization","name":"SportsNerd","url":url("")},
              "publisher":{"@type":"Organization","name":"Southeast Adventures LLC","url":COMPANY+"/"}}
    if published:
        schema["datePublished"] = displayed.isoformat()
    content = template("article",heading=escape(title),intro=escape(intro),date_value=displayed.isoformat(),
        metrics=metric_cards((("Matching seasons",str(len(results))), ("Final wins",f"{min(r[1] for r in results)}–{max(r[1] for r in results)}"), ("Record through nine games","8–1"))),
        date_label=date_label,date_prefix="Published" if published else "Updated",chart=chart,table=table,
        findings=section("What happened next?", recap + " These historical results describe four teams and do not predict a future finish."),
        coverage=section("Historical coverage", "The snapshot contained 21 prior BYU men’s seasons with at least nine completed games, from 2005–06 through 2025–26. All four 8–1 matches had verified final records. Eligibility required reaching game nine. A final record additionally required confirmed season closure."),
        method=section("Methodology", "SportsNerd ordered observed regular-season and postseason results by game start and game ID, then matched exactly eight wins and one loss after nine completed games. Canceled and unfinished fixtures do not count as completed games. The 2021–22 Portland fixture is treated as canceled, consistent with the <a href=\"https://portlandpilots.com/sports/mens-basketball/schedule/2021-22\">official Portland schedule</a>. Final records include postseason games in the verified record. The cutoff was December 6, 2026 (UTC)."),
        attribution=section("Data source", "Data provided by <a href=\"https://collegebasketballdata.com/\">CollegeBasketballData.com</a>. SportsNerd calculated the checkpoint matches and final records from its private historical snapshot."),
        related=related(route,((feature("time-machine"),"How Time Machine works"),("college-basketball/","College basketball research"))))
    return page(route,title,intro,[("insights/","Insights"),(route,title)],content,TIME_MACHINE_SOCIAL,schema,
                promotion_title="Find your team’s matches in Time Machine",
                call_to_action="Open Time Machine to find seasons that matched your team’s record and see their confirmed finishes.")


OHIO = "college-football/teams/ohio-state/"
DUKE = "college-basketball/teams/duke/"
RIVALRY = "college-football/rivalries/michigan-vs-ohio-state/"
GONZAGA = "college-basketball/teams/gonzaga/"
CALCULATOR = "college-basketball/calculators/true-shooting-percentage/"
VACATED = "https://ohiostatebuckeyes.com/sports/2018/7/2/2010-football-season"
SERIES = "https://ohiostatebuckeyes.com/sports/football/opponent-history/university-of-michigan/12"
DUKE_FINALE = "https://goduke.com/news/2026/3/8/mens-basketball-no-1-duke-defeats-no-17-north-carolina-76-61-on-senior-night"


def phase2_data():
    return json.loads((SOURCE / "phase2-results.json").read_text(encoding="utf-8-sig"))


def season_name(year, sport):
    return str(year) if sport == "football" else f"{year-1}–{year % 100:02d}"


def record_label(record):
    return "–".join(map(str, record if record[2] else record[:2]))


def pct(record):
    wins, losses, ties = record
    return (wins + ties / 2) / (wins + losses + ties)


def table_html(caption, headers, rows):
    header = "".join(f'<th scope="col">{escape(label)}</th>' for label in headers)
    body = []
    for first, *cells in rows:
        body.append(f'<tr><th scope="row">{escape(str(first))}</th>'
                    + "".join(f"<td>{escape(str(value))}</td>" for value in cells) + "</tr>")
    return (f'<div class="research-table-wrap" role="region" aria-label="{escape(caption)}" tabindex="0">'
            f'<table class="research-table"><caption>{escape(caption)}</caption>'
            f'<thead><tr>{header}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def comparison_chart(title, scale, rows):
    bars = []
    for label, value, maximum, display, style in rows:
        bars.append(f'<li><strong>{escape(label)}</strong><span class="track" aria-hidden="true">'
                    f'<span class="{("bar phase2-bar " + style).rstrip()}" style="--bar-size:{100*value/maximum:.4f}%"></span>'
                    f'</span><span>{escape(display)}</span></li>')
    return (f'<figure class="research-chart"><figcaption><strong>{escape(title)}</strong> · {escape(scale)}'
            f'</figcaption><ol>{"".join(bars)}</ol></figure>')


def phase2_schema(kind, route, heading, summary):
    common = {"@context":"https://schema.org","@type":kind,"name":heading,"description":summary,"url":url(route)}
    if kind == "Article":
        common.update(headline=heading,mainEntityOfPage=url(route),
            author={"@type":"Organization","name":"SportsNerd","url":url("")},
            publisher={"@type":"Organization","name":"Southeast Adventures LLC","url":COMPANY+"/"})
    else:
        common.update(applicationCategory="SportsApplication",operatingSystem="Any",
                      offers={"@type":"Offer","price":"0","priceCurrency":"USD"})
    return common


def attribution(sport):
    provider = "CollegeFootballData" if sport == "football" else "CollegeBasketballData"
    return f'Data provided by <a href="https://{provider.lower()}.com/">{provider}.com</a>. '


def checkpoint_groups(seasons):
    eligible = [r for r in seasons if not r["unresolved"] and r["checkpoint"] is not None
                and sum(r["record"]) > sum(r["checkpoint"])]
    perfect = [r for r in eligible if r["checkpoint"] == [9, 0, 0]]
    others = [r for r in eligible if r["checkpoint"] != [9, 0, 0]]
    return eligible, perfect, others


def average_after_checkpoint(group):
    records = [tuple(total - start for total, start in zip(r["record"], r["checkpoint"]))
               for r in group]
    return sum(map(pct, records)) / len(records)


ALABAMA_TENNESSEE = "college-football/rivalries/alabama-vs-tennessee/"
KENTUCKY_LOUISVILLE = "college-basketball/rivalries/kentucky-vs-louisville/"
DUKE_UNC = "college-basketball/rivalries/duke-vs-north-carolina/"
NORTH_CAROLINA = "college-basketball/teams/north-carolina/"


def expansion_team(route):
    slug = route.split("/")[2]
    if route.startswith("college-basketball/"):
        return BASKETBALL_RESULTS["teams"].get(slug) or EXPANSION["teams"].get(slug, {})
    return EXPANSION["teams"].get(slug) or FOOTBALL_RESULTS["teams"].get(slug, {})


def supporting_discoveries(route):
    notes = expansion_team(route).get("notes")
    if not notes:
        return ""
    cards = "".join(f'<section><h3>{escape(title)}</h3><p>{escape(copy)}</p>'
                    f'<p class="discovery-scope">{escape(scope)}</p></section>'
                    for title, copy, scope, *_ in notes)
    return f'<section><h2>More Nerd Notes</h2><div class="research-grid">{cards}</div></section>'


def expansion_feature(route, card):
    headline, copy, scope, *extra = card["featured"]
    chart = table_html(*card["feature_table"]) if "feature_table" in card else ""
    values = [(label, f"{value:+.1f}") for label, value in extra[0][1]] if extra else ()
    subtitle = extra[0][0] if extra else card.get("subject", "The numbers behind the discovery")
    return discovery(route, headline=headline, title=subtitle, copy=copy, scope=scope,
                     target=feature(card.get("feature_target", "season-comparisons")), values=values, chart=chart, checked=RESEARCH_PILOT["checked"])


def team_research_links(route, links):
    additions = {
        "college-football/teams/oregon/": ("college-football/rivalries/oregon-vs-washington/", "Oregon vs. Washington rivalry history"),
        "college-basketball/teams/arizona/": ("college-basketball/rivalries/arizona-vs-ucla/", "Arizona vs. UCLA rivalry history"),
        "college-basketball/teams/ucla/": ("college-basketball/rivalries/arizona-vs-ucla/", "Arizona vs. UCLA rivalry history"),
        GONZAGA: ("college-basketball/rivalries/gonzaga-vs-saint-marys/", "Gonzaga vs. Saint Mary’s rivalry history"),
        "college-football/teams/alabama/": (ALABAMA_TENNESSEE, "Alabama vs. Tennessee rivalry history"),
        "college-football/teams/tennessee/": (ALABAMA_TENNESSEE, "Alabama vs. Tennessee rivalry history"),
        "college-football/teams/georgia/": ("college-football/rivalries/alabama-vs-georgia/", "Alabama vs. Georgia rivalry history"),
        "college-football/teams/notre-dame/": ("college-football/rivalries/notre-dame-vs-usc/", "Notre Dame vs. USC rivalry history"),
        "college-football/teams/usc/": ("college-football/rivalries/notre-dame-vs-usc/", "Notre Dame vs. USC rivalry history"),
        "college-basketball/teams/duke/": (DUKE_UNC, "Duke vs. North Carolina rivalry history"),
        "college-basketball/teams/kentucky/": (KENTUCKY_LOUISVILLE, "Kentucky vs. Louisville rivalry history"),
        "college-basketball/teams/kansas/": (NORTH_CAROLINA, "North Carolina basketball records"),
        "college-basketball/teams/uconn/": ("college-basketball/teams/duke/", "Duke basketball records"),
    }
    if route == "college-basketball/teams/kansas/":
        return (*links, additions[route], ("college-basketball/rivalries/kansas-vs-missouri/", "Kansas vs. Missouri Border War history"))
    if route == "college-basketball/teams/kentucky/":
        return (*links, additions[route], ("college-basketball/rivalries/kentucky-vs-tennessee/", "Kentucky vs. Tennessee basketball history"),
                ("college-basketball/teams/tennessee/", "Tennessee basketball records"))
    if route == "college-basketball/teams/michigan-state/":
        return (*links, ("college-basketball/teams/michigan/", "Michigan basketball records"))
    if route == "college-football/teams/georgia/":
        return (*links, additions[route], ("college-football/rivalries/florida-vs-georgia/", "Florida vs. Georgia rivalry history"))
    if route == "college-football/teams/alabama/":
        return (*links, additions[route], *((card["route"], " vs. ".join(card["names"]))
                for card in FOOTBALL_EDITORIAL["rivalries"] if card["names"][0] == "Alabama"))
    return (*links, additions[route]) if route in additions else links


def team_page(route, team, sport, seasons):
    football = sport == "football"
    sport_label = "College football" if football else "Men’s college basketball"
    heading = f"{team} {'Football' if football else 'Men’s Basketball'} Records and History"
    first, last = (season_name(seasons[i]["season"],sport) for i in (0,-1))
    summary = f"Explore {team} season-by-season results from {first} through {last}, with winning percentages and comparisons after nine completed regular-season games."
    latest = seasons[-1]
    excluded = [r for r in seasons if r["unresolved"]]
    eligible, perfect, others = checkpoint_groups(seasons)
    perfect_mean = average_after_checkpoint(perfect)
    other_mean = average_after_checkpoint(others)
    strongest = max(pct(r["record"]) for r in eligible)
    best = ", ".join(season_name(r["season"], sport) for r in eligible if pct(r["record"]) == strongest)
    leader = (f"{team} finished {last} at {record_label(latest['record'])}, "
              f"a {pct(latest['record']):.1%} winning percentage. "
              f"The best winning percentage among seasons eligible for the nine-game comparison "
              f"was {strongest:.1%}, in {best}.")
    compare = (f"{len(perfect)} of {len(eligible)} eligible seasons started 9–0. "
               f"From game 10 through the regular-season finale, those {len(perfect)} teams averaged "
               f"a {perfect_mean:.1%} winning percentage, versus {other_mean:.1%} across the "
               f"{len(others)} seasons with other starts. Each season has equal weight. "
               "Eligibility requires at least ten completed games and no unresolved listings.")
    if excluded:
        names = ", ".join(season_name(r["season"], sport) for r in excluded)
        compare += (f" The {len(excluded)} seasons with unresolved listings ({names}) are excluded from both groups. "
                    "Their observed records remain in the table.")
    if football:
        compare += (" Ohio State’s abbreviated 5–0 season in 2020 is shown separately from full-length "
                    "undefeated seasons and did not reach game nine.")
    compare += " These historical results do not predict future results."

    def abbreviated(row):
        return football and row["season"] == 2020

    chart = comparison_chart("Winning percentage in the last six covered seasons", "0–100% scale",
        [(season_name(r["season"], sport) + (" (5 games)" if abbreviated(r) else ""),
          pct(r["record"]), 1, f"{pct(r['record']):.1%}", "") for r in seasons[-6:]])
    rows = [(season_name(r["season"], sport), record_label(r["record"]), f"{pct(r['record']):.1%}",
             record_label(r["checkpoint"]) if r["checkpoint"] else "Fewer than 9 games",
             "Abbreviated (5 games)" if abbreviated(r) else
             "Wins vacated" if football and r["season"] == 2010 else
             f"{r['unresolved']} unresolved" if r["unresolved"] else "—") for r in reversed(seasons)]
    exclusions = ("conference championship games, bowls and playoffs" if football else
                  "conference tournaments and the national postseason")
    coverage = (f"The table shows {len(seasons)} observed {team} "
                f"{'football' if football else 'men’s basketball'} regular seasons from {first} through {last}. "
                f"Records exclude {exclusions}.")
    if football:
        details = (f'The annual Michigan finale sets each season boundary. The 2020 meeting was canceled and Ohio State played five games. '
                   f'Ohio State’s 2010 on-field 11–1 includes 11 wins later vacated. Its official record is 0–1. '
                   f'<a href="{VACATED}">Ohio State’s 2010 season record</a>.')
        links = ((RIVALRY,"Michigan vs. Ohio State rivalry history"),(feature("season-comparisons"),"Compare season progress"))
    else:
        details = (f'The last non-neutral North Carolina game sets the regular-season boundary. '
                   f'<a href="{DUKE_FINALE}">Duke’s 2025–26 finale recap</a> confirms the latest boundary and record. '
                   'The snapshot has unscored or unresolved listings in 2013–14, 2020–21 and 2021–22. '
                   'The table reports observed results, and the checkpoint for those seasons uses observed games.')
        links = ((CALCULATOR,"True shooting percentage calculator"),(feature("stats-lab"),"Explore Stats Lab"),(ARTICLE,"BYU’s comparable starts"),
                 ("college-basketball/rivalries/duke-vs-north-carolina/","Duke vs. North Carolina rivalry history"))
    parent = "college-football/" if football else "college-basketball/"
    metrics = metric_cards(((f"{last} regular-season record", record_label(latest["record"])),
        ("Eligible seasons that started 9–0", f"{len(perfect)} of {len(eligible)}"),
        ("Remaining win rate after a 9–0 start", f"{perfect_mean:.1%}")))
    if football:
        metrics += season_line(team, seasons)
    body = team_content(route,colors=team_tokens(route),sport=sport_label,team=heading,
        summary=summary,metrics=metrics,
        featured=team_discovery(route, seasons),
        analysis=supporting_discoveries(route)+section("Best seasons in this window",leader),
        comparisons=section("How the best starts compare",compare)+chart+
            '<div id="season-records">'+table_html("Observed regular-season records",("Season","Record","Win %","Through game 9","Coverage note"),rows)+"</div>",
        coverage=section("Historical coverage",coverage),
        method=section("Methodology",attribution(sport)+details+" Winning percentage counts a tie as half a win. Cutoff July 1, 2026 UTC."),
        related=related(route,team_research_links(route,links)),app_store="")
    return page(route,heading,summary,[(parent,sport_label),(route,team)],body,
        article=phase2_schema("Article",route,heading,summary),
        promotion_title="Compare seasons in Trends",
        call_to_action="Open Trends to compare your team’s seasons at the same completed-game checkpoint.")


def rivalry_metrics(first, second, first_wins, second_wins, ties, vacated, vacated_label="Vacated results"):
    notes = [(f"{first} credited wins", str(first_wins)), (f"{second} credited wins", str(second_wins))]
    if ties or not vacated:
        notes.append(("Ties", str(ties)))
    if vacated:
        notes.append((vacated_label, str(vacated)))
    return metric_cards(notes)


def rivalry_distribution(first, second, first_wins, second_wins, ties, vacated, colors=("", "")):
    total = first_wins + second_wins + ties + vacated
    if not total:
        return ""
    rows = [(first, first_wins, total, f"{first_wins} wins", colors[0]),
            (second, second_wins, total, f"{second_wins} wins", colors[1])]
    if ties:
        rows.append(("Ties", ties, total, str(ties), ""))
    if vacated:
        rows.append(("Vacated", vacated, total, "1 game" if vacated == 1 else f"{vacated} games", "vacated"))
    return comparison_chart("Credited wins in the covered meetings", f"Bars use the {total} played games as the scale", rows)


def rivalry_page(data):
    route = RIVALRY
    heading = "Michigan vs. Ohio State Football Rivalry: All-Time Record and Recent Scores"
    pilot = RESEARCH_PILOT["michigan_ohio_state"]
    games = [*data["rivalry"], pilot["latest"]]
    awarded = [r for r in games if r["season"] != 2010]
    ohio = sum(a > b for a, b in (r["score"] for r in awarded))
    michigan = sum(a < b for a, b in (r["score"] for r in awarded))
    ties = len(awarded) - ohio - michigan
    intro = (f"Ohio State leads the covered 2006–2026 games with {ohio} credited wins to Michigan’s {michigan}. "
             "But Michigan won four meetings in a row from 2021 through 2024, including two trips to Columbus. "
             "See the scores, venue splits and why the schools report different all-time records.")
    columbus = set(pilot["columbus"])
    venue_groups = []
    for label, first, last in (("2006–19", 2006, 2019), ("2021–26", 2021, 2026)):
        for venue, in_columbus in (("Columbus", True), ("Ann Arbor", False)):
            group = [r for r in awarded if first <= r["season"] <= last
                     and (r["season"] in columbus) == in_columbus]
            wins = sum(a < b for a, b in (r["score"] for r in group))
            venue_groups.append((label, venue, wins, len(group)))
    road_groups = [(period, wins, total) for period, venue, wins, total in venue_groups if venue == "Columbus"]
    before, after = road_groups
    feature_note = discovery(route, headline="Columbus, twice.", title="Michigan’s road wins changed the rivalry",
        copy=(f"Michigan won {before[1]} of {before[2]} credited games in Columbus from 2006 through 2019. "
              f"The Wolverines took {after[1]} of the next {after[2]} there, 45–23 in 2022 and 13–10 in 2024."),
        scope="Credited regular-season games. The vacated 2010 result is excluded, and the 2020 game was canceled.",
        target=feature("matchups"), checked=RESEARCH_PILOT["checked"],
        chart=comparison_chart("Michigan wins in Columbus", "Share of credited games",
            [(period, wins, total, f"{wins} of {total}", "rivalry-michigan") for period, wins, total in road_groups]))
    all_time = section("What is the all-time Michigan–Ohio State record?",
        '<a href="https://mgoblue.com/news/2026/11/28/football-postgame-notes-michigan-at-ohio-state">Michigan’s postgame notes</a> '
        'list a 62–54–6 Michigan lead through November 28, 2026. '
        '<a href="https://ohiostatebuckeyes.com/documents/download/2026/11/28/Postgame_Notes_vs_Michigan_11.28.26.pdf">Ohio State’s postgame notes</a> '
        'list the series as 53–62–6 from the Buckeyes’ perspective. The school totals differ by Ohio State’s vacated 2010 win.')
    eras = section("How the rivalry shifted",
        "Ohio State won 12 of 13 credited meetings from 2006 through 2019, including eight straight from 2012 through 2019. "
        "Michigan won four straight from 2021 through 2024. Ohio State then won 27–9 in Ann Arbor in 2025 "
        "and 45–0 in Columbus in 2026. The 2026 shutout was the largest winning margin in the covered games. "
        "The 62–39 Ohio State win in 2018 produced the most combined points in that window, 101.")
    venue_table = table_html("Credited results by venue and era", ("Era", "Host city", "Michigan", "Ohio State", "Games"),
        [(period, venue, wins, total - wins, total) for period, venue, wins, total in venue_groups])
    vacated = len(games) - len(awarded)
    chart = rivalry_distribution("Ohio State", "Michigan", ohio, michigan, ties, vacated, ("rivalry-scarlet", "rivalry-michigan"))
    rows = [(r["season"], "Columbus" if r["season"] in columbus else "Ann Arbor", *r["score"],
             "Vacated" if r["season"] == 2010 else "Ohio State" if r["score"][0] > r["score"][1]
             else "Michigan" if r["score"][1] > r["score"][0] else "Tie") for r in reversed(games)]
    common = data["common"]
    shared = (f"In {common['season']}, the teams shared {common['opponents']} opponents before or at the rivalry finale. "
              f"Ohio State went {record_label(common['records'][0])} and Michigan went {record_label(common['records'][1])}.")
    method = (attribution("football") +
        'The score table and venue splits use 20 verified regular-season games from 2006 through 2026; none were neutral-site games. '
        'The team credited as home identifies the host city, cross-checked against '
        f'<a href="{SERIES}">Ohio State’s series archive</a> and '
        '<a href="https://mgoblue.com/sports/2026/11/23/michigan-monday-game-12-at-ohio-state">Michigan’s game notes</a>. '
        f'The 2020 matchup was canceled; <a href="{VACATED}">Ohio State vacated its 37–7 win in 2010</a>. '
        'The 2010 score is shown for context and excluded from credited records and venue comparisons. '
        'The 2025 common-opponent analysis excludes the rivalry game. Evidence checked December 16, 2026.')
    body = template("rivalry", heading=heading, intro=intro, featured=feature_note + "\n",
        article_style=f' style="{palette_tokens("michigan", "michigan")}"',
        metrics=rivalry_metrics("Ohio State", "Michigan", ohio, michigan, ties, vacated, "Vacated Ohio State win"),
        eras=all_time + eras, chart=chart + venue_table,
        results=table_html("Verified regular-season head-to-head scores", ("Season", "Host city", "Ohio State", "Michigan", "Credited winner"), rows),
        common=section("Common opponents in 2025", shared), method=section("Coverage and methodology", method),
        related=related(route, ((OHIO, "Ohio State football records"), ("college-football/teams/michigan/", "Michigan football records"),
                                (feature("matchups"), "How to compare matchups"))), app_store="")
    return page(route, heading, intro, [("college-football/", "College football"), (route, "Michigan vs. Ohio State")], body,
        article=phase2_schema("Article", route, heading, intro), promotion_title="Get ready for the next meeting",
        call_to_action="Open Matchups in SportsNerd to look up your own rivalry, compare common opponents and follow the season.")


def calculator_page(data):
    route = CALCULATOR
    heading = "True Shooting Percentage Calculator"
    intro = "Calculate TS% from points, field-goal attempts and free-throw attempts. True shooting accounts for the different point values of shots."
    examples = data["shooting_examples"]
    def ts(row):
        return 100 * row["points"] / (2 * (row["fga"] + .44 * row["fta"]))
    values = [ts(row) for row in examples]
    example_text = (f"Duke scored {examples[1]['points']-examples[0]['points']} more points against {examples[1]['opponent']} than "
                    f"against {examples[0]['opponent']}, while its true shooting was {abs(values[1]-values[0]):.1f} "
                    f"percentage points {'higher' if values[1]>=values[0] else 'lower'}. "
                    "More points can come from more attempts, higher efficiency, or both.")
    rows = [(f"Duke vs. {r['opponent']}",r["points"],r["fga"],r["fta"],f"{ts(r):.1f}%") for r in examples]
    formula = ('<strong>TS% = 100 × points ÷ (2 × (FGA + 0.44 × FTA)).</strong> '
               'FGA includes two- and three-point attempts. FTA counts all free-throw attempts. '
               'For a group of games, sum the three inputs first instead of averaging individual game percentages. '
               '<a href="https://www.nba.com/stats/help/glossary">NBA stat glossary</a>.')
    limits = ("The 0.44 multiplier estimates the share of free throws that use a shooting opportunity. Exact possession counts vary "
              "with and-ones, technical free throws and trips of different lengths. TS% does not measure turnovers, playmaking or defense. "
              "It can exceed 100% in small samples, and is undefined when both attempt counts are zero.")
    body = template("calculator",heading=heading,intro=intro,form=template("true-shooting-form").rstrip("\n"),formula=section("The true shooting formula",formula),
        examples=section("Two verified college basketball examples",example_text+" "+attribution("basketball")+
                         "Both examples are Duke team totals from the 2025–26 regular season. They are worked examples, not a league benchmark.")+
            table_html("Duke team box-score examples",("Game","PTS","FGA","FTA","TS%"),rows),
        limits=section("What true shooting can tell you",limits),
        related=related(route,((feature("stats-lab"),"Explore Stats Lab and its efficiency metrics"),(DUKE,"Duke basketball records"))),app_store="")
    return page(route,heading,intro,[("college-basketball/","College basketball"),(route,"True shooting calculator")],body,
        app=phase2_schema("WebApplication",route,heading,intro), script="assets/true-shooting.js",
        promotion_title="Explore shooting efficiency in Stats Lab",
        call_to_action="Open Stats Lab to compare team and player shooting statistics with an on-court sample and qualification context.")


def phase2_pages():
    stats = phase2_data()
    return {OHIO:team_page(OHIO,"Ohio State","football",stats["ohio_state"]),
            DUKE:team_page(DUKE,"Duke","basketball",stats["duke"]),
            RIVALRY:rivalry_page(stats),CALCULATOR:calculator_page(stats)}



def near_insight(route, title, insight, cta):
    return (f'<section><h2>{escape(title)}</h2><p>{escape(insight)}</p>'
            f'<p>{escape(cta)} <a href="{escape(app_store_url(route))}">Get SportsNerd on the App Store</a>.</p></section>')


def reviewed(row):
    return not (row["open"] or row.get("partial"))


def coverage_note(row):
    return " · ".join(filter(None, (row["note"], f'{row["open"]} unresolved' if row["open"] else ""))) or "—"


def team_insight(card, seasons):
    from itertools import groupby
    from statistics import mean

    complete = [r for r in seasons if reviewed(r) and "vacated" not in r["note"]]
    label = lambda r: season_name(r["year"], card["sport"])
    kind = card["analysis"]
    if kind == "win_streak":
        floor = card["minimum_wins"]
        runs = [list(rows) for qualified, rows in groupby(seasons,
            key=lambda r: r in complete and r["record"][0] >= floor) if qualified]
        consecutive = [run for rows in runs for _, block in groupby(enumerate(rows),
                       key=lambda item: item[1]["year"]-item[0])
                       if (run := [row for _,row in block])]
        if consecutive:
            longest = max(consecutive, key=len)
            title = "The longest run of double-digit wins" if floor == 10 else f"The longest run of {floor}-win seasons"
            return (title,
                    f'{card["name"]} won at least {floor} regular-season games in {len(longest)} consecutive seasons '
                    f'from {label(longest[0])} through {label(longest[-1])}. Seasons with unresolved outcomes or '
                    'vacated wins do not qualify for the streak.')
    elif kind == "eras":
        comparisons = []
        for first, last, era in card["eras"]:
            window = [r for r in seasons if first <= r["year"] <= last]
            included = [r for r in window if r in complete]
            if not included:
                break
            rate = mean(pct(r["record"]) for r in included)
            span = f'{season_name(first, card["sport"])} through {season_name(last, card["sport"])}'
            comparisons.append(f'The {era} window spans {span}. The average was {rate:.1%} '
                               f'across {len(included)} verified seasons out of {len(window)}.')
            excluded = [label(r) for r in window if r not in included]
            if excluded:
                comparisons.append("Excluded from the average: " + " and ".join(excluded) + ".")
        else:
            return ("Average regular-season win percentage across two eras",
                    " ".join(comparisons) + " Each included season has equal weight. Schedules and opponents "
                    "changed across eras, so the comparison is descriptive.")
    elif kind == "perfect_checkpoint":
        n=card["checkpoint"]
        eligible=[r for r in complete if r[f"wins_at_{n}"] is not None]
        matching=[r for r in eligible if r[f"wins_at_{n}"]==n]
        names=[f'{label(r)} ({record_label(r["record"])} at the regular-season finish)' for r in matching]
        if names:
            return (f"How rare was a {n}–0 start?",
                    f'{len(names)} of {len(eligible)} eligible seasons reached {n}–0: '+", ".join(names)+
                    ". The comparison excludes unresolved or known partial seasons and uses the first completed games, independent of date.")
    elif kind == "win_threshold":
        floor = card["minimum_wins"]
        matching = [r for r in complete if r["record"][0] >= floor]
        names = ", ".join(f'{label(r)} ({record_label(r["record"])})' for r in matching)
        if matching:
            return (f"How often did the team win {floor} games?",
                    f"{len(matching)} of {len(complete)} eligible teams reached {floor} regular-season wins: {names}. "
                    "Seasons with unresolved listings, confirmed gaps or vacated wins are excluded.")
    elif kind == "scoring_window":
        recent=[r for r in complete if r["year"] >= card["start"]]
        if recent:
            findings = [f'{label(r)} ({record_label(r["record"])}, {r["margin"]/sum(r["record"]):+.1f} points per game)'
                        for r in recent]
            return ("Scoring margin in the first Big 12 seasons",
                    f'{card["name"]}’s regular-season record and average scoring margin changed across '
                    +"; ".join(findings)+". Margin is points scored less points allowed, divided by completed games. "
                    "It does not adjust for schedule strength, venue or opponent.")
    return ("What the covered seasons show",
            "The table reports observed results. There are too few eligible seasons for the selected comparison.")


def gonzaga_discovery(route, seasons):
    eligible = [row for row in seasons if reviewed(row) and row["wins_at_20"] is not None]
    matching = [row for row in eligible if row["record"] == [29, 2, 0]]
    rows = []
    for row in matching:
        wins = row["wins_at_20"]
        rows.append((season_name(row["year"], "basketball"), f"{wins}–{20 - wins}",
                     f"{29 - wins}–{2 - (20 - wins)}", record_label(row["record"])))
    return discovery(route, headline="Same finish, different starts.", title="Four roads to a 29–2 regular season",
        copy=(f"Gonzaga finished 29–2 in {len(matching)} of {len(eligible)} eligible regular seasons. "
              "Twice the Zags went 11–0 after game 20. The other two teams went 10–1 over the same stretch."),
        values=(("Regular-season finish", "29–2"), ("Seasons with that finish", str(len(matching)))),
        scope="2005–06 through 2025–26. Conference and national postseason games and seasons with unresolved coverage are excluded.",
        chart=table_html("Gonzaga’s four 29–2 regular seasons", ("Season", "Game 20", "Last 11", "Final"), rows),
        target=feature("season-comparisons"), checked=RESEARCH_PILOT["checked"])


def gonzaga_context(seasons):
    complete = [row for row in seasons if reviewed(row)]
    winning = sum(row["record"][0] > row["record"][1] for row in complete)
    return section("Winning seasons and postseason context",
        f"Gonzaga posted a winning regular-season record in {winning} of {len(complete)} fully covered seasons. "
        "In 2025–26 the Zags went 28–3 before the WCC tournament, tied for the regular-season conference title at 16–2 "
        'and <a href="https://gozags.com/news/2026/3/10/mens-basketball-no-12-gonzaga-beats-santa-clara-79-68-to-win-the-wcc-tournament">won the WCC tournament 79–68 over Santa Clara</a>. '
        '<a href="https://gozags.com/sports/mens-basketball/schedule/2025-26">The full season ended 31–4</a> after the NCAA second round. '
        '<a href="https://gozags.com/news/2026/3/15/mens-basketball-mbb-meets-kennesaw-state-in-first-round-of-ncaa-tournament">Gonzaga counted 2026 as its 27th consecutive NCAA tournament appearance</a>. '
        "The 2020 WCC champions qualified before the NCAA tournament was canceled, so that year does not add a played appearance.")


def configured_team(card, seasons):
    route, sport = card["route"], card["sport"]
    title, summary, team = card["title"], card["description"], card["name"]
    parent = "college-football/" if sport=="football" else "college-basketball/"
    sport_name = "College football" if sport=="football" else "Men’s college basketball"
    if "checkpoint" in expansion_team(route):
        insight_title, insight = "How the 2026–27 start compares", basketball_checkpoint(expansion_team(route)["checkpoint"])
    else:
        insight_title, insight = team_insight(card,seasons)
    view = [row for row in seasons[-6:] if row["record"] is not None]
    chart = comparison_chart(("Observed winning percentage by season" if route == NORTH_CAROLINA else "Observed winning percentage in the last six covered seasons"),"0–100% scale",
        [(season_name(r["year"],sport),pct(r["record"]),1,f'{pct(r["record"]):.1%}',"") for r in view])
    rows = [(season_name(r["year"],sport), record_label(r["record"]) if r["record"] is not None else "—",
             f'{pct(r["record"]):.1%}' if r["record"] is not None else "—", coverage_note(r))
            for r in reversed(seasons)]
    exclusions = ("conference championships, bowls and playoffs" if sport == "football"
                  else "conference tournaments and national postseason games")
    coverage = (f'{len(seasons)} observed {team} regular seasons from {season_name(seasons[0]["year"],sport)} through '
                f'{season_name(seasons[-1]["year"],sport)}. Records exclude {exclusions}. '
                "Flagged records show available completed results only.")
    latest = seasons[-1]
    metrics = metric_cards((
        ("Observed regular seasons", str(len(seasons))),
        (f'{season_name(latest["year"], sport)} observed record', record_label(latest["record"])),
        (f'{season_name(latest["year"], sport)} observed win percentage', f'{pct(latest["record"]):.1%}'),
    ))
    featured = team_discovery(route, seasons)
    research_links = team_research_links(route, card["links"])
    analysis = (gonzaga_context(seasons) if route == GONZAGA else near_insight(route, insight_title, insight, card["cta"]))
    body = team_content(route,colors=team_tokens(route),sport=sport_name,team=title,summary=summary,metrics=metrics,featured=featured,
        analysis=supporting_discoveries(route) + analysis,
        comparisons='<div id="season-records">'+chart+table_html("Observed regular-season records",("Season","Record","Win %","Coverage note"),rows)+"</div>",
        coverage=section("Historical coverage",coverage),
        method=section("Methodology",attribution(sport)+card["source"]+" A tie counts as half a win. "
                       + ("Evidence checked December 16, 2026." if route == NORTH_CAROLINA else card.get("cutoff", "Snapshot cutoff July 1, 2026 UTC."))),
        related=related(route, research_links),app_store="")
    if route == "college-football/teams/byu/":
        return byu_page(route, body)
    return page(route,title,summary,[(parent,sport_name),(route,team)],body,
                article=phase2_schema("Article",route,title,summary),promotion_title="Compare seasons in Trends",
                call_to_action=card["cta"],download_title=card.get("download_title"))


def configured_rivalry(card, games):
    from statistics import mean

    route,title,summary=card["route"],card["title"],card["description"]
    first,second=card["names"]
    start,last=card["range"]
    vacated=set(card.get("vacated_years",[]))
    credited=[r for r in games if r["year"] not in vacated]
    def split(group):
        margins=[a-b for a,b in (r["score"] for r in group)]
        return (sum(m>0 for m in margins),sum(m<0 for m in margins),sum(m==0 for m in margins),
                sum(abs(m)<=8 for m in margins),mean(map(abs,margins)) if margins else None)
    wins,losses,ties,close,_=split(credited)
    early=[r for r in credited if r["year"]<card["split"]]
    late=[r for r in credited if r["year"]>=card["split"]]
    panels=[(f'{start}–{card["split"]-1}',early),(f'{card["split"]}–{last}',late)]
    summaries=[]
    bars=[]
    for label,group in panels:
        w,l,t,c,m=split(group)
        if group:
            summaries.append(f'{label}: {first} led {w}–{l}' if w>l else
                             f'{label}: {second} led {l}–{w}' if l>w else f"{label}: wins were even at {w}–{l}")
            summaries[-1] += f', with {c} of {len(group)} within eight points and an average absolute margin of {m:.1f}.'
            bars.append((label,c,len(group),f'{c}/{len(group)} games',""))
    intro = (f'{first} won {wins} credited meetings and {second} won {losses} from {start} to {last}. '
             f'{ties} ended in a tie. {close} of {len(credited)} credited games were decided by eight points or fewer.')
    chart=comparison_chart("One-score meetings by period","Counted at an absolute margin of eight points or fewer",bars)
    rows=[(r["year"],*r["score"],"Win vacated" if r["year"] in vacated else
           first if r["score"][0]>r["score"][1] else second if r["score"][1]>r["score"][0] else "Tie")
          for r in reversed(games)]
    missing=[str(y) for y in range(start,last+1) if not any(r["year"]==y for r in games)]
    method=(attribution("football")+f'{len(games)} observed regular-season meetings from {start} through {last}. '
            "Older meetings and postseason games are outside the scope. "
            +("No regular-season meeting in "+", ".join(missing)+". " if missing else "")
            +card["source"]+" Close games count each meeting once. Absolute margin ignores which team won. Snapshot cutoff July 1, 2026 UTC.")
    vacated_count = len(games) - len(credited)
    body=template("rivalry",heading=title,intro=intro,metrics=rivalry_metrics(first, second, wins, losses, ties, vacated_count),
        eras=near_insight(route, "How the rivalry changed", " ".join(summaries),card["cta"]),chart=rivalry_distribution(first, second, wins, losses, ties, vacated_count)+chart,
        results=table_html("Observed regular-season rivalry scores",("Year",first,second,"Credited winner"),rows),
        common="",method=section("Coverage and methodology",method),related=related(route,card["links"]),app_store="").replace("\n  \n", "\n")
    return page(route,title,summary,[("college-football/","College football"),(route,title)],body,
                article=phase2_schema("Article",route,title,summary),promotion_title="Explore your rivalry in Matchups",call_to_action=card["cta"])


def team_content(route, **values):
    team = research_teams()[route]
    sport = team["sport"]
    parent = f"college-{sport}/"
    label = "Football" if sport == "football" else "Men’s Basketball"
    directory = dict(directory_entries(parent))
    links = {name: link(route, target, name) for name, target in directory.items()}
    opponents = {name: path.split("/")[2] for name, path in directory.items()}
    related_html = values.pop("related")
    related_html += f'<p>{link(route, parent+"teams/", sport.title()+" directory")} · {link(route, "methodology/", "Research methodology")}</p>'
    history = template("team", **values)
    return team_page_layout.body(team, label, links, opponents, history, related_html,
                                 app_store_badge(route, 150, 50), WORDMARK)


def byu_page(route, body):
    # Preserve the two pilot pages' existing search metadata and breadcrumbs.
    team = research_teams()[route]
    sport = team["sport"]
    parent = f"college-{sport}/"
    label = "Football" if sport == "football" else "Men’s Basketball"
    heading = f'{team["name"]} {label} Records and Season Comparisons'
    description = (f'Explore {team["name"]} {label.lower()} results, upcoming games, winning streaks and historical records. '
                   "Compare seasons by wins, losses and winning percentage.")
    schema = phase2_schema("Article", route, heading, description)
    schema["dateModified"] = team["updated"]
    return page(route, heading, description, [(parent, DIRECTORY_LABELS[parent]), (route, team["name"])],
                body, article=schema)


def byu_comparisons(seasons):
    route="college-basketball/teams/byu/season-comparisons/"
    title="BYU Men’s Basketball Historical Season Comparisons"
    description="Compare BYU men’s basketball seasons at five, ten, fifteen and twenty completed games, with records and scoring margins from 2005–06 onward."
    latest=seasons[-1]
    eligible=[r for r in seasons if reviewed(r) and r["checkpoints"][-1] is not None]
    best=max(r["checkpoints"][-1][0] for r in eligible)
    leaders=[r for r in eligible if r["checkpoints"][-1][0]==best]
    def label(r): return season_name(r["year"],"basketball")
    def record(r,i):
        value=r["checkpoints"][i]
        return record_label(value) if value is not None else "—"
    insight=(f'BYU was {record(latest,-1)} through 20 games in {label(latest)}. The best game-20 record among '
             f'{len(eligible)} eligible seasons was {record(leaders[0],-1)}, reached in '
             + " and ".join(label(r) for r in leaders)+". Through the same 20 games, average scoring margins were "+
             ", ".join(f'{r["margin_at_20"]/20:+.1f} in {label(r)}' for r in [*leaders,latest])+".")
    chart=comparison_chart("Wins at game 20","0–20 wins scale",
        [(label(r),r["checkpoints"][-1][0],20,record(r,-1),"") for r in [*leaders,latest]])
    rows=[(label(r),*(record(r,i) for i in range(4)),
           f'{r["margin_at_20"]/20:+.1f}' if r["margin_at_20"] is not None else "—",coverage_note(r))
          for r in reversed(seasons)]
    cta="Open SportsNerd Trends to move the checkpoint and choose the BYU seasons you want to compare."
    body = team_content(route,colors=team_tokens(route),sport="Men’s college basketball",team=title,summary=description,
        metrics=metric_cards(((f"{label(latest)} through 20 games", record(latest,-1)),
                              ("Best record through 20 games", record(leaders[0],-1)),
                              ("Eligible seasons", str(len(eligible))))),
        analysis=near_insight(route, "Where 2025–26 stood after 20 games",insight,cta),comparisons=chart+
        table_html("BYU records at equivalent completed-game counts",("Season","Game 5","Game 10","Game 15","Game 20","Margin/game at 20","Coverage note"),rows),
        coverage=section("Historical coverage","The sample spans 2005–06 through 2025–26 and counts only regular-season games through February in each season. The table retains observed checkpoints for flagged seasons; they are excluded from the headline comparison."),
        method=section("Methodology",attribution("basketball")+"Games are ordered by start time and game ID. Margin is points scored less points allowed, averaged across the first 20 completed games. Shared records do not adjust for schedule strength or predict later results. Snapshot cutoff July 1, 2026 UTC."),
        related=related(route, ((ARTICLE, "BYU basketball after an 8–1 start"),
                               (feature("season-comparisons"), "How season comparisons work"))), app_store="")
    return route, byu_page(route, body)


def effective_field_goal(examples):
    route="college-basketball/calculators/effective-field-goal-percentage/"
    title="Effective Field Goal Percentage Calculator"
    intro="Calculate eFG% from field goals made, field goals attempted and three-pointers made. The metric gives extra credit to shots worth three points."
    def efg(r): return (r["fgm"] + .5*r["three"])/r["fga"]
    rows=[(f'Duke vs. {r["opponent"]}',r["fgm"],r["fga"],r["three"],f'{r["fgm"]/r["fga"]:.1%}',f'{efg(r):.1%}')
          for r in examples]
    gains=[100*(efg(r)-r["fgm"]/r["fga"]) for r in examples]
    text=(f'Duke’s three-pointers added {gains[0]:.1f} percentage points to field goal percentage against {examples[0]["opponent"]} '
          f'and {gains[1]:.1f} against {examples[1]["opponent"]}. The adjustment was larger against {examples[0]["opponent"]} '
          'because Duke made more threes per field-goal attempt, even though its overall eFG% was lower.')
    cta="Use SportsNerd Stats Lab to compare effective field goal percentage across college teams and see which games qualify."
    fields=(("efg-fgm","Field goals made"),("efg-fga","Field goals attempted"),("efg-three","Three-pointers made"))
    field_html="\n".join(f'<label for="{key}">{label} <input id="{key}" type="number" inputmode="numeric" required min="0" step="1"></label>' for key,label in fields)
    form=(f'<section class="research-aside" aria-labelledby="calculator-heading"><h2 id="calculator-heading">Calculate eFG%</h2>'
          f'<form class="research-calculator" id="effective-field-goal" novalidate><div class="research-inputs">{field_html}</div>'
          '<button type="submit" disabled>Calculate eFG%</button>'
          '<output aria-live="polite" aria-atomic="true" for="efg-fgm efg-fga efg-three">Enter totals for the same games.</output></form>'
          '<noscript><p>The calculator requires JavaScript. Use the formula and examples below to calculate it manually.</p></noscript></section>')
    body=template("calculator",heading=title,intro=intro,form=form,
        formula=section("The effective field goal formula",'<strong>eFG% = 100 × (FGM + 0.5 × 3PM) ÷ FGA.</strong> '
             'FGM and FGA include both two- and three-point shots. Three-pointers made are already included in field goals made. '
             'Sum each count before comparing multiple games. <a href="https://www.nba.com/stats/help/glossary">NBA stat glossary</a>.'),
        examples=near_insight(route, "What three-point shooting changed",text,cta)+
             table_html("Duke 2025–26 regular-season examples",("Game","FGM","FGA","3PM","FG%","eFG%"),rows),
        limits=section("Coverage and limitations",attribution("basketball")+"These are two observed Duke team box scores, not a national benchmark. "
             "eFG% excludes free throws and turnovers and does not measure scoring volume. A result is undefined with zero attempts and can exceed 100% in a small sample."),
        related=related(route,((CALCULATOR,"True shooting percentage calculator"),(feature("stats-lab"),"SportsNerd Stats Lab"))),app_store="")
    return route,page(route,title,intro,[("college-basketball/","College basketball"),(route,"eFG% calculator")],body,
        app=phase2_schema("WebApplication",route,title,intro),script="assets/effective-field-goal.js",promotion_title="Explore shooting efficiency in Stats Lab",call_to_action=cta)


def phase2b_pages():
    read = lambda name: json.loads((SOURCE / name).read_text(encoding="utf-8-sig"))
    data=read("phase2b-results.json")
    editorial=read("phase2b-editorial.json")
    pages={editorial[key]["route"]:configured_team(editorial[key],data["teams"][key]) for key in editorial if key in data["teams"]}
    pages.update({editorial[key]["route"]:configured_rivalry(editorial[key],games)
                  for key,games in data["rivalries"].items()})
    pages.update((byu_comparisons(data["teams"]["byu-basketball"]),effective_field_goal(data["efg_examples"])))
    return pages



def phase3a_editorial():
    return json.loads((SOURCE / "phase3a-editorial.json").read_text(encoding="utf-8-sig"))


def period_rivalry(card, rows):
    route, sport = card["route"], card["sport"]
    left, right = card["names"]
    title, description = card["title"], card["description"]
    football = sport == "football"
    label = lambda year: season_name(year, sport)
    first, last = label(rows[0]["year"]), label(rows[-1]["year"])
    groups = [[r for r in rows if r["year"] < card["split"]],
              [r for r in rows if r["year"] >= card["split"]]]
    results = [sum(r["record"][i] for r in rows) for i in range(3)]
    total = sum(results)
    threshold = card["close"]
    intro = (f"{left} won {results[0]} of {total} covered regular-season meetings and {right} won {results[1]}"
             f" from {first} through {last}."
             + (f" Ties: {results[2]}." if results[2] else ""))
    spans = [f'{label(g[0]["year"])} to {label(g[-1]["year"])}' for g in groups]
    games = [sum(sum(row["record"]) for row in group) for group in groups]
    close = [sum(row["close"] for row in group) for group in groups]
    if football:
        wins = [sum(row["record"][0] for row in group) for group in groups]
        margins = [sum(row["margin"] for row in group) / n for group, n in zip(groups, games, strict=True)]
        insight = (f"Texas went {wins[0]}–{games[0]-wins[0]} in {spans[0]} with a {margins[0]:+.1f}-point average margin. "
                   f"In {spans[1]}, Texas went {wins[1]}–{games[1]-wins[1]} with a {margins[1]:+.1f}-point margin. "
                   f"The later period had {close[1]} games decided by {threshold} points or fewer, compared with {close[0]} in the earlier period.")
        chart_title = f"Games decided by {threshold} points or fewer"
        values = close
        table = table_html("Regular-season rivalry scores", ("Season", left, right, "Winner"),
            [(label(r["year"]), *r["score"], left if r["record"][0] else right if r["record"][1] else "Tie")
             for r in reversed(rows)])
        method = "Scoring margin is Texas points minus Oklahoma points, averaged over all meetings in each period."
    else:
        road = [sum(row["road_wins"] for row in group) for group in groups]
        close_summary = (f"Each period had {close[0]} meetings decided by {threshold} points or fewer."
                         if close[0] == close[1] else
                         f"The numbers of games decided by {threshold} points or fewer were {close[0]} and {close[1]}.")
        insight = (f"Road teams won {road[0]} of {games[0]} meetings in {spans[0]} and {road[1]} of {games[1]} in {spans[1]}. "
                   + close_summary)
        chart_title = "Road wins by period"
        values = road
        table = table_html("Regular-season series by season", ("Season", "Duke wins", "North Carolina wins", "Road wins", "Margin ≤5"),
            [(label(r["year"]), *r["record"][:2], r["road_wins"], r["close"]) for r in reversed(rows)])
        method = "A road win means the visiting team won a non-neutral game. The close-game count uses the absolute final margin."
    chart = comparison_chart(chart_title,"Share of covered meetings in each period",
        [(span, count, n, f"{count}/{n}", "") for span,count,n in zip(spans,values,games,strict=True)])
    sport_label = "College football" if football else "Men’s college basketball"
    metrics = metric_cards(((f"{left} wins", str(results[0])), (f"{right} wins", str(results[1])),
                            ("Regular-season meetings", str(total))))
    featured = ""
    extra = ""
    links = card["links"]
    article_style = ""
    comparison = rivalry_distribution(left,right,*results,0)
    if route == DUKE_UNC:
        featured = discovery(route, headline="The road team didn’t mind.", title="The venue split changed",
            copy=insight, scope="42 regular-season meetings, two per season. Conference and NCAA tournament games excluded.",
            target=feature("matchups"), chart=chart, checked=RESEARCH_PILOT["checked"])
        chart = ""
        extra = section("Two different ways to split a season",
            '<a href="https://goduke.com/news/2020/2/8/mens-basketball-no-7-duke-wins-ot-thiller-over-unc">Duke won 98–96 in overtime at North Carolina in 2019–20</a>, the highest combined score in this covered sample '
            "(194 points). In 2025–26, each team won at home. North Carolina won 71–68, then Duke won 76–61.") + section(
            "School-reported all-time series",
            '<a href="https://goduke.com/documents/2026/3/5/North_Carolina__03-07-26_.pdf">Duke’s March 2026 game notes</a> '
            "listed a 146–120 North Carolina lead before the March 7 game, a broader series than the regular-season results below.")
        links = (*links, (NORTH_CAROLINA, "North Carolina basketball records"))
        article_style = rivalry_palette("duke", "north-carolina")
        comparison = rivalry_distribution(left,right,*results,0,("series-left", "series-right"))
    body = template("rivalry", heading=escape(title), intro=escape(intro), sport_label=sport_label, metrics=metrics, featured=featured, article_style=article_style,
        eras=extra if featured else near_insight(route, "How the rivalry changed",insight,card["cta"]),
        chart=comparison+chart, results=table, common="",
        method=section("Coverage and methodology",attribution(sport)+card["source"]+" "+method+" Snapshot cutoff July 1, 2026 UTC."),
        related=related(route,links),app_store="").replace("\n  \n","\n")
    parent = "college-football/" if football else "college-basketball/"
    return page(route,title,description,[(parent,"College football" if football else "College basketball"),(route,title)],body,
                article=phase2_schema("Article",route,title,description),promotion_title="Explore your rivalry in Matchups",call_to_action=card["cta"])


def phase3a_pages():
    data = json.loads((SOURCE / "phase3a-results.json").read_text(encoding="utf-8-sig"))
    pages = {}
    for key, card in phase3a_editorial().items():
        if key == "red-river":
            continue
        pages[card["route"]] = (configured_team(card, data["teams"][key]) if key in data["teams"]
                                else period_rivalry(card, data["rivalries"][key]))
    return pages



def rivalry_palette(left, right):
    return f' style="{palette_tokens(left, "series-left")};{palette_tokens(right, "series-right")}"'


def expansion_rivalry(card):
    route, sport = card["route"], card["sport"]
    left, right = card["names"]
    rows = EXPANSION["rivalries"][card["key"]]
    # Host 0 is the first team's city and host 1 is the second team's city.
    # Scores are always ordered by team, regardless of the host.
    venue_records = []
    for host, (site, style) in enumerate(zip(card["venues"], ("series-left", "series-right"), strict=True)):
        games = [row for row in rows if row["host"] == host]
        wins = sum(row["score"][0] > row["score"][1] for row in games)
        venue_records.append((site, wins, len(games), style))
    left_wins = sum(wins for _, wins, _, _ in venue_records)
    right_wins = len(rows) - left_wins
    intro = (f"{left} won {left_wins} of {len(rows)} covered meetings. {card['summary']}")
    metrics = rivalry_metrics(left, right, left_wins, right_wins, 0, 0)
    venue = comparison_chart(f"{left} wins by site", "Share of covered meetings",
        [(site, wins, size, f"{wins}/{size}", style) for site, wins, size, style in venue_records])
    featured = discovery(route, headline=card["headline"], title=card["question"], copy=card["finding"],
                         scope=card["scope"], target=feature("matchups"), chart=venue, checked=RESEARCH_PILOT["checked"])
    results = table_html("Covered regular-season results", ("Season", "Site", left, right),
        [(season_name(r["year"], sport), card["venues"][r["host"]], *r["score"]) for r in reversed(rows)])
    body = template("rivalry", heading=escape(card["title"]), intro=escape(intro), featured=featured,
        article_style=rivalry_palette(*card["key"].split("-")), metrics=metrics, sport_label=card["label"],
        eras=section("What changed", escape(card["context"])) + section("School-reported all-time series", card["all_time"]),
        chart="", results=results, common="", method=section("Coverage and methodology", attribution(sport) + escape(card["scope"])),
        related=related(route, card["links"]), app_store="")
    parent = "college-football/" if sport == "football" else "college-basketball/"
    return page(route, card["title"], intro, [(parent, card["label"]), (route, " vs. ".join(card["names"]))], body,
                article=phase2_schema("Article", route, card["title"], intro),
                promotion_title="Get ready for the next meeting",
                call_to_action="Open Matchups in SportsNerd to explore the series and compare common opponents.")


def expansion_pages():
    cards = json.loads((SOURCE / "research-expansion-editorial.json").read_text(encoding="utf-8"))
    return {NORTH_CAROLINA: configured_team(cards["north_carolina"], EXPANSION["north_carolina_seasons"]),
            **{card["route"]: expansion_rivalry(card) for card in cards["rivalries"]}}


def football_matchup_page(card, rows):
    route = card["route"]
    left, right = card["names"]
    credited = [row for row in rows if not row.get("vacated")]
    total = len(credited)
    vacated = len(rows) - total
    left_wins = sum(a > b for a, b in (row["score"] for row in credited))
    right_wins = sum(a < b for a, b in (row["score"] for row in credited))
    ties = total - left_wins - right_wins
    sample_label = "credited games" if vacated else "covered games"
    intro = f"{left} won {left_wins} of {total} {sample_label} and {right} won {right_wins}. {card['summary']}"
    counts = []
    for key, label in card["venues"].items():
        site_scores = [row["score"] for row in credited if row["site"] == key]
        wins = sum(a > b for a, b in site_scores)
        losses = sum(a < b for a, b in site_scores)
        site_ties = len(site_scores) - wins - losses
        if site_scores:
            counts.append((label, wins, losses, site_ties, len(site_scores), f"{wins / len(site_scores):.1%}"))
    venue_table = table_html("Results by venue", ("Site", f"{left} wins", f"{right} wins", "Ties", "Games", f"{left} win %"), counts)
    bar_chart = rivalry_distribution(left, right, left_wins, right_wins, ties, vacated, ("series-left", "series-right series-hatch"))
    featured = discovery(route, headline=card["headline"], title=card["subject"], copy=card["finding"], scope=card["scope"],
                         target=feature("matchups"), chart=bar_chart, checked=RESEARCH_PILOT["checked"])
    if "stages" in card:
        results = ""
        for stage in card["stages"]:
            games = [(r["year"], card["venues"][r["site"]], *r["score"],
                      "Win vacated" if r.get("vacated") else "OT" if r.get("overtime") else "—")
                     for r in reversed(rows) if r["stage"] == stage]
            results += table_html(f"{stage} scores", ("Season", "Site", left, right, "Result note"), games)
    else:
        results = table_html("Covered regular-season scores", ("Season", "Site", left, right),
                             [(r["year"], card["venues"][r["site"]], *r["score"]) for r in reversed(rows)])
    stories = ""
    if "notes" in card:
        notes = "".join(f'<section><h3>{escape(title)}</h3><p>{escape(copy)}</p></section>'
                        for title, copy in card["notes"])
        stories = f'<section><h2>More from the series</h2><div class="research-grid">{notes}</div></section>'
    denominator = ("credited games" if vacated else "covered games")
    body = template("rivalry", heading=escape(card["title"]), intro=escape(intro),
        sport_label="College football", series_type="matchup" if card["key"] == "alabama-texas-am" else "rivalry",
        featured=featured, article_style=rivalry_palette(*card["palette"]),
        metrics="", eras=stories + section("How the series changed", card["context"])
                       + section("School-reported all-time series", card["all_time"]),
        chart=venue_table, results=results, common="",
        method=section("Coverage and methodology", attribution("football") + escape(card["scope"])
                       + f" The venue table divides wins by all {denominator} at each site."),
        related=related(route, (*card["links"], (feature("matchups"), "How to compare matchups"))), app_store="")
    return page(route, card["title"], intro, [("college-football/", "College football"), (route, f"{left} vs. {right}")], body,
                article=phase2_schema("Article", route, card["title"], intro), promotion_title="Get game ready with SportsNerd",
                call_to_action="Use Matchups to compare teams, past meetings and common opponents.")


def football_research_pages():
    teams = {card["route"]: configured_team(card, FOOTBALL_RESULTS["teams"][slug]["seasons"])
             for slug, card in FOOTBALL_EDITORIAL["teams"].items()}
    matchups = {card["route"]: football_matchup_page(card, FOOTBALL_RESULTS["rivalries"][card["key"]])
                for card in FOOTBALL_EDITORIAL["rivalries"]}
    return {**teams, **matchups}


def basketball_checkpoint(checkpoint):
    games, wins = checkpoint["count"], checkpoint["wins"]
    seasons, matched, best = checkpoint["coverage"], checkpoint["matched"], checkpoint["best"]
    return (f'In results through December 14, 2026, the team went {wins}–{games - wins} in its first {games} credited games. '
            f'That same start appeared in {matched} of the {seasons} earlier seasons at the same recorded-game checkpoint. '
            f'The best earlier start at that checkpoint was {best}–{games - best}. '
            "This comparison uses completed games in order and makes no adjustment for schedule strength.")


def basketball_rivalry_page(card, rows):
    route = card["route"]
    left, right = card["names"]
    credited = [row for row in rows if not row.get("vacated")]
    total = len(credited)
    vacated = len(rows) - total
    left_wins = sum(a > b for a, b in (row["score"] for row in credited))
    right_wins = total - left_wins
    sample = f"{total} credited games" if vacated else f"{total} covered games"
    intro = (f"{left} won {left_wins} of {sample} and {right} won {right_wins}. "
             + card.get("intro_detail", "Explore regular-season meetings, tournament games and results by venue."))
    venue_rows = []
    for key, label in card["venues"].items():
        group = [row["score"] for row in credited if row["site"] == key]
        if group:
            wins = sum(a > b for a, b in group)
            venue_rows.append((label, wins, len(group) - wins, len(group), f"{wins / len(group):.1%}"))
    venue = table_html("Results by venue", ("Site", f"{left} wins", f"{right} wins", "Games", f"{left} win %"), venue_rows)
    chart = rivalry_distribution(left, right, left_wins, right_wins, 0, vacated, ("series-left", "series-right series-hatch"))
    featured = discovery(route, headline=card["headline"], title=card["subject"], copy=card["finding"], scope=card["scope"],
                         target=feature("matchups"), chart=chart, checked=RESEARCH_PILOT["checked"])
    notes = "".join(f'<section><h3>{escape(title)}</h3><p>{escape(copy)}</p></section>' for title, copy in card["notes"])
    stories = f'<section><h2>More from the series</h2><div class="research-grid">{notes}</div></section>'
    phases = card.get("stages", ("Regular season", "Conference tournament", "NCAA tournament"))
    results = ""
    for phase in phases:
        games = [(season_name(row["year"], "basketball"), card["venues"][row["site"]], *row["score"],
                  "Vacated result" if row.get("vacated") else "OT" if row.get("overtime") else "—")
                 for row in reversed(rows) if row["stage"] == phase]
        if games:
            result_label = "Result note" if vacated else "OT noted"
            results += table_html(f"{phase} scores", ("Season", "Site", left, right, result_label), games)
    body = template("rivalry", heading=escape(card["title"]), intro=escape(intro), sport_label="Men’s college basketball",
        series_type="rivalry", featured=featured, article_style=rivalry_palette(*card["palette"]), metrics="",
        eras=stories + section("School-reported all-time series", card["all_time"]), chart=venue, results=results, common="",
        method=section("Coverage and methodology", attribution("basketball") + escape(card["scope"]) + " "
                       + card["source"] + " Overtime is marked where independently confirmed."),
        related=related(route, (*card["links"], (feature("matchups"), "Compare teams in SportsNerd"))), app_store="")
    return page(route, card["title"], card["description"], [("college-basketball/", "College basketball"),
                (route, f"{left} vs. {right}")], body, article=phase2_schema("Article", route, card["title"], card["description"]),
                promotion_title="Get game ready with SportsNerd", call_to_action="Use Matchups to explore past meetings and common opponents.")


def basketball_research_pages():
    teams = {card["route"]: configured_team(card, BASKETBALL_RESULTS["teams"][slug]["seasons"])
             for slug, card in BASKETBALL_EDITORIAL["teams"].items()}
    rivalries = {card["route"]: basketball_rivalry_page(card, BASKETBALL_RESULTS["rivalries"][card["key"]])
                 for card in BASKETBALL_EDITORIAL["rivalries"]}
    return {**teams, **rivalries}


# Only these reviewed static resources can enter the publishing artifact.
ASSETS = (
    "team-page.css", "landing.css",
    "season-explorer.js",
    "foundation.css", "research.css", "team-search.js", "icon.png", DEFAULT_SOCIAL, TIME_MACHINE_SOCIAL,
    "my-teams.webp", "my-teams-screen.webp", "time-machine.webp", "trends.webp", "matchups.webp",
    "football-stadium-704.webp", "football-stadium-1536.webp",
    "basketball-stadium-704.webp", "basketball-stadium-1536.webp",
    "true-shooting.js", "effective-field-goal.js", "download-on-the-app-store.svg",
)
DIRECTORY_LABELS = {
    "college-football/": "College football",
    "college-basketball/": "Men’s college basketball",
}
LEGACY_DIRECTORY_ENTRIES = {
    "college-football/": (("Alabama", "college-football/teams/alabama/"), ("BYU", "college-football/teams/byu/"),
                          ("Ohio State", OHIO)),
    "college-basketball/": (("BYU", "college-basketball/teams/byu/season-comparisons/"), ("Duke", DUKE),
                            ("Kentucky", "college-basketball/teams/kentucky/"), ("North Carolina", NORTH_CAROLINA),
                            ("UConn", "college-basketball/teams/uconn/")),
}


def directory_entries(sport):
    editorial = FOOTBALL_EDITORIAL if sport == "college-football/" else BASKETBALL_EDITORIAL
    entries = dict(LEGACY_DIRECTORY_ENTRIES[sport])
    for card in (*phase3a_editorial().values(), *editorial["teams"].values()):
        if "name" in card and card["route"].startswith(sport):
            entries[card["name"]] = card["route"]
    entries.update((card["name"], path) for path, card in HISTORY["teams"].items() if path.startswith(sport))
    return sorted(entries.items(), key=lambda entry: entry[0].casefold())


def is_team_route(route):
    return "/teams/" in route and not route.endswith("/teams/")


def research_roster():
    return {(parent.split("-")[1].rstrip("/"), route.split("/")[2]): (name, route)
            for parent in DIRECTORY_LABELS for name, route in directory_entries(parent)}


@lru_cache(maxsize=1)
def research_teams():
    return team_research.load(research_roster())


def team_search(route, sports):
    aliases = {"NC State": " North Carolina State Wolfpack", "SMU": " Southern Methodist",
               "TCU": " Texas Christian", "Ole Miss": " Mississippi Rebels", "Texas A&M": " Texas AM Aggies", "St. John’s": " St Johns St. John's Red Storm",
               "Miami (Florida)": " Miami FL Hurricanes", "Penn State": " PSU Nittany Lions",
               "Clemson": " Tigers", "Auburn": " Tigers", "Nebraska": " Cornhuskers Huskers",
               "Texas Tech": " TTU Red Raiders", "USC": " Southern California Trojans"}
    groups = []
    for sport in sports:
        label = DIRECTORY_LABELS[sport]
        teams = []
        for name, target in directory_entries(sport):
            search_text = f"{name} {label}{aliases.get(name, '')}"
            teams.append(f'<li data-team="{escape(search_text)}">{link(route, target, name)}</li>')
        heading = f"<h3>{label}</h3>" if len(sports) > 1 else ""
        groups.append(f'<section class="team-search-group">{heading}<ul>'+"".join(teams)+"</ul></section>")
    label, placeholder = {
        "college-football/": ("Search football teams", "Try BYU or Penn State"),
        "college-basketball/": ("Search basketball teams", "Try Duke or Gonzaga"),
    }.get(sports[0] if len(sports) == 1 else "", ("Search published team research", "Try BYU, Alabama or Duke"))
    results = '<div class="team-search-groups" id="team-results">' + "".join(groups) + "</div>"
    if route in ("", *DIRECTORY_LABELS):
        results = '<details class="browse-teams"><summary>Browse teams</summary>' + results + '</details>'
    return ('<section class="team-search" id="teams" aria-labelledby="teams-heading"><h2 id="teams-heading">Find your team</h2>'
            f'<div class="team-search-control" hidden><label for="team-query">{label}</label>'
            '<div class="team-search-field">'
            f'<input id="team-query" type="search" placeholder="{placeholder}" autocomplete="off" aria-controls="team-results">'
            '<button type="button" class="team-search-clear">Clear</button></div>'
            '<p role="status"></p></div>' + results + "</section>")


def discovery(route, *, headline, title, copy, scope, target, values=(), chart="", checked=""):
    """Presentation for a small, already reviewed public discovery."""
    metrics = metric_cards(values) if values else ""
    verified = f'<p class="discovery-scope">Evidence checked {escape(checked)}.</p>' if checked else ""
    return (f'<section class="discovery"><p class="discovery-kicker">Nerd Notes</p>'
            f'<h2>{escape(headline)}</h2><h3>{escape(title)}</h3>'
            f'<p>{escape(copy)}</p>{metrics}{chart}<p class="discovery-scope">{escape(scope)}</p>{verified}'
            f'{link(route,target,"Explore the research →")}</section>')


def team_discovery(route, seasons):
    card = expansion_team(route)
    if "featured" in card:
        return expansion_feature(route, card)
    if route == GONZAGA:
        return gonzaga_discovery(route, seasons)
    if route == "college-football/teams/byu/":
        evidence = margin_chart(PILOTS["byu"], table_html, comparison_chart)
        headline = "Home sweet home."
    elif route == "college-football/teams/alabama/":
        evidence = wins_chart(seasons, table_html)
        headline = "A run for the ages."
    elif route == "college-basketball/teams/duke/":
        evidence = streak_chart(PILOTS["duke"], table_html)
        headline = "Catching fire."
    else:
        return ""
    return discovery(route, checked=checked_date(PILOTS), headline=headline, **evidence)


def landing_content(route):
    sports = (route,) if route else tuple(DIRECTORY_LABELS)
    teams = {path: team for path, team in research_teams().items() if path.startswith(route)}
    return team_search(route, sports) + landing_research.sections(teams, lambda path: relative(route, path))


def homepage():
    sports = "".join(
        f'<a class="sport-tile sport-{sport}" href="college-{sport}/">{sport_photo("", sport)}'
        f'<span class="sport-tile-copy"><strong>College <span class="sport-tile-name">{sport} <span aria-hidden="true">→</span></span></strong>'
        f'<span class="sport-tile-description">{description}</span></span></a>'
        for sport, description in (("football", "Team records and rivalry history"),
                                   ("basketball", "Team records and season comparisons"))
    )
    screenshot = app_screenshot("", "my-teams-screen.webp",
                                "SportsNerd My Teams with the BYU football record, next-game countdown and cumulative wins chart",
                                priority=True, height=1298)
    hero = ('<section class="home-hero"><div class="home-hero-copy">'
            '<h1>Get Game Ready.</h1><p class="home-lead">For fans who do their homework.</p>'
            '<p>Know your team. Study your opponent. Discover the stats that make every game more interesting.</p>'
            f'<div class="hero-actions">{app_store_badge("", 144, 48)}<a href="#teams">Find Your Team ↓</a></div></div>'
            f'{screenshot}</section>'
            '<nav class="home-sports" aria-label="Explore by sport">'
            f'{sports}</nav>')
    note = discovery("", headline="We’ve been here before.", title="Four BYU teams started 8–1",
                     copy="Three finished with 23 or 24 wins. The fourth won 30.",
                     scope="Four prior men’s basketball seasons that matched after nine completed games.",
                     target=ARTICLE, values=(("Matched seasons","4"),("Final wins","23–30")))
    extra = research_directory("", (
        ("Rivalry research", (("college-football/rivalries/michigan-vs-ohio-state/","Michigan vs. Ohio State"),
                              ("college-basketball/rivalries/duke-vs-north-carolina/","Duke vs. North Carolina"))),
        ("Research tools", (("features/time-machine/","Time Machine"),
                            ("college-basketball/calculators/effective-field-goal-percentage/","Effective field goal calculator"),
                            ("college-basketball/calculators/true-shooting-percentage/","True shooting calculator"))),
    ))
    desc = "Explore college football and men’s basketball records, rivalry history and original statistical research."
    return page("", "Get Game Ready", desc, [], hero + landing_content("") + extra + note +
                promotion("", GAME_DAY_PROMOTION, DEFAULT_PROMOTION), script="assets/team-search.js",
                footer_source=f'<p>{attribution("football")} {attribution("basketball")}</p>',
                app={"@context":"https://schema.org","@type":"WebSite","name":"SportsNerd","url":url("")})


def reviewed_document(name, title):
    source = (SITE / "templates" / (name + ".html")).read_text(encoding="utf-8-sig")
    main = source.split('<main id="main"', 1)[1].split("</main>", 1)[0].split(">", 1)[1]
    main = main.replace('<p class="sn-label">SportsNerd</p>', f'<p class="sn-label">{WORDMARK}</p>')
    # Preserve reviewed policy and support copy while moving links within the section.
    main = main.replace("https://southeast-adventures.com/sportsnerd/", ORIGIN + "/").replace('href="/sportsnerd/', 'href="/').replace("href='/sportsnerd/", "href='/")
    return page(name+"/", title, f"SportsNerd {title.lower()} and contact information.",
                [(name+"/",title)], '<article class="research-article">'+main+'</article>')


def combine_records(rows, field="record"):
    return [sum(row[field][i] for row in rows) for i in range(3)]


def history_team(route, card):
    name, sport, seasons = card["name"], card["sport"], card["seasons"]
    parent = f"college-{sport}/"
    label = "Football" if sport == "football" else "Men’s Basketball"
    heading = f"{name} {label} Records, Winning Streaks and Scoring"
    current = seasons[-1]
    current_label = season_name(current["year"], sport)
    years = seasons[:10]
    span = f'{season_name(years[0]["year"], sport)} through {season_name(years[-1]["year"], sport)}'
    total = combine_records(years)
    recent = combine_records(years[-5:])
    home, away = (combine_records(years, site) for site in ("home", "away"))
    summary = (f"See {name} {sport} records from {span}, including home and away wins, "
               f"scoring averages, winning streaks and the {current_label} start.")
    last = current["biggest_win"]
    games = sum(current["record"])
    peak = max((row for row in seasons if not row["gaps"]), key=lambda row: row["streak"])
    run = peak["streak"]
    run_year = season_name(peak["year"], sport)
    start, finish = peak["run_ends"]
    streak = (f"{name} won {run} straight in {run_year}, starting against {start} and ending against {finish}. "
              f"That was its longest run within a single season in this sample.")
    checkpoint = [r for r in seasons if r["first_ten"] is not None]
    prior = next((r for r in reversed(checkpoint) if r["year"] < current["year"]), None)
    if current["first_ten"] and prior:
        previous = season_name(prior["year"], sport)
        delta = (current["first_ten_points"] - prior["first_ten_points"]) / 10
        comparison = (f"Through ten games, {name} went {record_label(current['first_ten'])} in {current_label} "
                      f"and {record_label(prior['first_ten'])} in {previous}. "
                      f"Scoring moved from {prior['first_ten_points']/10:.1f} to {current['first_ten_points']/10:.1f} "
                      f"points per game ({delta:+.1f}).")
    else:
        comparison = ("An unresolved listing prevents a matched start comparison. "
                      "The scoring averages below use only completed games.")
    if abs(pct(home) - pct(away)) >= .24:
        headline = f"{name} at home and on the road"
        finding = (f"{name} won {pct(home):.1%} at home and {pct(away):.1%} away from {span}. "
                   f"That’s a gap of {abs(pct(home)-pct(away))*100:.1f} percentage points.")
        details = (("Home", record_label(home)), ("Away", record_label(away)))
        scope = "Neutral sites and games without a verified venue are excluded from both groups."
    elif run >= 10:
        headline, finding = f"{run} wins in a row", streak
        details = ((run_year, record_label(peak["record"])), ("Streak", str(run)))
        scope = "Within-season streaks only. Seasons with unresolved listings are excluded."
    else:
        headline = f"How did {name} start {current_label}?"
        finding = comparison if current["first_ten"] and prior else (
            f"{name} beat {last[0]} {last[1]}–{last[2]}, its widest winning margin in {games} observed games.")
        details = (("Points per game", f"{current['points']/games:.1f}"), ("Allowed per game", f"{current['allowed']/games:.1f}"))
        scope = ("Matched ten-game starts. The figures below cover the current season to date."
                 if current["first_ten"] and prior else "Current season to date. Only verified finals count.")
    featured = discovery(route, headline=headline, title=f"{name} {label} • {span}", copy=finding,
                         scope=scope, values=details, target=feature("season-comparisons"), checked=HISTORY["checked"])
    split = (f"From {span}, {name} went {record_label(total)} in {sum(total)} "
             f"verified games. The last five seasons produced a {record_label(recent)} record. "
             f"The home record was {record_label(home)} and the away record was {record_label(away)}.")
    if sport == "basketball":
        split += f" The separate {current_label} season to date stands at {record_label(current['record'])}."
    else:
        split += f" The {current_label} season is still in progress at {record_label(current['record'])}."
    close = combine_records(years, "close")
    postseason = combine_records(years, "postseason")
    story = (f"{name} went {record_label(close)} in games decided by five points or fewer. "
             f"Across the same ten seasons, its record in {sum(postseason)} postseason games "
             f"was {record_label(postseason)}.")
    rows = []
    for row in seasons:
        n = sum(row["record"])
        rows.append((season_name(row["year"], sport), record_label(row["record"]), record_label(row["home"]),
                     record_label(row["away"]), record_label(row["neutral"]), f'{row["points"]/n:.1f}',
                     f'{row["allowed"]/n:.1f}', "Partial" if row["gaps"] or row is current else "Observed"))
    series = [(season_name(r["year"], sport), pct(r["record"]), 1, f'{pct(r["record"]):.1%}', "")
              for r in seasons[-6:]]
    chart = comparison_chart("Winning percentage by season", "Last six seasons, including the current season", series)
    table = table_html("Verified results by season", ("Season", "Record", "Home", "Away", "Neutral",
                      "Scored/game", "Allowed/game", "Coverage"), rows)
    notes = ("Data through December 28, 2026 UTC. These are observed results, not an all-time record. "
             f"The table includes regular-season and postseason finals. The postseason split uses the provider’s "
             f"season type, which may omit conference tournaments. Neutral games count only in overall and neutral records. "
             f"Unplayed or unresolved games are excluded. Partial rows include the current season and seasons with "
             f"unresolved listings. Records reflect games played, without recasting results for later sanctions.")
    if any(row["gaps"] for row in seasons):
        notes += " Unresolved listings affect " + ", ".join(season_name(row["year"], sport)
                                                             for row in seasons if row["gaps"]) + "."
    links = ((parent+"teams/", f"All {sport} teams"), (feature("time-machine"), "Compare historical starts"))
    body = team_content(route, colors=team_tokens(route), sport=label, team=heading, summary=summary, featured=featured,
                    metrics=metric_cards((("Ten-season record", record_label(total)), ("Last five seasons", record_label(recent)),
                                          (f"{current_label} to date", record_label(current["record"])))),
                    analysis=grouped(section("What is the five- and ten-season record?", escape(split)),
                                     section("How did close games and postseason games go?", escape(story))),
                    comparisons=section("Comparing the first ten games", escape(comparison))+chart+table,
                    coverage=section("Winning streaks and biggest wins", escape(streak + f" In {current_label}, "
                        f"the largest observed win was {last[1]}–{last[2]} against {last[0]}.")),
                    method=section("Coverage and methodology", attribution(sport)+escape(notes)),
                    related=related(route, links), app_store="")
    return page(route, heading, summary, [(parent, label), (route, name)], body,
                article=phase2_schema("Article", route, heading, summary), promotion_title="Compare seasons in Trends",
                call_to_action=f"Follow {name} and compare its current season with earlier starts in SportsNerd.")


def history_rivalry(route, card):
    sport = card["sport"]
    parent = f"college-{sport}/"
    label = "Football" if sport == "football" else "Men’s Basketball"
    a, b = card["names"]
    heading = f"{a} vs. {b} {label} Rivalry History and Head-to-Head Record"
    wins, losses, ties = card["record"]
    n = sum(card["record"])
    first = season_name(2017, sport)
    summary = f"Explore {n} verified {a} vs. {b} {sport} meetings since {first}, including venue splits, close games and scoring trends."
    leader = (f"{a} leads {wins}–{losses}" if wins > losses else f"{b} leads {losses}–{wins}"
              if losses > wins else f"The series is tied {wins}–{losses}")
    home, road = card["venues"]["home"], card["venues"]["away"]
    close = card["close"]
    run, index = card["run"]
    if wins == losses:
        headline, finding = "Even after all those games", f"{a} and {b} each won {wins} of the {n} verified meetings."
    elif sum(home) and sum(road) and abs(pct(home)-pct(road)) >= .35:
        headline = f"Home and away against {b}"
        finding = (f"{a} went {record_label(home)} at home against {b}, compared with {record_label(road)} "
                   f"on the road. Neutral games are counted separately.")
    elif sum(close) >= 3:
        headline = "Five points or fewer"
        finding = f"{sum(close)} of {n} meetings finished within five points. {a} went {record_label(close)} in those games."
    else:
        headline = f"{run} straight for {card['names'][index]}"
        finding = f"{card['names'][index]} won {run} consecutive meetings, the longest run in this window."
    featured = discovery(route, headline=headline, title=f"{a} vs. {b}", copy=finding,
                         scope=f"Verified meetings from {first} through December 28, 2026 UTC.",
                         target=feature("matchups"), checked=HISTORY["checked"])
    venues = [(name, record[0], record[1], sum(record)) for name, record in
              ((a+" home", home), (b+" home", road), ("Neutral", card["venues"]["neutral"]),
               ("Unknown", card["venues"]["unknown"])) if sum(record)]
    periods = []
    for year, record, left, right in card["periods"]:
        period = season_name(year, sport) if year == 2027 else f"{season_name(year,sport)} to {season_name(year+4,sport)}"
        periods.append((period, *record[:2], f"{left/sum(record):.1f}", f"{right/sum(record):.1f}"))
    chart = comparison_chart("Wins in the covered series", f"{n} meetings",
        [(a,wins,n,str(wins),"series-left"),(b,losses,n,str(losses),"series-right")])
    last, largest = card["latest"], card["largest"]
    def result(row):
        year, x, y = row
        winner, loser = (a,b) if x>y else (b,a)
        return f"{winner} beat {loser} {max(x,y)}–{min(x,y)} in {season_name(year,sport)}"
    facts = (f"{result(last)} in the latest verified meeting. The widest margin was "
             f"{abs(largest[1]-largest[2])} points, when {result(largest)}. "
             f"The longest winning streak was {run} games by {card['names'][index]}.")
    methods = (f"These are observed games from {first} onward, not all-time totals. Regular-season and postseason "
               "finals count once each. Unplayed and unresolved games are excluded. The home team is the listed "
               "host unless the game is marked neutral. Close games have a margin of five points or fewer. "
               "Streaks follow the order of verified meetings. Scoring averages use each period’s game count.")
    directory = dict(directory_entries(parent))
    links = [(directory[name], f"{name} {sport} records") for name in (a,b)]
    body = template("rivalry", article_style=rivalry_palette(*(directory[name].split("/")[2] for name in (a,b))),
                    sport_label=label, heading=heading, intro=f"{leader} across {n} verified meetings since {first}.",
                    featured=featured, metrics=metric_cards(((f"{a} wins",str(wins)),(f"{b} wins",str(losses)),
                    ("Within five points",str(sum(close))))), eras=section("How has the rivalry changed?", escape(facts)),
                    chart=chart, results=table_html("Head-to-head by venue",("Site",a+" wins",b+" wins","Games"),venues),
                    common=table_html("Wins and points per game by period",("Seasons",a+" wins",b+" wins",a+" points/game",b+" points/game"),periods),
                    method=section("Coverage and methodology", attribution(sport)+escape(methods)),
                    related=related(route, (*links,(parent,"More "+sport+" rivalry research"))), app_store="")
    return page(route,heading,summary,[(parent,label),(route,f"{a} vs. {b}")],body,
                article=phase2_schema("Article",route,heading,summary),promotion_title="Explore the rivalry in Matchups",
                call_to_action=f"Compare {a} and {b} and explore their shared opponents in SportsNerd.")


def outputs():
    research_teams.cache_clear()
    rendered = pages()
    for sport in DIRECTORY_LABELS:
        route = sport+"teams/"
        title = "College Football Teams" if sport == "college-football/" else "Men’s College Basketball Teams"
        rendered[route] = page(route,title,f"Find {DIRECTORY_LABELS[sport].lower()} records, season comparisons and rivalry research by school.",
            [(sport,title.removesuffix(" Teams")),(route,"Teams")],
            f"<h1>{title}</h1>"+team_search(route,(sport,)), script="assets/team-search.js")
    rendered[""] = homepage()
    for name,title in (("privacy","Privacy Policy"),("terms","Terms of Use"),("support","Support")):
        rendered[name+"/"] = reviewed_document(name,title)
    rendered["methodology/"] = page("methodology/","Research Methodology",
        "How SportsNerd calculates college sports records, comparisons and historical checkpoints.",
        [("methodology/","Methodology")],'<h1>Research methodology</h1>' +
        grouped(section("Records and coverage", "We count verified completed results and label the date range, sample and exclusions. Unresolved results do not count as wins, losses or ties."),
                section("Comparisons", "We compare teams at the same completed-game checkpoint or over labeled seasons. Historical matches describe observed results."),
                section("Data sources", attribution("football") + " " + attribution("basketball"))))
    migration = json.loads((SOURCE/"migration.json").read_text(encoding="utf-8"))
    if len(migration) != 33 or any(entry["destination"].lstrip("/") not in rendered for entry in migration.values()):
        raise ValueError("Incomplete legacy route mapping")
    files = {route+"index.html": html.encode("utf-8") for route,html in rendered.items()}
    files.update({"assets/"+asset: (SITE/"assets"/asset).read_bytes() for asset in ASSETS})
    teams = research_teams()
    files["assets/team-research.json"] = json.dumps(
        {"schema": 1, "teams": list(teams.values())}, ensure_ascii=False, separators=(",", ":")).encode()
    entries = "".join(f"  <url><loc>{url(route)}</loc>" +
                      (f'<lastmod>{teams[route]["updated"][:10]}</lastmod>' if route in teams else "") +
                      "</url>\n" for route in sorted(rendered))
    files["sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+entries+"</urlset>\n").encode()
    files["robots.txt"] = f"User-agent: *\nAllow: /\n\nSitemap: {url('sitemap.xml')}\n".encode()
    files["CNAME"] = b"getsportsnerd.com\n"
    files[".nojekyll"] = b""
    return files


def redirect_templates():
    """Review files for the corporate repository. Never included in site output."""
    migration = json.loads((SOURCE/"migration.json").read_text(encoding="utf-8"))
    for old, entry in migration.items():
        if entry["legacy"] != "redirect":
            continue
        target = escape(ORIGIN + entry["destination"], quote=True)
        page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>SportsNerd has moved</title>'
                f'<link rel="canonical" href="{target}"><meta http-equiv="refresh" content="0; url={target}">'
                f'</head><body><main><h1>SportsNerd has moved</h1><p><a href="{target}">'
                'Continue to the new SportsNerd page</a></p></main></body></html>\n')
        yield old.lstrip("/")+"index.html", page.encode()


def write_artifact(folder, files, *, check=False):
    if folder.is_symlink():
        raise ValueError("An artifact root cannot be a symlink")
    if folder.exists():
        if any(path.is_symlink() for path in folder.rglob("*")):
            raise ValueError("Symlinks are not allowed in an artifact")
        extra = {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()} - files.keys()
        if extra:
            raise ValueError(f"Unexpected artifact files: {sorted(extra)}")
    for name, data in files.items():
        path = folder/name
        if check:
            if not path.is_file() or path.read_bytes() != data:
                raise ValueError(f"Artifact differs: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--redirect-preview", action="store_true")
    args = parser.parse_args()
    root = SITE.parents[1]
    if args.redirect_preview:
        write_artifact(root/".redirect-preview", dict(redirect_templates()), check=args.check)
    else:
        write_artifact(root/"dist", outputs(), check=args.check)


if __name__ == "__main__":
    main()
