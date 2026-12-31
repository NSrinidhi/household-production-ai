import pandas as pd

r = pd.read_csv("tier3.csv", dtype={"code": str})


def bound(a, b):
    if a.isna().any() or b.isna().any():
        return None
    return (a - b).abs().sum() / 2


z = []
for k, g in r.groupby(r.code.str[:4]):
    x = g.post_within_parent_pct
    z.append(
        [
            k,
            g.post_min.sum(),
            g.post_n.sum(),
            g.loc[x.idxmax(), "label"] if x.notna().any() else "",
            x.max(),
            bound(x, g.pre_within_parent_pct),
            bound(g.men_post_parent_pct, g.women_post_parent_pct),
        ]
    )
d = pd.DataFrame(
    z,
    columns=[
        "code",
        "post_minutes",
        "positive_code_days",
        "largest_component",
        "largest_pct",
        "max_pre_post_pp",
        "max_sex_gap_pp",
    ],
)
d.to_csv("composition.csv", index=False, float_format="%.5f")
print(
    d[d.code.isin("0201 0202 0209 0301 0701 0207 0208 0205".split())]
    .round(2)
    .to_string(index=False)
)
