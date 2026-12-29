
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path("output/bulk_generation")
BASE = ROOT / "priority_review_assisted"
HTML = Path("eduos_ocr/review_browser.html")
BACKUP = BASE / "v22_original_browser.html"
STATE = BASE / "v23_launcher_state.json"
MARKER = "<!-- EDUOS_ASSISTED_V23 -->"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    temp = path.with_name(path.name + ".v23tmp")
    with temp.open("xb") as f:
        f.write(data)
    os.replace(temp, path)


def restore():
    if not STATE.exists():
        print("No assisted-mode restoration record.")
        return
    state = read_json(STATE)
    original = BACKUP.read_bytes()
    current = HTML.read_bytes()
    if sha(original) != state["original"]:
        raise RuntimeError("Backup integrity failure.")
    if sha(current) == state["original"]:
        print("Original V2.2 HTML already restored.")
        return
    if sha(current) != state["patched"]:
        raise RuntimeError("HTML changed externally; restore refused.")
    atomic_write(HTML, original)
    print("Original V2.2 HTML restored.")


if "--restore" in sys.argv:
    restore()
    sys.exit(0)


chapters = {
    "lebo101.pdf": (1, "Sexual Reproduction in Flowering Plants"),
    "lebo102.pdf": (2, "Human Reproduction"),
    "lebo103.pdf": (3, "Reproductive Health"),
    "lebo104.pdf": (4, "Principles of Inheritance and Variation"),
    "lebo107.pdf": (7, "Human Health and Disease"),
    "lech101.pdf": (1, "Solutions"),
    "lech102.pdf": (2, "Electrochemistry"),
    "lech103.pdf": (3, "Chemical Kinetics"),
    "lech104.pdf": (4, "The d- and f- Block Elements"),
    "lech105.pdf": (5, "Coordination Compounds"),
    "lech202.pdf": (7, "Alcohols, Phenols and Ethers"),
    "lemh101.pdf": (1, "Relations and Functions"),
    "lemh102.pdf": (2, "Inverse Trigonometric Functions"),
    "lemh103.pdf": (3, "Matrices"),
    "lemh104.pdf": (4, "Determinants"),
    "leph101.pdf": (1, "Electric Charges and Fields"),
    "leph102.pdf": (2, "Electrostatic Potential and Capacitance"),
    "leph103.pdf": (3, "Current Electricity"),
    "leph104.pdf": (4, "Moving Charges and Magnetism"),
}

topics = {
    1: "Allergies", 2: "Microsporogenesis",
    3: "Parthenocarpy", 4: "Solubility",
    5: "Solubility of solids in liquids",
    7: "Coordination entities and counter ions",
    8: "Concentration of solutions",
    9: "Inner transition elements",
    10: "Electronic conductance and insulators",
    12: "Solubility of solids in liquids",
    15: "Bijective functions", 17: "Equivalence relations",
    19: "Trivial relations", 23: "Coulomb's law",
    24: "Electrostatics", 25: "Coulomb's law",
    27: "Gene flow", 29: "Natural selection",
    30: "Pollen-pistil interaction", 31: "Pollen tube",
    32: "Polar and nonpolar solubility",
    33: "Saturated solutions", 37: "Wind pollination",
    39: "Human reproductive events", 46: "Pollen viability",
    48: "Chromosomal theory of inheritance",
    51: "Law of segregation", 54: "Reproductive health",
    57: "Ovulation and LH surge", 60: "Mammary glands",
    61: "Male external genitalia", 63: "Sterilisation",
    65: "Pollen-pistil interaction", 66: "Sperm structure",
    68: "Blastocyst", 69: "Uterine wall",
    71: "Catalytic hydrogenation", 74: "Arrhenius equation",
    78: "Werner's coordination theory",
    79: "Effect of temperature on reaction rate",
    84: "Alcohols and phenols", 86: "Acidity of phenols",
    88: "Exchange energy", 89: "Properties of methanol",
    92: "Classification by hydroxyl groups",
    96: "Uses of methanol", 97: "Reduction of aldehydes",
    102: "Osmosis", 109: "Ideal and non-ideal solutions",
    116: "Lanthanoid contraction", 119: "Complex compounds",
    120: "Conducting polymers", 122: "Lanthanoid contraction",
    123: "Classification of ethers",
    138: "Domain and range of cosine",
    144: "Applications of matrices", 148: "Cofactors",
    150: "Properties of determinants", 154: "Minors",
    161: "Magnetic field of a solenoid",
    163: "Resistance and resistivity",
    168: "Work and magnetic force",
    182: "Electrostatics of conductors",
    186: "Electron volt and energy units",
    189: "Coulomb's law",
}

final = read_json(BASE / "eduos_source_review_final.json")
review = read_json(BASE / "eduos_priority_content_review.json")
validation = read_json(
    ROOT / "bulk_validation_v21/validation_results.json"
)
decisions = read_json(ROOT / "v21_decisions.json")

originals = {r["candidate_id"]: r for r in review["recommendations"]}
records = {r["candidate_id"]: r for r in validation}
decided = {r["candidate_id"] for r in decisions}

assert len(records) == len(validation) == 737
for d in decisions:
    assert d["candidate_digest"] == records[d["candidate_id"]]["candidate_digest"]

shortlist = [
    r for r in final["recommendations"]
    if r["recommendation"] == "retain_pending_final_review"
]
assert len(shortlist) == 65
assert {r["review_number"] for r in shortlist} == set(topics)

rows = []
for r in shortlist:
    cid = r["candidate_id"]
    if cid in decided:
        continue

    old = originals[cid]
    record = records[cid]
    candidate = record["candidate"]
    n = r["review_number"]
    span = r["source_span"]

    assert r["candidate_digest"] == old["candidate_digest"]
    assert r["candidate_digest"] == record["candidate_digest"]
    assert candidate["source"]["span"] == span
    assert candidate["question"] == old["question"]
    assert record["status"] == "review_required"

    filename = span["source_filename"]
    chapter, title = chapters.get(filename, (None, None))

    if filename == "std-12-biology-june-2024.pdf":
        chapter, title = (
            (6, "Evolution") if n in (27, 29)
            else (1, "Sexual Reproduction in Flowering Plants")
        )

    evidence = r["evidence"]
    if isinstance(evidence, dict):
        reference = f'{evidence["file"]}, page {evidence["page"]}'
    else:
        reference = str(evidence)

    note = (
        f"AI-assisted review #{n}. Original textbook: {filename}, "
        f"physical page {span['page_number']}. "
        f"Comparison reference: {reference}. "
        f"Finding: {r['review_note']} "
        "Final human confirmation required."
    )

    rows.append({
        "number": n,
        "id": cid,
        "stem": candidate["question"]["question"],
        "chapter": chapter,
        "title": title,
        "topic": topics[n],
        "evidence": note,
    })

print(f"Prepared {len(rows)} pending shortlist candidates.")

if not rows:
    print("No outstanding shortlisted candidates.")
    sys.exit(0)

js = r"""
<script>
(() => {
    const rows = __ROWS__;
    const norm = s => String(s || "").replace(/\s+/g, " ").trim();
    const panel = document.createElement("details");
    panel.open = true;
    panel.style.cssText =
        "background:#fff;color:#173042;padding:14px;border:2px solid #327367;margin:12px;border-radius:8px";
    panel.innerHTML = `
        <summary><strong>V2.3 Assisted Review — human confirmation required</strong></summary>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin:12px 0">
          <select id="assist-list"></select>
          <button type="button" id="assist-load">Load and prefill</button>
          <button type="button" id="assist-next">Next shortlisted</button>
          <button type="button" id="assist-copy">Copy evidence</button>
        </div>
        <pre id="assist-info" style="white-space:pre-wrap"></pre>
        <div id="assist-status" role="status"></div>
    `;
    document.body.prepend(panel);

    const list = panel.querySelector("#assist-list");
    const status = panel.querySelector("#assist-status");
    const current = () => rows[Number(list.value)];

    rows.forEach((r, i) => list.add(new Option(
        `Review ${r.number}: ${r.stem.slice(0, 100)}`, i
    )));

    function show() {
        const r = current();
        panel.querySelector("#assist-info").textContent =
            `Chapter: ${r.chapter ?? "Verify manually"}\n` +
            `Title: ${r.title ?? "Verify original Gujarati chapter"}\n` +
            `Topic: ${r.topic}\nEvidence: ${r.evidence}`;
    }

    function selects() {
        return [...document.querySelectorAll("select")]
            .filter(s => !panel.contains(s));
    }

    function identityMatches(r) {
        const selected = selects().some(s => s.value === r.id);
        const provenance = [...document.querySelectorAll("details")]
            .filter(d => !panel.contains(d))
            .some(d =>
                /provenance/i.test(d.querySelector("summary")?.textContent || "") &&
                d.textContent.includes(r.id)
            );

        const stem = [...document.querySelectorAll(
            "h1,h2,h3,h4,h5,p,div,strong,span"
        )].some(e =>
            !panel.contains(e) &&
            e.getClientRects().length > 0 &&
            norm(e.textContent) === norm(r.stem)
        );
        return (selected || provenance) && stem;
    }

    function locateField(labelText, aliases) {
        const fields = [...document.querySelectorAll("input,textarea")]
            .filter(e => !panel.contains(e));
        const key = s => norm(s).toLowerCase().replace(/[^a-z0-9]/g, "");
        const hits = new Set();

        for (const label of document.querySelectorAll("label")) {
            if (key(label.textContent) !== key(labelText)) continue;
            if (fields.includes(label.control)) hits.add(label.control);
            for (const e of fields) {
                if (label.contains(e) || label.nextElementSibling === e) hits.add(e);
            }
        }
        for (const e of fields) {
            if (aliases.includes(key(e.id)) || aliases.includes(key(e.name))) {
                hits.add(e);
            }
        }
        return hits.size === 1 ? [...hits][0] : null;
    }

    async function load() {
        const r = current();
        show();
        status.textContent = "Finding exact candidate...";

        if (!identityMatches(r)) {
            const matches = [];
            for (const s of selects()) {
                for (const o of s.options) {
                    if (o.value === r.id) matches.push([s, o]);
                }
            }

            if (!matches.length) {
                for (const s of selects()) {
                    for (const o of s.options) {
                        const parts = norm(o.textContent).split(" — ");
                        if (parts.length < 2) continue;
                        const prefix = parts.slice(1).join(" — ")
                            .replace(/(?:…|\.\.\.)$/, "").trim();
                        if (prefix.length >= 24 && norm(r.stem).startsWith(prefix)) {
                            matches.push([s, o]);
                        }
                    }
                }
            }

            if (matches.length !== 1) {
                status.textContent =
                    "Candidate not uniquely available. Use the existing pending priority filter and select it manually.";
                return;
            }
            const [s, o] = matches[0];
            s.value = o.value;
            s.dispatchEvent(new Event("change", {bubbles:true}));
        }

        for (let i = 0; i < 50 && !identityMatches(r); i++) {
            await new Promise(resolve => setTimeout(resolve, 100));
        }

        if (!identityMatches(r)) {
            status.textContent =
                "Candidate identity not confirmed. No fields changed. Copy the suggested metadata manually.";
            return;
        }

        const targets = [
            ["Chapter no.", ["chapterno","chapternumber","chapter"], r.chapter],
            ["Verified chapter name", ["chaptername","verifiedchaptername","chaptertitle"], r.title],
            ["Verified topic", ["topic","verifiedtopic"], r.topic],
            ["Evidence / rejection reason", ["evidence","evidencetext","reason"], r.evidence]
        ].filter(x => x[2] !== null);

        const resolved = targets.map(([label, aliases, value]) =>
            [locateField(label, aliases), value]
        );

        if (resolved.some(([e]) => !e) ||
            new Set(resolved.map(([e]) => e)).size !== resolved.length) {
            status.textContent =
                "Form fields could not be identified safely. No fields changed; use the displayed suggestions.";
            return;
        }

        const existingEvidence = resolved[resolved.length - 1][0];
        if (existingEvidence.value &&
            existingEvidence.value !== r.evidence &&
            !window.confirm("Replace existing evidence with this assisted recommendation?")) {
            return;
        }

        for (const [field, value] of resolved) {
            field.value = String(value);
            field.dispatchEvent(new Event("input", {bubbles:true}));
            field.dispatchEvent(new Event("change", {bubbles:true}));
        }

        status.textContent =
            "Metadata suggested. Verify the original page and all checks yourself before approving.";
    }

    list.addEventListener("change", show);
    panel.querySelector("#assist-load").onclick = load;
    panel.querySelector("#assist-next").onclick = () => {
        if (list.selectedIndex < rows.length - 1) {
            list.selectedIndex++;
            load();
        }
    };
    panel.querySelector("#assist-copy").onclick = async () => {
        try {
            await navigator.clipboard.writeText(current().evidence);
            status.textContent = "Evidence copied.";
        } catch {
            window.prompt("Copy suggested evidence:", current().evidence);
        }
    };
    show();
})();
</script>
"""

original = HTML.read_bytes()
html = original.decode("utf-8")

if MARKER in html:
    raise RuntimeError("Previous assisted patch exists. Run --restore first.")

position = html.lower().rfind("</body>")
assert position >= 0 and "EduOS" in html

data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
import re

scripts = [
    m for m in re.finditer(
        r"<script\b[^>]*>.*?</script\s*>",
        html,
        flags=re.IGNORECASE | re.DOTALL
    )
    if not re.search(
        r"\bsrc\s*=",
        m.group().split(">", 1)[0],
        re.IGNORECASE
    )
]

assert len(scripts) == 1, (
    "Expected one original inline script; patch refused."
)

script = scripts[0]

close = html.lower().rfind(
    "</script", script.start(), script.end()
)

body = js.strip()

assert body.startswith("<script>")
assert body.endswith("</script>")

code = body[len("<script>"):-len("</script>")]
code = code.replace("__ROWS__", data)

# Remove inline styling from the new panel markup.
code = re.sub(r' style="[^"]*"', "", code)

patched = (
    html[:close]
    + "\n;\n"
    + code
    + "\n"
    + html[close:script.end()]
    + MARKER
    + html[script.end():]
).encode("utf-8")

if BACKUP.exists():
    assert BACKUP.read_bytes() == original, "Existing backup differs."
else:
    with BACKUP.open("xb") as f:
        f.write(original)

atomic_write(
    STATE,
    json.dumps({
        "original": sha(original),
        "patched": sha(patched)
    }).encode("utf-8")
)

atomic_write(HTML, patched)

try:
    subprocess.run([
        sys.executable, "-X", "utf8",
        "run_review_browser.py",
        "--validation", str(ROOT / "bulk_validation_v21"),
        "--decisions", str(ROOT / "v21_decisions.json"),
        "--reviewer", "Mihir Chauhan",
        "--pdf-root", "input_pdfs/bulk_expansion",
        "--pdf-root", "input_pdfs/bulk_pilot",
        "--export-root", str(ROOT / "final_review_exports")
    ])
except KeyboardInterrupt:
    pass
finally:
    restore()
