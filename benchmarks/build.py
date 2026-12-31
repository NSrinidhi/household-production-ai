import csv, json, html, pathlib

out = pathlib.Path("../outputs")
R = {r["code2025"]: r for r in csv.DictReader(open("activity-index.csv"))}
D = {r["code"]: r for r in csv.DictReader(open("tier3.csv"))}
a = []
for line in open("pilot.txt"):
    i, _, example = line.strip().split("|")
    r = R[i]
    assert i == r["pooled_code"]
    a.append([i, r["label2025"], example, r["examples_link"]])
assert len(a) == len(set(i[0] for i in a)) == 24
rule = """Use ordinary software without generative AI as the baseline. Allow current chatbots and existing AI-enabled consumer products. Estimate the percentage of original active time saved at equal quality. Exclude extra time spent prompting, checking AI output and correcting it. Keep required physical actions and human decisions. Examples define scope, not time weights."""
page = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Household AI | First pass</title>
<style>body{background:#f6f5ef;color:#183b36;font:17px/1.48 system-ui;margin:35px auto;padding:0 5%;max-width:820px}h1{font:42px Georgia;margin:6px 0}small{font:600 13px monospace;letter-spacing:1px}article{padding:22px;border-radius:12px;margin:14px 0;background:white;border:1px solid #d5dfda}h2{font-size:20px;margin:6px 0}label{display:inline-block;margin-right:16px;font-size:15px}input{display:block;width:100px;padding:8px;font:inherit;border:1px solid #89a49c;border-radius:6px}input:invalid{background:#fee}textarea{font:inherit;width:96%;margin-top:12px;padding:8px;border:1px solid #89a49c;border-radius:6px}button{font:bold 15px system-ui;background:#175951;color:white;padding:12px;border:0;border-radius:6px}a{color:#136358}footer{position:sticky;bottom:0;background:#f6f5ef;padding:10px 0}summary{cursor:pointer;padding:12px;font-weight:bold}</style>
<small>HOUSEHOLD AI　 /　 RESEARCHER REVIEW</small><h1>Six activities to score first</h1><p>RULE</p><p>Start with savings only. Optionally estimate the share of baseline minutes AI could shorten even partly (addressable) and the share requiring hands-on work or presence (physical). Leave uncertain answers blank. Write what drove the estimate. All three numbers are percentages of total baseline time.</p><p>Examples are condensed from the 2025 BLS lexicon. No model answers or usage data are shown. Export before closing. Entries stay in this page until you download them.</p><form>CARDS<footer><button>Download ratings as CSV</button>　<span id="count"></span></footer></form>
<script>const f=document.querySelector('form'),rows=[...document.querySelectorAll('article')];function read(r){return [r.dataset.code,...Array.from(r.querySelectorAll('input,textarea'),e=>e.value)]}f.oninput=()=>document.querySelector('#count').textContent=rows.filter(r=>read(r)[1]).length+' scored';f.onsubmit=e=>{e.preventDefault();let txt=['code,savings_pct,addressable_pct,physical_pct,notes',...rows.map(read).filter(a=>a.slice(1).some(Boolean)).map(a=>a.map(v=>'"'+v.replace(/^([=+@-])/,"'$1").replaceAll('"','""')+'"').join(','))].join('\\r\\n');let l=document.createElement('a');l.download='household-ratings.csv';l.href=URL.createObjectURL(new Blob([txt],{type:'text/csv'}));l.click()};</script>"""
cards = ""
for j, (i, title, ex, link) in enumerate(a):
    if j == 6:
        cards += "<details><summary>Optional • 18 more activities</summary>"
    cards += (
        f'<article data-code="{i}"><small>{j+1:02d}　 /　 <a target="_blank" href="{link}">ATUS {i}</a></small><h2>{html.escape(title)}</h2><p>{html.escape(ex)}</p>'
        + "".join(
            f'<label>{x} %<input min="0" max="100" step="any" type="number"></label>'
            for x in ["Savings", "Addressable", "Physical"]
        )
        + '<textarea aria-label="Notes" placeholder="What is limiting the saving? What is ambiguous?" rows="2"></textarea></article>'
    )
(out / "Researcher-review.html").write_text(
    page.replace("RULE", rule).replace("CARDS", cards + "</details>")
)
with open("pilot-24.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(
        [
            "code",
            "activity",
            "examples",
            "source",
            "review_first",
            "post_min",
            "within_parent_pct",
            "atlas_us_pct",
        ]
    )
    for j, (i, t, e, l) in enumerate(a):
        w.writerow(
            [
                i,
                t,
                e,
                l,
                j < 6,
                *[
                    D[i][k]
                    for k in ["post_min", "post_within_parent_pct", "atlas_us_pct"]
                ],
            ]
        )
with open("single-activity-prompts.md", "w") as f:
    print(
        "# Separate pilot requests\n\nUse one fenced block per fresh unpersonalized chat. Never attach the usage or time estimates.\n",
        file=f,
    )
    for i, t, e, l in a:
        print(
            f'## {i}\n\n```\n{rule}\n\n{R[i]["major"]} / {R[i]["tier2"]} / {i} {t}\nExamples: {e}\n\nReturn one JSON object with code (string), savings_pct, addressable_pct (baseline time share on components AI can shorten at least partly), physical_pct (share requiring physical execution or presence), components (array), binding_constraint, rationale (2 sentences), main_uncertainty. Percentages are 0–100. Give no confidence or exposure label.\n```\n',
            file=f,
        )

prompts = pathlib.Path("single-activity-prompts.md")
prompts.write_text(prompts.read_text().rstrip() + "\n")
