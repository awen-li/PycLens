"""Render the integrated RQ1 dimensions and fixed-cohort sensitivity for the paper."""
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
import sqlite3


def iterate(path):
    with path.open(newline='') as stream:
        yield from csv.DictReader(stream)


def read(path):
    return list(iterate(path))


def percent(n, d, digits=2):
    return f'{100*n/d:.{digits}f}' if d else '--'


def prose_number(value):
    """Spell small counts as in the author-provided RQ1 text."""
    words = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    return words[int(value)] if 0 <= int(value) < 10 else str(value)


def table(caption, label, headers, rows):
    return '\n'.join([r'\begin{table}[t]\centering\small',
        r'\caption{'+caption+r'}\label{'+label+'}',
        r'\begin{tabular}{l'+'r'*(len(headers)-1)+r'}\toprule',
        ' & '.join(headers)+r' \\\midrule',
        *(' & '.join(str(x) for x in row)+r' \\' for row in rows),
        r'\bottomrule\end{tabular}\end{table}'])


def render(report, dimensions, out):
    summary = json.loads((report/'summary.json').read_text())
    provenance = json.loads((dimensions/'provenance.json').read_text())
    if not provenance['graphs'] or provenance['input_sha256']['summary.json'] != hashlib.sha256((report/'summary.json').read_bytes()).hexdigest():
        raise ValueError('dimensions do not identify this completed graph report')
    inventory = {r['kind']:r for r in read(dimensions/'inventory.csv')}
    overall = {r['local']:r for r in read(dimensions/'dimensions.csv') if r['dimension']=='overall'}
    allrow = inventory['all']
    n, positive, total, gaps = (int(allrow[k]) for k in ('artifacts','positive_artifacts','occurrences','artifacts_with_gap'))
    concentration = {(r['unit'],r['cohort']):r for r in read(dimensions/'concentration.csv') if r['kind']=='all'}
    profiles = Counter()
    for r in read(dimensions/'artifact_profiles.csv'):
        profiles[r['source_profile']] += int(r['artifacts'])
    complete_n = n-summary['outcomes']['partial_or_failed']
    complete_positive=summary['counts']['complete_positive_artifacts']
    a,p=concentration['artifact','all'],concentration['project','all']
    missing_projects=concentration['project','absent']
    missing=int(overall['absent']['occurrences'])
    companion=[r for r in read(dimensions/'dimensions.csv') if r['dimension']=='companion' and r['local']=='absent']
    def amount(kind, state):
        return sum(int(r['occurrences']) for r in companion if r['kind']==kind and r['stratum']==state)
    paired_rows=[]; searched=unique=unavailable=0
    for kind in ('wheel','sdist'):
        u=amount(kind,'candidate/complete=True')
        c=sum(amount(kind,s+'/complete=True') for s in ('candidate','ambiguous','no_candidate_under_policy'))
        un=amount(kind,'no_counterpart/complete=True')+amount(kind,'no_counterpart/complete=False')
        paired_rows.append([kind.title(),f'{int(inventory[kind]["absent_occurrences"]):,}',f'{un:,}',f'{c:,}',f'{u:,} ({percent(u,c)})'])
        searched+=c;unique+=u;unavailable+=un
    gap_rows=read(dimensions/'gap_artifacts.csv')
    with sqlite3.connect((report/'tables.sqlite').resolve().as_uri()+'?mode=ro',uri=True) as db:
        artifacts={a:(pkg,status) for a,pkg,status in db.execute('select id,package,status from artifacts where pyc>0')}
    receiving=sum(int(r['unique_in_complete_search'])>0 for r in gap_rows)
    covered=sum(int(r['unique_in_complete_search'])==int(r['absent']) and artifacts[int(r['artifact_id'])][1]=='ok' for r in gap_rows)
    residual=missing-searched-unavailable
    pairs=read(dimensions/'release_pairs.csv')
    determinate={(r['wheel'],r['sdist']):int(r['releases']) for r in pairs if r['endpoint']=='pyc' and r['wheel'] in ('yes','no') and r['sdist'] in ('yes','no')}
    denominator=sum(determinate.values());b=determinate['yes','no'];c=determinate['no','yes']
    absent=overall['absent'];targets=sum(int(r['from_present_init']) for r in gap_rows)
    # Fixed ranking is based on total bytecode before examining source absence.
    project_all=Counter();project_missing=Counter();artifact_all=Counter()
    for row in iterate(report/'pyc_occurrences.csv'):
        artifact_id=int(row['artifact_id']);pkg=artifacts[artifact_id][0]
        project_all[pkg]+=1;artifact_all[artifact_id]+=1
        project_missing[pkg]+=int(row['local_source_status']=='absent')
    top10=set(sorted(project_all,key=lambda k:(-project_all[k],k))[:10])
    rest_total=sum(v for k,v in project_all.items() if k not in top10)
    rest_missing=sum(v for k,v in project_missing.items() if k not in top10)
    rest_candidate=0
    for row in iterate(report/'bytecode_analysis.csv'):
        if artifacts[int(row['artifact_id'])][0] not in top10 and row['local_source_status']=='absent' and row['cross_artifact_status']=='candidate':rest_candidate+=1
    sensitivity={'excluded_projects':sorted(top10),'ranking':'total bytecode occurrences descending; project name breaks ties',
        'remaining_occurrences':rest_total,'remaining_local_misses':rest_missing,'remaining_observed_companion_candidates':rest_candidate}
    (out/'concentration_sensitivity.json').write_text(json.dumps(sensitivity,indent=2)+'\n')
    for label,values in [('all',project_all),('absent',project_missing)]:
        ordered=sorted((v for v in values.values() if v>0),reverse=True);den=sum(ordered);cum=0
        with (out/f'concentration-{label}.csv').open('w') as f:
            w=csv.writer(f,lineterminator='\n');w.writerow(['projects_pct','occurrences_pct']);w.writerow([0,0])
            keep={*range(1,min(10,len(ordered))+1),*(math.ceil(i*len(ordered)/200) for i in range(1,201))}
            for i,value in enumerate(ordered,1):
                cum+=value
                if i in keep:w.writerow([100*i/len(ordered),100*cum/den])
    (out/'concentration.tex').write_text(r'''\documentclass[tikz,border=3pt]{standalone}
\usepackage{pgfplots}\pgfplotsset{compat=1.18}
\begin{document}\begin{tikzpicture}\begin{axis}[
width=11cm,height=6cm,xmin=0,xmax=100,ymin=0,ymax=100,
xlabel={Share of projects (\%)},
ylabel={Share of files (\%)},
legend pos=south east,grid=major,legend style={font=\small}]
\addplot[blue,thick] table[x=projects_pct,y=occurrences_pct,col sep=comma]{concentration-all.csv};
\addlegendentry{All bytecode files}
\addplot[orange!80!black,thick,dashed] table[x=projects_pct,y=occurrences_pct,col sep=comma]{concentration-absent.csv};
\addlegendentry{Files without a source match}
\end{axis}\end{tikzpicture}\end{document}
''')
    # Author's PycLens_RQ1.pdf supplies the presentation; values remain evidence-derived.
    text = [r'\noindent\textbf{How common is bytecode?} '+
        f'We found {total:,} bytecode files in {positive:,} of the {n:,} archives we downloaded '
        f'({percent(positive,n,3)}\\%). These archives came from {int(allrow["positive_projects"]):,} '
        f'of the {int(allrow["projects"]):,} projects in our collection. '
        r'Bytecode appeared more often in sdists than in wheels (Table~\ref{tab:rq1-formats}).']
    text.append(table(r'Bytecode in downloaded archives. The last column counts archives containing at least one \texttt{.pyc} file with no matching \texttt{.py} file in that archive.',
        'tab:rq1-formats',['Format','Downloaded','With bytecode',r'\shortstack{Missing at least one\\source match}'],
        [[kind.title(),f'{int(inventory[kind]["artifacts"]):,}',
          f'{int(inventory[kind]["positive_artifacts"]):,} ({float(inventory[kind]["observed_pct"]):.3f}\\%)',
          f'{int(inventory[kind]["artifacts_with_gap"]):,}'] for kind in ('wheel','sdist','all')]))
    text.append(f'Our inspection of {summary["outcomes"]["partial_or_failed"]:,} archives was incomplete. '
        f'We found bytecode in {prose_number(summary["counts"]["partial_positive_artifacts"])} of them. '
        f'Even if all {int(allrow["unresolved_negative"]):,} remaining archives contained bytecode, '
        f'the rate would rise to just {float(allrow["upper_pct"]):.3f}\\%. '
        f'Among the {complete_n:,} archives we inspected completely, {complete_positive:,} '
        f'contained bytecode ({percent(complete_positive,complete_n,3)}\\%).')
    text.append(r'\noindent\textbf{How many files lack a source match?} '+
        f'Of the {total:,} bytecode files, {int(overall["present"]["occurrences"]):,} '
        f'({percent(int(overall["present"]["occurrences"]),total)}\\%) had a source match in the same archive '
        f'and {missing:,} ({percent(missing,total)}\\%) did not. '
        f'We could not determine the source status of {prose_number(overall["unknown"]["occurrences"])} files. '
        f'Among the {positive:,} archives containing bytecode, {gaps:,} ({percent(gaps,positive)}\\%) '
        f'had at least one file without a source match. These represent {percent(gaps,n,3)}\\% of all downloaded archives. '
        f'Of the fully inspected archives containing bytecode, {profiles["all_present"]:,} had matches for all bytecode files, '
        f'{profiles["mixed"]:,} had matches for some, and {profiles["all_absent"]:,} had no matches at all.')
    text.append(r'\noindent\textbf{How concentrated are bytecode files across projects?} '+
        f'Among archives containing bytecode, the median was {prose_number(a["p50"])} files per archive. '
        f'The 90th and 99th percentiles were {a["p90"]} and {a["p99"]} files, respectively. '
        f'The largest count was {int(a["max"]):,}.\n\n'
        f'The ten projects with the most bytecode files accounted for {float(p["top10_pct"]):.2f}\\% of all such files. '
        f'When we ranked projects by the number of files without a source match, the top ten accounted for '
        f'{float(missing_projects["top10_pct"]):.2f}\\% of those files '
        r'(Figure~\ref{fig:rq1-concentration}).')
    text.append(r'''\begin{figure}[t]\centering
\includegraphics[width=0.85\linewidth]{sections/5-evaluation/generated/rq1/concentration.pdf}
\caption{Cumulative share of bytecode files by project. Each curve includes projects with at least one file in that group and ranks them from the largest file count to the smallest.}
\label{fig:rq1-concentration}
\Description{Cumulative shares of all bytecode files and files without a source match across independently ranked projects.}
\end{figure}''')
    text.append(r'\noindent\textbf{Can we find a match in the other archive?} '+
        f'For each of the {missing:,} files without a source match in its own archive, we looked for a match '
        'in the other archive from the same release. For a wheel, we searched the sdist, and vice versa. '
        f'We had no other archive for {unavailable:,} files and could not complete the search for {residual:,}. '
        f'Of the {searched:,} completed searches, {unique:,} ({percent(unique,searched)}\\%) found exactly one match '
        r'(Table~\ref{tab:rq1-companions}).')
    companion_rows=[]
    for kind in ('wheel','sdist'):
        u=amount(kind,'candidate/complete=True')
        c=sum(amount(kind,state+'/complete=True') for state in ('candidate','ambiguous','no_candidate_under_policy'))
        un=sum(amount(kind,'no_counterpart/complete='+flag) for flag in ('True','False'))
        m=int(inventory[kind]['absent_occurrences'])
        companion_rows.append([kind.title(),f'{m:,}',f'{un:,}',f'{m-c-un:,}',f'{c:,}',f'{u:,} ({percent(u,c)}\\%)'])
    companion_rows.append(['All',f'{missing:,}',f'{unavailable:,}',f'{residual:,}',f'{searched:,}',f'{unique:,} ({percent(unique,searched)}\\%)'])
    text.append(table('Source matches in the other archive. The last column gives the count and share of completed searches that yielded exactly one match.',
        'tab:rq1-companions',[r'\shortstack{Archive with\\bytecode}',r'\shortstack{Files without\\a match}',
        r'\shortstack{Other archive\\not collected}',r'\shortstack{Search\\unresolved}',r'\shortstack{Completed\\searches}',r'\shortstack{Exactly one\\match}'],companion_rows))
    text.append(f'The {unique:,} additional matches covered {percent(unique,missing)}\\% of the {missing:,} files '
        f'and raised the share of all bytecode files with a match by {percent(unique,total,3)} percentage points. '
        f'They came from {receiving} archives. In {covered} fully inspected archives, the other archive supplied '
        'a match for every previously unmatched file.')
    text.append(f'After excluding the ten projects with the most bytecode files overall, {rest_missing:,} of '
        f'{rest_total:,} files ({percent(rest_missing,rest_total)}\\%) still lacked a match in their own archive. '
        f'The other archive supplied a unique match for {rest_candidate:,} of these files ({percent(rest_candidate,rest_missing)}\\%).')
    text.append(r'\noindent\textbf{How often does only one archive contain bytecode?} '+
        f'For {denominator:,} releases, we could classify both the wheel and the sdist by bytecode presence '
        r'(Table~\ref{tab:rq1-pairs}). '+
        f'Bytecode appeared only in the sdist for {determinate["no","yes"]:,} releases and only in the wheel for {b:,}. '
        f'Across these pairs, the share of sdists containing bytecode exceeded the share of wheels by '
        f'{100*(determinate["no","yes"]-b)/denominator:.3f} percentage points. '
        f'We collected only one archive for {sum(int(r["releases"]) for r in pairs if r["endpoint"]=="pyc" and "unavailable" in (r["wheel"],r["sdist"])):,} releases. '
        f'For {sum(int(r["releases"]) for r in pairs if r["endpoint"]=="pyc" and "unavailable" not in (r["wheel"],r["sdist"]) and "unresolved" in (r["wheel"],r["sdist"])):,} further releases, bytecode presence remained unresolved.')
    text.append(table('Releases grouped by whether the wheel and the sdist contain bytecode. Each release counts once.',
        'tab:rq1-pairs',['','Sdist with bytecode','Sdist without bytecode'],
        [['Wheel with bytecode',f'{determinate["yes","yes"]:,}',f'{b:,}'],
         ['Wheel without bytecode',f'{determinate["no","yes"]:,}',f'{determinate["no","no"]:,}']]))
    text.append(r'\noindent\textbf{How many functions are reachable?} '+
        'We traced paths in CPyGraph\'s static call graph from the top-level code of every analyzed module. '
        'We supplied no other entry points. '
        f'Among the {int(absent["analyzed_occurrences"]):,} analyzed bytecode files without a source match in the same archive, '
        f'{int(absent["with_callable_occurrences"]):,} contained functions. '
        f'In {int(absent["reached_occurrences"]):,} of these files, the graph contained a path to at least one function '
        r'(Table~\ref{tab:rq1-source-paths}). '+
        f'Across these {int(absent["analyzed_occurrences"]):,} files, we found paths to '
        f'{int(absent["reached_functions"]):,} of {int(absent["callable_objects"]):,} functions '
        f'({percent(int(absent["reached_functions"]),int(absent["callable_objects"]))}\\%). '
        'We count each callable code object separately, excluding module and class bodies.')
    text.append(table('Static reachability by source match in the same archive. The first four rows count files. The last row counts archives, which can appear in more than one column.',
        'tab:rq1-source-paths',['','Match found','No match','Unknown'],
        [[label,*[f'{int(overall[local][key]):,}' for local in ('present','absent','unknown')]]
         for label,key in [('Bytecode files observed','occurrences'),('Files analyzed','analyzed_occurrences'),
          ('Analyzed files containing functions','with_callable_occurrences'),('Files with a reachable function','reached_occurrences'),
          ('Archives with a reachable function','artifacts_reached')]]))
    text.append('A module can reach its own functions during initialization. To examine paths between files, '
        'we kept the graph fixed and started only at modules with a source match in the same archive. '
        f'From these modules, we found paths to {int(absent["from_present_initializers"]):,} functions in {targets} files without a source match. '
        f'These files belonged to {absent["projects_from_present_init"]} projects and {absent["artifacts_from_present_init"]} of the '
        f'{absent["artifacts_in_mixed_graph"]} archives '
        f'({percent(int(absent["artifacts_from_present_init"]),int(absent["artifacts_in_mixed_graph"]))}\\%) '
        'whose graphs included both kinds of files. These paths show which calls the model allows. '
        'Actual execution depends on which modules load and which calls run.')
    text.append(r'\find{\textbf{RQ1 finding.} About one in five archives containing bytecode lacked a source match for at least one file. '+
        f'Searching the other archive from the same release supplied additional matches in {receiving} of these {gaps:,} archives. '
        f'In {absent["artifacts_from_present_init"]} archives, the static call graph connected modules with a source match to functions in files without one.' + '}')
    (out/'results.tex').write_text('\n\n'.join(text)+'\n')
    return {'dimensions_provenance_sha256':hashlib.sha256((dimensions/'provenance.json').read_bytes()).hexdigest(),
            'renderer_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'dimension_tables_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dimensions.glob('*.csv'))},
            'cross_origin_files':targets,'cross_origin_artifacts':int(absent['artifacts_from_present_init']),
            'companion_complete_searches':searched,'companion_unique_complete':unique}
