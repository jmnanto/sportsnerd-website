"""Bounded, verified public summaries for existing canonical team pages."""
from datetime import date, datetime
from html import escape
import json
from pathlib import Path
import os
import re

SOURCE = Path(os.environ.get("TEAM_RESEARCH_INPUT", Path(__file__).parent / "content" / "team-research.json"))


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def valid_record(record):
    return (isinstance(record, list) and len(record) == 3 and
            all(type(n) is int and 0 <= n <= 100 for n in record) and sum(record) <= 100)


def validate(data, roster):
    check(set(data) == {"schema", "teams"} and data["schema"] == 1, "Unsupported team research schema")
    pages = {}
    for team in data["teams"]:
        check(set(team) == {"name", "slug", "sport", "updated", "year", "record", "streak",
                            "conference", "conference_record", "seasons", "recent", "upcoming", "notes"},
              "Unexpected team fields")
        key = team["sport"], team["slug"]
        check(key in roster and roster[key][0] == team["name"] and roster[key][1] not in pages, "Unknown or duplicate team")
        route = roster[key][1]
        stamp = datetime.fromisoformat(team["updated"])
        check(stamp.utcoffset() is not None and stamp.isoformat(timespec="seconds") == team["updated"], "Invalid timestamp")
        year = stamp.year - (stamp.month < 7) + (team["sport"] == "basketball")
        check(team["year"] == year and valid_record(team["record"]), "Invalid season")
        seasons = team["seasons"]
        check(0 < len(seasons) <= 150, "Missing season history")
        previous = 0
        for row in seasons:
            closed_now = row["year"] == year and row["status"] == "complete"
            keys = {"year", "record", "status"} | ({"completion"} if closed_now else set())
            check(set(row) == keys and type(row["year"]) is int and
                  previous < row["year"] <= year and valid_record(row["record"]) and sum(row["record"]) > 0,
                  "Invalid historical record")
            check(row["status"] in ({"current", "partial", "complete"} if row["year"] == year else {"partial", "complete"}),
                  "Incorrect coverage classification")
            check(team["sport"] != "basketball" or row["record"][2] == 0, "Basketball ties are invalid")
            previous = row["year"]
        if sum(team["record"]):
            check(seasons[-1]["year"] == year and seasons[-1]["record"] == team["record"], "Current record mismatch")
        else:
            check(previous < year, "Unexpected current season")
        if previous == year and seasons[-1]["status"] == "complete":
            check(team["sport"] == "football" and seasons[-1]["completion"] == "postseason_loss"
                  and not team["upcoming"] and team["recent"], "Unverified season closure")
            score = team["recent"][0]["score"]
            check(score[0] < score[1], "Missing closing loss")
        conf = team["conference_record"]
        check(conf is None or (valid_record(conf) and all(x <= y for x, y in zip(conf, team["record"]))),
              "Invalid conference record")
        streak = team["streak"]
        check(set(streak) == {"outcome", "games"} and streak["outcome"] in ("win", "loss", "tie", None)
              and type(streak["games"]) is int and 0 <= streak["games"] <= sum(team["record"]), "Invalid streak")
        for field in ("recent", "upcoming"):
            rows = team[field]
            check(len(rows) <= 3, "Game sample exceeds public limit")
            days = []
            for item in rows:
                keys = {"date", "opponent", "site"} | ({"score"} if field == "recent" else {"time", "venue"})
                check(set(item) == keys and item["site"] in ("home", "away", "neutral", "unknown"), "Invalid game")
                day = date.fromisoformat(item["date"])
                days.append(day)
                check(0 < len(item["opponent"]) <= 80, "Invalid opponent")
                if field == "recent":
                    check(day <= stamp.date() and len(item["score"]) == 2 and
                          all(type(n) is int and 0 <= n <= 300 for n in item["score"]), "Invalid completed game")
                    check(team["sport"] != "basketball" or item["score"][0] != item["score"][1], "Tied basketball final")
                else:
                    check(day >= stamp.date() or (stamp.date()-day).days == 1, "Past fixture")
                    check(item["time"] is None or re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", item["time"]), "Invalid time")
                    check(item["venue"] is None or len(item["venue"]) <= 120, "Invalid venue")
            check(days == sorted(days, reverse=field == "recent") and len(set(days)) == len(days), "Duplicate or unordered games")
        recent = team["recent"]
        check(len(recent) == min(3, sum(team["record"])), "Missing recent results")
        outcomes = ["win" if a > b else "loss" if a < b else "tie" for a, b in (r["score"] for r in recent)]
        for i, outcome in enumerate(("win", "loss", "tie")):
            check(outcomes.count(outcome) <= team["record"][i], "Recent results disagree with record")
        check(bool(streak["games"]) == bool(streak["outcome"]) and
              all(x == streak["outcome"] for x in outcomes[:streak["games"]]), "Inconsistent streak")
        if streak["games"]:
            check(streak["games"] <= team["record"][("win", "loss", "tie").index(streak["outcome"])]
                  and (streak["games"] >= len(outcomes) or outcomes[streak["games"]] != streak["outcome"]),
                  "Invalid streak length")
        notes = team["notes"]
        check(len(notes) <= 5 and len({n["kind"] for n in notes}) == len(notes) and
              len({n["text"] for n in notes}) == len(notes), "Duplicate discoveries")
        for note in notes:
            check(set(note) in ({"kind", "title", "text", "scope"}, {"kind", "title", "text", "scope", "highlight"},
                                {"kind", "title", "text", "scope", "highlight", "unit"}) and
                  all(isinstance(s, str) and 0 < len(s) <= 320 for s in note.values()), "Invalid discovery")
            if "unit" in note:
                check(len(note["unit"]) <= 32, "Invalid discovery unit")
            if "highlight" in note:
                check(re.fullmatch(r"(?:[+-]?\d{1,4}(?:\.\d)?|\d{1,3}–\d{1,3})", note["highlight"]), "Invalid highlight")
        pages[route] = team
    check(set(pages) == {route for _, route in roster.values()}, "Incomplete research batch")
    return pages


def load(roster, path=None):
    return validate(json.loads((path or SOURCE).read_text(encoding="utf-8")), roster)


def label(year, sport):
    return str(year) if sport == "football" else f"{year-1}–{year%100:02d}"


def record(values):
    return "–".join(str(n) for n in (values if values[2] else values[:2]))


def date_label(value):
    d = date.fromisoformat(value)
    return f"{d:%b} {d.day}, {d.year}"


def game_list(rows, links, future):
    if not rows:
        return "<p>No upcoming game confirmed.</p>" if future else "<p>No verified results yet.</p>"
    items = []
    for game in rows:
        opponent = links.get(game["opponent"], escape(game["opponent"]))
        site = {"home": "vs.", "away": "at", "neutral": "vs.", "unknown": "vs."}[game["site"]]
        line = f'{site} {opponent}'
        day = date_label(game["date"])
        if future:
            time = datetime.strptime(game["time"], "%H:%M") if game["time"] else None
            detail = f'{time:%I:%M %p}'.lstrip("0") + " MT" if time else "Time TBD"
            if game["venue"]:
                detail += " · " + escape(game["venue"])
        else:
            a, b = game["score"]
            detail = f'{"W" if a > b else "L" if a < b else "T"} {a}–{b}'
        if game["site"] == "neutral":
            detail += " · Neutral site"
        items.append(f'<li><span>{day}</span><strong>{line}</strong><span>{detail}</span></li>')
    return '<ul class="game-list">' + "".join(items) + "</ul>"


def explorer(team, compact=False):
    sport = team["sport"]
    rows = []
    values = []
    for season in reversed(team["seasons"]):
        year = label(season["year"], sport)
        w, l, t = season["record"]
        status = {"complete": "Complete", "partial": "Partial", "current": "In progress"}[season["status"]]
        rows.append(f'<tr><th scope="row">{year}</th><td>{record([w,l,t])}</td>'
                    f'<td>{(w+t/2)/(w+l+t):.1%}</td><td>{status}</td></tr>')
        values.append([year, w, l, t, season["status"]])
    payload = json.dumps(values, separators=(",", ":"), ensure_ascii=False)
    toggle = ""
    if team["seasons"][-1]["year"] == team["year"]:
        toggle = '<label class="include-current"><input id="include-current" type="checkbox" checked>Include Current Season</label>'
    chart = f"""<section id="season-explorer">
<div class="explorer-heading"><h2>Season Explorer</h2>
<p>Compare seasons, including postseason games.</p></div>
<div id="explore-controls" hidden>
<label>Seasons <select id="span"><option value="5">Last 5</option><option value="10">Last 10</option>
<option value="20">Last 20</option><option value="all">All available</option><option value="custom">Custom range</option></select></label>
<div id="range" hidden><label>From <select id="start"></select></label><label>To <select id="end"></select></label></div>
<label>Chart <select id="metric"><option value="record">Wins and losses</option><option value="pct">Win percentage</option></select></label>
{toggle}
</div>
<div id="explore-summary" role="status"></div>
<div id="explore-chart"></div>
<script type="application/json" id="season-totals">{payload}</script>
"""
    def table(records, title):
        return f"""<div class="research-table-wrap" tabindex="0" role="region" aria-label="{title}">
<table class="research-table"><caption>Season records · regular season and postseason</caption>
<thead><tr><th scope="col">Season</th><th scope="col">Record</th><th scope="col">Win %</th><th scope="col">Coverage</th></tr></thead>
<tbody>{"".join(records)}</tbody></table></div>"""
    explanation = """
<p>Only verified full seasons count toward summaries. A season in progress or with missing results is shown separately from completed seasons. A tie counts as half a win. Winning seasons have more wins than losses.
Unresolved or unfinished games are excluded. Records reflect observed results, with any reviewed vacaturs identified separately.</p>
</section>"""
    if compact:
        history = (f'<section class="season-history"><h2>Season records</h2>'
                   f'<details><summary><span>Season records</span><span>Show all {len(rows)} seasons</span></summary>'
                   f'{table(rows[5:], "Earlier seasons")}{explanation.removesuffix("</section>")}</details>'
                   f'{table(rows[:5], "Recent seasons")}</section>')
        return chart + "</section>", history
    return chart + table(rows, "Season records") + explanation
