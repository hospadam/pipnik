"""Badges, for things worth doing at least once, and coats for the companion to wear, some of
which come with badges.

Both are numbered by their place in these lists. The meter knows them by number:
firmware/src/badges.cpp has the badges' names and pictures, and buddy.cpp the coats' colours.
"""

import datetime

BADGES = ["first", "house", "duet", "marathon", "owl", "bird", "quick", "bee", "roll", "century", "tower", "bullseye"]
COATS = [("cloud", 0), ("ginger", 0), ("midnight", 0), ("mint", 3), ("rose", 6), ("gold", 12)]  # badges they take

DUET, HOUSE = 2, 5  # agents at once
MARATHON = 3600  # seconds
QUICK = (2, 10)  # seconds; anything faster was not a person answering
BEE = 25  # runs in a day
ROLL = 5  # days in a row
CENTURY = 100  # runs
TOWER = 20  # floors
BULLSEYE = 5  # perfect floors in a row


def streak(days, today):
    """On how many days in a row agents have finished something, up to today or yesterday."""
    def finished(day):
        return days.get(day.isoformat(), {}).get("finished", 0) > 0

    one = datetime.timedelta(days=1)
    day = today if finished(today) else today - one
    count = 0
    while finished(day):
        count += 1
        day -= one
    return count


def for_history(total, days, today):
    """What the days so far are worth, including those from before there were badges."""
    earned = {
        "first": total >= 1,
        "century": total >= CENTURY,
        "marathon": any(day["longest"] >= MARATHON for day in days.values()),
        "bee": any(day["finished"] >= BEE for day in days.values()),
        "roll": streak(days, today) >= ROLL,
    }
    return [name for name, yes in earned.items() if yes]


def for_agents(by_provider):
    """What the agents at work right now are worth."""
    busy = sum(a["state"] in ("run", "ask") for agents in by_provider for a in agents)
    return ["house"] * (busy >= HOUSE) + ["duet"] * (busy >= DUET)


def for_hour(hour):
    """What finishing a run at this time of day is worth."""
    return ["owl"] if hour < 5 else ["bird"] if hour < 8 else []


def for_answer(seconds):
    """What answering an agent within this time is worth."""
    return ["quick"] if QUICK[0] <= seconds <= QUICK[1] else []


def for_game(floors, row):
    return ["tower"] * (floors >= TOWER) + ["bullseye"] * (row >= BULLSEYE)


def coats(badges):
    """The names of the coats that so many badges give a choice of."""
    return [name for name, takes in COATS if badges >= takes]


def coat_number(name, badges):
    """The meter's number for a coat, or for the plain one if that has not been earned."""
    return next((i for i, (coat, takes) in enumerate(COATS) if coat == name and badges >= takes), 0)


def next_coat(name, badges):
    choice = coats(badges)
    return choice[(choice.index(name) + 1) % len(choice)] if name in choice else choice[0]
