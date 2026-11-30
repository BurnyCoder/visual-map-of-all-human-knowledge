"""Exercise the populated report layout before or after the full data release."""
from copy import deepcopy
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import report_atlas as report


def test_report_text_matches_git_archive_bytes_even_after_windows_checkout(tmp_path):
    output = tmp_path / "summary.md"
    output.write_bytes(b"Title\r\n\r\nA finding.\r\n")
    report.write(output, "Title\n\nA finding.\n")
    assert output.read_bytes() == b"Title\n\nA finding.\n"


def test_packing_comparison_requires_identical_audited_inputs(tmp_path):
    import json
    import pytest
    original={'sourceSha256':'pinned','selection':{'pages':2},'releaseVersion':'trial',
              'levelOfDetail':10,'counts':{'articles':2},'coverage':{'artifactPass':True}}
    first=tmp_path/'pack-mechanical-slice-prepublication.json'
    repeated=tmp_path/'pack-mechanical-slice.json'
    first.write_text(json.dumps(original),encoding='utf8')
    assert report.read_pack_trials(tmp_path) is None
    repeated.write_text(first.read_text(encoding='utf8'),encoding='utf8')
    assert report.read_pack_trials(tmp_path)==(original,original)
    repeated.write_text(json.dumps(dict(original,sourceSha256='different')),encoding='utf8')
    with pytest.raises(ValueError,match='same input'):
        report.read_pack_trials(tmp_path)


def test_join_timings_use_only_finished_runs_and_keep_missing_phase_distinct(tmp_path):
    from knowledge_atlas.join_timings import completed_joins, timing_ranges
    import json
    log=tmp_path/'joins.jsonl'
    first=dict(event='finished',outcome='adopted',partition=10,articles=5,input_seconds=60,join_seconds=30,transfer_seconds=30,elapsed_seconds=120)
    second=dict(first,partition=50,articles=9,census_seconds=30,elapsed_seconds=150)
    log.write_text('\n'.join(json.dumps(row) for row in [dict(event='copying_inputs',partition=1),first,dict(first,outcome='owned'),second]),encoding='utf8')
    runs=completed_joins(log)
    assert [r['partition'] for r in runs]==[10,50]
    measures={phase:key for phase,key in timing_ranges(runs)}
    assert measures['Independent XML census']==(1,0.5,0.5,0.5)
    assert measures['Complete join']==(2,2.0,2.25,2.5)


def test_complete_report_fits_with_field_intervals_and_case_readings(tmp_path, monkeypatch):
    # The saved editorial evidence supplies the unchanged lesson and protocol sections.
    # The synthetic release summary and files live only inside this test.
    evidence = report.Evidence(tmp_path)
    evidence.full = deepcopy(evidence.preview)
    evidence.full.update(complete=True, sourceComplete=True, sourceAuditPass=True)
    large_count = 12_345_678
    for key in ("expected", "card", "search", "browse", "tile", "allFourDestinations"):
        evidence.full["coverage"][key] = large_count
    evidence.full["coverage"]["revisionPairs"] = {"verified": True}
    evidence.full["coverage"]["content"] = dict(introductions=dict(excerpt=large_count, description=111, reference=222),
                                                cardsWithSections=large_count, sectionLinks=large_count * 8)
    for key in ("revisionMatches", "renderedIntroductions", "xmlIntroductions", "missingSourceIntroductions",
                "fallbackIntroductions", "referenceOnlyIntroductions", "disambiguations", "uncertainPlacements",
                "aliasesResolved", "aliasesUnresolved", "modelExcludedDisambiguations", "disambiguationsWithStoredTopics"):
        evidence.full["counts"][key] = large_count
    evidence.census = {"canonical_ids": large_count, "redirects": large_count}
    evidence.http = {**evidence.http, "complete": False, "inventory": len(evidence.catalog["articles"])}
    assert f"public preview contains **{evidence.http['inventory']:,}" in evidence.dataset_edition()
    evidence.http.update(complete=True, version=evidence.full["version"], inventory=large_count)
    assert f"title index resolves {large_count:,} redirects" in evidence.dataset_edition()
    rates = dict.fromkeys(report.METHODS, 0.5)
    bands = {method: [0.49, 0.51] for method in rates}
    fields = {p["field"]: {"n": 9999, **rates, "agreement95": bands, "pairedDifference95": [-0.01, 0.01]}
              for p in evidence.ref["sources"]}
    evidence.placement = dict(n=9999, macro=rates, macro95=bands, pageWeighted=rates, perField=fields,
                              combinedMinusTopicOnly=0, pairedDifference95=[-0.01, 0.01], decision="inconclusive",
                              exclusions={"layout seed": 11111, "unresolved title": 11111})
    evidence.audit = {key: {"eligible": large_count, "cases": [{}] * 30} for key in ("lowLink", "multiDomain")}
    source = "https://example.org/layout-test"
    text = "A synthetic example exercises line wrapping for population counts, field names and judgments. "
    cases = [dict(id=i, judgment=judgment, title="Lengthy example title for a layout check", stratum="lowLink",
                  domain="reference", source=source, evidence=text * 3)
             for i, judgment in enumerate(("misplaced", "insufficient-evidence", "supported"))]
    strata = {key: dict(sampled=30, judgments={}, unsupportedRelations=0, missingSources=0) for key in evidence.audit}
    evidence.review = {"cases": cases, "strata": strata}
    monkeypatch.setattr(evidence, "placement_examples", lambda: [(text * 2, source)] * 2)
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(report, "FIGURES", tmp_path / "figures")
    rendered = report.build_markdown(evidence, date(2026, 11, 30))
    figures = report.save_figures(evidence)
    assert "Whiskers" in (report.FIGURES / "placement.svg").read_text(encoding="utf-8")
    assert "Mean across fields (95% interval)" in rendered[0]
    assert report.build_paper(evidence, date(2026, 11, 30), figures, rendered) >= 9
