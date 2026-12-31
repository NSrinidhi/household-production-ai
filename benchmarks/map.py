import csv, json, itertools

rows = list(csv.DictReader(open("crosswalk.csv")))
h = iter(json.load(open("heads.json")))


def pop(c):
    line, (p, s) = next(h)
    assert s[:2] == c, (s, c)
    return s[3:], str(p)


for ma, rr in itertools.groupby(rows, lambda r: r["code2025"][:2]):
    m, _ = pop(ma)
    for mid, ss in itertools.groupby(rr, lambda r: r["code2025"][2:4]):
        t, _ = pop(mid)
        for r in ss:
            l, page = pop(r["code2025"][-2:])
            r.update(
                major=m,
                tier2=t,
                examples_page=page,
                examples_link="https://www.bls.gov/tus/lexicons/lexiconwex2025.pdf#page="
                + page,
            )
            if r["code2025"] in open("pilot.txt").read():
                print(r["code2025"], page, l)
assert next(h, None) == None
with open("activity-index.csv", "w") as f:
    w = csv.DictWriter(f, rows[0].keys())
    w.writeheader()
    w.writerows(rows)
