# Study contract

Source: author-supplied design guide v1.0 (2026-12-19), §§1, 5–11.
This specification contains no new corpus results.

| RQ | Question | Unit and evidence |
|---|---|---|
| RQ1 Exposure | Where is bytecode distributed, what source is available, and which occurrences are eligible for loading under declared conditions? | Selected artifacts and outcomes; occurrences × environment; same-release wheel/sdist pairs including negative pairs |
| RQ2 Consistency | How does shipped bytecode agree with uniquely matched source compiled under stated settings? | B–S and independently B–P by compiler profile; unmatched/ambiguous cases retained in accounting |
| RQ3 Recoverability | Which properties survive source recovery and recompilation? | All planned occurrence–tool attempts, including source-present subjects; stages and B–R comparisons |
| RQ4 Implications | Does representation change a verified answer to the same inspection question? | Matched subject–query observations and workflow transitions; agreements and unresolved cases included |

Freeze inventory, paired-release, structural, graph, diagnostic and control
cohorts separately. A selected wheel is one build, not every release variant.
Do not replace missing historical artifacts with current releases. Distinguish
projects, releases, artifacts, occurrences, payloads, attempts and review questions.

## Representations and context

B is exact immutable shipped bytecode. S is compiled local source; P is compiled
independently matched same-release companion source; R(tool) is compiled exact
extracted recovery output. Store source bytes separately. Source exists even if
compilation fails; local absence persists when P exists. Match candidates before
comparison and never choose the one that maximizes agreement.

Persist a pair plan with subject, target placeholder, interpreter/environment,
compiler profiles, peers/digests, entry points, queries, scope and analysis settings.
Context ID covers held-fixed fields; view ID includes target bytes. Reject
incompatible pairs. Whole-view experiments record every changed/omitted module.

## Exposure and loading

Preserve raw paths and ordinals, canonical paths, read errors, collisions and
bytes/digests. Pair by normalized project and exact release. Retain local and
paired candidate sets and ambiguity. Project wheel paths from WHEEL metadata and
purelib/platlib relocation. Sdist presence alone does not establish installation.

Under a declared filesystem scenario distinguish ignored source-less tagged
caches, compatible standalone candidates, competing source, conditional cache
validity, incompatible formats and unresolved layouts. Use actual or declared
installed timestamp/size or runtime source-hash evidence; archive timestamps are
not installed timestamps. Cache validity does not establish body consistency.
Separate preserved/regenerated-cache scenarios. A loader keyword is triage only;
file-specific references require resolution evidence. Loading eligibility, static
root reachability and observed execution are separate; user execution is unmeasured.

## Shared comparison

Compile with the matching runtime, explicit optimization, original encoding and
no inherited flags. Freeze a primary profile and separate optimization 0/1/2
sensitivity when settings are unknown. Retain patch-build uncertainty.

Keep raw, structural and query observations separate. Preserve typed constants
(bool/int, float bits, bytes/text), nested code references, arguments, flags,
stack size, lexical bindings, packed operands, control flow, multiplicity and
exception regions. Record normalization losses. Never use code-object `repr`
as identity or guess headers by trial deserialization.

Align independently of the measured property; preserve ambiguous definitions,
lambdas and sites. Graph IDs/constant indexes are within-view locations only.
Use same/different/unknown/not_applicable with reasons. Directional differences
require comparable coverage/alignment. Keep partial witnessed facts. Complete
empty syntactic answers may agree; incomplete empty answers remain unknown.
Missing graph edges do not prove behavior impossible.

## Queries, workflows and review

Begin with Q1 definitions, Q2 static imports and Q3 reported call targets.
Add Q4 branch guards, Q5 parameter-to-argument dependencies and Q6 exception
coverage after validating witnesses and controls. Preserve scope, multiplicity,
branch polarity and interprocedural context.

W1 uses local source; W2 fills missing source by recovery in a fixed tool order;
W3 adds bytecode facts and exposes conflicts. Optional W1+P consults companion
source. Recovery over all bytecode is a separate policy. Give every workflow the
same inventory. Automated cost does not measure human productivity.

Probability-sample agreements, differences and unresolved cases across projects,
formats, versions and tool status. Keep diagnostic samples separate. Two reviewers
independently assess narrow facts with conclusions/tool names hidden where feasible.
Keep initial labels, evidence, disagreements, adjudication and unknowns. Dynamic
validation is restricted to trusted authored controls. A verified fact difference
still needs a declared workflow consequence before claiming practical impact.

Report counts before rates. Recovery yield uses all planned attempts; conditional
agreement uses comparable pairs and reports planned-pair coverage separately.
Report concentration, occurrences and unique payloads. Weight sampled estimates
by inclusion probability and resample projects as clusters. Census counts describe
the frozen snapshot. Eligibility bounds use one fixed denominator: confirmed
cases below, confirmed plus unresolved potentially eligible cases above.
