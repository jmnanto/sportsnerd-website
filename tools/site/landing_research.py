"""Select from the same validated public projection used by team pages."""
from datetime import date, datetime, timedelta
from html import escape

from team_colors import palette_tokens
from team_research import date_label, label


def featured(teams):
    """Prefer qualified comparisons, recent updates and teams playing soon."""
    comparisons = {"home", "margin_rank", "match", "close", "defense", "starts", "change", "road"}
    candidates = []
    latest = max((date.fromisoformat(team["updated"][:10]) for team in teams.values()), default=date.min)
    for route, team in sorted(teams.items()):
        if not team["seasons"] or team["seasons"][-1]["status"] == "partial":
            continue
        soon = bool(team["upcoming"] and date.fromisoformat(team["upcoming"][0]["date"]) <= latest + timedelta(days=2))
        for index, note in enumerate(team["notes"]):
            score = (note["kind"] in comparisons, bool(note.get("highlight")), soon, bool(team["upcoming"]),
                     team["updated"][:10], -index)
            candidates.append((score, route, team, note))
    candidates.sort(key=lambda item: item[0], reverse=True)
    chosen, kinds, routes = [], set(), set()
    limit = 2 if len({team["sport"] for team in teams.values()}) > 1 else 4
    for quota in (1, limit, 4):
        for _, route, team, note in candidates:
            if route in routes or note["kind"] in kinds:
                continue
            if sum(t["sport"] == team["sport"] for _, t, _ in chosen) >= quota:
                continue
            chosen.append((route, team, note))
            kinds.add(note["kind"])
            routes.add(route)
            if len(chosen) == 4:
                return chosen
    return chosen


def notes(teams, relative):
    cards = []
    for route, team, note in featured(teams):
        name = escape(team["name"])
        year = label(team["year"], team["sport"])
        sport = team["sport"].title()
        value = escape(note.get("highlight", ""))
        unit = escape(note.get("unit", ""))
        stat = f'<span class="landing-stat">{value}<small>{unit}</small></span>' if value else ""
        title = escape(note["title"])
        text = escape(note["text"])
        scope = escape(note["scope"])
        cards.append(f'<a href="{relative(route)}">{stat}<span><small>{name} · {sport} · {year}</small>'
                     f'<strong>{title}</strong><span>{text}</span><small>{scope}</small></span></a>')
    if not cards:
        return ""
    return ('<section class="landing-notes"><h2>Featured Nerd Notes</h2><div class="landing-cards">'
            + cards[0] + '<div class="landing-secondary">' + "".join(cards[1:]) + '</div></div></section>')


def school_key(name):
    return name.casefold().replace("’", "'").removesuffix(" (florida)")


def games(teams, field):
    """Combine team samples, keeping a single perspective on each meeting."""
    upcoming = field == "upcoming"
    meetings = {}
    for route, team in sorted(teams.items()):
        for game in team[field]:
            names = tuple(sorted(map(school_key, (team["name"], game["opponent"]))))
            key = (team["sport"], game["date"], names)
            if key in meetings:
                _, _, mirror = meetings[key]
                if upcoming and game["time"] and not mirror["time"]:
                    meetings[key] = route, team, game
                elif not upcoming and game["score"] != mirror["score"][::-1]:
                    raise ValueError("Conflicting results for a shared game")
            else:
                meetings[key] = route, team, game

    def order(entry):
        _, team, game = entry
        day = game["date"]
        if upcoming:
            return day, game["time"] or "24:00", team["name"]
        return -datetime.fromisoformat(day).toordinal(), team["name"]
    return sorted(meetings.values(), key=order)


def scoreboard(teams, relative):
    schools = {(t["sport"], school_key(t["name"])): t["slug"] for t in teams.values()}

    def chip(sport, name):
        slug = schools.get((sport, school_key(name)))
        style = f' style="{palette_tokens(slug)}"' if slug else ""
        return f'<b{style}>{escape(name)}</b>'

    columns = []
    for field, title in (("upcoming", "Upcoming games"), ("recent", "Recent results")):
        rows = []
        for route, team, game in games(teams, field)[:12]:
            sport = team["sport"]
            day = date_label(game["date"])
            if field == "upcoming":
                time = datetime.strptime(game["time"], "%H:%M") if game["time"] else None
                day += " · " + (f"{time:%I:%M %p}".lstrip("0") + " MT" if time else "Time TBD")
                middle = "at" if game["site"] == "away" else "vs."
            else:
                middle = "–".join(map(str, game["score"]))
            site = " · Neutral site" if game["site"] == "neutral" else ""
            rows.append(f'<a href="{relative(route)}"><small>{day} · {sport.title()}{site}</small>'
                        f'<span>{chip(sport, team["name"])}<strong>{middle}</strong>'
                        f'{chip(sport, game["opponent"])}</span></a>')
        if rows:
            more = ('<details><summary>View more</summary>' + "".join(rows[3:]) + '</details>') if len(rows) > 3 else ""
            columns.append(f'<section><h2>{title}</h2>' + "".join(rows[:3]) + more + '</section>')
    if not columns:
        return ""
    checked = date_label(max(t["updated"][:10] for t in teams.values()))
    return ('<div class="landing-games">' + "".join(columns) + '</div>'
            f'<p class="landing-source">Selected games from published team schedules through {checked}. '
            'All times Mountain.</p>')


def sections(teams, relative):
    return notes(teams, relative) + scoreboard(teams, relative)
