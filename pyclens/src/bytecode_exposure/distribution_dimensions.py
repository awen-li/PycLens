"""Read-only RQ1 dimensions derived from reconciled inventory and frozen graphs.
Call build(report_directory, new_destination) after a report is reconciled.
The optional graph pass must be explicitly enabled on the corrected report.
"""
import csv
import hashlib
import json
import math
import os
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict, deque
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def write(path, headers, data):
    with path.open("w", encoding="utf-8", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(headers.split())
        w.writerows(data)


def pct(x, n):
    return round(100 * x / n, 6) if n else None


def distribution(values):
    v = sorted(x for x in values if x > 0)
    n, total = len(v), sum(v)
    if not n:
        return [0, 0] + [None] * 7
    return [n, total, round(total/n, 5),
            *(v[math.ceil(q*n)-1] for q in (.5, .9, .99, 1)),
            pct(sum(v[-10:]), total), pct(sum(v[-math.ceil(n/100):]), total)]


def reachable(nodes, adj, roots):
    seen = set(roots)
    require(seen <= nodes.keys(), "unknown graph root")
    q = deque(seen)
    while q:
        for t in adj[q.popleft()]:
            if t not in seen:
                seen.add(t)
                q.append(t)
    return seen


def graph_counts(g, source):
    """All origins are projections of one frozen graph, not new PTA solutions."""
    nodes = {x["id"]: x for x in g["nodes"]}
    require(len(nodes) == len(g["nodes"]), "duplicate node")
    init, backed, adj = set(), set(), defaultdict(list)
    for i, x in nodes.items():
        require(x["member_ordinal"] in source, "missing occurrence")
        if x["kind"] == "module_initializer":
            init.add(i)
            if source[x["member_ordinal"]] == "present":
                backed.add(i)
    require(init <= set(g["roots"]), "incomplete initializer root set")
    for e in g["edges"]:
        t = e["target"]
        require(e["caller"] in nodes and (t is None or t in nodes), "invalid edge")
        if t is not None:
            adj[e["caller"]].append(t)
    all_nodes = reachable(nodes, adj, g["roots"])
    from_init = reachable(nodes, adj, init)
    from_backed = reachable(nodes, adj, backed)
    from_entry = reachable(nodes, adj, set(g["roots"]) - init)
    mixed = bool(backed and any(source[nodes[i]["member_ordinal"]] == "absent" for i in init))
    out = defaultdict(Counter)
    for i, x in nodes.items():
        c = out[x["member_ordinal"]]
        c["mixed"] = int(mixed)
        if x["kind"] == "callable_code":
            c["functions"] += 1
            c["reached"] += int(i in all_nodes)
            c["initializer"] += int(i in from_init)
            c["present_init"] += int(i in from_backed)
            c["entry"] += int(i in from_entry)
            c["entry_only"] += int(i in from_entry and i not in from_init)
    return out


def enrich(report, positives, items):
    seen = set()
    for r in rows(report / "bytecode_analysis.csv"):
        key = int(r["artifact_id"]), int(r["ordinal"])
        require(key in items and key not in seen, "invalid enriched occurrence")
        seen.add(key)
        x = items[key]
        require(x["local"] == r["local_source_status"] and x["path"] == r["path"],
                "enrichment differs from inventory")
        ev = json.loads(r["bytecode_evidence_json"])
        x.update(companion=r["cross_artifact_status"], complete=r["candidate_set_complete"],
                 ref=r["reference_status"], status=ev["status"],
                 magic=ev.get("magic") or "unassigned", expected=ev.get("reachable_functions", 0),
                 expected_total=len(ev.get("functions", [])), digest=r["artifact_sha256"])
    require(len(seen) == len(items), "enrichment coverage mismatch")
    sources = defaultdict(dict)
    for (a, o), x in items.items():
        sources[a][o] = x["local"]
    covered = set()
    with (report / "artifact_coverage.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            record = json.loads(line)
            a = int(record["artifact_id"])
            require(a in positives and a not in covered, "invalid coverage key")
            covered.add(a)
            for o in sources[a]:
                require(items[a,o]["digest"] == record["artifact_sha256"], "artifact digest mismatch")
            for view in record["bytecode"].get("graphs", []):
                g = view["graph"]
                if g.get("status") != "ok":
                    continue
                for o, counts in graph_counts(g, sources[a]).items():
                    x = items[a,o]
                    require("g" not in x and x["status"] == "analyzed" and
                            x["magic"] == view["magic"], "graph assignment mismatch")
                    require(counts["functions"] == x["expected_total"] and
                            counts["reached"] == x["expected"], "callable total mismatch")
                    x["g"] = counts
    require(covered == positives.keys(), "missing coverage record")
    require(all(("g" in x) == (x["status"] == "analyzed") for x in items.values()),
            "missing successful graph")


def emit(report, out, graphs):
    summary = json.loads((report / "summary.json").read_text())
    with sqlite3.connect((report / "tables.sqlite").resolve().as_uri()+"?mode=ro", uri=True) as db:
        n, nproj, p, total = db.execute(
            "select count(*),count(distinct package),sum(pyc>0),sum(pyc) from artifacts").fetchone()
        expected = summary["counts"]
        require((n,nproj,p or 0,total or 0) == (expected["artifacts"], summary["projects"],
                expected["artifacts_with_pyc"], expected["pyc_files"]), "report totals differ")
        positive = {a:(pkg,k,c,b,u,status,v,f) for a,pkg,v,f,k,status,c,b,u in db.execute(
            "select id,package,version,filename,kind,status,pyc,absent,unknown from artifacts where pyc>0")}
        inventory = []
        for kind in ("all","wheel","sdist"):
            where = "" if kind == "all" else " where kind='"+kind+"'"
            v = db.execute("""select count(*),count(distinct package),count(distinct case when pyc>0
               then package end),coalesce(sum(pyc>0),0),coalesce(sum(pyc=0 and status!='ok'),0),
               coalesce(sum(pyc),0),coalesce(sum(absent>0),0),coalesce(sum(absent),0),
               count(distinct case when absent>0 then package end) from artifacts"""+where).fetchone()
            d,pr,bp,b,missing,c,ba,absent,ap = v
            inventory.append([kind,*v,pct(b,d),pct(b+missing,d),pct(bp,pr),pct(ba,b),pct(absent,c)])
        write(out/"inventory.csv","kind artifacts projects positive_projects positive_artifacts unresolved_negative occurrences artifacts_with_gap absent_occurrences projects_with_gap observed_pct upper_pct project_pct gap_among_positive_artifacts_pct absent_occurrences_pct",inventory)
        # Presence across selected files, independent of which side contains a source candidate.
        matrices = Counter()
        for target in ("pyc","absent"):
            def side(k):
                unknown = "status!='ok'" + (" or unknown>0" if target=="absent" else "")
                return f"""case when max(kind='{k}' and {target}>0) then 'yes'
                    when max(kind='{k}' and ({unknown})) then 'unresolved'
                    when max(kind='{k}') then 'no' else 'unavailable' end"""
            for w,s,count in db.execute(f"""select w,s,count(*) from (select {side('wheel')} as w,
                 {side('sdist')} as s from artifacts group by package,version) group by w,s"""):
                matrices[target,w,s]=count
        states = ("yes","no","unresolved","unavailable")
        write(out/"release_pairs.csv","endpoint wheel sdist releases",
              ([t,w,s,matrices[t,w,s]] for t in ('pyc','absent') for w in states for s in states))
    items, checks = {}, defaultdict(Counter)
    for r in rows(report/"pyc_occurrences.csv"):
        a,o = int(r["artifact_id"]), int(r["ordinal"])
        require(a in positive and (a,o) not in items, "unknown or duplicate occurrence")
        pkg,k,c,b,u,st,v,fn = positive[a]
        require((r["filename"],r["version"],r["artifact_status"]) == (fn,v,st), "identity mismatch")
        local = r["local_source_status"]
        require(local in {"present","absent","ambiguous","unknown"}, "invalid source state")
        checks[a][local] += 1
        layout = "cache" if "__pycache__" in r["path"].split("/")[:-1] else "outside_cache"
        items[a,o] = dict(local=local, path=r["path"], layout=layout, sha=r["sha256"], kind=k, pkg=pkg)
    for a,(_,_,c,b,u,*_) in positive.items():
        require((sum(checks[a].values()),checks[a]["absent"],checks[a]["unknown"]) == (c,b,u),
                "occurrence totals differ")
    require(len({x["sha"] for x in items.values() if x["sha"]}) ==
            summary["unique_readable_pyc_payloads"], "payload count differs")
    if graphs:
        enrich(report,positive,items)
    groups = defaultdict(list)
    profiles = Counter()
    for a,c in checks.items():
        state = ("incomplete" if positive[a][5]!="ok" or c["unknown"] or c["ambiguous"] else
                 "mixed" if c["present"] and c["absent"] else
                 "all_present" if c["present"] else "all_absent")
        profiles[positive[a][1],state]+=1
    write(out/"artifact_profiles.csv","kind source_profile artifacts",
          ([*k,v] for k,v in sorted(profiles.items())))
    sizes, payloads = defaultdict(Counter), defaultdict(list)
    for (a,o),x in items.items():
        local,k=x["local"],x["kind"]
        for cohort in ("all",k):
            for unit,key in (("project",x["pkg"]),("artifact",a)):
                sizes[cohort,unit,"all"][key]+=1
                if local=="absent":
                    sizes[cohort,unit,"absent"][key]+=1
        if x["sha"]:
            payloads[x["sha"]].append((x["pkg"],a,local))
        groups["layout",k,x["layout"],local].append((a,x))
        groups["by_format",k,"all",local].append((a,x))
        groups["overall","all","all",local].append((a,x))
        if graphs:
            status = x["companion"]
            if x["complete"].lower() != "true" and status != "no_counterpart":
                status = "single_candidate_in_incomplete_search" if status == "candidate" else "incomplete_search"
            groups["companion_outcome","all",status,local].append((a,x))
            if x["status"] == "analyzed":
                g=x["g"]
                route = ("present_init_path" if g["present_init"] else
                         "other_path_only" if g["reached"] else
                         "no_path_observed" if g["functions"] else "no_callable")
            else:
                route="not_analyzed"
            groups["evidence_overlap","all",x["ref"]+"/"+route,local].append((a,x))
            for dim,label in (("companion",x["companion"]+"/complete="+x["complete"]),
                              ("graph_status",x["status"]),("magic",x["magic"]),
                              ("source_reference",x["ref"])):
                groups[dim,k,label,local].append((a,x))
    write(out/"concentration.csv","kind unit cohort positive_units occurrences mean p50 p90 p99 max top10_pct top1percent_pct",
          ([*k,*distribution(v.values())] for k,v in sorted(sizes.items())))
    repeat = Counter()
    for vals in payloads.values():
        footprint = ("across_projects" if len({v[0] for v in vals})>1 else
                     "across_artifacts_one_project" if len({v[1] for v in vals})>1 else
                     "within_artifact_only" if len(vals)>1 else "singleton")
        states = {v[2] for v in vals}
        repeat[footprint,"+".join(sorted(states)),"hashes"]+=1
        repeat[footprint,"+".join(sorted(states)),"occurrences"]+=len(vals)
    write(out/"payloads.csv","scope local_states distinct_hashes occurrences",
          ([a,b,repeat[a,b,"hashes"],repeat[a,b,"occurrences"]]
           for a,b in sorted({k[:2] for k in repeat})))
    repeat_states = {h:{v[2] for v in vals} for h,vals in payloads.items()}
    for (a,o),x in items.items():
        if x["local"]=="absent":
            cls = ("unhashed" if not x["sha"] else
                   "also_present" if "present" in repeat_states[x["sha"]] else "no_present_observed")
            groups["shared_with_present","all",cls,"absent"].append((a,x))
    if graphs:
        gaps = defaultdict(Counter)
        for (a,o),x in items.items():
            if x["local"] != "absent":
                continue
            c=gaps[a]
            c["absent"] += 1
            if x["companion"]=="no_counterpart":
                c["unavailable"]+=1
            elif x["complete"].lower()=="true" and x["companion"] in {
                    "candidate","no_candidate_under_policy","ambiguous"}:
                c["searched"]+=1
                c["unique"]+=int(x["companion"]=="candidate")
            if x["status"]=="analyzed":
                c["analyzed"]+=1
                c["path"]+=int(x["g"]["reached"]>0)
                c["from_present"]+=int(x["g"]["present_init"]>0)
        write(out/"gap_artifacts.csv","artifact_id kind absent counterpart_unavailable complete_search unique_in_complete_search analyzed with_path from_present_init",
              ([a,positive[a][1],*[c[m] for m in ("absent","unavailable","searched","unique","analyzed","path","from_present")]]
               for a,c in sorted(gaps.items())))
    result=[]
    for key,group in sorted(groups.items()):
        row=[*key,len(group),len({a for a,x in group}),len({x["pkg"] for a,x in group}),
             sum(bool(x["sha"]) for a,x in group),len({x["sha"] for a,x in group if x["sha"]})]
        if graphs:
            analyzed=[(a,x["g"]) for a,x in group if "g" in x]
            sets=[{a for a,g in analyzed if g[metric]} for metric in ("functions","reached","mixed","present_init")]
            row += [len(analyzed),sum(g["functions"]>0 for a,g in analyzed),
                    sum(g["reached"]>0 for a,g in analyzed),*[len(s) for s in sets],
                    len({positive[a][0] for a in sets[-1]}),
                    *[sum(g[m] for a,g in analyzed) for m in
                      ("functions","reached","initializer","entry","entry_only","present_init")]]
        result.append(row)
    suffix = (" analyzed_occurrences with_callable_occurrences reached_occurrences artifacts_with_callables artifacts_reached artifacts_in_mixed_graph artifacts_from_present_init projects_from_present_init callable_objects reached_functions from_initializers from_declared_callables declared_only from_present_initializers" if graphs else "")
    write(out/"dimensions.csv","dimension kind stratum local occurrences artifacts projects hashed_occurrences unique_hashes"+suffix,result)
    def checksum(path):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    inputs = ["summary.json", "tables.sqlite", "pyc_occurrences.csv"]
    if graphs:
        inputs += ["bytecode_analysis.csv", "artifact_coverage.jsonl"]
    (out/"provenance.json").write_text(json.dumps({"graphs":graphs,"manifest_sha256":summary.get("manifest_sha256"),
        "statistics_code_sha256":summary.get("statistic_code_sha256"),"generated_at":summary.get("generated_at"),
        "occurrences":len(items),"unhashed":sum(not x["sha"] for x in items.values()),
        "report":str(report.resolve()), "reporter_sha256":checksum(Path(__file__)),
        "input_sha256":{name:checksum(report/name) for name in inputs},
        "root_sensitivity":"traversal of full frozen edges; no PTA recomputation"},indent=2)+"\n")


def build(report_directory, new_destination, *, corrected_graphs=False):
    """Use only reconciled reports. Set corrected_graphs=True for verified all-occurrence results (v5/v6 or later)."""
    report, dest = Path(report_directory),Path(new_destination)
    if dest.exists():
        raise FileExistsError(dest)
    old = csv.field_size_limit()
    try:
        csv.field_size_limit(sys.maxsize)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            out = Path(tmp)/"tables"
            out.mkdir()
            emit(report,out,corrected_graphs)
            os.rename(out,dest)
    finally:
        csv.field_size_limit(old)
