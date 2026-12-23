#!/usr/bin/env python3
"""Prepare artifact-based RQ1 tables from a completed, frozen statistics report."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys
import shutil


def prepare(report, out, provisional=False, dimensions_dir=None):
    summary_path = report / "summary.json"
    summary = json.loads(summary_path.read_text())
    counts = summary["counts"]
    analysis = summary["static_analysis"]["counts"]
    assert analysis["occurrences"] == counts["pyc_files"]
    assert analysis["positive_artifacts"] == counts["artifacts_with_pyc"]
    if not provisional:
        assert not analysis.get("bytecode_unresolved_module_layout", 0)
        assert not analysis.get("bytecode_ambiguous_module_identity", 0)
    csv.field_size_limit(sys.maxsize)
    source_pairs = Counter()
    observed = Counter()
    with (report / "bytecode_analysis.csv").open() as stream:
        for row in csv.DictReader(stream):
            source_pairs[(row["local_source_status"], row["cross_artifact_status"])]+=1
            evidence = json.loads(row["bytecode_evidence_json"])
            observed["bytecode_" + evidence["status"]] += 1
            observed["observed_callable_code_objects"] += len(evidence.get("functions", []))
            observed["reachable_functions"] += evidence.get("reachable_functions", 0)
    assert sum(source_pairs.values()) == counts["pyc_files"]
    for key, value in observed.items():
        assert value == analysis.get(key, 0), (key, value, analysis.get(key))
    out.mkdir(parents=True, exist_ok=True)
    inventory = [("Downloaded artifacts", counts["artifacts"]),
                 ("Artifacts containing .pyc", counts["artifacts_with_pyc"]),
                 ("Observed .pyc occurrences", counts["pyc_files"]),
                 ("Distinct readable .pyc payloads", summary["unique_readable_pyc_payloads"]),
                 ("Occurrences with local source candidates", summary["local_source_candidate_status"]["present"]),
                 ("Occurrences without local source candidates", summary["local_source_candidate_status"]["absent"]),
                 ("Occurrences with unknown local source status", summary["local_source_candidate_status"]["unknown"])]
    with (out / "inventory.csv").open("w") as stream:
        writer=csv.writer(stream, lineterminator="\n"); writer.writerow(["measure", "count"]); writer.writerows(inventory)
    with (out / "source_pairing.csv").open("w") as stream:
        writer=csv.writer(stream, lineterminator="\n"); writer.writerow(["local_source_status", "companion_source_status", "pyc_occurrences"])
        writer.writerows((local, paired, n) for (local, paired), n in sorted(source_pairs.items()))
    missing=summary["local_source_candidate_status"]["absent"]
    paired_missing=source_pairs[("absent", "candidate")]
    text = [r"\begin{table}[t]\centering\small",
            r"\caption{RQ1 artifact inventory and local source availability. Bytecode counts denote observed file occurrences.}\label{tab:rq1-results}",
            r"\begin{tabular}{lr}\toprule Measure & Count \\\midrule"]
    text += [label.replace(".pyc", r"\texttt{.pyc}") + " & " + f"{value:,}" + r" \\" for label, value in inventory]
    text += [r"\bottomrule\end{tabular}\end{table}",
             f"We observed bytecode in {counts['artifacts_with_pyc']:,} of {counts['artifacts']:,} downloaded artifacts "
             f"({100*counts['artifacts_with_pyc']/counts['artifacts']:.2f}\\%). "
             f"The inventory contains {counts['pyc_files']:,} bytecode occurrences and "
             f"{summary['unique_readable_pyc_payloads']:,} distinct readable payloads. "
             f"Of the {missing:,} occurrences without a local source candidate, "
             f"{paired_missing:,} have a unique path-based candidate in a same-release companion artifact. "
             "Candidate presence does not establish source--bytecode equivalence.",
             f"The inventory retains {summary['outcomes']['partial_or_failed']:,} incomplete artifact observations; "
             f"{counts['unresolved_without_observed_pyc']:,} of these contain no observed bytecode. "
             "Bytecode prevalence therefore describes observed presence."]
    pairing_rows = [("Unique companion source candidate", "candidate"),
                    ("No candidate under the path rule", "no_candidate_under_policy"),
                    ("No collected companion artifact", "no_counterpart"),
                    ("Unresolved companion evidence", "unresolved")]
    assert sum(source_pairs[("absent", key)] for _, key in pairing_rows) == missing
    text += [r"\begin{table}[t]\centering\small",
             r"\caption{Companion-source outcomes for the " + f"{missing:,}" + r" bytecode occurrences without a local source candidate. Categories are mutually exclusive.}\label{tab:rq1-companions}",
             r"\begin{tabular}{lrr}\toprule Outcome & Occurrences & Share (\%) \\\midrule"]
    text += [label + f" & {source_pairs[('absent', key)]:,} & {100*source_pairs[('absent',key)]/missing:.2f}" + r" \\" for label, key in pairing_rows]
    text += [r"\bottomrule\end{tabular}\end{table}",
             f"Local source candidates are absent for {missing:,} of {counts['pyc_files']:,} bytecode occurrences "
             f"({100*missing/counts['pyc_files']:.2f}\\%). Companion matching supplies candidates for "
             f"{paired_missing:,} of these {missing:,} occurrences ({100*paired_missing/missing:.2f}\\%; "
             r"Table~\ref{tab:rq1-companions}). Thus, the collected same-release companions close only a small part of the observed local-source gap under the path rule."]
    if provisional:
        text.append(r"\noindent\textbf{Reachability results pending.} The corrected all-occurrence analysis is running; earlier reachability totals are not used here.")
    else:
        graph_counts=Counter()
        with (report / "artifact_coverage.jsonl").open() as stream:
            for line in stream:
                row=json.loads(line); graphs=row["bytecode"].get("graphs", [])
                graph_counts["bytecode_artifacts_processed"]+=1
                graph_counts["artifacts_with_successful_graph"]+=any(g["graph"].get("status")=="ok" for g in graphs)
                graph_counts["artifacts_with_graph_error"]+=any(g["graph"].get("status") not in {"ok", "analysis_timeout"} for g in graphs)
                graph_counts["artifacts_with_graph_timeout"]+=any(g["graph"].get("status")=="analysis_timeout" for g in graphs)
        assert graph_counts["bytecode_artifacts_processed"] == counts["artifacts_with_pyc"]
        graph_counts.update({"analyzed_pyc_occurrences": analysis["bytecode_analyzed"],
            "observed_function_occurrences": analysis["observed_callable_code_objects"],
            "reachable_function_occurrences": analysis["reachable_functions"],
            "malformed_bytecode_decoder_rejected_occurrences": analysis.get("bytecode_decode_failed",0),
            "pyc_occurrences_affected_by_graph_error": analysis.get("bytecode_graph_failed",0),
            "pyc_occurrences_affected_by_graph_timeout": analysis.get("bytecode_analysis_timeout",0),
            "unsupported_format_occurrences": analysis.get("bytecode_unsupported_magic",0)})
        outcomes = [("Analyzed", "bytecode_analyzed"),
                    ("Unsupported format", "bytecode_unsupported_magic"),
                    ("Graph budget exhausted", "bytecode_analysis_timeout"),
                    ("Malformed bytecode (decoder-rejected)", "bytecode_decode_failed"),
                    ("Affected by artifact-level graph error", "bytecode_graph_failed")]
        assert sum(analysis.get(key, 0) for _, key in outcomes) == counts["pyc_files"]
        text += [r"\begin{table}[t]\centering\small",
                 r"\caption{Graph-analysis outcomes for all " + f"{counts['pyc_files']:,}" + r" bytecode occurrences. Categories are mutually exclusive; repeated payloads remain separate occurrences.}\label{tab:rq1-graph-coverage}",
                 r"\begin{tabular}{lrr}\toprule Outcome & Occurrences & Share (\%) \\\midrule"]
        text += [label + f" & {analysis.get(key,0):,} & {100*analysis.get(key,0)/counts['pyc_files']:.2f}" + r" \\" for label, key in outcomes]
        text += [r"\bottomrule\end{tabular}\end{table}"]
        with (out / "reachability.csv").open("w") as stream:
            writer=csv.writer(stream, lineterminator="\n"); writer.writerow(["measure","count"]); writer.writerows(sorted(graph_counts.items()))
        text.append(r"Table~\ref{tab:rq1-graph-coverage} accounts for every observed bytecode occurrence. "
                    f"Static analysis completed for {analysis['bytecode_analyzed']:,} bytecode occurrences. "
                    f"It recorded {analysis['observed_callable_code_objects']:,} callable code-object occurrences, "
                    f"of which {analysis['reachable_functions']:,} have a discovered path from the declared roots. "
                    f"The reachable share is {100*analysis['reachable_functions']/analysis['observed_callable_code_objects']:.2f}\\% of the observed callable code-object occurrences in completed analyses. "
                    "These counts preserve repeated payloads across artifacts and are not counts of unique functions. "
                    r"The analysis model is described in Section~\ref{sec:method:exposure}.")
    (out / "results.tex").write_text("\n\n".join(text)+"\n")
    exposure_provenance = {}
    dimensions = Path(dimensions_dir) if dimensions_dir else report / "dimensions"
    if not provisional and dimensions.exists():
        from prepare_rq1_exposure import render
        exposure_provenance = render(report, dimensions, out)
        for source in dimensions.glob("*.csv"):
            shutil.copy2(source, out / ("exposure_" + source.name))
    (out / "provenance.json").write_text(json.dumps({"report":str(report.resolve()),
        "summary_sha256":hashlib.sha256(summary_path.read_bytes()).hexdigest(),
        "manifest_sha256":summary["manifest_sha256"], "reachability_pending":provisional,
        "occurrence_counts_reconciled":dict(observed),
        "exposure":exposure_provenance,
        "preparation_script_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},indent=2)+"\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--provisional",action="store_true")
    parser.add_argument("--dimensions-dir", type=Path)
    args=parser.parse_args()
    prepare(args.report,args.out,args.provisional,args.dimensions_dir)
