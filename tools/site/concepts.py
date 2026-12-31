"""Two local BYU football presentations using the same verified research and explorer."""
from datetime import datetime
from html import escape
from team_colors import palette_tokens, TEAM_PALETTES
from team_research import record, date_label, game_list, explorer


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
        site = {"home": "Home", "away": "Away", "neutral": "Neutral site", "unknown": "Site TBD"}[game["site"]]
        if key == "recent":
            scored, allowed = game["score"]
            result = "Win" if scored > allowed else "Loss" if scored < allowed else "Tie"
            value = f"{scored}–{allowed}"
            detail = f"{result} · Final"
            matchup = f'BYU <span>vs.</span> {link}'
        else:
            value = date_label(game["date"])
            time = datetime.strptime(game["time"], "%H:%M").strftime("%I:%M %p").lstrip("0") + " MT" if game["time"] else "Time TBD"
            detail = time
            matchup = f'BYU <span>vs.</span> {link}'
        info = date_label(game["date"]) if key == "recent" else escape(game["venue"] or "Venue TBD")
        extra = (f'<details><summary>More {"results" if key == "recent" else "fixtures"}</summary>'
                 f'{game_list(games[1:], links, key == "upcoming")}</details>') if len(games) > 1 else ""
        blocks.append(f'<section class="score-{key}" style="{color}"><h2>{title} <span>{site}</span></h2>'
                      f'<div class="match-line"><strong>{matchup}</strong><b>{value}</b></div>'
                      f'<p>{info}<span>{detail}</span></p>{extra}</section>')
    return '<div class="matchboard">' + "".join(blocks) + "</div>"


def notes(team):
    cards = []
    for note in team["notes"]:
        value = escape(note.get("highlight", ""))
        mark = f'<strong class="note-value">{value}</strong>' if value else ""
        if note["kind"] == "home" and value == "8–0":
            mark += '<div class="home-sequence" aria-hidden="true">' + "<span></span>" * 8 + "</div>"
        cards.append(f'<article class="note-{escape(note["kind"])}">{mark}<div><h3>{escape(note["title"])}</h3>'
                     f'<p>{escape(note["text"])}</p><small>{escape(note["scope"])}</small></div></article>')
    return '<section class="note-desk"><h2>Nerd Notes</h2><div>' + "".join(cards) + "</div></section>"


def body(team, links, opponents, concept, archive, promotion, related, attribution):
    stamp = datetime.fromisoformat(team["updated"])
    streak = team["streak"]
    run = f'{streak["games"]} {streak["outcome"]}s' if streak["outcome"] else "—"
    conf = record(team["conference_record"]) if team["conference_record"] else "—"
    score = record(team["record"])
    title = f'{escape(team["name"])} Football'
    header = f"""<header class="team-lead">
<div><p>{team["year"]} season · {escape(team["conference"] or "College football")}</p>
<h1>{title}<span>Records and season comparisons</span></h1></div>
<div class="team-ledger">
<div><strong>{score}</strong><span>Overall</span></div>
<div><strong>{conf}</strong><span>Conference</span></div>
<div><strong>{run}</strong><span>Streak</span></div></div>
<p class="verified">Verified {date_label(stamp.date().isoformat())} · {stamp:%H:%M} UTC</p></header>"""
    chart, table = explorer(team, compact=True)
    return (f'<article class="team-concept {concept}">{header}{scoreboard(team, links, opponents)}'
            f'{notes(team)}{chart}{promotion}{table}'
            f'<section class="archive-study"><h2>More BYU research</h2>{archive}</section>'
            f'{related}<!-- Future newsletter placement: sport and school slug only. -->'
            f'<section class="team-method"><h2>How we count</h2><p>{attribution}Records cover verified finals, '
            'including postseason. Canceled and unplayed games are excluded. Scores show BYU first. '
            'Times are Mountain time. Results update after games.</p></section></article>')
