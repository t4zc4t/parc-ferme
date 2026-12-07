"""Next season's calendar before Jolpica has it, from F1's own published calendar.

Only the weekend dates are out when the calendar is announced, session times come later, so
this holds rounds by date. As soon as Jolpica carries the season, its rounds take over and
this file is dropped.

  nextcal.json   {season, testing: [{place, start, end}], rounds: [{round, name, circuit, start, end}]}
"""
import store

# formula1.com/en/racing/2027, read 7 December 2026
NEXT = {
    2027: {
        "testing": [("Bahrain", "2027-02-24", "2027-02-27")],
        "rounds": [
            ("Bahrain Grand Prix", "bahrain", "2027-03-12", "2027-03-14"),
            ("Saudi Arabian Grand Prix", "jeddah", "2027-03-19", "2027-03-21"),
            ("Australian Grand Prix", "albert_park", "2027-04-02", "2027-04-04"),
            ("Japanese Grand Prix", "suzuka", "2027-04-09", "2027-04-11"),
            ("Chinese Grand Prix", "shanghai", "2027-04-16", "2027-04-18"),
            ("Miami Grand Prix", "miami", "2027-04-30", "2027-05-02"),
            ("Canadian Grand Prix", "villeneuve", "2027-05-21", "2027-05-23"),
            ("Monaco Grand Prix", "monaco", "2027-06-04", "2027-06-06"),
            ("Portuguese Grand Prix", "portimao", "2027-06-18", "2027-06-20"),
            ("British Grand Prix", "silverstone", "2027-07-02", "2027-07-04"),
            ("Austrian Grand Prix", "red_bull_ring", "2027-07-09", "2027-07-11"),
            ("Belgian Grand Prix", "spa", "2027-07-23", "2027-07-25"),
            ("Hungarian Grand Prix", "hungaroring", "2027-07-30", "2027-08-01"),
            ("Italian Grand Prix", "monza", "2027-09-03", "2027-09-05"),
            ("Spanish Grand Prix", "madring", "2027-09-10", "2027-09-12"),
            ("Azerbaijan Grand Prix", "baku", "2027-09-24", "2027-09-26"),
            ("Turkish Grand Prix", "istanbul", "2027-10-01", "2027-10-03"),
            ("Singapore Grand Prix", "marina_bay", "2027-10-08", "2027-10-10"),
            ("United States Grand Prix", "americas", "2027-10-22", "2027-10-24"),
            ("Mexico City Grand Prix", "rodriguez", "2027-10-29", "2027-10-31"),
            ("São Paulo Grand Prix", "interlagos", "2027-11-05", "2027-11-07"),
            ("Las Vegas Grand Prix", "vegas", "2027-11-18", "2027-11-20"),
            ("Qatar Grand Prix", "losail", "2027-12-03", "2027-12-05"),
            ("Abu Dhabi Grand Prix", "yas_marina", "2027-12-10", "2027-12-12"),
        ],
    },
}


def build(seasons, out):
    """writes the file while next season is announced but not yet in the store"""
    f = out / "nextcal.json"
    last = seasons[-1] if seasons else None
    raced = last and any(r["results"] for r in last["rounds"])
    year = last["year"] + 1 if raced else None
    cal = NEXT.get(year)
    if not cal:
        if f.exists():
            f.unlink()
            return True
        return False
    return store.write_json(f, {
        "season": year,
        "testing": [{"place": p, "start": a, "end": b} for p, a, b in cal["testing"]],
        "rounds": [{"round": i + 1, "name": n, "circuit": c, "start": a, "end": b}
                   for i, (n, c, a, b) in enumerate(cal["rounds"])],
    })
