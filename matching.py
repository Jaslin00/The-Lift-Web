"""Offline corridor fixture. Distances and times are illustrative."""
from datetime import datetime, timedelta, timezone
from math import ceil

IST = timezone(timedelta(hours=5, minutes=30))
# Minute and kilometre markers on the demonstration route.
STOPS = {"Kochi Airport": (0, 0), "Angamaly": (12, 8), "Chalakudy": (40, 30),
         "Thrissur": (80, 65), "Perinthalmanna": (170, 137), "Nilambur": (230, 184)}
SPURS = {"Thrissur East": ("Thrissur", 8, 4)}

def location(name):
    base, extra, km = SPURS.get(name, (name, 0, 0))
    minute, distance = STOPS[base]
    return minute, distance, extra, km

def duration(a, b):
    if a == b:
        return 0, 0
    x, k, s, d = location(a)
    y, j, t, e = location(b)
    return abs(x-y)+s+t, abs(k-j)+d+e

def moment(value):
    return datetime.fromisoformat(value).replace(tzinfo=IST)

def evaluate(leg, request, now):
    start, end = leg["origin"], leg["destination"]
    pickup, drop = request["origin"], request["destination"]
    if not all(p in STOPS or p in SPURS for p in (start, end, pickup, drop)):
        return None
    markers = [location(p)[0] for p in (start, pickup, drop, end)]
    if markers not in (sorted(markers), sorted(markers, reverse=True)) or markers[1] == markers[2]:
        return None
    if request["seats"] > leg["seats"] or request["bags"] > leg["bags"]:
        return None
    first, ride, last = (duration(a,b) for a,b in ((start,pickup),(pickup,drop),(drop,end)))
    baseline = duration(start,end)
    extra = first[0]+ride[0]+last[0]-baseline[0]
    if extra > leg["detour"]:
        return None
    minutes = lambda n: timedelta(minutes=n)
    departure = max(moment(leg["early"]), now, min(moment(leg["late"]), moment(request["early"])-minutes(first[0])))
    boarding = max(departure+minutes(first[0]), moment(request["early"]))
    # For a pickup at the driver's origin, boarding also controls actual departure.
    if departure > moment(leg["late"]) or (start == pickup and boarding > moment(leg["late"])) or boarding > moment(request["late"]):
        return None
    arrival = boarding+minutes(ride[0]+last[0])
    if leg["deadline"] and arrival+minutes(leg["buffer"]) > moment(leg["deadline"]):
        return None
    cutoff = moment(request["late"])
    if start == pickup:
        cutoff = min(cutoff, moment(leg["late"]))
    if leg["deadline"]:
        cutoff = min(cutoff, moment(leg["deadline"])-minutes(leg["buffer"]+ride[0]+last[0]))
    base = ride[1]*24
    return dict(pickup=boarding.strftime("%Y-%m-%d %H:%M"), extra_minutes=extra,
                extra_km=first[1]+ride[1]+last[1]-baseline[1], fare=ceil(base/3),
                latest_pickup=cutoff.strftime("%Y-%m-%d %H:%M"),
                wait_minutes=int((boarding-departure-minutes(first[0])).total_seconds()//60),
                reference=base, payout=ceil(base/3),
                arrival=arrival.strftime("%Y-%m-%d %H:%M"),
                margin=int((moment(leg["deadline"])-arrival).total_seconds()//60) if leg["deadline"] else None)

def meeting_match(leg, rider, stamp):
    """Offer only a supported stop when the spur exceeds the detour budget."""
    spur = SPURS.get(rider["origin"])
    if not spur or leg["detour"] >= 2*spur[1]:
        return None
    original = evaluate(dict(leg, detour=180), rider, stamp)
    if not original or original["extra_minutes"] <= leg["detour"]:
        return None
    quote = evaluate(leg, dict(rider, origin=spur[0]), stamp)
    if quote:
        return dict(quote, origin=spur[0], previous=rider["origin"],
                    destination=rider["destination"], leg=leg["id"], rider=rider["id"])
