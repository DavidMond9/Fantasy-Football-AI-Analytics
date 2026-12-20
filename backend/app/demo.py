"""Deterministic sample league for local demos and tests."""


def sample():
    seasons = []
    for year in range(2026, 2022, -1):
        teams, games, picks = [], [], []
        for i, name in enumerate(["Sunday Club", "Fourth & Long", "The Hounds", "Red Zone"]):
            team = i + 1
            roster = []
            for r, player in enumerate(["Morgan", "Taylor", "Avery"], 1):
                key = str(team * 10 + r)
                roster.append(dict(player=key, name=f"{player} {['Hill','Jones','Lee','Park'][i]}"))
                picks.append(dict(**roster[-1], team=team, round=r, pick=i+1+4*(r-1),
                                  keeper=r == 3 and year > 2023, draft="demo", kind="snake"))
            total = 0
            for week in range(1, 7):
                starters = [dict(**p, points=round(10 + ((year + week*7 + i*5 + j*11) % 23)
                                                + (12 if not i and not j else 0) + i*j*2, 2))
                            for j, p in enumerate(roster)]
                points = sum(s["points"] for s in starters)
                total += points
                games.append(dict(team=team, week=week, matchup=i//2+1, playoff=False,
                                  points=points, starters=starters, bench=[]))
            teams.append(dict(id=team, manager=str(i), name=name, points=total, wins=0, losses=0, ties=0))
        for game in games:
            other = next(g for g in games if g["week"] == game["week"] and g["matchup"] == game["matchup"]
                         and g["team"] != game["team"])
            diff = game["points"] - other["points"]
            teams[game["team"]-1]["wins" if diff > 0 else "losses" if diff < 0 else "ties"] += 1
        seasons.append(dict(id=str(year), year=year, name="Sunday League", teams=teams, picks=picks,
                            games=games, transactions=[], bracket=[], settings={}, scoring={}, positions=[]))
    return seasons
