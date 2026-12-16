"""Render the bounded, verified public evidence for the three team pilots."""
from datetime import date
from fractions import Fraction
from html import escape
from itertools import groupby
from math import ceil


def signed(value):
    return f"{float(value):+.1f}"


def margins(data):
    groups = [(site, data[site]["games"], data[site]["total_margin"]) for site in ("home", "away")]
    return [(site, count, Fraction(margin, count)) for site, count, margin in groups]


def longest_run(outcomes):
    if not outcomes or set(outcomes) - {"W", "L"}:
        raise ValueError("Expected a complete sequence of verified wins and losses.")
    runs = []
    start = 1
    for result, group in groupby(outcomes):
        length = len(list(group))
        if result == "W":
            runs.append((start, start + length - 1))
        start += length
    return max(runs, key=lambda span: span[1] - span[0])


def figure(label, chart, table):
    return (f'<figure class="pilot-chart"><figcaption>{escape(label)}</figcaption>'
            f'{chart}</figure>{table}')


def margin_chart(data, table, comparison):
    values = margins(data)
    gap = values[0][2] - values[1][2]
    maximum = max(value for _, _, value in values)
    if any(value < 0 for _, _, value in values):
        raise ValueError("The zero-to-positive margin chart requires nonnegative values.")
    scale = max(5, 5 * ceil(maximum / 5))
    plot = comparison("Average scoring margin", f"Points per game · 0–{scale}",
        [(site.title(), float(value), scale, signed(value), "") for site,_,value in values])
    evidence = table("Regular-season scoring margin by site", ("Site", "Games", "Points per game"),
                     [(site.title(),count,signed(value)) for site,count,value in values])
    return ({"title":"BYU had more room at home", "copy":
         f"In {data['season']}, BYU’s average scoring margin was {signed(gap).lstrip('+')} points per game higher at home.",
         "scope":"Verified regular-season games. Neutral sites excluded. The difference uses the unrounded averages.",
         "values":tuple((site.title(),signed(value)) for site,_,value in values),
         "target":"college-football/teams/byu/#season-records",
         "chart":'<div class="pilot-chart">'+plot+'</div>'+evidence})


def wins_chart(seasons, table):
    rows = [(row["year"], row["record"][0]) for row in seasons if 2011 <= row["year"] <= 2023]
    if [year for year,_ in rows] != list(range(2011,2024)) or any(wins<10 for _,wins in rows):
        raise ValueError("Alabama discovery requires thirteen consecutive qualifying seasons.")
    marks = "".join(
        f'<rect x="{32+i*34}" y="{128-wins*8}" width="21" height="{wins*8}" />'
        f'<text x="{42+i*34}" y="{118-wins*8}">{wins}</text>' for i,(_,wins) in enumerate(rows)
    )
    chart = ('<svg viewBox="0 0 480 159" aria-hidden="true" focusable="false">'
             f'<g class="pilot-bars">{marks}</g><path class="pilot-axis" d="M27 129H473"/>'
             '<path class="pilot-reference" d="M27 48H473"/>'
             '<g class="pilot-years"><text x="42" y="150">2011</text><text x="246" y="150">2017</text>'
             '<text x="450" y="150">2023</text></g></svg>')
    return {"title":"Thirteen years of double-digit wins",
            "copy":"Alabama won at least ten regular-season games every year from 2011 through 2023.",
            "scope":"Regular-season games only. Conference title games, bowls and playoffs are excluded. The shortened 2020 regular season ended at Arkansas and finished 10–0. The wider records table flags vacated wins outside this run.",
            "target":"college-football/teams/alabama/#season-records",
            "chart":figure("Regular-season wins by year. The dashed line marks ten wins.", chart,
                           table("Wins by season", ("Season","Regular-season wins"), rows))}


def streak_chart(data, table):
    outcomes = data["outcomes"]
    if not data["closed"] or len(outcomes) != 39:
        raise ValueError("Duke discovery requires the verified 39-game season.")
    start,end = longest_run(outcomes)
    bars = []
    for index,result in enumerate(outcomes,1):
        kind = "pilot-streak" if start <= index <= end else "pilot-win" if result == "W" else "pilot-loss"
        bars.append(f'<rect class="{kind}" x="{6+(index-1)*12}" y="27" width="9" height="20"/>')
        if result == "L":
            x = 10.5 + (index-1)*12
            bars.append(f'<path class="pilot-loss-mark" d="M{x-2.5} 34l5 6m0-6l-5 6"/>')
    x1,x2=6+(start-1)*12,15+(end-1)*12
    chart = ('<svg viewBox="0 0 480 81" aria-hidden="true" focusable="false">'
             f'<path class="pilot-axis" d="M{x1} 23V17H{x2}V23"/>'
             f'<text class="pilot-callout" x="{(x1+x2)/2}" y="11">Games {start}–{end}</text>'
             + "".join(bars) +
             f'<g class="pilot-years"><text x="10.5" y="65">1</text><text x="{x1+4.5}" y="65">{start}</text>'
             f'<text x="{x2-4.5}" y="65">{end}</text><text x="466.5" y="65">39</text></g></svg>')
    segments=[]
    for a,b in ((1,start-1),(start,end),(end+1,len(outcomes))):
        if a<=b:
            segment=outcomes[a-1:b]
            segments.append((f"{a}–{b}",f"{segment.count('W')}–{segment.count('L')}",
                             " ".join(segment)))
    return {"title":f"Duke won {end-start+1} straight",
            "copy":f"The run stretched from game {start} against {data['first_opponent']} through game {end} against {data['last_opponent']}.",
            "scope":f"All 39 verified games of Duke’s {data['season']} season, including postseason, in played order.",
            "target":"college-basketball/teams/duke/#season-records",
            "chart":figure("Season timeline, left to right. The bracket marks the streak. An X marks a loss.",chart,
                         table("Chronological results (W = win, L = loss)",("Games","Record","Results"),segments))}


def checked_date(catalog):
    return date.fromisoformat(catalog["verified_on"]).strftime("%B %d, %Y")
