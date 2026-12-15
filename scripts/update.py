"""Refreshes the reference prices the page reads. Runs weekly on GitHub; uses only Python's standard library.

  site/prices.json   regular gas by city, state and region   U.S. Energy Information Administration (EIA)
  site/perdiem.json  meal rates (M&IE) by area and year      General Services Administration (GSA)

Each source is checked before anything is saved. If one fails, its last good file stays in place,
the other source still updates, and the run ends with an error so GitHub emails the repository owner.
"""
import datetime as dt, json, os, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = pathlib.Path(os.environ.get("SITE_DIR", ROOT / "site"))
EIA = os.environ.get("EIA_URL", "https://api.eia.gov/v2/petroleum/pri/gnd/data/")
GSA = os.environ.get("GSA_URL", "https://api.gsa.gov/travel/perdiem/v2/rates/conus/lodging/")
TODAY = dt.date.fromisoformat(os.environ.get("TODAY", dt.date.today().isoformat()))

AREAS = ("NUS R10 R1X R1Y R1Z R20 R30 R40 R50 R5XCA SCA SCO SFL SMA SMN SNY SOH STX SWA "
         "YBOS YORD YCLE YDEN Y44HO Y05LA YMIA Y35NY Y05SF Y48SE").split()


class Problem(Exception):
    pass


def get(url, headers, name):
    """Never puts the web address in a message, because EIA's contains the key."""
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "instructor-travel-estimator", **headers})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Problem(f"{name} did not accept the key (code {e.code}). Check the repository secret.") from None
            if e.code < 500 and e.code != 429:
                raise Problem(f"{name} answered with code {e.code}.") from None
            why = f"{name} answered with code {e.code}."
        except ValueError:
            why = f"{name} sent something other than data."
        except OSError:
            why = f"{name} could not be reached."
        if attempt < 2:
            time.sleep(float(os.environ.get("RETRY_WAIT", 20)))
    raise Problem(why)


def load(name):
    return json.loads((SITE / name).read_text("utf-8"))


def save(name, data):
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    (SITE / name).write_text(text, "utf-8")


# ---------- fuel ----------

def update_fuel(key):
    old = load("prices.json")
    query = [("api_key", key), ("frequency", "weekly"), ("data[0]", "value"),
             ("start", (TODAY - dt.timedelta(days=21)).isoformat()),
             ("sort[0][column]", "period"), ("sort[0][direction]", "desc"), ("length", "500")]
    query += [("facets[series][]", f"EMM_EPMR_PTE_{a}_DPG") for a in AREAS]
    reply = get(EIA + "?" + urllib.parse.urlencode(query), {}, "EIA")
    try:
        rows = [(r["period"], r["duoarea"], float(r["value"])) for r in reply["response"]["data"] if r["value"] is not None]
    except (KeyError, TypeError, ValueError):
        raise Problem("EIA changed the layout of its data.") from None
    if not rows:
        raise Problem("EIA returned no prices for the last three weeks.")
    week = max(r[0] for r in rows)
    new = {area: value for period, area, value in rows if period == week}
    missing = [a for a in AREAS if a not in new]
    if missing:
        raise Problem(f"EIA's week of {week} is missing {', '.join(missing)}.")
    odd = [a for a in AREAS if not 1 <= new[a] <= 15 or abs(new[a] / old["areas"][a] - 1) > 0.6]
    if odd:
        raise Problem(f"EIA prices look wrong for {', '.join(odd)}. Nothing was changed.")
    if week < old["week"]:
        raise Problem(f"EIA sent an older week ({week}) than the one in use.")
    save("prices.json", {"source": "EIA", "week": week, "areas": {a: new[a] for a in AREAS}})
    return f"Fuel: week of {week}, U.S. average ${new['NUS']:.3f}."


# ---------- meals ----------

def norm(s):
    return re.sub(r"[^a-z]", "", s.lower().replace("saint", "st"))


def parse_places(state, city, county, known):
    """Turns GSA's county wording for a NEW area into counties and cities. Raises if any part is unclear."""
    own = {norm(l[8:]): l for l in known if l.startswith("City of ")}
    plain = {norm(re.sub(r" (County|Parish)$", "", l)): l for l in known if not l.startswith("City of ")}
    places, cities = [], []
    text = re.sub(r"\s+(less the city of|excluding)\s+[^/]*", "", county, flags=re.I)
    for part in filter(None, (p.strip() for p in re.split(r"/|,", text))):
        part = re.sub(r"\s+(Counties|County|Parishes|Parish)$", "", part, flags=re.I)
        m = re.match(r"(?:city limits of|city of)\s+(.+)", part, re.I) or re.match(r"(.+)\s+city$", part, re.I)
        if m and norm(part) not in plain:
            name = m.group(1)
            (places.append(own[norm(name)]) if norm(name) in own else cities.append(name))
            continue
        close = [plain[norm(part)]] if norm(part) in plain else [l for n, l in plain.items() if n == norm(part) + "s"]
        if close:
            places.append(close[0])
        elif norm(part) in [norm(c) for c in city.split("/")]:
            cities.append(part)
        elif re.search(r"\b(AFB|NAWS|Base)\b", part):
            continue  # military sites inside counties that are already covered
        else:
            raise Problem(f"GSA has a new area this program cannot place: {city}, {state} ({county}).")
    return [f"{state}|{p}" for p in places], [f"{state}|{c}" for c in cities]


def read_year(year, key, before, counties):
    reply = get(f"{GSA}{year}", {"x-api-key": key}, "GSA")
    if not isinstance(reply, list):
        raise Problem("GSA changed the layout of its data.")
    earlier = {(a["state"], norm(a["label"])): a for a in before}
    standard, areas, seen = set(), [], set()
    try:
        for row in reply:
            city, state, rate = row["City"].strip(), (row["State"] or "").strip(), int(float(row["Meals"]))
            if city.lower() == "standard rate":
                standard.add(rate)
                continue
            if norm(city) == "districtofcolumbia":
                state = "DC"
            if (state, norm(city)) in seen:
                continue
            seen.add((state, norm(city)))
            old = earlier.get((state, norm(city)))
            places, cities = (old["places"], old["cities"]) if old else \
                parse_places(state, city, row["County"] or "", counties.get(state, []))
            areas.append({"label": old["label"] if old else city, "state": state, "rate": rate, "places": places, "cities": cities})
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Problem("GSA changed the layout of its data.") from None
    if not reply:
        return None
    if len(standard) != 1 or not 200 <= len(areas) <= 450 or any(not 40 <= r <= 250 for r in [*standard, *(a["rate"] for a in areas)]):
        raise Problem(f"GSA's {year} rates look wrong. Nothing was changed.")
    places = [p for a in areas for p in a["places"]]
    if len(places) != len(set(places)):
        raise Problem(f"GSA's {year} rates put one county in two areas. Nothing was changed.")
    return {"standard": standard.pop(), "areas": areas}


def update_meals(key):
    old = load("perdiem.json")
    counties = json.loads((ROOT / "scripts" / "counties.json").read_text("utf-8"))
    this_year = TODAY.year + (TODAY.month >= 10)  # GSA years start October 1
    before = old["years"][max(old["years"])]["areas"]
    current = read_year(this_year, key, before, counties)
    if current is None:
        raise Problem(f"GSA returned no rates for {this_year}.")
    years = {str(this_year): current}
    note = ""
    if TODAY.month in (8, 9):  # next year's rates come out by the end of August
        try:
            upcoming = read_year(this_year + 1, key, before, counties)
        except Problem as e:
            if TODAY.month == 9:
                raise
            upcoming, note = None, f" Next year is not ready: {e}"
        if upcoming:
            years[str(this_year + 1)] = upcoming
    save("perdiem.json", {"source": "GSA", "years": years})
    return "Meals: " + ", ".join(f"{y} ({len(v['areas'])} areas, standard ${v['standard']})" for y, v in years.items()) + "." + note


def main():
    failed = False
    for name, secret, job in (("Fuel", "EIA_API_KEY", update_fuel), ("Meals", "GSA_API_KEY", update_meals)):
        key = os.environ.get(secret, "").strip()
        if not key:
            print(f"::warning::{name} prices were not refreshed because the secret {secret} is not set.")
            continue
        try:
            print(job(key))
        except Problem as e:
            failed = True
            print(f"::error::{name} prices were not refreshed. {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
