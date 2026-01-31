TEAM_COLORS = {
    "Red Bull Racing": "#0600EF",
    "Ferrari": "#DC0000",
    "Mercedes": "#00D2BE",
    "McLaren": "#FF8700",
    "Aston Martin": "#006F62",
    "Alpine": "#0090FF",
    "Williams": "#005AFF",
    "Haas": "#FFFFFF",
    "RB": "#1E41FF",
    "Kick Sauber": "#00E701",
}

# Fallbacks for common alternate team strings
TEAM_ALIASES = {
    "Red Bull": "Red Bull Racing",
    "Mercedes-AMG": "Mercedes",
    "Alfa Romeo": "Kick Sauber",
    "Sauber": "Kick Sauber",
    "Visa Cash App RB": "RB",
    "AlphaTauri": "RB",
}


def team_color(team: str) -> str:
    if team in TEAM_COLORS:
        return TEAM_COLORS[team]
    if team in TEAM_ALIASES:
        return TEAM_COLORS.get(TEAM_ALIASES[team], "#AAAAAA")
    return "#AAAAAA"
