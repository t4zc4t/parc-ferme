"""Checks on the parts that have bitten before: provisional results, standings maths,
the feed, replay track maths and the trivia files."""
import copy
import importlib
import json
import math
import re
import statistics
import unittest
from datetime import datetime, timezone

from helpers import scratch_store

scratch_store()
import store  # noqa: E402  (reads PF_STORE when imported)
importlib.reload(store)
import early  # noqa: E402
import feed  # noqa: E402
import history  # noqa: E402
import og  # noqa: E402
import ping  # noqa: E402
import openf1  # noqa: E402
import replay  # noqa: E402
import sitegen  # noqa: E402
import standings  # noqa: E402
import trivia  # noqa: E402

# the season in progress, or the last one once it's archived over the winter
YEAR = max(int(p.stem) for p in list((store.ROOT / "current").glob("*.json")) or list((store.ROOT / "archive").glob("*.json")))


def fake_openf1(results, sessions, drivers=(), grid=()):
    def get(ep, tries=4):
        if ep.startswith("starting_grid"):
            return list(grid)
        if ep.startswith("sessions"):
            return sessions
        if ep.startswith("session_result"):
            return results
        if ep.startswith("drivers"):
            return list(drivers)
        if ep.startswith("laps"):
            return []
        raise AssertionError(ep)
    return get


class Provisional(unittest.TestCase):
    def setUp(self):
        self.season = store.load(YEAR)
        # the latest race with its official result, a provisional one has no points to check against
        self.done = [r for r in self.season["rounds"] if r["results"] and "R" not in (r.get("provisional") or [])]
        self.rnd = self.done[-1]

    def test_race_rows_and_standings(self):
        s = copy.deepcopy(self.season)
        r = [x for x in s["rounds"] if x["round"] == self.rnd["round"]][0]
        official = r["results"]
        numbers = {int(x["no"]): x for x in official if str(x.get("no") or "").isdigit()}
        res = [{"position": x["pos"] if (x["text"] or "").isdigit() else None, "driver_number": n,
                "number_of_laps": x["laps"], "points": x["pts"], "dnf": not (x["text"] or "").isdigit(),
                "dns": False, "dsq": False, "duration": 5000.0 if x["pos"] == 1 else None,
                "gap_to_leader": 0 if x["pos"] == 1 else 10.5} for n, x in numbers.items()]
        start = r["sessions"]["R"]
        # a stand-in who only drove this race is only known from openf1's driver list
        drivers = [{"driver_number": n, "first_name": s["drivers"][x["d"]]["first"], "last_name": s["drivers"][x["d"]]["last"],
                    "name_acronym": s["drivers"][x["d"]].get("code"), "full_name": x["d"], "team_name": s["teams"][x["c"]]["name"]}
                   for n, x in numbers.items()]
        openf1.get = fake_openf1(res, [{"date_start": start, "session_key": 1}], drivers)
        # start from the last official table, so a later race that's still provisional isn't counted twice
        s["standings"] = copy.deepcopy(s.get("official_standings") or s["standings"])
        for o in s["rounds"]:
            if o is not r:
                o.pop("provisional", None)
        before_pts = {x["d"]: x["pts"] for x in s["standings"]["drivers"]}
        r["results"] = []
        s.pop("official_standings", None)
        # pretend the standings are from before this race
        for x in s["standings"]["drivers"]:
            x["pts"] -= next((o["pts"] for o in official if o["d"] == x["d"]), 0)
        now = sitegen.when(start).replace(tzinfo=timezone.utc) if sitegen.when(start).tzinfo is None else sitegen.when(start)
        from datetime import timedelta
        added = early.fill(s, now + timedelta(hours=3))
        self.assertTrue(any("race" in a for a in added))
        self.assertEqual(r["results"][0]["d"], official[0]["d"])
        self.assertIn("R", r["provisional"])
        after = {x["d"]: x["pts"] for x in s["standings"]["drivers"]}
        for d, pts in before_pts.items():
            self.assertAlmostEqual(after.get(d, 0), pts, msg=d)

    def test_official_grid_and_points_from_order(self):
        # openf1 still has zero points and the stewards moved the polesitter back
        s = copy.deepcopy(self.season)
        r = [x for x in s["rounds"] if x["round"] == self.rnd["round"]][0]
        official = sorted(r["results"], key=lambda x: x["pos"])
        numbers = [(int(x["no"]), x) for x in official if str(x.get("no") or "").isdigit()]
        res = [{"position": i, "driver_number": n, "number_of_laps": 50, "points": 0, "dnf": False, "dns": False,
                "dsq": False, "duration": 5000.0 if i == 1 else None, "gap_to_leader": 0 if i == 1 else float(i)}
               for i, (n, x) in enumerate(numbers, 1)]
        grid = [{"position": i, "driver_number": n} for i, (n, _) in enumerate(reversed(numbers[1:]), 1)]
        start = r["sessions"]["R"]
        openf1.get = fake_openf1(res, [{"date_start": start, "session_key": 1}], grid=grid)
        r["results"] = []
        from datetime import timedelta
        early.fill(s, sitegen.when(start) + timedelta(hours=3))
        rows = {x["d"]: x for x in r["results"]}
        first, last = numbers[0][1]["d"], numbers[-1][1]["d"]
        self.assertEqual(rows[first]["pts"], 25)
        self.assertEqual(rows[numbers[1][1]["d"]]["pts"], 18)
        self.assertEqual(rows[last]["grid"], 1)
        # left out of the grid means a pit lane start
        self.assertEqual(rows[first]["grid"], 0)
        self.assertIn("R", r["grids"])
        # nothing new the second time round
        self.assertEqual(early.fill(s, sitegen.when(start) + timedelta(hours=3)), [])


class Standings(unittest.TestCase):
    def test_running_totals_end_on_official_points(self):
        seasons = list(store.all_seasons())
        names = sitegen.Names(seasons)
        for s in seasons:
            if s["year"] < 1991 or not any(r["results"] for r in s["rounds"]):
                continue
            out = standings.season(s, names)
            for d in out["drivers"]:
                self.assertAlmostEqual(d["pts"][-1], d["final"], msg=f"{s['year']} {d['id']}")


class Feed(unittest.TestCase):
    def test_new_result_and_official_changes(self):
        s = store.load(YEAR)
        rnd = [r for r in s["rounds"] if r["results"] and "R" not in (r.get("provisional") or [])][-1]
        before = copy.deepcopy(s)
        b = [r for r in before["rounds"] if r["round"] == rnd["round"]][0]
        b["results"] = []
        items = feed.diff(before, s)
        self.assertTrue(any(i["session"] == "Race" and i["type"] == "result" for i in items))
        b["results"] = copy.deepcopy(rnd["results"])
        b["results"][0], b["results"][1] = dict(b["results"][1], pos=1), dict(b["results"][0], pos=2)
        b["provisional"] = ["R"]
        items = feed.diff(before, s)
        official = [i for i in items if i["type"] == "official"]
        self.assertEqual(len(official), 1)
        self.assertEqual(len(official[0]["changes"]), 2)


class Track(unittest.TestCase):
    def test_distance_runs_on_round_a_square(self):
        line = replay.Track([[0, 0], [100, 0], [100, 100], [0, 100]])
        self.assertAlmostEqual(line.length, 400, delta=1)
        xs = [10, 60, 100, 100, 50, 0, 0, 20]
        ys = [0, 0, 40, 90, 100, 60, 10, 0]
        d = line.distances(xs, ys)
        self.assertTrue(all(b > a for a, b in zip(d, d[1:])), d)
        self.assertGreater(d[-1], 400)


class Trivia(unittest.TestCase):
    def test_questions_are_well_formed(self):
        seasons = list(store.all_seasons())
        out = trivia.build(seasons, sitegen.Names(seasons))
        qs = out["quiz"]["questions"]
        self.assertGreater(len(qs), 100)
        ids = set()
        for q in qs:
            self.assertNotIn(q["id"], ids)
            ids.add(q["id"])
            self.assertEqual(len(set(q["options"])), len(q["options"]), q["id"])
            self.assertGreaterEqual(len(q["options"]), 2, q["id"])
            self.assertTrue(0 <= q["answer"] < len(q["options"]), q["id"])
            self.assertTrue(q["explain"].strip(), q["id"])
        self.assertGreater(out["facts"]["count"], 20)


class SprintReplay(unittest.TestCase):
    def test_own_file(self):
        self.assertTrue(str(replay.path(2026, 4, True)).endswith("2026/4-sprint.json"))
        self.assertTrue(str(replay.path(2026, 4)).endswith("2026/4.json"))

    def test_uses_sprint_rows(self):
        season = store.load(YEAR)
        rnd = next((r for r in season["rounds"] if r.get("sprint")), None)
        if rnd is None:
            self.skipTest("no sprint this season")
        asked = []

        def get(ep, tries=4):
            asked.append(ep)
            return []
        old = replay.openf1.get
        replay.openf1.get = get
        try:
            self.assertFalse(replay.race(YEAR, rnd, 1, sprint=True))
        finally:
            replay.openf1.get = old
        self.assertTrue(any(e.startswith("laps?session_key=1") for e in asked))


class ShareImages(unittest.TestCase):
    def test_cards_draw(self):
        if og.Image is None:
            self.skipTest("Pillow is not installed")
        import json
        site = store.ROOT / "site"
        drivers = sorted((site / "drivers").glob("*.json"))
        races = sorted((site / "races" / str(YEAR)).glob("*.json"))
        if not drivers or not races:
            self.skipTest("no site files in the test store")
        img = og.driver_card(json.loads(drivers[0].read_text()))
        self.assertEqual(img.size, (1200, 630))
        race = next(json.loads(r.read_text()) for r in races if json.loads(r.read_text()).get("results"))
        self.assertEqual(og.race_card(race, og.track_points("M10 10 L90 10 L90 90 Z")).size, (1200, 630))


class IndexNow(unittest.TestCase):
    def test_sends_full_urls(self):
        import json
        sent = []

        class Reply:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        old = ping.urllib.request.urlopen
        ping.urllib.request.urlopen = lambda req, timeout=0: sent.append(json.loads(req.data)) or Reply()
        try:
            self.assertTrue(ping.send({"/races/2026/20", "/", None}))
        finally:
            ping.urllib.request.urlopen = old
        body = sent[0]
        self.assertEqual(body["host"], "parc-ferme.pages.dev")
        self.assertIn("https://parc-ferme.pages.dev/races/2026/20", body["urlList"])
        self.assertTrue(body["keyLocation"].endswith(body["key"] + ".txt"))


class History(unittest.TestCase):
    def test_pages_add_up(self):
        import json
        import tempfile
        from pathlib import Path
        seasons = list(store.all_seasons())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            history.build(seasons, sitegen.Names(seasons), out, set())
            read = lambda *p: json.loads(out.joinpath(*p).read_text())
            monza = read("circuits", "monza.json")
            self.assertEqual(monza["held"], len(monza["races"]))
            ferrari = read("teams", "ferrari.json")
            self.assertGreater(ferrari["wins"], 200)
            self.assertEqual(ferrari["wins"], sum(s["wins"] for s in ferrari["seasons"]))
            senna = read("careers", "senna.json")
            self.assertEqual(senna["wins"], len(senna["winList"]))
            self.assertEqual(senna["titles"], [1988, 1990, 1991])
            years = read("wrapped", "index.json")["years"]
            self.assertIn(2021, years)
            self.assertEqual(read("wrapped", "2021.json")["champion"]["id"], "max_verstappen")


if __name__ == "__main__":
    unittest.main()


class Maps(unittest.TestCase):
    def test_outlines_match_known_circuits(self):
        import maps
        drawn = maps.load()
        known = {r["circuit"]["id"] for s in store.all_seasons() for r in s["rounds"]}
        self.assertTrue(drawn)
        for cid, path in drawn.items():
            self.assertIn(cid, known)
            self.assertTrue(path.startswith("M") and path.endswith("Z"), cid)
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", path)]
            self.assertTrue(all(0 <= n <= 100 for n in nums), cid)


class Calendar(unittest.TestCase):
    def test_lines_fold_and_text_escapes(self):
        import pages
        line = "DESCRIPTION:" + "Grand Prix, Circuit de Barcelona-Catalunya; é " * 6
        folded = pages.ics_fold(line).split("\r\n")
        self.assertTrue(all(len(x.encode()) <= 75 for x in folded))
        self.assertTrue(all(x.startswith(" ") for x in folded[1:]))
        self.assertEqual("".join([folded[0]] + [x[1:] for x in folded[1:]]), line)
        self.assertEqual(pages.ics_text(r"a, b; c\d"), r"a\, b\; c\\d")


class LapModel(unittest.TestCase):
    """the pieces of the car and driver model"""
    def test_quali_read_in_the_same_session(self):
        import laptime
        rnd = {"quali": [{"d": "a", "q1": "1:20.000", "q2": "1:19.500", "q3": "1:19.000"},
                         {"d": "b", "q1": "1:20.100", "q2": "1:19.600", "q3": ""},
                         {"d": "c", "q1": "1:20.000", "q2": "1:19.500", "q3": "1:19.100"}]}
        g = laptime.quali_gaps(rnd)
        self.assertAlmostEqual(g["b"], 100 * math.log(79.6 / 79.5))
        self.assertEqual(g["a"], 0)

    def test_far_off_counts_for_less(self):
        import laptime
        self.assertAlmostEqual(laptime.t_weight(0, 1, 4), 1.25)
        self.assertLess(laptime.t_weight(5, 1, 4), 0.2)

    def test_radio_finds_damage_not_questions(self):
        import radio
        self.assertEqual(radio.found("we did not manage to remove all the debris, there is massive damage"), {"damage"})
        self.assertEqual(radio.found("any damage on the car?"), set())
        self.assertEqual(radio.found("no damage, keep pushing"), set())
        self.assertEqual(radio.found("hold position, don't attack him"), {"orders"})
        self.assertEqual(radio.found("we see signs of damage on the front for the cars ahead"), set())
        self.assertEqual(radio.found("the damage limitation has stopped"), set())
        self.assertEqual(radio.found("debris on track turn 4"), set())

    def test_small_systems_solve(self):
        import laptime
        x = laptime.solve([[2, 1], [1, 3]], [3, 5])
        self.assertAlmostEqual(x[0], 0.8)
        self.assertAlmostEqual(x[1], 1.4)

    def test_recovers_made_up_drivers(self):
        """two cars, four drivers swapping seats, known values: the model has to find them"""
        import random
        import laptime
        rng = random.Random(3)
        truth = {"a": -0.3, "b": 0.1, "c": 0.0, "d": 0.2}
        weeks = []
        for rd in range(1, 13):
            seats = {"x": ("a", "b"), "y": ("c", "d")} if rd % 3 else {"x": ("a", "c"), "y": ("b", "d")}
            car = {"x": rng.gauss(0, 0.5), "y": rng.gauss(0, 0.5)}
            laps = []
            for c, ds in seats.items():
                for d in ds:
                    for n in range(2, 50):
                        y = car[c] + truth[d] - 0.05 * n + 0.04 * (n % 20) + rng.gauss(0, 0.2)
                        if d == "b" and rd == 5 and n > 10:
                            continue       # damage the radio reported: those laps never reach the model
                        laps.append((d, c, n, y, "MEDIUM", n % 20, 0))
            weeks.append(((2024, rd), laps))
        m = laptime.Model(weeks).fit()
        mean = sum(truth.values()) / 4
        for d, v in truth.items():
            self.assertAlmostEqual(m.drv[(2024, d)], v - mean, delta=0.05)

    def test_tyre_fade_against_the_teammate(self):
        """one driver's tyres fade faster than his teammates': it shows on him, not the car"""
        import random
        import laptime
        rng = random.Random(5)
        fade = {"a": 0.03, "b": 0.0, "c": 0.0, "d": 0.0}
        weeks = []
        for rd in range(1, 13):
            seats = {"x": ("a", "b"), "y": ("c", "d")} if rd % 3 else {"x": ("a", "c"), "y": ("b", "d")}
            laps = []
            for c, ds in seats.items():
                for d in ds:
                    for n in range(2, 50):
                        age = n % 20
                        y = (0.3 if c == "y" else 0) - 0.05 * n + (0.04 + fade[d]) * age + rng.gauss(0, 0.2)
                        laps.append((d, c, n, y, "MEDIUM", age, 0))
            weeks.append(((2024, rd), laps))
        level, var, n = laptime.Model(weeks).fit().wear_skill()
        self.assertGreater(level["a"], max(level[d] for d in "bcd") + 0.01)
        self.assertEqual(n["a"], 12)


class GridTest(unittest.TestCase):
    def test_next_grid_has_every_seat(self):
        import grid
        import tempfile
        from pathlib import Path
        seasons = list(store.all_seasons())
        out = Path(tempfile.mkdtemp())
        grid.build(seasons, sitegen.Names(seasons), out)
        g = json.loads((out / "grid.json").read_text())
        self.assertEqual(len(g["teams"]), 11)
        self.assertEqual(sum(len(t["drivers"]) for t in g["teams"]), 22)
        self.assertTrue(all(d["change"] in ("same", "full-time", "moves", "debut") for t in g["teams"] for d in t["drivers"]))


class StewardsTest(unittest.TestCase):
    """both layouts of the FIA document list read the same way"""
    def test_new_and_old_pages(self):
        import stewards
        new = ('<li class="document-row key-1"><a href="/system/files/decision-document/x.pdf" download>'
               '<div class="title"> Doc 48 - Infringement - Car 18 - Unsafe act </div>'
               '<div class="published">Published on <span class="date-display-single">29.11.26 19:47</span></div></li>'
               '<li class="document-row key-2"><a href="/system/files/decision-document/y.pdf" download>'
               '<div class="title"> Doc 50 - Final Race Classification </div>'
               '<div class="published">Published on <span class="date-display-single">29.11.26 20:40</span></div></li>')
        old = ('<li class="document-row key-3"><a href="/sites/default/files/decision-document/2023 B - Summons - Car 4 - Alleged unsafe release of car 21.pdf" download>'
               '<div class="title"><div class="field"><div class="field-item even">Summons - Car 4 - Alleged unsafe release of car 21</div></div></div>'
               '<div class="published"><span class="date-display-single">03.03.23 17:30</span></div></li>')
        a = stewards.parse(new)
        self.assertEqual([(d["n"], d["kind"], d["what"], d["cars"]) for d in a], [(48, "Infringement", "Unsafe act", [18])])
        b = stewards.parse(old)
        self.assertEqual((b[0]["n"], b[0]["kind"], b[0]["cars"], b[0]["at"]), (None, "Summons", [4, 21], "2023-03-03 17:30"))
        self.assertIn("%20", b[0]["url"])


class AnalysisTest(unittest.TestCase):
    def test_every_question_has_a_topic_and_a_headline(self):
        import questions
        seasons = list(store.all_seasons())
        qs = questions.build(seasons, sitegen.Names(seasons), None)["questions"]
        self.assertTrue(qs)
        for q in qs:
            self.assertIn(q["topic"], ("This season", "Drivers", "Race craft", "Records"), q["id"])
            self.assertTrue(q["stat"] and q["stat"]["value"] and q["stat"]["label"], q["id"])


class CarScoreTest(unittest.TestCase):
    """the car order can't lean on which session a lap came from, who drove or who was missing"""
    def test_missing_car_moves_no_one(self):
        import random
        import carscore
        truth = {"a": 0.0, "b": 0.3, "c": 0.6, "d": 0.9}
        rnd = random.Random(3)
        rows = []
        for wk in range(20):
            swing = rnd.gauss(0, 1)
            for c, v in truth.items():
                if c == "a" and wk % 3 == 0:
                    continue    # the quickest car has no lap some weekends
                rows += [(wk, c, v + swing + rnd.gauss(0, 0.05)) for _ in range(2)]
        got = carscore.two_way(rows)
        for c in truth:
            self.assertAlmostEqual(got[c] - got["a"], truth[c], delta=0.05)

    def test_session_and_track_shift(self):
        import carscore
        quali = [{"d": f"x{i}", "q1": "1:30.000", "q2": "1:29.500", "q3": "1:29.000" if i < 10 else ""}
                 for i in range(15)] + [{"d": f"y{i}", "q1": "1:31.000"} for i in range(5)]
        e12, e23 = carscore.shifts(quali)
        self.assertAlmostEqual(e12, 100 * math.log(89.5 / 90), places=6)
        self.assertAlmostEqual(e23, 100 * math.log(89 / 89.5), places=6)
        self.assertEqual(carscore.session_of(89.5, quali[12]), "q2")
        self.assertIsNone(carscore.session_of(88.9, quali[0]))    # a deleted lap

    def test_second_car_doesnt_sink_the_team(self):
        import random
        import carscore
        # two equal cars, but team b runs its second car 0.5% down every weekend
        rnd = random.Random(5)
        race = {}
        for wk in range(12):
            swing = rnd.gauss(0, 1)
            race[wk] = {"a1": ("a", swing + rnd.gauss(0, 0.02)), "a2": ("a", swing + 0.05 + rnd.gauss(0, 0.02)),
                        "b1": ("b", swing + rnd.gauss(0, 0.02)), "b2": ("b", swing + 0.5 + rnd.gauss(0, 0.02))}
        got = carscore.order({}, race, lambda v: v)
        self.assertAlmostEqual(got["b"]["eng"] - got["a"]["eng"], 0, delta=0.05)

    def test_halves(self):
        import carscore
        wk, rc = carscore.half({r: None for r in range(1, 11)}, {r: None for r in range(1, 24)}, 1)
        self.assertEqual(sorted(rc), list(range(1, 13)))
        wk, rc = carscore.half({r: None for r in range(1, 11)}, {r: None for r in range(1, 24)}, 2)
        self.assertEqual(sorted(rc), list(range(13, 24)))
        self.assertEqual(wk, {})

    def test_debut_prior(self):
        import laptime
        # a debut held to where debuts sit: with no readings at all it lands on that mean
        got, _ = laptime.drivers_exact([[((2026, "a"), 0.0, 100.0), ((2026, "b"), 0.0, 100.0)]], 0.01, 0.04,
                                       {(2026, "c"): 0.2})
        self.assertAlmostEqual(got[(2026, "a")], 0.0)

    def test_collision_takes_laps_out(self):
        import laptime
        msgs = [{"lap": 12, "d": None, "text": "TURN 1 INCIDENT INVOLVING CARS 4 (NOR) AND 81 (PIA) NOTED - CAUSING A COLLISION"},
                {"lap": 20, "d": None, "text": "10 SECOND TIME PENALTY FOR CAR 16 (LEC) - TRACK LIMITS"}]
        got = laptime.damaged(msgs, {"4": "norris", "81": "piastri", "16": "leclerc"})
        self.assertEqual(got, {"norris": 12, "piastri": 12})   # a penalty takes nothing out

    def test_lapped(self):
        import laptime
        # b crosses for the 3rd time while a is on its 2nd lap: a was being lapped
        at = {1: {"a": (5, 100000), "b": (1, 90000)}, 2: {"a": (5, 200000), "b": (1, 180000)},
              3: {"b": (1, 199000)}}
        self.assertTrue(laptime.lapped("a", 2, at))
        self.assertFalse(laptime.lapped("b", 2, at))


class CheckTest(unittest.TestCase):
    """the checks a fair ranking has to pass: names change nothing, equal cars come out level,
    known abilities come back out, reliability stays out of the pace order"""
    def season(self, skill, car, rounds=20, seed=1, missing=(), race_skill=None):
        """made-up results: a driver beats the cars by his skill plus noise, and the race runs
        partly from the grid; returns (round, rivals in quicker cars, rivals ahead, rivals who
        started ahead) for races and (round, rivals in quicker cars, rivals ahead) for the grid"""
        import random
        rnd = random.Random(seed)
        race_skill = race_skill or skill
        fin, grd = {}, {}
        for k in range(rounds):
            here = [d for d in skill if (d, k) not in missing]
            q = {d: car[d] - skill[d] + rnd.gauss(0, 0.6) for d in here}
            r = {d: 0.5 * q[d] + 0.5 * (car[d] - race_skill[d]) + rnd.gauss(0, 0.4) for d in here}
            for d in here:
                rivals = [o for o in here if o[0] != d[0]]
                quick = sum(car[o] < car[d] for o in rivals)
                grd.setdefault(d, []).append((k, quick, sum(q[o] < q[d] for o in rivals)))
                fin.setdefault(d, []).append((k, quick, sum(r[o] < r[d] for o in rivals), sum(q[o] < q[d] for o in rivals)))
        return fin, grd

    def setUp(self):
        # ten teams of two, drivers named team letter + seat; car 0 is quickest
        self.car = {f"{t}{i}": 0.3 * n for n, t in enumerate("abcdefghij") for i in (1, 2)}
        self.skill = {d: (n * 37 % 20) / 20 - 0.5 for n, d in enumerate(sorted(self.car))}

    def test_names_change_nothing(self):
        import ratings
        fin, grd = self.season(self.skill, self.car)
        got = ratings.grades(fin, grd, set(fin), draws=40)
        swap = {d: d[0] + ("2" if d[1] == "1" else "1") for d in fin}
        again = ratings.grades({swap[d]: v for d, v in fin.items()}, {swap[d]: v for d, v in grd.items()}, {swap[d] for d in fin}, draws=40)
        for d in fin:
            self.assertEqual(got[d]["grade"], again[swap[d]]["grade"], d)
            self.assertEqual(got[d]["results"], again[swap[d]]["results"], d)

    def test_known_skill_comes_back(self):
        import ratings
        skill = {d: (n % 7) * 0.15 for n, d in enumerate(sorted(self.car))}
        fin, grd = self.season(skill, self.car, rounds=23, seed=4)
        got = ratings.grades(fin, grd, set(fin), draws=40)
        order = sorted(fin, key=lambda d: -got[d]["z"])
        truth = sorted(fin, key=lambda d: -skill[d])
        rank = {d: i for i, d in enumerate(order)}
        tr = {d: i for i, d in enumerate(truth)}
        n = len(fin)
        rho = 1 - 6 * sum((rank[d] - tr[d]) ** 2 for d in fin) / (n * (n * n - 1))
        self.assertGreater(rho, 0.8)

    def test_few_races_wider(self):
        import ratings
        gone = {("f1", k) for k in range(16)}     # a mid-field driver who ran four races
        fin, grd = self.season(self.skill, self.car, missing=gone, seed=9)
        got = ratings.grades(fin, grd, set(fin), draws=120)
        span = lambda d: got[d]["placeHigh"] - got[d]["placeLow"]
        self.assertGreater(span("f1"), statistics.median(span(d) for d in fin))

    def test_equal_cars_level(self):
        import random
        import carscore
        rnd = random.Random(2)
        race = {}
        for wk in range(20):
            swing = rnd.gauss(0, 1)
            race[wk] = {"a1": ("a", swing + rnd.gauss(0, 0.05)), "b1": ("b", swing + rnd.gauss(0, 0.05)),
                        "c1": ("c", swing + 0.4 + rnd.gauss(0, 0.05))}
        got = carscore.season({}, race, lambda v: v)
        self.assertLess(abs(got["a"]["eng"] - got["b"]["eng"]), 0.05)
        self.assertEqual((got["c"]["placeLow"], got["c"]["placeHigh"]), (3, 3))
        self.assertEqual(min(got["a"]["placeLow"], got["b"]["placeLow"]), 1)

    def test_scatter_gives_no_edge(self):
        import random
        import carscore
        # two equal cars, one team's two readings scatter far more: picking the quicker reading
        # every weekend would hand that team a few tenths
        edge = []
        for seed in range(8):
            rnd = random.Random(seed)
            race = {}
            for wk in range(23):
                swing = rnd.gauss(0, 1)
                race[wk] = {"a1": ("a", swing + rnd.gauss(0, 0.05)), "a2": ("a", swing + rnd.gauss(0, 0.05)),
                            "b1": ("b", swing + rnd.gauss(0, 0.4)), "b2": ("b", swing + rnd.gauss(0, 0.4)),
                            "c1": ("c", swing + 1.0 + rnd.gauss(0, 0.05)), "c2": ("c", swing + 1.0 + rnd.gauss(0, 0.05))}
            got = carscore.order({}, race, lambda v: v)
            edge.append(got["a"]["eng"] - got["b"]["eng"])
        self.assertLess(abs(statistics.mean(edge)), 0.06)     # the quicker reading alone gives about 0.17

    def test_second_car_still_counts(self):
        import random
        import carscore
        # a team whose second car is always 0.5 down is judged on its quicker car
        rnd = random.Random(6)
        race = {wk: {"a1": ("a", rnd.gauss(0, 0.05)), "a2": ("a", 0.5 + rnd.gauss(0, 0.05)),
                     "b1": ("b", 0.2 + rnd.gauss(0, 0.05)), "b2": ("b", 0.2 + rnd.gauss(0, 0.05))} for wk in range(20)}
        got = carscore.order({}, race, lambda v: v)
        self.assertLess(got["a"]["eng"], got["b"]["eng"])

    def test_grid_not_counted_twice(self):
        import ratings
        # e1 is only quick over one lap: the places he holds on Sunday came from Saturday
        skill = {d: 0.0 for d in self.car}
        skill["e1"] = 1.0
        race_skill = dict(skill, e1=0.0)
        fin, grd = self.season(skill, self.car, rounds=23, seed=3, race_skill=race_skill)
        got = ratings.grades(fin, grd, set(fin), draws=10)
        self.assertGreater(got["e1"]["grid"], 1.5)
        self.assertLess(abs(got["e1"]["results"]), 0.6)

    def test_reliability_stays_out_of_pace(self):
        import carscore
        race = {wk: {"a1": ("a", 0.0), "b1": ("b", 0.2), "c1": ("c", 0.6)} for wk in range(10)}
        chance = {"a": carscore.finish_chance(14, 20), "b": carscore.finish_chance(0, 20), "c": carscore.finish_chance(0, 20)}
        pace = carscore.order({}, race, lambda v: v)
        self.assertLess(pace["a"]["eng"], pace["b"]["eng"])
        got = carscore.delivery(race, chance)
        self.assertGreater(got["b"], got["a"])     # a quick car that keeps breaking loses the race
        self.assertGreater(got["a"], got["c"])
        self.assertLess(carscore.finish_chance(0, 20), 1)

    def test_own_crash_counts(self):
        import ratings
        msgs = [{"lap": 1, "text": "TURN 8 INCIDENT INVOLVING CARS 10 (GAS) AND 31 (OCO) NOTED - CAUSING A COLLISION"},
                {"lap": 8, "text": "FIA STEWARDS: 10 SECOND TIME PENALTY FOR CAR 31 (OCO) - CAUSING A COLLISION"}]
        self.assertTrue(ratings.caused(msgs, {"no": "31"}, 0))
        self.assertFalse(ratings.caused(msgs, {"no": "10"}, 0))      # hit, not at fault
        self.assertFalse(ratings.caused(msgs, {"no": "31"}, 30))     # stopped later for another reason


class FastestStopTest(unittest.TestCase):
    """the official fastest stop is read off the award page and goes to the right round"""
    PAGE = ('<table><thead><tr><th>Grand Prix</th><th>Winner</th><th>Time</th></tr></thead><tbody>'
            '<tr class="r"><td class="c"><a href="/x"><svg><title>Flag of Qatar</title></svg>Qatar</a></td>'
            '<td><span><span><img></span>Racing Bulls</span></td><td>1.91s</td></tr>'
            '<tr><td><a href="/y"><svg></svg>Abu Dhabi</a></td><td><span>Williams</span></td><td>1.95s</td></tr></tbody></table>')

    def test_parse_and_match(self):
        import dhl
        rows = dhl.parse(self.PAGE)
        self.assertEqual(rows, [("Qatar", "Racing Bulls", 1.91), ("Abu Dhabi", "Williams", 1.95)])
        season = {"rounds": [{"round": 22, "results": [{"d": "lawson", "c": "rb"}]},
                             {"round": 23, "results": [{"d": "albon", "c": "williams"}]}]}
        got = dhl.match(rows, season)
        self.assertEqual(got["22"], {"gp": "Qatar", "team": "rb", "time": 1.91})
        self.assertEqual(dhl.driver("rb", {"lawson": "rb", "albon": "williams"},
                                    [["albon", 10, 0, 2.0], ["lawson", 16, 0, 2.2]]), "lawson")


class BuilderTest(unittest.TestCase):
    """chassis-engine entries count for the team that built the car"""
    def test_make(self):
        import history
        self.assertEqual(history.make("mclaren-ford"), "mclaren")
        self.assertEqual(history.make("lotus-climax"), "team_lotus")
        self.assertEqual(history.make("tec-mec"), "tec-mec")
        self.assertEqual(history.make("red_bull"), "red_bull")


class NextCalendarTest(unittest.TestCase):
    """next season's dates show until the store has that season, then go"""
    def test_shown_then_dropped(self):
        import tempfile
        import nextcal
        from pathlib import Path
        out = Path(tempfile.mkdtemp())
        done = {"year": 2026, "rounds": [{"results": [{"d": "x"}]}]}
        self.assertTrue(nextcal.build([done], out))
        cal = json.loads((out / "nextcal.json").read_text())
        self.assertEqual((cal["season"], len(cal["rounds"]), cal["rounds"][0]["circuit"]), (2027, 24, "bahrain"))
        self.assertEqual(cal["rounds"][-1]["round"], 24)
        nextcal.build([done, {"year": 2027, "rounds": [{"results": []}]}], out)
        self.assertFalse((out / "nextcal.json").exists())


class Ratings(unittest.TestCase):
    """the car and driver split has to agree with seasons people know"""
    @classmethod
    def setUpClass(cls):
        import tempfile
        import ratings
        import sitegen
        from pathlib import Path
        seasons = list(store.all_seasons())
        cls.out = Path(tempfile.mkdtemp())
        ratings.build(seasons, sitegen.Names(seasons), cls.out)

    def page(self, name):
        return json.loads((self.out / "ratings" / name).read_text())

    def test_only_seasons_with_lap_data(self):
        years = self.page("index.json")["years"]
        self.assertTrue(years)
        self.assertTrue(all(y >= 2023 for y in years))

    def test_dominant_cars_come_out_on_top(self):
        for year, team in ((2023, "red_bull"), (2025, "mclaren")):
            self.assertEqual(self.page(f"{year}.json")["cars"][0]["id"], team, year)

    def test_verstappen_quickest_against_his_car(self):
        for year in (2023, 2024, 2025):
            self.assertEqual(self.page(f"{year}.json")["drivers"][0]["id"], "max_verstappen", year)

    def test_ranges_hold_the_number(self):
        for d in self.page("2025.json")["drivers"]:
            self.assertLessEqual(d["low"] - 1e-9, d["high"])
            self.assertTrue(1 <= d["grade"] <= 99)


class FinishGapTest(unittest.TestCase):
    def test_lapped_cars_show_laps_down(self):
        import compare
        self.assertEqual(compare.finish_gap({"laps": 56, "status": "Lapped", "time": "+22.479"}, 57), "+1 lap")
        self.assertEqual(compare.finish_gap({"laps": 55, "status": "+2 Laps"}, 57), "+2 laps")
        self.assertEqual(compare.finish_gap({"laps": 57, "status": "Finished", "time": "+3.104"}, 57), "+3.104")
        self.assertEqual(compare.finish_gap({"laps": 30, "status": "Engine"}, 57), "Engine")
