#!/usr/bin/env python3
"""Prepare artifact-based RQ1 tables from a completed, frozen statistics report."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys


def prepare(report, out, provisional=False):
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
    with (report / "bytecode_analysis.csv").open() as stream:
        for row in csv.DictReader(stream):
            source_pairs[(row["local_source_status"], row["cross_artifact_status"])]+=1
    assert sum(source_pairs.values()) == counts["pyc_files"]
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
    if provisional:
        text.append(r"\noindent\textbf{Reachability results pending.} The corrected all-occurrence analysis is running; earlier reachability totals are not used here.")
    else:
        graph_counts=Counter()
        with (report / "artifact_coverage.jsonl").open() as stream:
            for line in stream:
                row=json.loads(line); graphs=row["bytecode"].get("graphs", [])
                graph_counts["bytecode_artifacts_processed"]+=1
                graph_counts["artifacts_with_successful_graph"]+=any(g["graph"].get("status")=="ok" for g in graphs)
                graph_counts["artifacts_with_graph_error"]+=any(g["graph"].get("status")!="ok" for g in graphs)
        assert graph_counts["bytecode_artifacts_processed"] == counts["artifacts_with_pyc"]
        graph_counts.update({"analyzed_pyc_occurrences": analysis["bytecode_analyzed"],
            "observed_function_occurrences": analysis["observed_callable_code_objects"],
            "reachable_function_occurrences": analysis["reachable_functions"],
            "malformed_bytecode_decoder_rejected_occurrences": analysis.get("bytecode_decode_failed",0),
            "pyc_occurrences_affected_by_graph_error": analysis.get("bytecode_graph_failed",0),
            "unsupported_format_occurrences": analysis.get("bytecode_unsupported_magic",0)})
        with (out / "reachability.csv").open("w") as stream:
            writer=csv.writer(stream, lineterminator="\n"); writer.writerow(["measure","count"]); writer.writerows(sorted(graph_counts.items()))
        text.append(f"Static analysis completed for {analysis['bytecode_analyzed']:,} bytecode occurrences. "
                    f"It recorded {analysis['observed_callable_code_objects']:,} callable code-object occurrences, "
                    f"of which {analysis['reachable_functions']:,} have a discovered path from the declared roots. "
                    "These counts preserve repeated payloads across artifacts and are not counts of unique functions. "
                    f"The worker recorded {analysis.get('bytecode_decode_failed',0):,} malformed-bytecode "
                    "(decoder-rejected) occurrences; this operational label records decoder rejection, not an independently established cause. "
                    f"Separately, artifact-level analysis errors affected {analysis.get('bytecode_graph_failed',0):,} bytecode occurrences. "
                    f"{analysis.get('bytecode_unsupported_magic',0):,} occurrences had formats outside the registered workers. "
                    r"The root policy and interpretation are discussed in Section~\ref{sec:threats}.")
    (out / "results.tex").write_text("\n\n".join(text)+"\n")
    (out / "provenance.json").write_text(json.dumps({"report":str(report.resolve()),
        "summary_sha256":hashlib.sha256(summary_path.read_bytes()).hexdigest(),
        "manifest_sha256":summary["manifest_sha256"], "reachability_pending":provisional},indent=2)+"\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--provisional",action="store_true")
    args=parser.parse_args()
    prepare(args.report,args.out,args.provisional)
