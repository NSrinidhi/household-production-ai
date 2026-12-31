import pandas as pd, numpy as np, hashlib, zipfile, json, collections
from pathlib import Path

assert (
    hashlib.sha256(Path("sum.zip").read_bytes()).hexdigest()
    == "a33499aa7b74e855ec2727e8007931dd0de469507acc05ead4af32831b1d4d68"
)
L = [json.loads(x)["codes"] for x in open("codes")]
labels = {i["code"]: i["label"] for group in L[:3] for i in group}
mp = {
    x["code"]: i["code"]
    for i in L[0]
    for x in i.get("includes", [])
    if x["code_list"].endswith("2025")
}
M = {i["code"]: mp.get(i["code"], i["code"]) for i in L[-1]}
print("mapped", len(set(M.values())))
A = pd.read_csv(zipfile.ZipFile("atlas.zip").open("atlas_v1_household_activities.csv"))
A["code"] = A.atus_tier3.str.split(" - ").str[0].str.zfill(6)
print("missing", set(A.code) - set(M))
A["pooled"] = A.code.map(M)
us = A[A.geographic_region == "US"]
print("us", us.code.nunique(), us.pooled.nunique(), us.request_share.sum())
cross = pd.DataFrame(
    [
        dict(
            code2025=k,
            label2025=i["label"],
            pooled_code=M[k],
            pooled_label=labels[M[k]],
            note=next(
                t["attributes"].get("note", "") for t in L[0] if t["code"] == M[k]
            ),
        )
        for i in L[-1]
        for k in [i["code"]]
    ]
)
cross = cross.join(
    A.groupby("code").atus_tier3.first().rename("google_label"), on="code2025"
)
for region, g in A.groupby("geographic_region"):
    cross = cross.join(
        g.groupby("code").request_share.sum().rename(region + "_pct"), on="code2025"
    )
cross.to_csv("crosswalk.csv", index=False)
X = pd.concat(
    [
        x[x.TUYEAR >= 2017]
        for x in pd.read_csv(
            zipfile.ZipFile("sum.zip").open("atussum_0325.dat"),
            chunksize=5000,
            engine="c",
            dtype={k: np.int16 for k in ["t" + i["code"] for i in L[0]]},
        )
    ]
)
C = X.filter(regex="^t[0-9]").columns
assert (X[C].sum(axis=1) == 1440).all()
print(X.groupby("TUYEAR").size())
out = []
for n in (2, 4, 6):
    groups = collections.defaultdict(list)
    for c in C:
        groups[c[1 : n + 1]].append(c)
    D = pd.DataFrame({k: X[v].sum(axis=1) for k, v in groups.items()})
    agg = pd.DataFrame(index=list(groups))
    agg["label"] = agg.index.map(labels)
    for tag, years in [
        (str(y), [y]) for y in [2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025]
    ] + [("pre", [2017, 2018, 2019]), ("post", [2023, 2024, 2025])]:
        b = X.TUYEAR.isin(years)
        w = X.loc[b, "TUFNWGTP"]
        z = D.loc[b]
        assert w.min() > 0
        m = z.mul(w, axis=0).sum() / w.sum()
        assert abs(m.sum() - 1440) < 1e-6
        agg[tag + "_min"] = m
        if tag in ("pre", "post", "2024"):
            agg[tag + "_participation_pct"] = (
                z.gt(0).mul(w, axis=0).sum() / w.sum()
            ) * 100
            agg[tag + "_n"] = z.gt(0).sum()
            if n > 2:
                agg[tag + "_within_parent_pct"] = (
                    100 * m / m.groupby(m.index.str[:-2]).transform("sum")
                )
    agg["change_min"] = agg.post_min - agg.pre_min
    g = us.groupby(us.pooled.str[:n]).request_share.sum()
    agg["atlas_us_pct"] = g
    agg["atlas_codes"] = us.groupby(us.pooled.str[:n]).code.nunique()
    agg.index.name = "code"
    agg.to_csv("tier" + str(n // 2) + ".csv", float_format="%.7f")
    print(
        agg.loc[
            (
                agg.index.str.startswith(("02", "0301", "07"))
                if n != 4
                else agg.index.isin("0201 0202 0209 0301 0701 0702 0207 0208".split())
            ),
            (
                [
                    "pre_min",
                    "post_min",
                    "post_n",
                    "post_within_parent_pct",
                    "atlas_us_pct",
                ]
                if n > 2
                else ["pre_min", "post_min"]
            ),
        ]
        .round(3)
        .to_string()
    )
for sex, tag in [(1, "men"), (2, "women")]:
    mask = (X.TUYEAR >= 2023) & (X.TESEX == sex)
    w = X.loc[mask, "TUFNWGTP"]
    m = D.loc[mask].mul(w, axis=0).sum() / w.sum()
    agg[tag + "_post_min"] = m
    agg[tag + "_post_parent_pct"] = (
        100 * m / m.groupby(m.index.str[:-2]).transform("sum")
    )
agg.to_csv("tier3.csv", float_format="%.7f")
print(
    agg.loc[
        ["020901", "020902", "020904", "030108", "020201"],
        ["men_post_parent_pct", "women_post_parent_pct"],
    ]
)
