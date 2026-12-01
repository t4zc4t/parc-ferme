"""Team radio, 2023 on: what the published radio says about damage, failures and team orders.

OpenF1 lists every radio clip F1 publishes from a race, about ten a driver. Each one is
turned into text on the runner with a small speech model (faster-whisper, tiny.en) and
checked for three things:

  damage    damage, debris, a puncture, a broken front wing or floor
  failure   lost power or drive, engine, gearbox, brakes, told to stop or retire the car
  orders    hold position, let him by, swap, don't fight, give the place back

Only what's found is kept, the kind and the lap, never the words, as
radio/<year>/<round>.json. Damage or a failure usually started before anyone said so on
the radio, so the lap-time model leaves out that driver's whole race; after a team order it
leaves out the laps from then on. Speech to text gets things wrong now and then,
so a match next to "no" or "any" ("any damage?", "no damage") doesn't count.

Needs faster-whisper and ffmpeg, which only the radio workflow installs; everything else
in the pipeline runs without them.
"""
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import openf1  # noqa: E402
import store  # noqa: E402
import trackside  # noqa: E402

FIRST = 2023
MODEL = "tiny.en"
KINDS = {
    "damage": re.compile(r"\b(damage[sd]?|debris|puncture|front wing (is )?(gone|broken|damaged)|floor (is )?(gone|broken|damaged))\b"),
    "failure": re.compile(r"\b(lost (all )?(power|drive)|no (power|drive)|engine (problem|issue|failure)|gearbox (problem|issue)"
                          r"|brake (problem|issue|failure)|retire the car|stop the car|box to retire)\b"),
    "orders": re.compile(r"\b(hold (your )?(position|station)|let (him|her|[a-z]+) (by|through|past)|swap (positions|places|the cars)"
                         r"|don'?t (attack|fight|race) (him|each other|[a-z]+)|give (the |that )?(position|place) back)\b"),
}
NOT = re.compile(r"\b(no|any|not|zero|without)\s+(\w+\s+)?$")
_model = None


def path(year, rnd):
    return store.ROOT / "radio" / str(year) / f"{rnd}.json"


def have(year, rnd):
    return path(year, rnd).exists()


def load(year, rnd):
    try:
        return store.read_json(path(year, rnd))
    except FileNotFoundError:
        return None


def found(text):
    """the kinds a clip's text mentions, skipping "no damage", "any damage?" and the like"""
    text = text.lower()
    out = set()
    for kind, rx in KINDS.items():
        for m in rx.finditer(text):
            if not NOT.search(text[max(0, m.start() - 20):m.start()]):
                out.add(kind)
    return out


def listen(url):
    global _model
    import numpy
    from faster_whisper import WhisperModel
    if _model is None:
        _model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    # race names like São Paulo end up in the link as they are
    url = urllib.parse.quote(url, safe=":/%")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parc-ferme-site"}), timeout=30) as res:
        mp3 = res.read()
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", "-", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         input=mp3, capture_output=True, check=True).stdout
    audio = numpy.frombuffer(raw, numpy.int16).astype(numpy.float32) / 32768
    segs, _ = _model.transcribe(audio, beam_size=1)
    return " ".join(s.text.strip() for s in segs)


def when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def race(year, rnd):
    key = trackside.session(year, rnd, "Race")
    if key is None:
        return False
    numbers = {int(x["no"]): x["d"] for x in rnd["results"] if str(x.get("no") or "").isdigit()}
    clips = openf1.get(f"team_radio?session_key={key}") or []
    if not clips:
        print(f"{year} round {rnd['round']}: no team radio published")
        return False
    starts = {}
    for lap in openf1.get(f"laps?session_key={key}") or []:
        if lap.get("date_start") and lap.get("driver_number") in numbers:
            starts.setdefault(numbers[lap["driver_number"]], []).append((when(lap["date_start"]), lap["lap_number"]))
    flags = {}
    for c in clips:
        d = numbers.get(c.get("driver_number"))
        if not d or not c.get("recording_url"):
            continue
        try:
            kinds = found(listen(c["recording_url"]))
        except Exception as err:
            # a race only counts as read when every clip was, so a failed download is tried again
            print(f"{year} round {rnd['round']}: a clip failed, {err}, will try the race again")
            return False
        if not kinds:
            continue
        t = when(c["date"])
        lap = max((n for s, n in starts.get(d, []) if s <= t), default=None)
        for kind in sorted(kinds):
            mine = flags.setdefault(d, {})
            # the first time each thing comes up is the one that matters
            if kind not in mine or (lap or 0) < (mine[kind] or 0):
                mine[kind] = lap
    flags = {d: [{"kind": k, "lap": n} for k, n in sorted(v.items())] for d, v in flags.items()}
    return store.write_json(path(year, rnd["round"]), {"clips": len(clips), "flags": flags})


def fill(year, season, limit=None):
    if year < FIRST:
        return 0
    todo = [r for r in season["rounds"] if r["results"] and not have(year, r["round"])]
    done = 0
    for r in todo[:limit]:
        done += bool(race(year, r))
    return done


def main(limit=20):
    """up to `limit` races without a radio file, newest season first, then the site files and
    one build; about three minutes a race, so a first run of every season takes a few days"""
    import sitegen
    import update
    done = 0
    for year in range(datetime.now().year, FIRST - 1, -1):
        season = store.load(year)
        if season is None or done >= limit:
            continue
        try:
            n = fill(year, season, limit=limit - done)
        except RuntimeError as err:
            print(f"radio {year} stopped: {err}")
            break
        print(f"radio {year}: {n} races")
        done += n
    if (sitegen.build() or done) and store.commit(f"Team radio for {done} race" + ("" if done == 1 else "s")):
        print("committed")
        update.trigger_build()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
