"""Regenerate the scientific report, figures and experiment ledger from saved evidence.

Run with the repository's locked uv project. ReportLab supplies both vector PDF
and SVG exports. The report reads measurement files and never starts inference.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
from math import ceil, sqrt
import subprocess
import tempfile
import time
from contextlib import contextmanager
from xml.sax.saxutils import escape

from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from knowledge_atlas.join_timings import PHASES, completed_joins, timing_ranges
from knowledge_atlas.corpus_navigation_index_report import write_report as write_navigation_index_report


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
RECORDS = REPORTS / "experiments/records"
FIGURES = ROOT / "docs/figures"
RESULTS = ROOT / "results"
DATA = ROOT / "public/data"
REPO = "https://github.com/BurnyCoder/visual-map-of-all-human-knowledge"
SITE = "https://burnycoder.github.io/visual-map-of-all-human-knowledge/"
HUB = "https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge"
METHODS = {"combined": "Outlines, links and topics", "topicOnly": "Wikimedia topics only", "shuffled": "Permuted domain control"}
CONDITIONS = {"intact": "Intact", "induction": "Selected head off", "control": "Control head off"}
INK, FAINT = colors.HexColor("#203c39"), colors.HexColor("#485e59")
TEAL, RUST, BLUE = (colors.HexColor(v) for v in ("#197a69", "#ae4f35", "#4c6695"))
GRID, CREAM = colors.HexColor("#ccdad4"), colors.HexColor("#f3f3e9")
PAPER_W, PAPER_H = A4
MARGIN, WIDTH = 49, 496


def repo(path):
    return f"{REPO}/blob/main/{path}"


SOURCES = {
    "export": ("Wikimedia · dated export and checksums", "https://dumps.wikimedia.org/other/mediawiki_content_current/enwiki/2026-11-01/xml/bzip2/SHA256SUMS"),
    "input_ledger": ("Verified source files and hashes", repo("results/source-manifest.json")),
    "pack_warmup": ("First SSD packing run", repo("results/pack-mechanical-slice-prepublication.json")),
    "pack_repeat": ("Repeated SSD packing run", repo("results/pack-mechanical-slice.json")),
    "pack_trial": ("Published slice and timing procedure", f"{REPO}/blob/bcd871c/src/knowledge_atlas/pack_benchmark.py"),
    "xml_census": ("Article and redirect census", repo("results/xml-census.json")),
    "join_times": ("Raw partition timings and hashes", repo("results/join-assist.jsonl")),
    "handoff": ("Source-preserving storage handoff", repo("results/corpus-join-handoff.json")),
    "join_method": ("Verified workspace join", repo("src/knowledge_atlas/corpus_local_join.py")),
    "outline": ("Wikipedia contributors · subject outlines", "https://en.wikipedia.org/wiki/Wikipedia:Contents/Outlines"),
    "permanent": ("MediaWiki · permanent revision links", "https://www.mediawiki.org/wiki/Help:PermanentLink"),
    "cartograph": ("Sen et al. · Cartograph", "https://brenthecht.com/publications/iui_cartograph.pdf"),
    "topics": ("Johnson, Gerlach & Sáez-Trumper · topic classification", "https://arxiv.org/abs/2103.00068"),
    "modelcard": ("Wikimedia · article-topic model card", "https://meta.wikimedia.org/w/index.php?oldid=30923401"),
    "disambiguation_rule": ("Pre-scoring disambiguation amendment", f"{REPO}/blob/157dae7/reports/preregistration-disambiguation.md"),
    "disambiguation_observation": ("Exploratory first-shard counts", repo("results/exploratory-cirrus-disambiguation-topics.json")),
    "vital": ("Wikipedia contributors · Vital Articles", "https://en.wikipedia.org/wiki/Wikipedia:Vital_articles/Level/4"),
    "map": ("Protomaps · MapLibre and PMTiles", "https://docs.protomaps.com/pmtiles/maplibre"),
    "protocol": ("Atlas preregistration", f"{REPO}/blob/f2a47de/reports/preregistration.md"),
    "store": ("Release format and coverage procedure", repo("docs/data-format.md")),
    "pack": ("Saved packaging manifests", f"{REPO}/tree/main/reports/experiments/records"),
    "browser": ("Saved browser journeys", repo("results/lesson-browser.json")),
    "models": ("Equation and evidence checks", repo("tests/lessons.test.mjs")),
    "navigation": ("Map navigation and recovery checks", repo("results/atlas-browser.json")),
    "http": ("Public range and tile checks", repo("results/release-http.json")),
    "tile_ui": ("Browser selection from real tiles", repo("results/tile-browser.json")),
    "placement": ("Placement evaluator and bootstrap", repo("src/knowledge_atlas/pack_evaluate.py")),
    "crosswalk": ("Frozen field crosswalk", repo("docs/vital-crosswalk.json")),
    "circuit": ("Olsson et al. · induction heads", "https://transformer-circuits.pub/2022/in-context-learning-and-induction-heads/index.html"),
    "checkpoint": ("Nanda · fixed model weights", "https://huggingface.co/NeelNanda/Attn_Only_2L512W_C4_Code/tree/4fb5f8490562081b69a0139e0469f36e88fdb160"),
    "replay": ("Archived intervention outputs", repo("public/data/lessons/induction.json")),
    "inference": ("Published intervention implementation", f"{REPO}/blob/389dc35/scripts/lesson_assets_induction.py"),
    "gwosc": ("GWOSC · GW150914 version 3", "https://gwosc.org/eventapi/html/GWTC-1-confident/GW150914/v3/"),
    "ligo": ("Abbott et al. · discovery analysis", "https://doi.org/10.1103/PhysRevLett.116.061102"),
    "gjp": ("Good Judgment Project · Dataverse archive", "https://doi.org/10.7910/DVN/BPCDH5"),
    "brier": ("Wikipedia contributors · Brier score", "https://en.wikipedia.org/wiki/Brier_score"),
    "ar6": ("Byers et al. · AR6 Scenarios Database", "https://doi.org/10.5281/zenodo.7197970"),
    "reward": ("Menegas et al. · mouse recordings, figure 3", "https://elifesciences.org/articles/21886/figures#fig3"),
    "td": ("Schultz, Dayan & Montague · neural prediction", "https://www.gatsby.ucl.ac.uk/~dayan/papers/sdm97.html"),
    "lessons": ("Methods and attribution for lessons", repo("docs/lessons.md")),
    "reuse": ("Wikimedia · attribution and licensing", "https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use/en#7._Licensing_of_Content"),
    "limitations": ("Lones · avoiding evaluation pitfalls", "https://arxiv.org/abs/2108.02497"),
}


def read(path):
    return json.loads(path.read_bytes())


@contextmanager
def atomic_output(path):
    """Readers see a complete file. Independent regenerations use distinct staging names."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=path.name+".",suffix=".tmp",dir=path.parent,delete=False) as stream:
        temp = Path(stream.name)
    try:
        yield temp
        if path.is_file() and temp.read_bytes()==path.read_bytes():
            return
        # Windows PDF viewers can briefly hold a non-shareable handle during a render.
        for attempt in range(12):
            try:
                temp.replace(path)
                break
            except PermissionError:
                if attempt==11:
                    raise
                time.sleep(.25)
    finally:
        temp.unlink(missing_ok=True)


def write(path, text):
    """Keep archived report bytes identical on Windows and Unix, including line endings."""
    data = text.encode("utf-8")
    if not path.exists() or path.read_bytes() != data:
        with atomic_output(path) as temp:
            temp.write_bytes(data)


def replace_measured_section(path, name, content):
    """Keep authored documentation around the marker pair when measurements change."""
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    original = path.read_text(encoding="utf-8")
    if original.count(start) != 1 or original.count(end) != 1 or original.index(start) > original.index(end):
        raise ValueError(f"Expected one ordered {name} marker pair in {path.name}")
    before, after = original.split(start,1)[0], original.split(end,1)[1]
    write(path, before + start + "\n\n" + content.rstrip() + "\n\n" + end + after)


def capture(name, source, transform=None):
    """Keep lightweight exact manifests or declared summaries usable on a clean checkout."""
    target = RECORDS / (name + ".json")
    if source.is_file():
        item = transform(source) if transform else read(source)
        write(target, json.dumps(item, ensure_ascii=False, indent=2) + "\n")
        return item
    return read(target) if target.is_file() else None


def reference_summary(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        raw = json.load(stream)
    return {**{k: raw[k] for k in ("snapshot", "crosswalk_sha256", "sources")},
            "entries": len(raw["records"]), "unparsed": len(raw["unparsed"])}


def pct(value, digits=1):
    return "pending" if value is None else f"{value * 100:.{digits}f}%"


def pretty(value):
    return f"{value:,}"


def links(*keys):
    return " · ".join(f"[{SOURCES[k][0]}]({SOURCES[k][1]})" for k in keys)


def md_table(header, rows):
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(x).replace("|", "\\|") for x in row) + " |" for row in lines)


def join_time_note(runs):
    n,low,middle,high=dict(timing_ranges(runs))['Complete join']
    return f"Across {n} completed workspace joins, the median elapsed time per article group was {middle:.2f} minutes. The recorded range was {low:.2f} to {high:.2f} minutes."


def read_pack_trials(results):
    """Compare two local packing trials only if the inputs and audited outputs agree."""
    paths=[results/'pack-mechanical-slice-prepublication.json',results/'pack-mechanical-slice.json']
    if not all(path.is_file() for path in paths):
        return None
    first,repeat=map(read,paths)
    identity=('sourceSha256','selection','releaseVersion','levelOfDetail','counts','coverage')
    if any(first[key]!=repeat[key] for key in identity) or not repeat['coverage']['artifactPass']:
        raise ValueError('The mechanical trials did not use the same input and verified output')
    return first,repeat


def mechanical_experiment(trials):
    """Generate the ledger entry from matching source identities and measured seconds."""
    first,repeat=trials
    phases={'verified_inputs':'Verify source','build_catalog':'Place articles and resolve redirects',
            'write_indexes':'Write cards, search and browse','write_tiles':'Draw map tiles',
            'audit':'Read back and verify every article','publish_families':'Build and verify family links'}
    rows=[]
    for key,label in [*phases.items(),('total','Complete packing run')]:
        times=[run['total'] if key=='total' else run['phases'][key] for run in (first,repeat)]
        rows.append([label,*[f"{timing[measure]:.3f}" for timing in times for measure in ('wallSeconds','processCpuSeconds')]])
    selection,counts=repeat['selection'],repeat['counts']
    method=(f"The sample took the first {pretty(selection['normalizedSourcePages'])} source articles by ID from `{repeat['sourceName']}`, "
            f"added {pretty(selection['additionalLandmarks'])} editorial landmarks, and included {pretty(counts['redirects'])} redirect titles. "
            f"Both trials verified the same {pretty(counts['articles'])} article IDs in cards, search, browse and maximum-zoom map tiles at level {repeat['levelOfDetail']}. "
            "The first run finished before the benchmark code was pushed. The second repeated the published procedure under the same host workload policy. "
            +links('pack_trial','pack_warmup','pack_repeat')+'\n\n'+md_table(['Phase','First wall (s)','First process CPU (s)','Repeat wall (s)','Repeat process CPU (s)'],rows))
    learning=(f"Elapsed packing time was {first['total']['wallSeconds']:.2f} seconds on the first run and {repeat['total']['wallSeconds']:.2f} seconds on the repeat. "
              "Both read and wrote a small image on the same SSD. Selection by page ID and targeted inclusion of redirects change the mix of articles and links. "
              "The complete snapshot also requires external sorting, bulk-drive reads, upload and public verification. These two observations do not establish a full-release rate. "
              +links('pack_warmup','pack_repeat'))
    return 'Packing and verifying a bounded source slice',method,learning


class Evidence:
    """Expose one explicitly scoped set of saved results to PDF, Markdown and plots."""

    def __init__(self, bulk):
        self.catalog = read(DATA / "catalog.json")
        self.snapshot = self.catalog["snapshot"]
        source_ledger = RESULTS / "source-manifest.json"
        self.inputs = read(source_ledger) if source_ledger.is_file() else None
        self.joins = completed_joins(RESULTS / "join-assist.jsonl")
        self.pack_trials = read_pack_trials(RESULTS)
        if self.inputs and self.inputs["snapshot"] != self.snapshot:
            raise ValueError("Source ledger and editorial snapshot dates differ")
        census_path = RESULTS / "xml-census.json"
        self.census = read(census_path) if census_path.is_file() else None
        if self.census and (self.census["snapshot"] != self.snapshot or not self.census["disjoint_ranges_verified"]
                            or not self.census["all_source_and_sql_digests_match"]):
            raise ValueError("The article census does not verify this snapshot")
        if self.census and (not self.inputs or hashlib.sha256(source_ledger.read_bytes()).hexdigest() != self.census["source_manifest_sha256"]):
            raise ValueError("The article census identifies a different source ledger")
        self.wiki = read(DATA / "lessons/wikipedia.json")
        # Import the same static ES module as the browser rather than duplicating
        # route-to-lesson assignments in report prose. It needs no npm packages.
        manifest = subprocess.run(["node","--input-type=module","-e",
            "import {LESSONS} from './src/lessons/catalog.js'; console.log(JSON.stringify(LESSONS.map(({id,route})=>({id,route}))));"],
            cwd=ROOT,check=True,capture_output=True,encoding="utf-8")
        course = json.loads(manifest.stdout)
        if {r["id"] for r in course} != set(self.wiki) or len(course)!=len(self.wiki):
            raise ValueError("Lesson catalog and revision citation IDs disagree")
        self.route_counts = Counter(r["route"] for r in course)
        self.routes = len(self.catalog["routes"])
        self.subjects = len(self.catalog["subjects"])
        self.preview = capture("preview-manifest", bulk / "preview-release/manifest.json")
        self.full = capture("corpus-map-manifest", bulk / "release/manifest.json")
        if self.census and self.complete:
            census_counts = self.census["canonical_ids"], self.census["redirects"]
            if (self.full["coverage"]["expected"], self.full["counts"]["redirects"]) != census_counts:
                raise ValueError("Published population differs from the independent XML census")
        self.corpus = capture("corpus-inventory", bulk / "derived/corpus/corpus-manifest.json")
        self.ref = capture("vital-reference-summary", bulk / "evaluation/reference.json.gz", reference_summary)
        self.http = read(RESULTS / "release-http.json")
        self.browser = read(RESULTS / "lesson-browser.json")
        nav = RESULTS / "atlas-browser.json"
        self.nav = read(nav) if nav.is_file() else None
        self.check_browser_records()
        self.induction = read(DATA / "lessons/induction.json")
        self.forecasts = read(DATA / "lessons/forecast.json")["cases"]
        self.traces = read(DATA / "lessons/ligo.json")
        self.scenarios = read(DATA / "lessons/pathways.json")["scenarios"]
        self.placement = read(RESULTS / "placement.json") if (RESULTS / "placement.json").is_file() else None
        self.audit = read(RESULTS / "qualitative-sample.json") if (RESULTS / "qualitative-sample.json").is_file() else None
        self.review = read(RESULTS / "qualitative-review.json") if (RESULTS / "qualitative-review.json").is_file() else None
        observation = RESULTS / "exploratory-cirrus-disambiguation-topics.json"
        self.navigation_observation = read(observation) if observation.is_file() else None
        if self.placement and (not self.complete or self.placement["version"] != self.full["version"]):
            raise ValueError("Placement results require the matching complete audited map manifest.")
        if self.review and (not self.complete or self.review["version"] != self.full["version"]):
            raise ValueError("Qualitative review and audited map versions disagree.")
        if self.preview and len(self.catalog["articles"]) != self.preview["counts"]["articles"]:
            raise ValueError("Preview manifest and the local editorial catalog disagree.")

    def check_browser_records(self):
        self.widths = sorted({int(row["width"]) for row in self.browser})
        seen = [(row["id"], int(row["width"])) for row in self.browser]
        if len(seen) != len(set(seen)) or any(key not in self.wiki for key, _ in seen):
            raise ValueError("Unexpected or repeated lesson-browser records.")
        self.passes = sum(row["status"] == "pass" for row in self.browser)
        self.browser_expected = len(self.wiki) * len(self.widths)

    @property
    def complete(self):
        return bool(self.full and self.full.get("complete") and self.full.get("sourceComplete")
                    and self.full.get("sourceAuditPass") and self.full["coverage"].get("artifactPass"))

    @property
    def acquisition_status(self):
        if not self.inputs:
            return ""
        rows = self.inputs["inputs"]
        kinds = Counter(row["kind"] for row in rows)
        total = sum(row["bytes"] for row in rows)
        text = (f"The verified download contains {kinds['xml']} Wikipedia XML files and {kinds['cirrus']} search shards "
                f"({total/1e9:.2f} GB compressed).")
        if self.census:
            return (text+f" The XML census identified {pretty(self.census['canonical_ids'])} eligible articles "
                    f"and {pretty(self.census['redirects'])} redirect titles.")
        return text+" The ledger gives each file's source URL and SHA-256."

    @property
    def release_status(self):
        if self.complete:
            counts = self.full["counts"]
            return (f"The audited snapshot map covers {pretty(self.full['coverage']['allFourDestinations'])} canonical page IDs. "
                    f"Search resolves {pretty(counts['aliasesResolved'])} redirect titles. "
                    f"{pretty(counts['aliasesUnresolved'])} redirects have no eligible destination.")
        if self.full:
            c = self.full["coverage"]
            return f"The partial corpus build maps {pretty(c['allFourDestinations'])} of its {pretty(c['expected'])} input IDs. Full-snapshot coverage is pending."
        return "A complete, independently audited map of the snapshot is pending."

    def dataset_edition(self):
        """Describe the remotely probed release even when a larger local build is ready."""
        edition = "snapshot" if self.http["complete"] else "preview"
        text = (f"The public {edition} contains **{pretty(self.http['inventory'])} searchable, mapped articles**. "
                f"[Manifest for this verified edition]({self.http['base']}manifest.json)")
        if self.census:
            text += (f"\n\nThe November XML inventory contains {pretty(self.census['canonical_ids'])} eligible articles "
                     f"and {pretty(self.census['redirects'])} redirect titles. "
                     f"[XML census]({HUB}/blob/main/research/xml-census.json) · "
                     f"[Checksummed source files]({HUB}/blob/main/research/source-manifest.json)")
        if self.http["complete"] and self.complete and self.http["version"] == self.full["version"]:
            counts = self.full["counts"]
            text += (f"\n\nThe title index resolves {pretty(counts['aliasesResolved'])} redirects. "
                     f"{pretty(counts['aliasesUnresolved'])} have no eligible destination in the snapshot.")
            if self.full["coverage"].get("content"):
                text += "\n\n" + self.source_quality()
            if self.placement and self.placement.get("version")==self.http["version"]:
                text += "\n\n"+self.placement_status+f" [Placement results]({HUB}/blob/main/research/placement.json)"
            if self.review and self.review.get("version")==self.http["version"]:
                text += "\n\n"+self.audit_status()+f" [Case-level source readings]({HUB}/blob/main/research/qualitative-review.json)"
        return text

    @property
    def preview_status(self):
        if not self.preview:
            return "The editorial artifact audit is pending."
        c = self.preview["coverage"]
        return f"The editorial preview resolves {pretty(c['allFourDestinations'])} of {pretty(c['expected'])} IDs to a card, search entry, browse entry and selectable point."

    @property
    def placement_status(self):
        p = self.placement
        if not p:
            return "Held-out placement agreement and its paired confidence interval await the complete audited inventory."
        lo, hi = p["pairedDifference95"]
        return (f"Across {pretty(p['n'])} eligible pages, the combined method differs from topic-only placement by "
                f"{100*p['combinedMinusTopicOnly']:+.2f} percentage points (paired 95% interval {100*lo:+.2f} to {100*hi:+.2f}). "
                f"The preregistered decision is {p['decision']}.")

    def field_changes(self):
        if not self.placement:
            return ""
        fields = self.placement["perField"]
        differences = {name:row["combined"]-row["topicOnly"] for name,row in fields.items() if row["n"]}
        lower = [f"{name} ({100*gain:+.2f} pp)" for name,gain in differences.items() if gain<0]
        if not lower:
            return ""
        higher = sum(gain>0 for gain in differences.values())
        return (f"The combined method had higher observed agreement in {higher} of {len(differences)} fields. "
                f"Agreement fell in {', '.join(lower)}. These are descriptive field comparisons.")

    @property
    def browser_status(self):
        return (f"{self.passes} of {self.browser_expected} expected lesson journeys passed at "
                f"{' and '.join(str(w) for w in self.widths)} CSS pixels.")

    @property
    def navigation_status(self):
        if not self.nav:
            return "The map navigation checks are pending."
        rows = self.nav["cases"]
        return (f"The map test log records {sum(r['status']=='pass' for r in rows)} passes across {len(rows)} checks "
                f"and {len(self.nav['errors'])} logged page errors. Its cases include browser history, keyboard entry and interrupted data requests.")

    def coverage_rows(self):
        rows = []
        for label, manifest in (("Editorial preview", self.preview), ("Snapshot map", self.full)):
            if manifest is None:
                expected = pretty(self.census["canonical_ids"]) if label=="Snapshot map" and self.census else "pending"
                rows.append([label, expected, "pending", "pending", "pending", "pending"])
                continue
            c = manifest["coverage"]
            rows.append([label] + [pretty(c[key]) for key in ("expected", "card", "search", "browse", "tile")])
        return rows

    def placement_rows(self):
        p = self.placement
        rows = []
        for key, name in METHODS.items():
            macro = pct(p["macro"][key], 2) if p else "pending"
            bounds = p.get("macro95",{}).get(key) if p else None
            if bounds and all(v is not None for v in bounds):
                lo, hi = bounds
                macro += f" [{pct(lo)}, {pct(hi)}]"
            rows.append([name, macro, pct(p["pageWeighted"][key],2) if p else "pending"])
        return rows

    def intervention_rows(self):
        rows = []
        for case in self.induction["cases"]:
            p = {k: case["responses"][k]["targetProbability"] for k in CONDITIONS}
            rows.append([case["target"], *[pct(p[k], 2) for k in CONDITIONS],
                         f"{100*(p['induction']-p['intact']):+.2f}"])
        return rows

    def forecast_rows(self):
        return [[r["title"], r["issued"], r["closed"], pct(r["p"], 1),
                 "yes" if r["outcome"] else "no", f"{(r['p']-r['outcome'])**2:.4f}"] for r in self.forecasts]

    @property
    def detector_status(self):
        d = self.traces
        return (f"The plotted traces use the same GPS reference {d['gps']} and {d['rate']} samples/s. "
                f"Each saved detector window contains {pretty(len(d['traces']['H1']))} samples, including its endpoints.")

    @property
    def induction_status(self):
        cases = self.induction["cases"]
        lowered = sum(c["responses"]["induction"]["targetProbability"] < c["responses"]["intact"]["targetProbability"] for c in cases)
        return f"Suppressing the selected head reduced the repeated continuation's probability on {lowered} of {len(cases)} fixed prompts."

    @property
    def rank_example(self):
        for c in self.induction["cases"]:
            intact, off = c["responses"]["intact"], c["responses"]["induction"]
            if intact["winningText"].strip() != c["target"] and off["winningText"].strip() == c["target"] and off["targetProbability"] < intact["targetProbability"]:
                return (f"On the sequence beginning “{', '.join(c['sequence'][:3])}”, the expected token “{c['target']}” "
                        f"fell from {pct(intact['targetProbability'], 2)} to {pct(off['targetProbability'], 2)} and became the top prediction. "
                        f"The original winner, “{intact['winningText'].strip()}”, lost more probability than the target.")
        return "Every prompt's winning token and target probability are available for each intervention in the raw replay."

    def audit_status(self):
        if not self.audit:
            return "Sparse and multidisciplinary audit samples await the completed corpus."
        groups = [(name, self.audit[key]) for name, key in (("low-link", "lowLink"), ("multi-domain", "multiDomain"))]
        summary = ", ".join(f"{len(g['cases'])} of {pretty(g['eligible'])} {name} pages" for name, g in groups)
        if not self.review:
            return "The seeded audit sampled " + summary + ". Individual source assessments are pending."
        issues = sum(s["missingSources"] for s in self.review["strata"].values())
        unsupported = sum(s["unsupportedRelations"] for s in self.review["strata"].values())
        missing = sum(s["judgments"].get("misplaced",0) for s in self.review["strata"].values())
        return ("The seeded audit sampled " + summary + f". Across stratum-specific reviews, {missing} placements were judged misplaced, "
                f"{unsupported} relationships lacked support and {issues} sources were missing. Pages appearing in both strata retain one judgment per stratum.")

    def audit_rows(self):
        if not self.review:
            return []
        labels = {"lowLink":"Low-link","multiDomain":"Multi-domain"}
        return [[labels[key],g["sampled"],*[g["judgments"].get(k,0) for k in
                ("supported","plausible","misplaced","abstained","insufficient-evidence")],g["unsupportedRelations"],g["missingSources"]]
                for key,g in self.review["strata"].items()]

    def source_quality(self):
        if self.full and "revisionMatches" in self.full["counts"]:
            counts = self.full["counts"]
            content = self.full["coverage"].get("content")
            if content:
                intro = content["introductions"]
                return (f"The released cards contain {pretty(intro['excerpt'])} source excerpts, {pretty(intro['description'])} "
                        f"atlas descriptions and {pretty(intro['reference'])} overview-only reference notes. "
                        f"{pretty(content['cardsWithSections'])} cards provide {pretty(content['sectionLinks'])} section links. "
                        f"{pretty(counts['revisionMatches'])} articles matched a search-export revision. "
                        f"{pretty(counts['uncertainPlacements'])} have uncertain placement.")
            keys = [("revisionMatches","revision-matched enrichments"),("renderedIntroductions","rendered introductions"),
                    ("xmlIntroductions","XML introductions"),("missingSourceIntroductions","missing source introductions"),
                    ("fallbackIntroductions","fallback introductions"),("referenceOnlyIntroductions","overview-only reference notes"),("disambiguations","disambiguation pages"),
                    ("uncertainPlacements","uncertain placements")]
            stats = [f"{pretty(counts[k])} {label}" for k,label in keys if k in counts]
            return f"The {'complete' if self.complete else 'partial'} map manifest records "+", ".join(stats)+"."
        if not self.corpus:
            return "Independent source-partition enrichment and sparse-evidence counts are pending."
        parts = self.corpus["parts"]
        label = "complete" if self.corpus.get("complete") else "partial"
        metrics = [("revision_matched","revision-matched enrichments"),("missing_leads","missing extracted introductions"),("uncertain","uncertain domain assignments")]
        stats = [f"{pretty(sum(p[k] for p in parts))} {name}" for k,name in metrics if all(k in p for p in parts)]
        return f"The {label} source inventory covers {len(parts)} of {self.corpus['expected_parts']} partitions. It records "+", ".join(stats)+"."

    def disambiguation_context(self):
        """Report the observed tag denominator separately from the full release's audited page count."""
        text = "Wikimedia excluded disambiguation pages from the topic model's training data. "
        if self.navigation_observation:
            group = self.navigation_observation["counts"]["publisher_disambiguation_category"]
            text += (f"In the first search shard, {pretty(group['records_with_article_topic_tag'])} of "
                     f"{pretty(group['records'])} records in the disambiguation category nevertheless carried topic tags. ")
        text += ("The pre-scoring amendment assigns these indexes a cited editorial home or files them under General reference. "
                 "The topic-only predictor abstains on them.")
        counts = self.full["counts"] if self.full else {}
        if "modelExcludedDisambiguations" in counts:
            text += (f" The release applied the rule to {pretty(counts['modelExcludedDisambiguations'])} pages. "
                     f"Of these, {pretty(counts['disambiguationsWithStoredTopics'])} carried upstream tags.")
        return text

    def field_rows(self):
        if not self.placement:
            return []
        rows = []
        for field, row in self.placement["perField"].items():
            n, rate = row["n"], row["combined"]
            measured = (row.get("agreement95") or {}).get("combined")
            if measured and all(v is not None for v in measured):
                interval = f"{pct(measured[0])} to {pct(measured[1])}"
            elif n:
                # Wilson score interval for a binomial fraction. The reference is
                # purposive, so this describes a hypothetical within-field resample.
                z = 1.959963984540054
                d = 1 + z*z/n
                center = (rate + z*z/(2*n))/d
                half = z*sqrt(rate*(1-rate)/n+z*z/(4*n*n))/d
                interval = f"{pct(max(0,center-half))} to {pct(min(1,center+half))}"
            else:
                interval = "no rows"
            rows.append([field, pretty(n), pct(rate), interval, pct(row["topicOnly"]), pct(row["shuffled"])])
        return rows

    def field_bands(self):
        if not self.placement:
            return []
        rows = []
        for name, stats in self.placement["perField"].items():
            limits = stats.get("agreement95")
            if not limits:
                continue
            row = [name,stats["n"]]
            for method in METHODS:
                b = limits.get(method)
                row.append(f"{pct(b[0])} to {pct(b[1])}" if b and all(v is not None for v in b) else "no rows")
            paired=stats.get("pairedDifference95")
            row.append(f"{100*paired[0]:+.2f} to {100*paired[1]:+.2f}" if paired and all(v is not None for v in paired) else "no rows")
            rows.append(row)
        return rows

    def interval_note(self):
        return ("The recorded per-field bootstrap intervals resample paired page outcomes within each frozen field. "
                "The accompanying experiment ledger lists intervals for all three methods and for the paired within-field difference."
                if self.field_bands() else "Wilson intervals describe a binomial resampling interpretation within each purposively selected field.")

    def placement_examples(self):
        if not self.placement:
            return []
        examples=self.placement.get('disagreementExamples')
        if examples is None:
            path=RESULTS/'placement-cases.json.gz'
            if not path.is_file():
                return []
            from knowledge_atlas.pack_evaluate import disagreement_examples
            with gzip.open(path,'rt',encoding='utf8') as stream:
                examples=disagreement_examples(json.load(stream))
        chosen = []
        for method in ('combined','topicOnly'):
            if method in examples['overall']:
                row=examples['overall'][method]['article']
                chosen.append((f"{row['title']} accepts {', '.join(row['accepted'])}. The combined method assigned {row['combined']} and topic-only assigned {row['topicOnly']}.",
                               f"https://en.wikipedia.org/w/index.php?oldid={row['rev']}"))
        return chosen


def label(drawing, x, y, value, size=9, color=INK, bold=False, align="start"):
    drawing.add(String(x, y, str(value), fontName="Helvetica-Bold" if bold else "Helvetica",
                       fontSize=size, fillColor=color, textAnchor=align))


def rule(drawing, x1, y1, x2, y2, color=GRID, weight=0.6):
    drawing.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=weight))


def architecture():
    d = Drawing(WIDTH, 188)
    columns = [(0, "Source"), (170, "Processing"), (340, "Reader or dataset")]
    rows = [
        ("Checksummed Wikipedia XML", "Page and revision IDs", "Cited article cards"),
        ("Subject outlines and topics", "Territory and coordinates", "PMTiles, search and browse"),
        ("Held-out editorial headings", "Paired method comparison", "Field scores and intervals"),
        ("Experiments and archives", "Models, controls and checks", "Interactive lessons"),
    ]
    tones = (TEAL, BLUE, RUST)
    for i, (x, name) in enumerate(columns):
        label(d, x+3, 173, name, 10, tones[i], True)
    for j, row in enumerate(rows):
        y = 131-37*j
        for i, value in enumerate(row):
            x = columns[i][0]
            d.add(Rect(x, y, 154, 27, rx=4, ry=4, fillColor=CREAM, strokeColor=GRID, strokeWidth=.5))
            d.add(Rect(x, y+3, 2.4, 21, fillColor=tones[i], strokeColor=None))
            label(d, x+8, y+10, value, 9.15)
            if i < 2:
                rule(d, x+155, y+13.5, x+168, y+13.5, FAINT, .8)
                rule(d, x+165, y+16, x+168, y+13.5, FAINT, .8)
                rule(d, x+165, y+11, x+168, y+13.5, FAINT, .8)
    return d


def induction_figure(e):
    d = Drawing(WIDTH, 172)
    label(d, 0, 158, "Probability of the expected next token (%)", 10, INK, True)
    series = list(CONDITIONS.items())
    cases = e.induction["cases"]
    ceiling = max(10, ceil(100*max(r["targetProbability"] for c in cases for r in c["responses"].values())/10)*10)
    left, right, bottom, top = 30, WIDTH-8, 37, 132
    for i in range(4):
        v = i*ceiling/3
        y = bottom + i*(top-bottom)/3
        rule(d, left, y, right, y)
        label(d, left-6, y-3, f"{v:g}", 8, FAINT, align="end")
    step = (right-left)/len(cases)
    bar = min(25, step/5.5)
    for i, case in enumerate(cases):
        center = left+(i+.5)*step
        for j, (key, _) in enumerate(series):
            value = case["responses"][key]["targetProbability"] * 100
            height = (top-bottom)*value/ceiling
            d.add(Rect(center+(j-1.5)*bar, bottom, bar-3, height, fillColor=(TEAL,RUST,BLUE)[j], strokeColor=None))
        label(d, center, 24, case["target"], 9, INK, True, "middle")
    for i, (_, name) in enumerate(series):
        x = 36+i*145
        d.add(Rect(x, 3, 11, 6, fillColor=(TEAL,RUST,BLUE)[i], strokeColor=None))
        label(d, x+16, 2, name, 8.5)
    return d


def detector_figure(e):
    d = Drawing(WIDTH, 151)
    label(d, 0, 137, "Filtered strain in units of 10^-21", 10, INK, True)
    tr = e.traces
    data = {}
    for key, values in tr["traces"].items():
        data[key] = [(t, v) for i, v in enumerate(values) if -100 <= (t := 1000*(tr["start"]+i/tr["rate"])) <= 100]
    bound = max(1, ceil(max(abs(v) for series in data.values() for _, v in series)))
    left, right = 70, WIDTH-10
    for i, (key, name, color) in enumerate((("H1","Hanford",TEAL),("L1","Livingston",RUST))):
        middle = 102-50*i
        label(d, 0, middle+4, name, 9, color, True)
        label(d, 0, middle-9, str(key), 8, FAINT)
        for tick in (-bound,0,bound):
            y = middle+18*tick/bound
            rule(d, left, y, right, y)
            label(d, left-6, y-3, str(tick), 7.5, FAINT, align="end")
        points = []
        for t, value in data[key]:
            points.extend([left+(t+100)/200*(right-left),middle+18*value/bound])
        d.add(PolyLine(points, strokeColor=color, strokeWidth=.95, fillColor=None))
        rule(d, (left+right)/2, middle-18, (left+right)/2, middle+18, BLUE, .5)
    for tick in (-100,-50,0,50,100):
        label(d, left+(tick+100)/200*(right-left), 19, tick, 8, FAINT, align="middle")
    label(d, (left+right)/2, 3, "Time relative to event reference (ms)", 8.5, INK, align="middle")
    return d


def placement_figure(e):
    """Render measured rates only. A missing result gets a textual state in the report."""
    if not e.placement:
        return None
    d = Drawing(WIDTH, 141)
    left, right = 155, WIDTH-29
    label(d, 0, 127, "Held-out agreement averaged equally across fields", 10, INK, True)
    for i, (key, name) in enumerate(METHODS.items()):
        y = 99-25*i
        label(d, 0, y-3, name)
        rule(d, left, y, right, y)
        p = e.placement["macro"][key]
        x = left+p*(right-left)
        tone = (TEAL,BLUE,RUST)[i]
        interval = e.placement.get("macro95", {}).get(key)
        if interval:
            lo, hi = (left + bound * (right-left) for bound in interval)
            rule(d,lo,y,hi,y,tone,2)
            for endpoint in (lo,hi):
                rule(d,endpoint,y-4,endpoint,y+4,tone,1.2)
        d.add(Circle(x, y, 3.3, fillColor=tone, strokeColor=None))
    for tick in (0,25,50,75,100):
        label(d, left+(right-left)*tick/100, 20, f"{tick}%", 8, FAINT, align="middle")
    if e.placement.get("macro95"):
        label(d, 0, 2, "Whiskers show the 95% stratified bootstrap interval for each estimate.", 8, FAINT)
    return d


def join_figure(runs):
    """Show the full observed range and median for each phase on a single zero-based axis."""
    phases=timing_ranges(runs)
    d=Drawing(WIDTH,166)
    left,span=131,315
    step=max(1,ceil(max(values[3] for _,values in phases)/4))
    axis_max=step*4
    label(d,0,152,"Elapsed minutes per article partition",10,INK,True)
    label(d,WIDTH,152,"Runs",8,FAINT,True,"end")
    for tick in range(5):
        x=left+span*tick/4
        rule(d,x,31,x,140)
        label(d,x,18,tick*step,8,FAINT,align="middle")
    for i,(phase,(n,low,middle,high)) in enumerate(phases):
        y=132-i*22
        start,mid,end=(left+span*x/axis_max for x in (low,middle,high))
        label(d,0,y-3,phase,9,INK,phase=="Complete join")
        rule(d,start,y,end,y,TEAL,2)
        for x in (start,end):
            rule(d,x,y-3.5,x,y+3.5,TEAL,1)
        d.add(Circle(mid,y,3.2,fillColor=BLUE,strokeColor=BLUE))
        label(d,WIDTH,y-3,n,9,INK,align="end")
    label(d,0,2,"Bars show observed minima and maxima. Dots mark medians.",8,FAINT)
    return d


def save_figures(e):
    FIGURES.mkdir(parents=True, exist_ok=True)
    figures = {"architecture": architecture(), "induction": induction_figure(e), "detectors": detector_figure(e)}
    measured = placement_figure(e)
    if measured:
        figures["placement"] = measured
    if e.joins:
        figures["source-joins"] = join_figure(e.joins)
    for name, drawing in figures.items():
        svg = renderSVG.drawToString(drawing)
        write(FIGURES/(name+".svg"),svg.decode("utf-8") if isinstance(svg,bytes) else svg)
    return figures


def review_text(e):
    return [
        ("Population and coverage", e.preview_status+" "+e.release_status+" Exact ID equality within a selected catalog cannot estimate completeness outside that catalog."),
        ("Reference leakage", "The evaluator drops direct layout seeds, merges redirect identities and accepts multiple reference homes. Outline links and Vital selections share Wikipedia editorial conventions. Agreement measures consistency with that reference."),
        ("Uncertainty", e.placement_status+" Equal field weights and page weights answer different questions. Purposive Vital Articles give little evidence about obscure pages. Sampling the sparse and multi-domain strata addresses different risks."),
        ("Model intervention", e.induction_status+" Selecting extreme heads on calibration guarantees a calibration contrast. Held-out vocabulary, a fixed prompt set and an intact/control comparison identify local effects. A weakest-head control leaves output magnitude and other head properties unmatched."),
        ("Historical information", "The GJP extractor restricts contributions to the first eligible archived forecast day, before suspension. It retains each participant's latest response on that day. Closure and outcomes enter scoring after the probability is fixed. The three selected questions are unsuitable for an overall skill estimate."),
        ("Measurement and simulation", "The detector figure preserves clocks, scale and polarity. Filtering changes waveform appearance. The TD model and mouse axon fluorescence have distinct units and time courses. Conditional energy pathways carry assumptions and horizons."),
        ("Software versus learning", e.browser_status+" Browser assertions measure access, controls and evidence presentation. A learner study with independent participants and defined outcomes would be required to estimate comprehension."),
        ("Operations and access", "The public probe requests small byte ranges from the published origin. Coverage fingerprints, URL checks and quantitative learning outcomes have different units. Textual links and subject labels do not independently establish causation."),
    ]


def make_results(e):
    rows = e.coverage_rows()
    source_keys = ("input_ledger","xml_census") if e.census else ("input_ledger",)
    placement_view = ""
    if e.placement:
        placement_view = ("\n\n" + md_table(["Placement method", "Mean across fields (95% interval)", "Mean across pages"], e.placement_rows())
                          + "\n\n"+e.field_changes()+" "+links("placement")
                          + "\n\n![Held-out agreement across fields with bootstrap confidence intervals]"
                            "(https://raw.githubusercontent.com/BurnyCoder/visual-map-of-all-human-knowledge/main/docs/figures/placement.svg)")
        if e.review:
            placement_view += "\n\n"+e.audit_status()+f" [Individual readings and citations]({repo('reports/experiments/placement/qualitative.md')})"
    text = (f"{e.preview_status} {e.release_status} {e.browser_status} {e.navigation_status} "
            + links("pack", "browser","navigation") + "\n\n"
            + md_table(["Release","Input IDs","Cards","Search","Browse","Map points"],rows)
            + ("\n\n"+e.acquisition_status+" "+links(*source_keys) if e.inputs else "")
            + ("\n\n"+join_time_note(e.joins)+f" [Phase timings and storage conditions]({repo('reports/experiments/storage/experiment.md')})" if e.joins else "")
            + "\n\n"+e.placement_status+" "+links("protocol","placement")+placement_view+"\n\n"
            +e.induction_status+" "+links("replay","circuit")+"\n\n"
            +md_table(["Expected token",*CONDITIONS.values(),"Selected minus intact (pp)"],e.intervention_rows())
            +"\n\n"+e.rank_example+" "+links("replay"))
    return text+"\n"


def build_markdown(e, edition):
    """Generate the README fragment, auditable case tables and bounded interpretations."""
    results = make_results(e)
    write(REPORTS / "generated-results.md", results)
    case_header = ["Expected token", *CONDITIONS.values(), "Selected minus intact (pp)"]
    forecast_header = ["Question", "Issue date", "Archive closure", "Mean P(yes)", "Outcome", "Binary Brier"]
    case_table = md_table(case_header, e.intervention_rows())
    forecast_table = md_table(forecast_header, e.forecast_rows())
    p_table = md_table(["Method", "Mean across fields", "Mean across pages"], e.placement_rows())
    d = e.induction
    scores = d["calibrationScores"]
    select_text = (f"Layer {d['layer']}, head {d['selectionHead']} had the highest mean attention to the earlier follower "
                   f"({scores[d['selectionHead']]:.5f}). Head {d['controlHead']} had the lowest ({scores[d['controlHead']]:.5f}). "
                   f"The calibration uses {d['calibrationExamples']} repeated sequences of length {d['calibrationPatternLength']} before repetition, "
                   f"with seed {d['selectionSeed']}.")
    n_http = sum(bool(x["tileContainsTitle"]) for x in e.http["cases"])
    n_range = sum(row["status"]==206 for row in e.http["ranges"])
    http_text = (f"The published probe on {e.http['checkedAt'][:10]} matched {n_http} of {len(e.http['cases'])} "
                 f"queried titles in their archived map tiles. {n_range} of {len(e.http['ranges'])} recorded byte-range requests returned HTTP 206. "
                 f"The probed release version is `{e.http['version']}`.")
    if e.http.get("familyCases"):
        http_text += f" The probe checked {len(e.http['familyCases'])} reverse links against their source revisions and canonical targets."
    tile_receipt = RESULTS / "tile-browser.json"
    if tile_receipt.is_file():
        tile_checks=read(tile_receipt)["cases"]
        http_text += f" With Twill withheld from the bundled catalog, {sum(c['status']=='pass' for c in tile_checks)} of {len(tile_checks)} browser viewports opened its card from a rendered tile."
        crowded=[c['overlap'] for c in tile_checks if 'overlap' in c]
        if crowded:
            resolved=sum(row['selected'] in row['ids'] and row['selected']!=row['top'] for row in crowded)
            http_text += f" In {resolved} of {len(crowded)} overlapping-pin tests the reader opened an article beneath the top pin."
    ref_text = (f"The frozen extraction contains {pretty(e.ref['entries'])} source entries from {len(e.ref['sources'])} subject lists, "
                f"with {e.ref['unparsed']} unparsed numbered lines. The final comparison first resolves pages, deduplicates identities and excludes layout seeds."
                if e.ref else "The frozen reference summary is pending.")
    field_table = md_table(["Field","Pages","Combined","95% interval for combined","Topic only","Shuffled"], e.field_rows()) if e.placement else ""
    bands = e.field_bands()
    if bands:
        field_table += "\n\n"+md_table(["Field","Pages","Combined 95%","Topic-only 95%","Shuffled 95%","Paired difference 95% (pp)"],bands)
    examples = " ".join(f"{text} [Revision]({link})" for text,link in e.placement_examples())
    neutral = (.5-0)**2
    cmp = sum((row['p']-row['outcome'])**2 < neutral for row in e.forecasts)
    scoring_note = (f"The archived mean beat an illustrative 50% probability on {cmp} of {len(e.forecasts)} cases. "
                    f"The comparator scores {neutral:.2f} for either binary outcome. The selected questions cannot estimate tournament-wide skill.")
    ledger = {
        "inventory": ("Release inventory and delivery",
           e.preview_status+" "+e.release_status+" "+links("pack","store")+"\n\n"
           +md_table(["Build","Input","Cards","Search","Browse","Tiles"],e.coverage_rows())+"\n\n"+http_text+" "+links("http")+"\n\n"+e.source_quality()+" "+links("pack")
           +"\n\n"+e.disambiguation_context()+" "+links("modelcard","disambiguation_rule","disambiguation_observation"),
           "An ID census establishes that each article in the tested input reaches each destination. The editorial catalog was chosen to illustrate routes. Its scientific denominator is the catalog itself. "+links("protocol","pack")),
        "placement": ("Held-out placement and sparse-page audit",
           ref_text+" "+links("vital","crosswalk")+"\n\n"+e.placement_status+" "+links("protocol","placement")+"\n\n"+p_table
           +("\n\n"+field_table+"\n\n"+e.interval_note()+" The preregistered inference uses the paired bootstrap on the overall difference." if field_table else "")
           +("\n\n"+examples if examples else "")+"\n\n"+e.audit_status(),
           "Home territory is an editorial classification. Multiple accepted homes allow a partial representation of cross-field topics. Choosing the lowest page ID within each discordant direction makes displayed examples reproducible. The fixed-seed permutation retains the overall frequency of predicted homes. "+links("topics","crosswalk","placement")),
        "intervention": ("Transformer copying intervention",
           select_text+" "+links("circuit","checkpoint","inference")+"\n\n"+case_table+"\n\n"+e.induction_status+" "+e.rank_example+" "+links("replay"),
           "The calibration/test token-overlap guard detected a shared token in the initial procedure. The corrected run excludes all evaluation-vocabulary IDs before calibration. The source was published before inference resumed. Zeroing a head's vector at the final query measures its conditional contribution on that fixed input. The weakest induction-score control is unmatched on magnitude and other functions. "+links("inference","replay")),
        "lesson-evidence": ("Archived forecasts, recorded signals and interfaces",
           e.browser_status+" "+links("browser")+"\n\n"+e.detector_status+" "+links("gwosc","ligo")+"\n\n"+forecast_table+"\n\n"+scoring_note+" "+links("gjp","lessons"),
           "A probability issued before closure can be evaluated after resolution. A conditional pathway fixes assumptions and a horizon. A mouse axon fluorescence trace, a numerical prediction-error diagram and a simultaneous detector trace each have different units and supporting evidence. Browser completion measures access to these distinctions. "+links("reward","td","ar6","lessons")),
    }
    if e.joins:
        rows=[[pretty(r['partition']),pretty(r['articles']),*[f"{r[key]/60:.2f}" if key in r else '—' for _,key in PHASES]] for r in e.joins]
        timing=join_time_note(e.joins)+" Groups differ in article count, source size and concurrent disk activity. Several workers ran at the same time."
        method=("The worker copied the XML database and the matching search extracts to the SSD, joined exact article revisions, and copied the result back to the bulk drive. It compared the source and output ID digests and reread the transferred bytes for a checksum. Durations are elapsed minutes. An em dash marks an unrecorded phase. "
                +links('join_times','join_method')+"\n\n![Observed phase durations in minutes](../../../docs/figures/source-joins.svg)\n\n"
                +md_table(['First page ID','Articles',*[name+' (min)' for name,_ in PHASES]],rows))
        ledger['storage']=("Building and verifying article partitions",method,timing+" Estimating a storage-device effect would require matched inputs and controlled load. "+links('join_times','handoff'))
    if e.pack_trials:
        ledger['packing-slice']=mechanical_experiment(e.pack_trials)
    table = []
    for slug, (name, method, learning) in ledger.items():
        write(REPORTS / "experiments" / slug / "experiment.md", f"# {name}\n\n{edition.isoformat()}\n\n{method}\n")
        write(REPORTS / "experiments" / slug / "learnings.md", f"# {name}\n\n{learning}\n")
        table.append([f"[{name}]({slug}/experiment.md)",f"[Interpretation]({slug}/learnings.md)"])
    if (RESULTS/'navigation-index-benchmark.json').is_file():
        write_navigation_index_report(ROOT,location=REPORTS/'experiments/navigation-index')
        table.append(['[Finding navigation pages](navigation-index/experiment.md)','[Interpretation](navigation-index/learnings.md)'])
    if e.review:
        detail = [[c["stratum"],f"[{c['title']}]({c['source']})",c["domain"],c["judgment"],c.get("alternateHome") or "—",
                   c.get("unsupportedRelation") or "—",yes_no_flag(c.get("missingSource")),c["evidence"]] for c in e.review["cases"]]
        audit_header = ["Stratum","Sampled","Supported","Plausible","Misplaced","Abstained","Insufficient evidence","Unsupported relations","Missing sources"]
        content = ("# Article-level review\n\n"+e.audit_status()+"\n\n"+md_table(audit_header,e.audit_rows())
                   +"\n\nJudgments are a single AI-assisted descriptive review. The strata overlap and do not estimate population prevalence. "
                   +f"[Source records]({repo('results/qualitative-review.json')})\n\n"+md_table(
                   ["Stratum","Page and revision","Home","Judgment","Alternate home","Unsupported relationship","Missing source","Reading"],detail))
        write(REPORTS/"experiments/placement/qualitative.md",content+"\n")
    write(REPORTS / "experiments/experiments.md", "# Experiment ledger\n\n"+md_table(["Experiment","What the evidence supports"],table)
          +"\n\nThe placement estimator combines precomputed Wikimedia labels and outline evidence. The transformer intervention reuses fixed weights. The browser and delivery checks exercise saved artifacts. These runs have no optimization loss curve. "+links("protocol","inference","browser")+"\n")
    write(REPORTS / "experiments/learnings.md", "# Findings and limits\n\n"+"\n\n".join(f"**{name}.** {body}" for name,body in [
        ("Catalog",e.preview_status+" "+e.release_status+" "+links("pack")),
        ("Placement",e.placement_status+" "+links("placement")),
        ("Intervention",e.rank_example+" "+links("replay")),
        ("Archived forecasts",scoring_note+" "+links("gjp")),
        ("Interface",e.browser_status+" "+links("browser"))])+"\n")
    citations = [("pack","export"),("crosswalk","placement"),("protocol","limitations"),("circuit","replay"),
                 ("gjp","lessons"),("gwosc","reward","ar6"),("browser","protocol"),("http","map")]
    notes = [f"## {name}\n\n{body} {links(*keys)}" for (name,body), keys in zip(review_text(e),citations)]
    write(REPORTS / "reviews/methods.md",f"# Methods review\n\n{edition.isoformat()} · Internal review of saved study artifacts.\n\n"+"\n\n".join(notes)+"\n")
    summary = (f"# Atlas of Human Knowledge\n\n{edition.isoformat()} · Results for the {e.snapshot} English Wikipedia edition.\n\n"
               + results+"\n## Intervention evidence\n\n"+select_text+" "+links("inference","replay")
               +"\n\n## Placement study\n\n"+ref_text+" "+links("crosswalk","vital")
               +("" if e.placement else "\n\n"+p_table)+"\n\n"+e.audit_status()+"\n\n## Data delivery\n\n"+http_text+" "+links("http")
               +"\n\n[Technical paper](paper.pdf) · [Experiment ledger](experiments/experiments.md) · [Methods review](reviews/methods.md) · [Reproduction](../docs/reproduction.md)\n")
    write(REPORTS / "summary.md", summary)
    return results, select_text, ref_text, scoring_note, http_text


def yes_no_flag(value):
    return "yes" if value else "no"


class Paper:
    """Draw accessible vector plots, text with live citations, and repeatable page furniture."""

    def __init__(self, path, edition, snapshot):
        import reportlab
        font_path = Path(reportlab.__file__).parent/"fonts"
        for name, filename in (("AtlasSans","Vera.ttf"),("AtlasSansBold","VeraBd.ttf")):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(font_path/filename)))
        self.canvas = Canvas(str(path),pagesize=A4,pageCompression=1,invariant=1)
        self.canvas.setAuthor("Libor “Burny” Burian")
        self.canvas.setCreator("Atlas of Human Knowledge · reproducible report generator")
        self.canvas.setDateFormatter(lambda *_: edition.strftime("D:%Y%m%d000000Z"))
        self.canvas.setTitle("Atlas of Human Knowledge | Reproducible map and evidence study")
        self.canvas.setSubject(f"English Wikipedia, {snapshot}. Study results as of {edition.isoformat()}.")
        self.edition, self.snapshot = edition, snapshot
        self.page_no = 0

    def page(self, section):
        if self.page_no:
            self.canvas.showPage()
        self.page_no += 1
        c = self.canvas
        c.setFillColor(TEAL); c.setFont("AtlasSansBold",8)
        c.drawString(MARGIN,PAPER_H-31,"ATLAS OF HUMAN KNOWLEDGE")
        c.setFillColor(FAINT); c.setFont("AtlasSans",8)
        c.drawRightString(PAPER_W-MARGIN,PAPER_H-31,section)
        c.setStrokeColor(GRID); c.line(MARGIN,PAPER_H-40,PAPER_W-MARGIN,PAPER_H-40)
        c.line(MARGIN,35,PAPER_W-MARGIN,35)
        c.setFillColor(FAINT); c.setFont("AtlasSans",7.5)
        c.drawString(MARGIN,21,f"Libor “Burny” Burian  ·  {self.edition.isoformat()}  ·  Snapshot {self.snapshot}")
        c.drawRightString(PAPER_W-MARGIN,21,str(self.page_no))
        self.y = PAPER_H-62

    def reserve(self, height):
        if self.y-height < 49:
            raise ValueError(f"Content exceeds the layout on page {self.page_no} by {49-(self.y-height):.1f} points")
        self.y -= height

    def para(self, text, keys=(), font="AtlasSans", size=9.9, leading=15.1, gap=9, color=INK):
        atoms = escape(text)
        if keys:
            for key in keys:
                name, url = SOURCES[key]
                atoms += f' <link href="{escape(url)}" color="#196d61">[{escape(name)}]</link>'
        self.paragraph_markup(atoms,font,size,leading,gap,color)

    def paragraph_markup(self, markup, font="AtlasSans", size=9.9, leading=15.1, gap=9, color=INK):
        style=ParagraphStyle("body",fontName=font,fontSize=size,leading=leading,textColor=color,allowWidows=0)
        p=Paragraph(markup,style); _, height=p.wrap(WIDTH,1000)
        self.reserve(height);p.drawOn(self.canvas,MARGIN,self.y);self.y-=gap

    def title(self, text):
        self.para(text,font="Times-Bold",size=29,leading=33,gap=13)

    def heading(self,text):
        self.para(text,font="AtlasSansBold",size=12.3,leading=16,gap=4,color=TEAL)

    def cap(self, text, keys=()):
        self.para(text,keys,size=8.0,leading=11.2,gap=10,color=FAINT)

    def figure(self, drawing):
        self.reserve(drawing.height)
        renderPDF.draw(drawing,self.canvas,MARGIN,self.y)
        self.y-=5

    def table(self, header, rows, widths, font=8.2):
        cellstyle = ParagraphStyle("table",fontName="AtlasSans",fontSize=font,leading=font+3.3,textColor=INK)
        headstyle = ParagraphStyle("head",parent=cellstyle,fontName="AtlasSansBold",textColor=colors.white)
        cells = [[Paragraph(escape(str(c)),headstyle if i==0 else cellstyle) for c in r] for i,r in enumerate([header,*rows])]
        t = Table(cells,colWidths=widths,hAlign="LEFT",repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),TEAL),("VALIGN",(0,0),(-1,-1),"MIDDLE"),
                              ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,CREAM]),
                              ("LEFTPADDING",(0,0),(-1,-1),6),("RIGHTPADDING",(0,0),(-1,-1),5),
                              ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
        _, h=t.wrap(WIDTH,1000);self.reserve(h);t.drawOn(self.canvas,MARGIN,self.y);self.y-=10


def build_paper(e, edition, figures, rendered):
    """The narrative pages share the same evidence object as the public Markdown tables."""
    with atomic_output(REPORTS/"paper.pdf") as path:
        return draw_paper(path,e,edition,figures,rendered)


def draw_paper(path, e, edition, figures, rendered):
    _, selection, reference, scoring, http_text = rendered
    p = Paper(path, edition, e.snapshot)
    p.page("Research report")
    p.title("Atlas of Human Knowledge")
    p.para("A dated map of English Wikipedia with traceable routes from subjects to evidence",
           font="Times-Roman",size=17,leading=21,gap=12,color=FAINT)
    p.para(f"Libor “Burny” Burian  ·  {edition.strftime('%B %d, %Y')}",font="AtlasSansBold",size=10,gap=18)
    p.heading("Abstract")
    p.para(f"The atlas lets a reader zoom through {e.subjects} subject territories, revisit a page by its stable identity, "
           f"and explore {len(e.wiki)} worked examples across {e.routes} specialist routes. We test whether every input page "
           "reaches all published destinations and whether a placement rule agrees with independently held-out editorial assignments. "
           +e.preview_status+" "+e.release_status+" "+e.placement_status,("outline","protocol","pack"))
    p.heading("Contribution and context")
    p.para("Cartograph demonstrated thematic navigation using semantic relationships. Wikimedia's topic classifier uses links to predict several labels per article. "
           "This atlas joins a dated article inventory, deterministic map positions, revision-cited explanations and source-based experiments. Its navigation question is whether a reader can follow a concept from an overview to an inspectable piece of evidence and find the same article again.",("cartograph","topics","permanent"))
    p.figure(figures["architecture"])
    p.cap("Figure 1. Data paths in the atlas. A canonical page ID joins the first two rows. The held-out comparison reads emitted choices and frozen reference labels. Original study data and their processing remain separately identifiable in each lesson.",("store","lessons"))

    p.page("Population, identity and delivery")
    p.title("What the map covers")
    p.heading("Population and identity")
    p.para(f"The target population is the public article namespace in the {e.snapshot} English Wikipedia export. The inventory retains lists and disambiguation pages. "
           "A nonredirect page contributes one canonical ID. A redirect supplies an alternative search title when its chain resolves. A revision ID identifies the cited historical text. "
           "The snapshot represents English Wikipedia's editorial coverage at that date.",("export","permanent","protocol"))
    p.table(["Release","Input IDs","Cards","Search","Browse","Map points"],e.coverage_rows(),[111,75,73,73,73,91])
    caption = ("Table 1. Counts are distinct canonical IDs read back from maximum-zoom tiles, article cards, "
               "the title index and the text outline. The audit checks identities, titles, territories and encoded coordinates.")
    if e.complete and e.full["coverage"].get("revisionPairs", {}).get("verified"):
        caption += " Every published card also matched its source page and revision pair."
    p.cap(caption,("pack","store"))
    if e.inputs:
        p.cap(e.acquisition_status,("input_ledger","xml_census") if e.census else ("input_ledger",))
    if e.corpus or (e.full and "revisionMatches" in e.full["counts"]):
        p.cap(e.source_quality(),("pack",))
    if e.preview and not e.complete:
        c = e.preview["counts"]
        p.para(f"The editorial version {e.preview['version']} includes {pretty(c['aliasesResolved'])} resolved alternate titles "
               f"and {pretty(c['aliasesUnresolved'])} unresolved redirects. Its expected inventory comes from selected revision-pinned articles.",("pack",))
    p.heading("What was actually reachable")
    p.para(http_text.replace("`",""),("http","tile_ui"))
    example = next((r for r in e.http["cases"] if r["title"]=="Twill"), None)
    if example:
        p.paragraph_markup(f'Following Culture, Textile arts, Weaving and Twill reaches page {example["id"]}. The probed tile contains that title in the {escape(example["domain"])} territory. The saved page revision is <link color="#196d61" href="{escape(example["source"])}">{example["revision"]}</link>.')
    p.para(e.navigation_status,("navigation",))
    p.heading("Coordinate interpretation")
    p.para("Territory shapes support navigation. An anchor has an assigned location, and other articles receive stable coordinates within a region. Distance between two points is insufficient evidence of a factual relationship. Named bridges expose a source and explanation.",("store","outline"))

    p.page("Placement hypothesis and controls")
    p.title("Where does an article belong?")
    p.para("The primary hypothesis is that adding outline and article-link evidence improves agreement with held-out editorial groupings. The comparison freezes a crosswalk from Vital Article headings to accepted territories. Each page can have several accepted homes. Uncertain predictions count as disagreement.",("protocol","vital","crosswalk"))
    p.heading("Predictors and control")
    p.para("The combined method takes direct outline membership when available. For other pages it adds weighted votes from links to unambiguous outline anchors to mapped Wikimedia topic scores. The topic-only ablation omits outline evidence. A fixed-seed permutation reassigns combined-method outputs across the same evaluation IDs, preserving their overall domain frequencies.",("modelcard","placement"))
    p.para(reference,("crosswalk","pack"))
    p.table(["Placement method","Mean across fields","Mean across pages"],e.placement_rows(),[213,144,139])
    p.cap("Table 2. The primary estimator weights each nonempty field equally. The secondary estimator weights each eligible page equally. Direct layout seeds and unresolved titles are excluded. A page with several source fields is counted once, in the alphabetically first field, while retaining every accepted home.",("protocol","placement"))
    p.para(e.placement_status,("placement",))
    p.heading("Uncertainty and audit")
    p.para("The paired bootstrap resamples whole page outcomes within each field. A positive lower endpoint of the 95% interval supports a gain on this reference. An upper endpoint at or below zero falsifies a positive gain. Otherwise the result is inconclusive. Shared Wikipedia editorial conventions limit external validity. "+e.audit_status(),("protocol","placement"))
    if e.placement:
        p.page("Field estimates and disagreements")
        p.title("Agreement by reference field")
        p.figure(figures["placement"])
        p.table(["Field","Pages","Combined","95% interval","Topic only","Shuffled"],e.field_rows(),
                [111,48,70,133,71,63],font=7.5)
        p.cap("Table 3. "+e.interval_note()+" The primary paired interval for the difference appears on the preceding page. Vital Articles are a purposively edited list.",("vital","placement"))
        p.para(f"The reference-to-page join excluded {pretty(sum(e.placement['exclusions'].values()))} entries. "
               +", ".join(f"{k}: {pretty(v)}" for k,v in e.placement['exclusions'].items())+".",("placement",))
        for text, url in e.placement_examples():
            p.paragraph_markup(escape(text)+f' <link color="#196d61" href="{escape(url)}">[Article revision]</link>')
        p.cap("Displayed disagreements are selected by lowest canonical ID in each discordant direction.")
    if e.review:
        p.page("Qualitative audit")
        p.title("Sparse and cross-field evidence")
        p.para(e.audit_status(),("protocol","placement"))
        p.table(["Stratum","n","Supported","Plausible","Misplaced","Abstained","Insufficient","Relation issues","Missing source"],
                e.audit_rows(),[70,25,59,53,55,50,57,67,60],font=6.9)
        p.cap("The single AI-assisted review reads the pinned page and the assignment evidence. A plausible second home is recorded separately. The strata overlap. A missing source and an unsupported relationship are independent flags.")
        for judgment in ("misplaced","insufficient-evidence","supported"):
            candidates=[c for c in e.review["cases"] if c["judgment"]==judgment]
            if candidates:
                chosen=min(candidates,key=lambda c:(c["id"],c["stratum"]))
                p.heading(chosen["title"]+" · "+judgment)
                p.paragraph_markup(escape(chosen["evidence"])+f' <link color="#196d61" href="{escape(chosen["source"])}">[Pinned article]</link>')
        p.paragraph_markup(f'All judgments, alternate homes and flags are available in the <link color="#196d61" href="{repo("reports/experiments/placement/qualitative.md")}">article-level audit</link>.')

    p.page("A causal intervention in a fixed model")
    p.title("What makes a transformer copy?")
    p.para("After a sequence begins repeating, a model may put weight on the token that followed the earlier occurrence. "
           "For each fixed prompt we ask how much of that expected continuation's probability depends on one attention head. The experiment uses a trained, two-layer attention-only checkpoint.",("circuit","checkpoint"))
    p.para(selection+" Calibration excludes every held-out token ID. The selection score is an average attention weight. Choosing its extremes makes the calibration contrast true by construction.",("inference",))
    p.figure(figures["induction"])
    p.cap("Figure 2. Probability assigned to the expected continuation after the repeated prefix. The full model, selected-head ablation and weakest-score control all see identical tokens. Prompt words underneath the bars identify the expected continuation.",("replay",))
    p.table(["Expected token","Intact","Selected off","Control off","Change, pp"],e.intervention_rows(),
            [121,88,99,99,89])
    p.cap("The final column is selected-off minus intact in percentage points. A hook zeros only that head's final-query context vector before the output projection. These deterministic, named examples have no population confidence interval.",("inference","replay"))
    p.heading("A change in rank can hide a loss in probability")
    p.para(e.induction_status+" "+e.rank_example,("replay",))
    p.cap("The control head is selected by minimum calibration score. It differs from the selected head in other properties as well. These fixed examples establish local causal effects on the tested prompts.")

    p.page("Observation, forecasting and simulation")
    p.title("From a chart to the underlying data")
    p.heading("Two detectors at the same GPS time")
    p.figure(figures["detectors"])
    p.cap("Figure 3. Measured GW150914 strain from Hanford and Livingston in equal time windows and at a common amplitude scale. The extractor uses a 35–250 Hz zero-phase bandpass and polyphase resampling. The native detector polarity and relative timing are preserved.",("gwosc","ligo"))
    p.para(e.detector_status+" The plotted interval shows local structure and noise. Discovery significance comes from the published detection analysis.",("gwosc","ligo"))
    p.heading("Scoring a forecast after it resolves")
    p.table(["Question","Issued","Closed","P(yes)","Result","Brier"],e.forecast_rows(),[149,84,84,55,58,66],font=7.8)
    p.cap("The aggregate is the mean of the latest probability per forecaster on the first eligible recorded day before suspension. The archive supplies the closure date and outcome. The binary Brier score is the squared distance between the probability and the observed 0 or 1. Lower is better.",("gjp","brier"))
    p.para(scoring,("gjp",))
    p.heading("Conditional results")
    scenario=e.scenarios[0]
    p.para(f"The scenario explorer compares world energy and emissions in {len(e.scenarios)} named {scenario['model']} runs. "
           "Each trace depends on policy and budget assumptions. A separate lesson compares an event-time reward-error simulation with recorded mouse dopamine-axon calcium and licking. The simulated error and measured fluorescence have different units.",("ar6","reward","td"))

    p.page("Discussion, reproducibility and disclosure")
    p.title("What a successful check establishes")
    p.heading("Interface evidence")
    p.para(e.browser_status+" Tests follow the actual atlas library, change controls, open evidence and return through navigation. For timed color naming they complete a balanced session. A browser pass measures implemented behavior. The study has no measure of learner comprehension, time to mastery or human navigational preference.",("browser","lessons"))
    p.heading("Coverage and validity")
    p.para("Editorial examples and the full input census have different denominators. A complete ID census establishes technical reachability. A held-out assignment comparison measures agreement with particular editorial groupings. A sparse-article audit inspects whether the displayed evidence explains a choice. Each result answers a separate question.",("protocol","store","limitations"))
    p.para(e.disambiguation_context(),("modelcard","disambiguation_rule","disambiguation_observation"))
    p.heading("Reproduction and access")
    p.para("The report generator reads the versioned audit manifests, browser logs and lesson records. It redraws every figure and recomputes the tables without calling the model. The project documents checksum verification, checkpointed corpus extraction, range packs and pinned study inputs. Article text credits Wikipedia contributors and links to each revision. Third-party empirical figures and excerpts retain source-specific attribution.",("store","lessons","reuse"))
    p.paragraph_markup(f'<link color="#196d61" href="{SITE}">Open the atlas</link>  ·  <link color="#196d61" href="{HUB}">Versioned dataset</link>  ·  <link color="#196d61" href="{repo("docs/reproduction.md")}">Reproduction steps</link>  ·  <link color="#196d61" href="{repo("reports/reviews/methods.md")}">Internal methods review</link>')
    p.heading("Conclusion")
    p.para("Readers can inspect the identity and revision behind an article and alter the inputs of source-linked examples. Publishing the denominators and the conditional results makes it possible to distinguish a functioning route from a tested scientific explanation.",("pack","browser","replay"))
    p.heading("Implications for study design")
    p.para("A subsequent navigation study could compare time to a specified revision and the accuracy of explaining a relationship, with randomized interface order and the same prompts across conditions. This would test whether spatial landmarks and source passages help readers complete those tasks.",("protocol","cartograph"))
    if e.joins:
        p.page("Appendix · build measurements")
        p.title("How long a verified article join took")
        p.para("Each worker read an XML partition and its search records, joined matching page and revision IDs on the workspace drive, and transferred its verified output back to bulk storage. The timing receipt records a monotonic elapsed duration and a UTC completion time. Individual rows and source digests are available in the experiment ledger.",("join_method","join_times"))
        p.figure(figures['source-joins'])
        p.cap("Figure A1. Each bar spans the observed run times of one phase. The first group's independent census ran separately from its timed join. The complete-join interval includes all time measured by the worker.",('join_times',))
        times=[[name,str(n),f'{low:.2f}',f'{middle:.2f}',f'{high:.2f}'] for name,(n,low,middle,high) in timing_ranges(e.joins)]
        p.table(['Phase','Runs','Min (min)','Median (min)','Max (min)'],times,[172,55,84,98,87])
        p.heading("Interpreting the variation")
        p.para("The original bulk-disk workers were observed during their intermediate SQLite lookups. The handoff retained those temporary files and checked the source ledger. Group sizes and simultaneous disk activity varied across the completed SSD-assisted runs. Estimating a storage-device effect would require matched inputs and controlled load. End-to-end release time also includes map construction, artifact audits and publication.",('handoff','join_times'))
        if e.pack_trials:
            first,repeat=e.pack_trials
            p.heading("Packing a source slice")
            p.para(f"On the SSD, building and verifying an atlas of {pretty(repeat['counts']['articles'])} selected articles took {first['total']['wallSeconds']:.2f} seconds on the first run and {repeat['total']['wallSeconds']:.2f} seconds on a repeat with the published procedure. The full corpus has a different redirect mix and requires external sorting, bulk storage and public delivery.",('pack_trial','pack_warmup','pack_repeat'),size=9.1,leading=13)
    p.page("Appendix · source trail")
    p.title("Tracing an example to its source")
    p.para("Each route below links to the pinned Wikipedia revision for an example used in the lessons. The application adds the original experiment, mathematical argument or archive whenever a stronger claim requires it.",("lessons","models","permanent"))
    sample_ids = {"stem":"bayes","ai":"attention","philosophy":"gettier","intelligence":"induction",
                  "physics":"ligo","mathematics":"fluid","futurology":"forecast"}
    route_rows = [[e.catalog["routes"][key]["title"],e.route_counts[key],e.wiki[article]["title"],e.wiki[article]["revision"]] for key,article in sample_ids.items()]
    p.table(["Route","Lessons","Example article","Revision"],route_rows,[132,60,210,94],font=8)
    linked_examples = [f'<link color="#196d61" href="{escape(e.wiki[x]["url"])}">{escape(e.wiki[x]["title"])}</link>' for x in sample_ids.values()]
    p.paragraph_markup("Historical article links  ·  "+"  ·  ".join(linked_examples),size=8.5,leading=12,gap=16)
    p.heading("Checking a study record")
    p.para("The replay stores the tokenizer revision, input IDs, prompt, calibration scores, chosen heads, target probabilities and top-token identities. In each selected forecast, the browser displays the original wording and resolution rule before revealing the recorded outcome. The detector file preserves immutable input URLs and hashes alongside the derived samples.",("replay","lessons","gwosc","gjp"))
    p.heading("Rerunning the report")
    p.para("Run uv run python scripts/report_atlas.py in the checkout. Supply --date and the documented bulk directory to repeat a dated edition. The generator reads current complete artifacts when they exist and otherwise reuses the small evidence manifests packaged with the report. The study ledger preserves the status of unmeasured outcomes.",("pack","protocol"))
    # Keep the requested disclosure at the end of the paper, below the scientific conclusions.
    p.y = min(p.y, 136)
    p.heading("AI authorship statement")
    p.para("Codex wrote this codebase and paper. A human provided the exact specification that Codex executed. Human cleanup and rewriting are in progress.",size=9.2,leading=13.4,gap=0)
    p.canvas.showPage();p.canvas.save()
    return p.page_no


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root",type=Path,default=Path("D:/AI/knowledge-atlas-20261101"),
                        help="Bulk project directory. Saved report evidence is used when it is absent.")
    parser.add_argument("--date",type=date.fromisoformat,default=date.today(),help="ISO date printed in the paper.")
    parser.add_argument("--sync-readme",action="store_true",help="Update the measured sections in the README and Hugging Face dataset card.")
    args=parser.parse_args()
    evidence=Evidence(args.data_root)
    rendered=build_markdown(evidence,args.date)
    figures=save_figures(evidence)
    pages=build_paper(evidence,args.date,figures,rendered)
    if args.sync_readme:
        replace_measured_section(ROOT/"README.md", "atlas-results", rendered[0])
        replace_measured_section(ROOT/"docs/dataset-card.md", "atlas-edition", evidence.dataset_edition())
    print(f"{args.date.isoformat()} | Wrote {pages} PDF pages, {len(figures)} source-linked figures, study tables and experiment records.")


if __name__=="__main__":
    main()
