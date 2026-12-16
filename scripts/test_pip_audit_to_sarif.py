"""Tests for scripts/pip_audit_to_sarif.py. No network: OSV is replaced by a dict."""

import json
from pathlib import Path

import pytest

from scripts import pip_audit_to_sarif as tool

ROOT = Path(__file__).resolve().parent.parent
REAL_MANIFEST = ROOT / "static/vendor/manifest.toml"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(tool, "osv_query", lambda name, version: [])


def report(*vulns, name="django", version="5.2.0"):
    return {"dependencies": [{"name": name, "version": version, "vulns": list(vulns)}]}


def fake_osv(records):
    return lambda vuln_id: records.get(vuln_id)


def test_severity_comes_from_osv_and_medium_means_moderate():
    lookup = fake_osv({"PYSEC-1": {"database_specific": {"severity": "MEDIUM"}}})
    assert tool.severity_of({"id": "PYSEC-1"}, lookup) == "MODERATE"


def test_severity_falls_back_to_an_alias():
    lookup = fake_osv({"GHSA-x": {"database_specific": {"severity": "CRITICAL"}}})
    vuln = {"id": "PYSEC-2", "aliases": ["CVE-1", "GHSA-x"]}
    assert tool.severity_of(vuln, lookup) == "CRITICAL"


def test_unknown_severity_counts_as_high():
    assert tool.severity_of({"id": "PYSEC-3", "aliases": []}, fake_osv({})) == "HIGH"


def test_only_high_and_critical_fail_the_build(tmp_path):
    rows = tool.collect(
        report(
            {"id": "A", "aliases": []},
            {"id": "B", "aliases": []},
            {"id": "C", "aliases": []},
        ),
        fake_osv(
            {
                "A": {"database_specific": {"severity": "LOW"}},
                "B": {"database_specific": {"severity": "MODERATE"}},
                "C": {"database_specific": {"severity": "HIGH"}},
            }
        ),
    )
    assert [r["id"] for r in tool.failing_rows(rows)] == ["C"]
    assert tool.failing_rows(rows[:2]) == []


def test_sarif_lists_every_finding_even_the_ones_that_do_not_fail():
    rows = tool.collect(
        report({"id": "A", "fix_versions": ["5.2.1"]}, {"id": "B"}),
        fake_osv(
            {
                "A": {"database_specific": {"severity": "LOW"}},
                "B": {"database_specific": {"severity": "CRITICAL"}},
            }
        ),
    )
    sarif = tool.build_sarif(rows)
    run = sarif["runs"][0]
    assert sarif["version"] == "2.1.0"
    assert [r["ruleId"] for r in run["results"]] == ["A", "B"]
    assert [r["level"] for r in run["results"]] == ["note", "error"]
    assert "5.2.1" in run["results"][0]["message"]["text"]
    assert run["tool"]["driver"]["rules"][1]["properties"]["security-severity"] == "9.5"


def test_clean_report_gives_empty_sarif_and_exit_zero(tmp_path):
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({"dependencies": [{"name": "x", "version": "1", "vulns": []}]}))
    out = tmp_path / "out.sarif"
    assert tool.main([str(audit), "--sarif", str(out)]) == 0
    assert json.loads(out.read_text())["runs"][0]["results"] == []


def test_main_exits_one_on_a_high_finding(tmp_path, monkeypatch):
    monkeypatch.setattr(
        tool, "osv_lookup", fake_osv({"A": {"database_specific": {"severity": "HIGH"}}})
    )
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps(report({"id": "A"})))
    assert tool.main([str(audit), "--sarif", str(tmp_path / "o.sarif")]) == 1


def test_the_same_advisory_twice_for_one_package_is_reported_once():
    rows = tool.collect(report({"id": "A"}, {"id": "A"}), fake_osv({}))
    assert len(rows) == 1


def npm_advisory(severity, vuln_id="GHSA-aaaa-bbbb-cccc", name="bootstrap"):
    return {
        "id": vuln_id,
        "summary": "A bug",
        "database_specific": {"severity": severity},
        "affected": [
            {
                "package": {"name": name, "ecosystem": "npm"},
                "ranges": [{"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "9.9.9"}]}],
            }
        ],
    }


def run_main(tmp_path, monkeypatch, query, pip_vulns=()):
    monkeypatch.setattr(tool, "osv_query", query)
    monkeypatch.setattr(tool, "osv_lookup", fake_osv({}))
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps(report(*pip_vulns)))
    out = tmp_path / "o.sarif"
    code = tool.main([str(audit), "--sarif", str(out), "--vendor-manifest", str(REAL_MANIFEST)])
    return code, json.loads(out.read_text())


@pytest.mark.story("U485")
def test_manifest_lists_every_vendored_library_and_matches_the_files():
    packages = tool.load_manifest(REAL_MANIFEST)
    assert [p["name"] for p in packages] == [
        "htmx",
        "Alpine",
        "Bootstrap",
        "Bootswatch",
        "Bootstrap Icons",
    ]
    assert tool.manifest_version_errors(packages, ROOT) == []


@pytest.mark.story("U485")
def test_a_wrong_manifest_version_is_an_error():
    packages = tool.load_manifest(REAL_MANIFEST)
    packages[0]["version"] = "2.0.5"
    errors = tool.manifest_version_errors(packages, ROOT)
    assert len(errors) == 1
    assert "htmx" in errors[0]


@pytest.mark.story("U485")
def test_a_wrong_version_without_a_marker_checks_the_path():
    packages = tool.load_manifest(REAL_MANIFEST)
    packages[-1]["version"] = "1.11.4"
    errors = tool.manifest_version_errors(packages, ROOT)
    assert len(errors) == 1
    assert "Bootstrap Icons" in errors[0]


@pytest.mark.story("U485")
def test_a_high_npm_advisory_goes_to_the_sarif_and_fails(tmp_path, monkeypatch):
    def query(name, version):
        return [npm_advisory("HIGH")] if name == "bootstrap" else []

    code, sarif = run_main(tmp_path, monkeypatch, query)
    assert code == 1
    (result,) = sarif["runs"][0]["results"]
    assert result["ruleId"] == "GHSA-aaaa-bbbb-cccc"
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "static/vendor/manifest.toml"
    assert "9.9.9" in result["message"]["text"]


@pytest.mark.story("U485")
def test_a_moderate_npm_advisory_is_listed_but_does_not_fail(tmp_path, monkeypatch):
    code, sarif = run_main(tmp_path, monkeypatch, lambda n, v: [npm_advisory("MODERATE", name=n)])
    assert code == 0
    assert sarif["runs"][0]["results"]


@pytest.mark.story("U485")
def test_pip_audit_output_is_unchanged_when_no_vendored_advisory(tmp_path, monkeypatch):
    vuln = {"id": "A", "description": "d", "fix_versions": ["1"]}
    code, sarif = run_main(tmp_path, monkeypatch, lambda n, v: [], pip_vulns=[vuln])
    expected = tool.build_sarif(tool.collect(report(vuln), fake_osv({})))
    assert sarif == expected
    assert code == 1  # unknown severity counts as HIGH


@pytest.mark.story("U485")
def test_osv_unavailable_fails_the_run(tmp_path, monkeypatch):
    def query(name, version):
        raise tool.OSVUnavailable(name)

    code, _ = run_main(tmp_path, monkeypatch, query)
    assert code == 1
