"""Color tokens for published team research. These are colors only, without marks."""

# Match the reviewed app palette where available. Institutional exceptions come
# from UGA Brand, Buckeye UX, Gonzaga Brand, Kentucky Brand and UConn Brand.
TEAM_PALETTES = {
    "south-carolina": ("#73000A", "#000000"),
    "oklahoma-state": ("#FE5C00", "#000000"),
    "smu": ("#D70000", "#0033A1"),
    "ole-miss": ("#13294B", "#CF142B"),
    "baylor": ("#154734", "#FFB81C"),
    "wisconsin": ("#A00000", "#FFFFFF"),
    "memphis": ("#00498F", "#9C9EA1"),
    "iowa-state": ("#C8102E", "#F1BE48"),
    "arkansas": ("#A32136", "#FFFFFF"),
    "colorado": ("#000000", "#CFB87C"),
    "florida-state": ("#782F40", "#CEB888"),
    "tcu": ("#4D1979", "#FFFFFF"),
    "kansas-state": ("#512888", "#FFFFFF"),
    "mississippi-state": ("#5D1725", "#C1C6C8"),
    "georgia-tech": ("#B3A369", "#FFFFFF"),
    "villanova": ("#00205B", "#13B5EA"),
    "marquette": ("#003366", "#FFCC00"),
    "creighton": ("#005CA9", "#6CADDE"),
    "cincinnati": ("#000000", "#717073"),
    "xavier": ("#21304E", "#A5A7A8"),
    "san-diego-state": ("#C41230", "#000000"),
    "maryland": ("#D5002B", "#FFCD00"),
    "nc-state": ("#CC0000", "#FFFFFF"),
    "arizona-state": ("#8E0C3A", "#FFC72C"),
    "syracuse": ("#FF6500", "#000E54"),
    "west-virginia": ("#002855", "#EAAA00"),
    "dayton": ("#004B8D", "#FFFFFF"),
    "alabama": ("#9E1B32", "#828A8F"),
    "auburn": ("#0B2341", "#E86100"),
    "arizona": ("#AB0520", "#0C234B"),
    "boise-state": ("#0033A0", "#D64309"),
    "byu": ("#003DA5", "#002E5D"),
    "clemson": ("#F56600", "#522D80"),
    "duke": ("#012169", "#00539B"),
    "florida": ("#0021A5", "#FA4616"),
    "georgia": ("#BA0C2F", "#000000"),
    "gonzaga": ("#06274F", "#5E8AB4"),
    "houston": ("#C8102E", "#FFFFFF"),
    "illinois": ("#13294B", "#FF5F05"),
    "indiana": ("#990000", "#FFFFFF"),
    "iowa": ("#000000", "#FFCD00"),
    "kansas": ("#0051BA", "#E8000D"),
    "kentucky": ("#0033A0", "#FFFFFF"),
    "louisville": ("#C9001F", "#000000"),
    "north-carolina": ("#4B9CD3", "#13294B"),
    "miami": ("#005030", "#F47321"),
    "michigan": ("#00274C", "#FFCB05"),
    "michigan-state": ("#18453B", "#FFFFFF"),
    "missouri": ("#000000", "#FDB719"),
    "nebraska": ("#D00000", "#F5F1E7"),
    "notre-dame": ("#0C2340", "#C99700"),
    "ohio-state": ("#BA0C2F", "#A7B1B7"),
    "oregon": ("#007030", "#FEE11A"),
    "penn-state": ("#001E44", "#FFFFFF"),
    "purdue": ("#000000", "#CFB991"),
    "saint-marys": ("#143257", "#D82732"),
    "st-johns": ("#CF102D", "#051C2C"),
    "tennessee": ("#FF8200", "#58595B"),
    "lsu": ("#461D7C", "#FDD023"),
    "oklahoma": ("#841617", "#FFFFFF"),
    "texas": ("#BF5700", "#FFFFFF"),
    "texas-am": ("#500000", "#FFFFFF"),
    "texas-tech": ("#E90802", "#000000"),
    "ucla": ("#2774AE", "#FFD100"),
    "usc": ("#990000", "#FFCC00"),
    "uconn": ("#000E2F", "#7C878E"),
    "utah": ("#BE0000", "#000000"),
    "vanderbilt": ("#000000", "#CFAE70"),
    "virginia": ("#232D4B", "#E57200"),
    "washington": ("#4B2E83", "#B7A57A"),
    "wake-forest": ("#000000", "#9E7E38"),
}


def contrast(first, second):
    def luminance(color):
        rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in rgb]
        return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

    dark, light = sorted(map(luminance, (first, second)))
    return (light + 0.05) / (dark + 0.05)


def team_colors(slug):
    primary, secondary = TEAM_PALETTES[slug]
    foreground = max(("#000000", "#FFFFFF"), key=lambda color: contrast(color, primary))
    ink = next(color for color in (primary, secondary, "#101D34") if contrast(color, "#F7F9FD") >= 4.5)
    return primary, secondary, foreground, ink


def palette_tokens(slug, prefix="team"):
    names = ("primary", "secondary", "foreground", "ink")
    return ";".join(f"--{prefix}-{name}:{color}" for name, color in zip(names, team_colors(slug)))


def team_tokens(route):
    return palette_tokens(route.split("/")[2])
