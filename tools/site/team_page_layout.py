"""Shared team presentation for the verified public research projection."""
from datetime import datetime
from html import escape

from team_colors import palette_tokens, TEAM_PALETTES
from team_research import record, label, date_label, game_list, explorer


def overview(team, sport_title):
    stamp = datetime.fromisoformat(team["updated"])
    streak = team["streak"]
    count = streak["games"]
    run = f'{count} {streak["outcome"].title()}{"s" if count != 1 else ""}' if count else "—"
    conference = escape(team["conference"] or "Conference")
    conf = record(team["conference_record"]) if team["conference_record"] else "—"
    status = "Conference record unavailable" if conf == "—" else conf
    conf_label = conference.removesuffix(" Conference")
    if team["conference_record"] is None:
        conf_label = "Unavailable"
    year = label(team["year"], team["sport"])
    return f"""<header class="team-lead">
<div><span class="season-tag">{year} season · {conference}</span>
<h1>{escape(team["name"])} {sport_title}</h1>
<p>Records, trends and statistical discoveries</p>
<time datetime="{team["updated"]}">Verified {date_label(stamp.date().isoformat())} at {stamp:%H:%M} UTC</time></div>
<dl class="team-ledger">
<div><dt>Overall</dt><dd>{record(team["record"])}</dd></div>
<div><dt>{conf_label}</dt><dd aria-label="{status}" title="{status}">{conf}</dd></div>
<div><dt>Streak</dt><dd>{run}</dd></div></dl></header>"""


def scoreboard(team, links, opponents):
    blocks = []
    for key, title in (("recent", "Last game"), ("upcoming", "Next game")):
        games = team[key]
        if not games:
            blocks.append(f'<section><h2>{title}</h2><p>None confirmed yet.</p></section>')
            continue
        game = games[0]
        opponent = game["opponent"]
        link = links.get(opponent, escape(opponent))
        slug = opponents.get(opponent)
        color = palette_tokens(slug, "opponent") if slug in TEAM_PALETTES else "--opponent-ink:#35475f"
        site = {"home": "Home", "away": "Away", "neutral": "Neutral", "unknown": "Site TBD"}[game["site"]]
        if game.get("venue"):
            site += f' ({escape(game["venue"])})'
        if key == "recent":
            scored, allowed = game["score"]
            result = "Win" if scored > allowed else "Loss" if scored < allowed else "Tie"
            value = f'{scored}–{allowed}<span class="result {result.lower()}">{result}</span>'
        else:
            value = (datetime.strptime(game["time"], "%H:%M").strftime("%I:%M %p").lstrip("0") + " MT"
                     if game["time"] else "Time TBD")
        versus = "at" if game["site"] == "away" else "vs."
        blocks.append(f'<section class="score-{key}" style="{color}"><div><h2>{title}</h2>'
                      f'<strong>{escape(team["name"])} <span>{versus}</span> <b>{link}</b></strong>'
                      f'<p>{date_label(game["date"])} · {site}</p></div><strong class="score">{value}</strong></section>')
    return '<div class="matchboard">' + "".join(blocks) + "</div>"


def notes(team):
    cards = []
    for note in team["notes"]:
        mark = ""
        if "highlight" in note:
            unit = f'<span>{escape(note["unit"])}</span>' if "unit" in note else ""
            mark = f'<strong class="note-value">{escape(note["highlight"])}{unit}</strong>'
        cards.append(f'<article>{mark}<div><h3>{escape(note["title"])}</h3>'
                     f'<p>{escape(note["text"])}</p><small>{escape(note["scope"])}</small></div></article>')
    return (f'<section class="note-desk"><div class="note-heading"><h2>Nerd Notes</h2>'
            f'<p>Key statistical discoveries about {escape(team["name"])} this season.</p></div>'
            f'<div class="note-grid">{"".join(cards)}</div></section>') if cards else ""


def results(team, links):
    recent, upcoming = team["recent"], team["upcoming"]
    more = game_list(recent[3:], links, False) if len(recent) > 3 else ""
    summary = "More results and upcoming games" if more else "Upcoming games"
    return (f'<section class="recent-results"><h2>Recent results</h2><details>'
            f'<summary><span>Recent results</span><span>{summary}</span></summary>'
            f'{more}<h3>Upcoming games</h3>{game_list(upcoming, links, True)}</details>'
            f'{game_list(recent[:3], links, False)}</section>')


def body(team, sport_title, links, opponents, archive, related, badge, wordmark):
    name = escape(team["name"])
    chart, table = explorer(team, compact=True)
    image = "my-teams" if team["sport"] == "football" else "matchups"
    promotion = f"""<aside class="team-promo">
<div class="phone"><img src="/assets/{image}.webp" width="600" height="1304" alt="" decoding="async"></div>
<div><h2>Go deeper with {wordmark}</h2>
<p>Compare seasons, explore matchups, analyze opponents and get personalized Nerd Notes for {name}.</p></div>
{badge}</aside>"""
    return (f'<article class="team-dashboard" style="{palette_tokens(team["slug"])}">'
            f'{overview(team, sport_title)}{scoreboard(team, links, opponents)}{notes(team)}{chart}{promotion}'
            f'<div class="history-grid">{results(team, links)}{table}</div>'
            f'<section class="more-research"><h2>More {name} research</h2>'
            f'<details><summary><span>More {name} research</span><span>Historical analysis and methodology</span></summary>'
            f'{archive}</details>{related}</section>'
            '<p class="team-method">Records include verified finals and postseason games. Canceled and unplayed games '
            f'are excluded. Scores show {name} first. Times are Mountain time. Results update after games.</p></article>')
