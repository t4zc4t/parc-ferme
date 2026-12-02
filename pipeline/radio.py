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
in the pipeline runs without them. F1's server turns away GitHub's runners, so there the
clips come through the Cloudflare Worker (RADIO_RELAY), proving who's asking with the
token GitHub signs for the run.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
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
RELAY_AUDIENCE = "parc-ferme-radio"
# only about the driver's own car: "we have damage", "there is massive damage", "damage on the
# floor", "I've lost power", "box to retire". Damage to someone else, debris on the track and
# "damage limitation" don't count
CAR = r"(car|floor|front wing|rear wing|wing|sidepod|diffuser|endplate|bodywork)"
KINDS = {
    "damage": re.compile(r"\b((we|you|i)('ve| have)?( got)? (some |a lot of |big |heavy |massive |significant )?damage"
                         r"|there('s| is) (some |a lot of |big |heavy |massive |significant )?damage"
                         r"|damage (on|to) (the |your |our )?" + CAR + r"\b"
                         r"|" + CAR + r" (is |looks )?(gone|broken|damaged|hanging off)"
                         r"|(we|you|i)('ve| have)?( got)? a puncture)"),
    "failure": re.compile(r"\b((we|you|i)('ve| have)? (lost|got no) (all )?(power|drive|the engine|the gearbox)"
                          r"|(engine|gearbox|hydraulics?|brake|power unit) (problem|issue|failure)"
                          r"|retire the car|stop the car|box to retire)\b"),
    "orders": re.compile(r"\b(hold (your )?(position|station)|swap (positions|places|the cars)"
                         r"|don'?t (attack|fight|race) (him|each other)|let (him|her) (by|through|past)"
                         r"|give (the |that )?(position|place) back)\b"),
}
NOT = re.compile(r"\b(no|any|not|zero|without|limit\w*)\s+(\w+\s+)?$")
ELSE = re.compile(r"\b(ahead|behind|in front|other cars?|cars|on (the )?track|limitation|turn \d+|their|his)\b")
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
    """the kinds a clip's text mentions, skipping "no damage", "any damage?", damage someone
    else has, and the like"""
    text = text.lower()
    out = set()
    for kind, rx in KINDS.items():
        for m in rx.finditer(text):
            before = text[max(0, m.start() - 20):m.start()]
            near = text[max(0, m.start() - 30):m.end() + 30]
            if NOT.search(before) or (kind == "damage" and ELSE.search(near)):
                continue
            out.add(kind)
    return out


def listen(url):
    """the clip's words; kept on this machine only (PF_RADIO_CACHE), never published"""
    cache = os.environ.get("PF_RADIO_CACHE")
    if cache:
        f = Path(cache) / (hashlib.sha1(url.encode()).hexdigest() + ".txt")
        if f.exists():
            return f.read_text()
        text = hear(url)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return text
    return hear(url)


_token = [None, 0.0]


def github_token():
    """the short-lived token GitHub signs for this run, which is all the relay accepts"""
    if _token[0] and time.time() - _token[1] < 240:
        return _token[0]
    ask = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + RELAY_AUDIENCE
    req = urllib.request.Request(ask, headers={"Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as res:
        _token[:] = [json.load(res)["value"], time.time()]
    return _token[0]


def download(url):
    """one clip. F1's server turns away GitHub's runners, so there it goes through the
    Cloudflare Worker (RADIO_RELAY), which fetches F1 team radio and nothing else"""
    # race names like São Paulo end up in the link as they are
    url = urllib.parse.quote(url, safe=":/%")
    relay = os.environ.get("RADIO_RELAY")
    if relay:
        path = urllib.parse.urlparse(url).path
        req = urllib.request.Request(relay.rstrip("/") + "/radio?path=" + urllib.parse.quote(path, safe=""),
                                     headers={"Authorization": "Bearer " + github_token(), "User-Agent": "parc-ferme-site"})
    else:
        req = urllib.request.Request(url, headers={"User-Agent": "parc-ferme-site"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read()


def hear(url):
    global _model
    import numpy
    from faster_whisper import WhisperModel
    if _model is None:
        _model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    mp3 = download(url)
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
    finish = max((x.get("laps") or 0 for x in rnd["results"]), default=0)
    for c in clips:
        d = numbers.get(c.get("driver_number"))
        if not d or not c.get("recording_url"):
            continue
        t = when(c["date"])
        lap = max((n for s, n in starts.get(d, []) if s <= t), default=None)
        if lap is None or lap >= finish:
            continue            # before the start or after the flag, the race is decided
        try:
            kinds = found(listen(c["recording_url"]))
        except Exception as err:
            # a race only counts as read when every clip was, so a failed download is tried again
            print(f"{year} round {rnd['round']}: a clip failed, {err}, will try the race again")
            return False
        if not kinds:
            continue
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
