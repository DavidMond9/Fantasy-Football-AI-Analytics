"""Repeatable regular-season replays with full supporting rows."""
from collections import defaultdict
import re

from app.analytics.impact import report
from app.providers.draft_scores import supplements


def grid(title, columns, rows):
    return dict(title=title, columns=columns, rows=rows, inline=True, truncated=False)


def games(s):
    last = s.get("settings", {}).get("last_scored_leg")
    return [g for g in s["games"] if not g["playoff"] and g["matchup"] is not None
            and (last is None or g["week"] <= last)]


def outcome(a,b):
    return "W" if a>b else "L" if a<b else "T"


def record(results):
    return f"{results.count('W')}–{results.count('L')}" + (
        f"–{results.count('T')}" if "T" in results else "")


def injury_replay(s, minimum=4):
    stats = report(s,minimum=minimum)
    if not stats or not stats.get("evidence"):
        return stats
    changes = {(t,w):v for t,w,v in stats["adjustments"]}
    names = {t["id"]: t["name"] for t in s["teams"]}
    pairs = defaultdict(list)
    for g in games(s):
        pairs[g["week"],g["matchup"]].append(g)
    if not pairs or any(len(pair)!=2 for pair in pairs.values()):
        return stats
    before, after = defaultdict(list), defaultdict(list)
    pf, adjusted = defaultdict(float), defaultdict(float)
    flips = 0
    for (week,_), pair in pairs.items():
        for a,b in (pair,pair[::-1]):
            t = a["team"]
            x = round(a["points"]+changes.get((t,week),0),2)
            y = round(b["points"]+changes.get((b["team"],week),0),2)
            pf[t] += a["points"]
            adjusted[t] += x
            before[t].append(outcome(a["points"],b["points"]))
            after[t].append(outcome(x,y))
            flips += int(before[t][-1]!=after[t][-1])
    def order(results, scores):
        return sorted(pf, key=lambda t: (results[t].count("W")+0.5*results[t].count("T"), scores[t]), reverse=True)
    old,new = order(before,pf),order(after,adjusted)
    rows = [[names[t],f"#{old.index(t)+1} · {record(before[t])}", f"#{i+1} · {record(after[t])}",
             round(pf[t],2),round(adjusted[t],2),round(adjusted[t]-pf[t],2)] for i,t in enumerate(new)]
    impact = sorted([[r[0],r[-1]] for r in rows], key=lambda r:-r[1])
    players = stats["evidence"][0]["rows"]
    affected = stats["evidence"][1]["rows"] if len(stats["evidence"])>1 else []
    leader = impact[0]
    return dict(replay=True, years=[s["year"]], rows=[], summary=f"{leader[0]} had the largest estimated gap at {leader[1]:.2f} points.",
        metrics=[["Scored matchups",len(pairs)],["Adjusted matchups",len(affected)],["Changed results",flips//2]],
        explanation=f"Both sides get the positive gap to each flagged starter’s median over the last "
                    f"{'four' if minimum==4 else 'three or four'} qualifying games. "
                    "Head-to-head standings use points scored to break record ties.",
        caveats="Weekly injury notes and reduced snaps don’t prove a mid-game exit. Zero-snap absences are excluded.",
        insights=[stats["summary"].split(" Largest")[0].split(" across ")[0]+".",
                  f"The biggest single gap was {players[0][2]} in Week {players[0][1]} "
                  f"({players[0][6]:.2f} actual vs {players[0][5]:.2f} typical)."],
        chart=dict(title="Estimated points gained",labels=[r[0] for r in impact],
                   series=[dict(name="Points",values=[r[1] for r in impact])]),
        tables=[grid("Regular-season standings",["Team","Original","Adjusted","Actual PF","New PF","Gain"],rows),
                grid("Players behind the adjustment",stats["evidence"][0]["columns"],players),
                grid("Matchups with changed scores",["Week","Team A","Team B","Original","Adjusted","Result"],affected)],
        method=stats["explanation"])


FLEX = {"FLEX":{"RB","WR","TE"},"REC_FLEX":{"WR","TE"},"WRRB_FLEX":{"WR","RB"},
        "SUPER_FLEX":{"QB","RB","WR","TE"}}


def best(slots, players):
    # Fixed positions first, then nested flex slots. Reject crossing eligibility sets.
    groups = [FLEX[k] for k in slots if k in FLEX]
    if any(not (a<=b or b<=a) for a in groups for b in groups):
        return None
    available = sorted(players,key=lambda p:-p[2])
    chosen = []
    for slot in sorted(slots,key=lambda k:len(FLEX.get(k,{k}))):
        eligible = FLEX.get(slot,{slot})
        candidate = next((p for p in available if p[1] in eligible),None)
        if candidate is None:
            return None
        chosen.append(candidate)
        available.remove(candidate)
    return chosen


def draft_replay(s, team):
    tid = team["id"]
    picks = {p["player"]:p for p in s["picks"] if p["team"]==tid}
    slots = [v for v in s["positions"] if v not in ("BN","IR","TAXI")]
    if not picks or not slots or len({p.get("draft") for p in s["picks"]})!=1:
        return None
    scores = {}
    opponents = {}
    for g in games(s):
        if g["team"]!=tid:
            opponents[g["week"],g["matchup"]]=g
        for p in g["starters"]+g["bench"]:
            if p["points"] is not None:
                scores[g["week"],p["player"]]=p["points"]
    extra = supplements(s)
    # Use reconstructed points only for players whose other observed scores agree.
    invalid = {pid for (w,pid),score in scores.items() if (w,pid) in extra
               and abs(extra[w,pid][0]-score)>0.011}
    rows, missing, starts, sources = [],[],defaultdict(list),defaultdict(int)
    actual, replay, swaps = [],[],[]
    names = {t["id"]:t["name"] for t in s["teams"]}
    for g in sorted(games(s),key=lambda g:g["week"]):
        if g["team"]!=tid:
            continue
        week = g["week"]
        other = opponents.get((week,g["matchup"]))
        if not other:
            return None
        actual.append(outcome(g["points"],other["points"]))
        pool = []
        for pid,pick in picks.items():
            pos = s["player_positions"].get(pid)
            value = scores.get((week,pid))
            if value is None and (week,pid) in extra and pid not in invalid:
                value,src = extra[week,pid]
                sources[src]+=1
            if value is None or not pos:
                missing.append([week,pick["name"],pos or "Unknown"])
            else:
                pool.append((pid,pos,value))
        chosen = best(slots,pool) if len(pool)==len(picks) else None
        total = round(sum(p[2] for p in chosen),2) if chosen else None
        change = round(total-g["points"],2) if chosen else None
        label = "Incomplete"
        if chosen:
            for pid,_,value in chosen:
                starts[pid].append(value)
            replay.append(outcome(total,other["points"]))
            label = actual[-1]+" → "+replay[-1]
            if actual[-1]!=replay[-1]:
                used = {p["player"] for p in g["starters"]}
                alternative = {pid for pid,_,_ in chosen}
                incoming = [f"{picks[pid]['name']} ({value:.2f})" for pid,_,value in chosen if pid not in used]
                outgoing = [f"{p['name']} ({p['points']:.2f})" for p in g["starters"]
                            if p["player"] not in alternative and p["points"] is not None]
                swaps.append([week,label,", ".join(incoming),", ".join(outgoing),change])
        rows.append([week,names[other["team"]],other["points"],g["points"],total,change,label])
    if not rows:
        return None
    complete = len(rows)==len(replay)
    original = sum(r[3] for r in rows)
    projected = sum(r[4] for r in rows if r[4] is not None)
    diff = projected-original
    original_record = record(actual)
    new_record = record(replay) if complete else "Incomplete"
    title = (f"{team['name']} goes from {original_record} to {new_record} with the best draft-only lineup."
             if complete else f"{team['name']} finished {original_record}. I could replay {len(replay)} of {len(rows)} weeks.")
    players = sorted([[p["name"],"Keeper" if p["keeper"] else "Round "+str(p["round"]),
                       len(starts[k]),round(sum(starts[k]),2)] for k,p in picks.items()],key=lambda r:-r[-1])
    tables = [grid("Weekly decisions",["Week","Opponent","Against","Actual","Draft only","Gap","Result"],rows),
              grid("Draft-only scoring",["Player","Draft","Starts","Points"],players)]
    if swaps:
        tables.insert(1,grid("Lineup changes in flipped games",["Week","Result","Draft-only starters","Actual starters replaced","Gap"],swaps))
    if missing:
        tables.insert(1,grid("Missing scores or positions",["Week","Player","Position"],missing))
    flips = [str(r[0]) for r in rows if r[-1] not in ("Incomplete","W → W","L → L","T → T")]
    gains = [str(r[0]) for r in rows if r[-1]=="L → W"]
    losses = [str(r[0]) for r in rows if r[-1]=="W → L"]
    decision = ("Losses turned into wins in weeks "+", ".join(gains)+". " if gains else "")
    decision += ("Wins turned into losses in weeks "+", ".join(losses)+"." if losses else "")
    return dict(replay=True, years=[s["year"]], rows=[],summary=title,
        metrics=[["Actual PF",f"{original:,.2f}"],["Draft-only PF",f"{projected:,.2f}" if complete else "—"],
                 ["Difference",f"{diff:+,.2f}" if complete else "—"]],
        chart=dict(title="Weekly fantasy points", labels=[f"W{r[0]}" for r in rows],
                   series=[dict(name="Actual",values=[r[3] for r in rows]),
                           dict(name="Draft only",values=[r[4] for r in rows])]),
        tables=tables, insights=[decision or "Changed outcomes in weeks "+", ".join(flips)+"." if flips else
                                 "No result changed in the weeks I could replay.",
                                 f"Used {sources['Weekly stats']} reconstructed player scores, "
                                 f"{sources['Bye']} byes and {sources['Inactive']} inactive weeks."],
        explanation="Each week uses the highest-scoring legal lineup from the original picks and keepers. "
                    "Opponents keep their actual scores, even if they later acquired one of those players.",
        caveats="Hindsight scenario. The gap includes lineup choices and waiver moves as well as trades.")


def scenario(question, seasons):
    text = question.lower().replace("’","'")
    injury = ("injur" in text and "standings" in text and "snap" in text and "matchup" in text)
    draft = ("draft" in text and ("record" in text or "would" in text)
             and any(w in text for w in ("original","draft-only","draft only","no trades","never traded")))
    if not (injury or draft) or re.search(r"all seasons|(?:past|last) (?:\w+ )?(?:season|year)|playoffs|since |across |compare seasons",text):
        return None
    years = set(map(int,re.findall(r"\b20\d\d\b",text)))
    matches = [s for s in seasons if s["year"] in years] if years else [max(seasons,key=lambda s:s["year"])]
    if len(matches)!=1 or len(years)>1:
        return None
    s = matches[0]
    if injury:
        return injury_replay(s,4 if re.search(r"(previous|past|last) (four|4)",text) else 3)
    teams = [t for t in s["teams"] if t["name"].strip().lower() in text]
    if len(teams)==1 and s.get("player_positions"):
        return draft_replay(s,teams[0])
