# Unreleased work snapshot

*[한국어](WORK_SNAPSHOT.ko.md)*

This snapshot collects the current local implementation, existing worktree
changes, examples, generated contracts and review work. It is **not a release**,
not full Matplotlib/Seaborn parity, and not attribution of every change to one
coding session. Package/editor **1.0.0** and spec **0.1** remain unchanged.

## Included work

- Opt-in raw-data statistics, weights/units, categorical/distribution options,
  scatter/line semantics, and legacy-default compatibility.
- Facet, joint and numeric pair composition, histogram/KDE grid subsets.
- Typed heatmap controls, optional advanced regression/residual effects and
  hierarchical clustermap with source-data/metadata alignment.
- Python/Rust editor integration, browser import/edit paths, bilingual guides,
  regenerated schema/capabilities/reference and executable visual examples.
- Strict JSON/data/output fixes: malformed row types/row-width truncation, Windows
  read-only staging cleanup, Rust reserved-key reinterpretation and omitted
  spec-version consistency, and missing categorical x becoming a phantom label.
  Rust denial responses now retain security headers; declared oversize bodies
  are rejected before upload. Query ingestion now closes its own cursor without
  closing borrowed cursors/connections or committing the transaction. Python
  framing is explicit; Rust checks unknown-size bodies before every handler. See the
  detailed findings and limits in the tracker. Fine-unit NumPy/Polars timestamps
  now preserve ISO precision; the Rust smoke CI installs its optional effects.

## Verification and review state

- **Latest operator target: v1.1 completion.** This supersedes the earlier v1-only
  stabilization limit, not release/tag/publish authority or full upstream parity.
  Operator-createdLoop8 is active every5m; no cancellation or expired-loop revival
  is inferred. Broader remainders/gates still remain.
- Historical CI6bc3eb2/39487189523 failed Python3.12 before tests: newly published
  critical certifi advisory in the audit tool's own lock; Python3.10 cancelled,
  not passed. Selective certifi2026.10.19/generated lock revision5 passes all three
  local audits, release tests3P and packaging. Exact47d042aCI39493638843 now ALL5SUCCESS; no ignore.
  [Scoped evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/audit_certifi_patch_verification.json).
- Swarm facets/selected empty frames:29new/1098related/floor196P/CLI3/full native
  HTTP+browser pass. Empty frames add no data/guides, share original size domains;
  plain empty still invalid and SetData/filter/option boundaries remain. Exact52acc3f
  CI39461524891 ALL5SUCCESS verifies this runtime. Warnings retained.
- BASE-05 partial map:53 classified IDs(52 scoped existing evidence, JSON-09 needs
  additional meaning tests)/97 unclassified. Recorded863 passed Python nodes and
  source receipts rechecked, not a new863-case run. Historical12 optional skips stay
  recorded; separate declared uv overlay95P0skip actually executed those cases.
  Runtime/tests remain unchanged by mapping docs; exact47d042aCI39493638843 ALL5SUCCESS.
  [Publication evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/review_map_publication_post_audit.json).
- Named Swarm-only sizes:18new/1069related/floor167P/CLI2/full nativeHTTP+browser
  pass; original-row pooling/limits share sizes/guides only, local colours/rows keep.
  Mixed-family/facet/empty/style/date remain rejected. Exactee876CI ALL5P is prior
  categorical proof; new runtime needs fresh CI. Warnings/partial neighbor coverage retained.
- New categorical swarm size/order:33new/1051related/floor149P/CLI2/full native
  HTTP+browser pass; stable rank/cohort/observed-only guides with exact shared
  helper AST preservation. Exact1dbCI ALL5P is prior numeric proof; new runtime
  needs fresh wholeCI. Style/date/shared/facet remain unsupported, warnings retained.
- New numeric size-only swarm:31new/1018related/floor116P/CLI2/fullnativeHTTP+
  browser pass; selected cohort/area-guides/JSON-source preserve, closed unsupported
  shared/facet/style/date modes. Exact3d51CI ALL5P is prior native-fix proof, not
  this new public runtime; publish for fresh wholeCI. Warning counts remain explicit.
- Native swarm size-array fix: pairwise radii/per-point gutters preserve old scalar
  geometry while normal artist edits no longer overlap.30new/616related/floor83P,
  native invalid-setter warning retained; no public size-semantic API. Exact24cd
  CI39415317017 ALL5P; heldb7350de verified unchanged and published for new CI.
- Latest B6 numeric interval band:39new/613related/floor41/CLI2/full nativeHTTP+
  browser pass, raw float endpoints/positive durations-height/source-overlap safety.
  Exact8eeCI39408472076 ALL5P; held480068a verified unchanged and published now.
  New interval source needs fresh wholeCI; the previous hold did not cancel jobs.
- Latest B6 single numeric event train:32new/572related/floor34/CLI2/full native
  HTTP+browser pass; raw offset/length/source/duplicates with strict linear limits.
  Initial floor dashed-zero legend failure retained/fixed without epsilon or lost
  label. Exact5eCI ALL5P validates prior HTMX, new event source needs wholeCI.
- Browser sync now waits for actual HTMX request/swap/settle completion after
  networkidle. Controlled delayed-DOM recovery failed before and passes after;
  all eight importing browser modules42P on3.12/isolated3.10. Preserve initial
  separate robust-compare failure; no product or timeout relaxation, new CI needed.
- Fixed native smoke scenario order: fresh-history boundary checks must run before
  recent-layer opens, which are undoable in Rust. Baseline6dWindows/Py3.12native
  smoke failure reproduced; all assertions kept. Full local nativeHTTP+browser0/
  connected118P/Rust22P6ignored/10checks pass. New CI needed, not stale full-suite proof.
- Integrated operator-merged e752175 dependency updates without rewriting either
  history; synced the locked venv. Post-merge full4165P/32skip/17warnings,required
  browser/PGF/Tectonic3P,floor100P,Rust22P6ignored,nativeHTTP3/schema/wheel and all
  three Python lock audits pass. Fixed the stairs fixture's missing bins value.
  Initial browser/Rust timing failures are retained; unchanged serial/full rechecks
  pass,not a claimed flakiness fix. Cargo-audit unavailable; LinuxMSRV needs CI.
- Latest B6 supplied-height stairs:29new/382related/floor31/CLI2/nativeHTTP3case
  pass; source/edges retained, explicit linear vertical outline limits. LocalRust
  22P6ignored/12checks; LinuxMSRV/fullGUI need CI. Baseline24baf now cancelled with
  minimumP/RustLinuxF/threecancels; publish queued fix+stairs,notoldpass.
- Native contract follow-up: old hardcoded kind count caused24bafRustCI failure;
  now exact raw JSON metadata preservation/stem/WLS assertions. LocalRust22P/
  6ignored+Python291P/actualWindowsnativeHTTPJSON-PNGundo-redo pass,notLinuxMSRV/
  GUI approval. Verification unit local while PythonCIjobs run;no stairs added.
- Latest B6 vertical numeric stem:34new/343related/floor36/CLI3pass, real gallery,
  closed option/data limits and primary/y2/log geometry. No old images replaced.
  Baseline2dCI failed generated gallery weights-row drift in full/minimum; new
  gallery sync/drift guard fixes it. First new-SVG packaging failure is preserved;
  final file placement/checks pass. New whole CI still required, not old pass.
- Latest B5 weighted poly/log-x point fits/raw residuals:35new/467related/floor35/
  CLI3pass, explicit no weighted inference/joint; original data and unweighted
  behavior retained. ExactefdcwholeCI ALL5P covers prior ECDF, not new WLS source.
- Latest B4 ECDF marginals/diagonals:27new/328related/floor27/CLI2pass. Exact cohort/
  ties/log/mass axes and default compatibility are preserved; no weighted/complementary
  grid options. Floor201Pyparsing/1old extreme-count ticker warning are recorded.
  Exact3f2wholeCI ALL5P validates prior binned work, not these new ECDF paths.
- Exact existing-v1.0.0 checksum/certificate/repo-workflow-tag-source verification
  and current scoped permission/audit guards make CI-08/09 PASS.34related/floor6
  pass/three locked audits clean; no downloaded code executed/new release created.
  Integrity/build provenance is not current-main runtime safety. Unit local duringfa1CI.

- Latest author-reviewed fixed-env baseline/control/diffs plus independent
  group/coordinate/canvas checks make CI-04 PASS in scope.76related/floor3passes;
  zero-pixel wrong-group control proves image similarity is not semantic validity.
  No old baseline replaced/automatic rebaseline/human-AT claim. Exactce717CI ALL5P
  validates prior CI-format fix; queued state+visual tests need fresh wholeCI.

- Latest independent5704trace oracle, reviewed deletion-minimal redo fixtures and
  five isolated mutants make CI-03/05 PASS in scope.52related/floor9passes and
  25controlpasses→23intentional mutant failures are not whole mutation coverage.
  Original runtime hashes/import isolation verified; no real checkout patch/reset.
  Current test unit stays local duringce717CI39212306093, not new wholeCI proof.

- Latest bounded same-data API/Python/Rust cold/warm/component probes plus explicit
  aggregation/history guidance make PERF-05/07/08 PASS in scope.79related/floor15
  passes preserve semantics/source/pixels; no streaming/SLA or new optimization.
  21dCI failed one old literal-command-format test; corrected test keeps whole-suite,
 60min/timing/JUnit/no-selector contract. Oldfailure/3.12cancel remain recorded.

- Latest required browser/TeX JUnit paths and matrix/ordering evidence make
  CI-02/06 PASS in scope.20new/37related/floor20pass; controlled absence is3SKIP/
  pytest0/gate1, real6paths pass and2x41original/shuffled cases agree. Reader bounds,
  distinct artifacts/cache and unchanged release guards are not signed provenance.
  Exactd221CI ALL5SUCCESS validates046/checkpoint; queued docs+new gate need freshCI.

- Latest paired README/recipe execution, API-delta inventory and evidence-level
  author report make DOC-01/02/03 PASS in scope.63related/floor9passes and198file
  links support claims, not independent release approval. Examples now close
  returned save Figures; API ownership/output bytes stay unchanged. DOC-04/05/06
  remain OPEN/decisionNOTRELEASEAPPROVED. Doc unit stays local duringd221CI.

- Latest gesture/undo evidence, bounded one-state default-reducer checkpoint and
  separate opt-in provenance recipe make HIST-07/08/OUT-10 PASS in scope.201related/
  4actualbrowser/floor10passes preserve events, listeners, snapshots and image
  bytes; measured replay speedup trades one extra supported Spec, not history loss.
  Exact06fCI ALL5SUCCESS validates044/045; publish layer+checkpoint for freshCI.

- Latest FIND-046 guards1024total layers before raw decode/add/facet/joint copy,
  not palette candidates.12new/591related/floor12/6HTTP and boundary snapshots
  agree; SEC-04 stillRUNNING for text/other algorithm/CPU/totalmemory scope.
 1024fixture costs are bounded observations, not universal safety. Keep this
  layer effect local during06fCI39196761559; fresh effect-source CI remains needed.

- Latest FIND-045 adds40millionpixel owned-effect checks before native canvas/
  save/tightwork, preserving sourceDPI/capped previews and old output/cache on
  failure.18new/315related/4OSskips/floor18/8HTTP pass; SEC-04 stillRUNNING for
  other complexity/CPU/totalmemory scope. Exact2a96CI ALL5SUCCESS validates prior
 041/042/043; publish queued structure+effect for fresh exact-source CI.

- Latest FIND-044 bounds raw/action/native figure expansion at256panels/cells,
  retaining positive-index auto-growth99/255 and accepted snapshots.11new/
  489related/2OSskips/floor11passes,6HTTP/13guarded outcomes agree. SEC-04 remains
  RUNNING for export/other complexity, not hard app memory/CPU safety. Local
  structure effect awaits full-source CI after ongoing2a96CI39191652835.

- Latest FIND-043 bounds bivariate grids at512 before quadratic allocation;11new/
  263related/floor11passes and4HTTP preservation checks agree. Private resource
  Job measurements distinguish18outcomes; structure/exact-export risks remain,
  so SEC-04 is RUNNING, not a global resource-safety claim. cb2CI's pinch Redo
  hit-test failure is separately corrected to UI Enter/local4pass; freshLinuxCI
  still needed. No forced clicks, new dependency/version or broad budget framework.

- Latest shared htmx/license/native-browser hash and4controlled version cases,
  release metadata mismatch test and176related/floor2passes make RUST-07 PASS
  in matching-source scope. No package-label runtime handshake/new runtime added.
  Full canonical smoke's outer-budget timeout remains inconclusive, separate from
  focused browser success. Baseline489aCI failed immediate-focus assertions;
  bounded observable-focus waits pass4locally but need newLinuxCI. Publish the
  queued HTML/assets/testfix without claiming the old run succeeded.

- Latest FIND-042 adds error-alert/current-page semantics without changing action
  or focus policy. Newpure3/actualkeyboard-only journey plus169related/6browser/
  floor3passes make EDIT-08 PASS in Python scope. EDIT01..09 reviewed, not human
  AT/native-control certification; long forwardTabpaths remain documented.
  New HTML effect stays local during489aCI39183500953; priorCI is not its proof.

- Latest FIND-041 adds public field context to decoder failures without changing
  error kinds/union acceptance.9new/386related/2OSskips,26actualCLI/UI/native cases,
  3browser/floor9passes make EDIT-07/09 PASS in scope. Not a generic redactor or
  new RPC. ExactB9CI ALL5SUCCESS validates prior040; publish three queued units
  for fresh decoder-source whole CI. Versions/dependencies/releases unchanged.

- Latest valid/bad/valid file and injected SVG-save failure UI sequence preserves
  cached state/history/draft/resources, then edits/exports/downloads successfully
  without changing source files.229related/6OSskips,4actualbrowser/floor43passes
  make EDIT-06 PASS in scope. No runtime change. Scaled+recovery units stay local
  duringnewB9CI39178688403; broader error/agent policies remain separate.

- Latest3emulated Chromium DPR/CSS/visual-viewport cases preserve high-DPI preview
  data frames/keyboard/focus/undo/redo and600DPIeditable state.178related/8actual
  browser/floorpure7passes make EDIT-02 PASS in scoped emulation, not all hardware.
  No runtime change. Published queued D535+B9after exact4bcCI ALL5SUCCESS; new
  B9CI39178688403is running. Current scaled test/docs remain local.

- Latest shared-session test observes two tabs/raw-action arrivals and serial
  commits without lost fields or partial preview, matching pure state and fresh
  PNG.169related/1OSskip,4actualbrowser/floor8passes make EDIT-05 PASS in local
  scope, not live collaboration/independent tab panels. No new runtime changes;
  keep tests/docs with queued response-order effect local during4bcCI.

- Latest FIND-040 protects newer HTML inspector state from late older replies
  using ephemeral UI response generations, not new spec/history revisions. Actual
  delayed-route DOM/spec/preview pixel hashes agree;179related/8browser/floor2
  passes and activeLSP5clean make EDIT-03/04 PASS in local scope. Requests remain
  committed, page reload needed after server restart. Effect stays local during4bcCI;
  older CI is not response-order effect proof.

- Latest FIND-039 fixes Python editor y2 data handles incorrectly reusing primary
  y limits/scale.15frame comparisons/newpure5/browser1,209related/1OSskip,6actual
  browsercases/floor17passes preserve primary/title/legend meanings and undo/redo.
  PLOT-11 is PASS in supported scope; allPLOT reviews scoped, not native parity.
  Baselineb8CI is ALL5SUCCESS; publish alpha+coordinate runtime effects for freshCI.

- Latest FIND-038 fixes ignored annotation text+arrow opacity in one shared
  branch, preserving default RGBA/native clipping/z-order. Manual overlay values
  and zero-alpha pixels agree:245related/floor12passes, activeLSP3clean. PLOT-09/12
  are PASS in scope; PLOT-11drag/coordinates remain separate. Runtime effect stays
  local duringb8CI(Rust/minsuccess,twoPytestrunning); priorCI is not alpha-fix proof.

- Latest shared/log checks verify9axis tables/3conflicts and supported domain
  policies:214selected/floor214passes.1841Pyparsing and2MPL3.8image warnings are
  distinguished; pixel/strict-warning probes preserve RGB/data/previous output.
  PLOT-05/10 are PASS in scope, not all extreme ranges. Exact3bCI39166807390 is
  ALL5SUCCESS, validating the numerical effect runtime. Publish the three docs
  units; no code/version/lock/release changes in these verification units.

- Latest12role-aware original-row traces preserve values/weights/units and strict
  invalid-input boundaries.388boundary-selected/floor388passes plus489classified
  Pyparsing deprecations make STAT-08 PASS in scope. STAT01..08 are reviewed in
  documented corpora, not universal statistical/API certification. No runtime/new
  tests; distribution+pairing docs stay local during3bCI(2Rustsuccess/3Pythonrunning).

- Latest8manual box/24violin checks and seed0jitter reordering/fresh-process
  export/RNG observations agree.408related/floor407passes with1649classified
  Pyparsing deprecations make STAT-06/07 PASS in supported scope. No new runtime/
  random API/test framework. Docs stay local during3bCI(2Rustsuccess/3Pythonrunning);
  prior numeric effect still needs the exact new whole CI result.

- Latest KDE285existing/24independent mixtures and bimodal grid verify bandwidth/
  PDF/CDF/tail mass/singular behavior:359related/floor285passes,317Pyparsing
  deprecations classified in repeated floor run. STAT-05 is PASS in supported
  corpus, not a new kernel/fallback contract. BaselineefCI is ALL5SUCCESS;
  publish queued numeric+histogram+KDE units for fresh effect-source CI.

- Latest histogram check reuses186existing cases and38independent Decimal rows:
  weighted boundaries/in-range denominators/density area/CDF/geometry/exports agree.
 269related/floor186passes and warning classification(all257Pyparsingdeprecations)
  make STAT-04 PASS in scope, without runtime/newtest changes. Numeric+docs units
  stay local duringefCI(last3.10Pytestrunning/other4success).

- Latest FIND-037 fixes legacy polynomial covariance under/overflow and explicit
  rank/arithmetic errors in the shared helper, with independent mean-fit OLS
  bands/original units/file cleanup intact.201related/floor19passes make STAT-03
  PASS in scope, not all huge-axis rendering. Effect stays local duringefCI.

- Latest quiver/3D/polar data-space checks and scalar domains/masks/colourbar or
  numeric-legend checks pass229related/floor12cases. PLOT-07/08 are PASS for
  supported combinations without new API/schema/runtime behavior. Baselineb777
  has4success/lastsitebuildrunning; preparation+projection units stay local.

- Latest preparation inventory separates5synthetic inputs from42shared JSON result
  snapshots and private raw logs, with explicit targeted-scan limitations. A conflict
  table records preserved contracts/rationale without new approval.313existing
  tests and7quality checks pass; BASE-06/07 are PASS in scope, not broad privacy
  certification. BASE-05 mapping remains separate; docs stay local duringb777CI.

- Latest isolated intentional drift/restoration checks use the real schema sync
  checker and cross-check action36/layer37 declarations.231related/floor4passes
  make JSON-11 PASS in scope without changing runtime/generated bytes or layer
  schema strictness. Keep the test/docs unit local during161CI; BASE and nullable
  semantic audits remain separate.

- Latest actual Windows readonly/locked targets and controlled ENOSPC/extension
  failures preserve bytes/staging/Figures. Open success/caller-close/weakref and
 80effect resource traces pass bounded scope:128related/6OSskips/floor17passes.
  OUT-04/05 are PASS, not all-ACL or long-session native-leak certification.
  Runtime is unchanged; keep test/docs local during161CI.

- Latest finite pattern/legend mappings and fixed one-column colour/grey review
  distinguish luminance from category separation. Thin marks and6transparentbands
  retain explicit limits; wording/gallery no longer promise unlimited distinction.
 77related/site9/floor8checks pass. COLOR-06/07/09/10 are PASS in this review scope,
  not printer/observer certification. Baseline16aCI is ALL5SUCCESS; publish queued
  report/doc/gallery units and inspect current-source CI.

- Latest final-HEX report/mapped-float lightness fix preserves generation while
  exposing evaluated CVD conditions and nominal-vs-output differences. Reference
  matrices, N±1 metrics and deterministic ties/process outputs pass:141related/
  floor18checks. COLOR-03/04/05/08 are PASS in measured scope, not certification.
  The earlier report hold protected16aCI to completion; later colour review is above.

- Latest complete caller-rc restoration/alternating-style/fresh-process checks
  make LAY-08 PASS in equivalent ambient conditions. Physical0.02inch padding
  improves150/300DPI geometry; low75DPI dense residual keeps LAY-09 RUNNING.
 88related/floor6passes and8quality checks retain source/state/vector sizing.
- Baseline5caCI39142799672 is ALL5SUCCESS, before queued guide/padding changes.
  Publish the pair and obtain exact current-source CI rather than retroactive proof.

- Latest mixed-guide bbox/actual renderer checks fix secondary-label/outside-legend
  overlap and coalesce only matching explicit ungrouped point/line identities.
 185related/floor14passes retain raw identities/manual anchors/fixed canvas and
  impossible-fit warnings. LAY-05 is PASS in scope; the earlier local hold
  protected5caCI until completion.

- Latest actual font files/glyph indices/bboxes distinguish available Hangul,
  missing minus/family and logged variable-weight fallback. CJK/long-group bounds
  plus earlier support/warning corpus make LAY-04/07 PASS in measured scope, not
  typography across all systems.97related/floor5checks pass with expected warnings.
  No runtime font rewriting/downloading; publish with queued layout diagnostics.
- Baseline66feCI39139498998 is ALL5SUCCESS; it predates the local layout effect
  change and does not replace the next current-source workflow result.

- Latest automatic layout warns on remaining title/suptitle/named-legend bounds
  or mutual overlap and avoids negative solver rects. CLI/warning-as-error paths
  preserve canvas and owned cleanup.145related/floor9checks pass. LAY-06 is PASS;
  LAY-04 was partial here; later installed-font/CJK observations above add that corpus,
  still not universal legibility.
- Previous805floor/native jobs completed successfully but the matrix failed its
  known platform type check. Published hotfix/preset66feCI has now succeeded;
  the later local layout effect still needs its own result.

- Latest5TeX presets×2columns×2fractions match both previews and actual PNG/PDF/
  SVG boxes in20rows. Existing size/style priority is explicit; runtime behavior
  and calibration are unchanged. LAY-03 is PASS for current registry values.
  Related58/floor24passes and8quality checks pass. That earlier hold ended after
  the prior floor completed and the hotfix/preset units published together.

- Latest805CI exposed2Linux Pyright errors in the extracted Windows factory, not
  a renderer/test failure. Explicit platform guarding restores that boundary;
  both Linux/Windows global checks pass locally, with4runtime tests/1OSskip.
  A fresh Linux guard execution/CI is still needed; the tooling fix is now published.

- Latest HTML/SVG literal/draft decode-once and actual raw-editor4payload checks
  preserve data without added active nodes. Explicit trusted PGF escaping/math
  compiles; OUT-09 is PASS, not an untrusted-TeX sandbox or all-font guarantee.
  Connected72passes/floor6passes and185classified upstream deprecations retain scope.
- Baseline06dCI39131994074 is ALL5SUCCESS. The queued tooling/tests have their own
  local results and can now publish; later CI still needs its exact current result.

- Latest reference-bearing deterministic exports retain labels/links without volatile
  dates/IDs. PGF relocation/missing/failure semantics and4real TeX/bibliography
  combinations pass; compiled PDFs retain resolved numbers,5embedded fonts each
  and actual DOI annotations. OUT-02/06/07/08 are PASS in this installed scope.
  Related70passes/no skips and floor6passes retain PGF non-transactional/OS/font
  limits; runtime is unchanged and the earlier local hold protected06dCI to completion.

- Latest137second session trace reclaims owned Figures and keeps handles/temp
  counts flat while history/cache changes are explicit. RSS/native lifetime still
  needs longer observation; PERF-04 is RUNNING, not leak-free certification.
- The sampler itself recreated ctypes types;20no-render calls reproduced662object
  growth. Lazy Windows bindings now reuse types without caching PID measurements;
  corrected session rerun/63related checks/2OSskips and6quality/package receipts pass.
  No product render/state change; the earlier tooling hold protected06dCI to completion.

- Latest owned Matplotlib effects use shared reentrant serialization after2serial/
  concurrent export mismatches. Three-format exact hashes, independent session
  previews/layout and nested calls pass:231connected/9site/floor6checks. PERF-06
  is PASS within owned calls; external Figures/pyplot remain caller-coordinated.
  This effect unit stays local during current31eCI, with no throughput promise.

- Latest independent-worker rows×history matrix completed6targets and explicitly
  stopped3at dispatch budgets; unknown undo/redo remains null, not zero. Core-PID
  RSS/peak is observed, not whole-app/native-renderer or hard-limit proof. PERF-02
  is PASS in scope;62related tests/2OSskips and6quality/package checks pass.
  No replay/alias optimization. Hold the new script/test/docs unit during31eCI.

- Latest renderer keeps supported empty marker/style values rather than automatic
  fallback.20representative cases agree across schema/Python/CLI/typedRust and
  both rawJSON editors40times; JSON-09 remains partial for other nullable meanings.
  Related266passes/floor79passes/native22passes are scoped; numeric0/defaults stay.
- Baselineea1CI39125371498 is ALL5SUCCESS before this token fix. Publish the queued
  performance/fixture changes, but don't call that baseline current-source proof.

- Latest bounded warm1k/10k/100k-row cost profile separates core editing, JSON and
  render/save. Title dispatch medians0.803/6.993/67.867ms; measured copying dominates
  a separate instrumented profile, not a guarantee on all hardware. PERF-01/03 PASS.
  No core optimization/alias-safety reduction; only the reproducible script is new.
- Exactea1Linux/Windows foreground descendant and currentMSRV checks passed20/21
  tests (5/6helpers ignored), so RUST-04 is PASS in its documented non-detached scope.
  The earlier publication hold protected its full CI until that run completed.

- Latest foreground descendant timeout now uses a held Windows tree/fresh Unix
  process group, bounded cleanup command and explicit cleanup-error diagnostics.
  Windows21tests/6helpers ignored and normal native bridge pass; later remote
  Unix/MSRV controls above now confirm that scope. Detached workers remain unsupported.
- Baselinee728CI39122032427 is ALL5SUCCESS. It predates the cleanup change; queued
  local units can publish, but CI-01 is not retroactive proof of this new runtime.

- Actuale728Linux floor completed2872passes/26optional+TeXskips/3906warnings;
  exact source and complete skip summary support4staging symlink passes. Both OS
  native jobs passed19tests/3helpers ignored plus HTTP path checks. SEC-06 is now
  PASS for measured policies, not a sandbox/all-OS guarantee. The later privacy/
  cleanup changes retain their own evidence; the earlier full jobs have now succeeded.

- Latest default-log probes preserve state/PNG and do not record synthetic input
  markers or tracebacks in Python/Rust stdout/stderr. Same-client draft/diagnostic
  output remains intentional.211related/floor1checks pass; runtime code is unchanged.
- Current3Python-lock audits and69Cargo-registry OSV queries report no known
  advisory within their scoped snapshots, not security certification. SEC-08 is
  PASS. The local test/docs publication hold protectede728CI until it completed.

- Latest CI full/floor separation retains the ordered60-file floor and complete
  full/browser/Rust checks under3finite60minute Python jobs and2Rust20minute jobs.
  Same TeX/system-font prerequisites and both timing reports are preserved.
  CI/release7passes and critical floor39passes/4skips are local, not5job remote proof.
  The ownership/docs queue can publish with this change; CI-01 still needs that run.

- Latest staging ownership and fixed HTTP path/query guards pass; normal PNG/PDF/
  SVG references stay offline data. Related128passes/6OSskips and floor80passes/
  4symlink skips were local; the later Linux result above covers those cases.
  SEC-07 is PASS. The exclusive reservation prevents collision deletion.
- Baseline621CI ended cancelled at1hour during floor checks after3.10Pytest passed;
  other3jobs succeeded. The floor now has separate finite execution without
  dropping coverage; this prior cancelled run is not all-green.

- Latest Windows TMP controls12cases distinguish observed venv startup limits from
  core/capture. ShortTMP/longTEMP on the same interpreter passes native open/action/
  PNG and long source preservation; related47checks pass. PKG-06 is PASS only for
  this supported host configuration and documented limits, not general descendant
  cleanup or all long paths. That earlier diagnostic did not change product runtime.

- Latest locked43-package snapshot/repeat sync, separate isolated PEP517 backend,
  equal55-member observed wheel builds and an independent core consumer pass.
  Both matching-checkout source editors start with expected shared assets; PKG-08/
  09 are PASS. Runtime code is unchanged; this is not release or universal-byte approval.
  The earlier documentation publication hold protected621CI until it settled.

- Latest82optional-related and floor11passes/13warnings plus installed-wheel7
  progressive extras stages/98CLI calls pass outside checkout. Missing effects
  now explain the right extra without masking other imports. Browser binary
  absence is distinct from package installation; PKG-02/04 are PASS.
- Baselinee14CI39111782233 succeeded in all4Python/Rust OS jobs; these later guards
  still need their own integrated run. Windows93/336character file/lock paths pass
  from short cwd; the later TMP control above now explains that observed startup limit.

- Latest249field/marker+169connected passes, floor174passes/13warnings and native
  JSON recovery18boundary cases retain explicit marker0 without changing automatic
  defaults.139nullable schema/Python field states pass; JSON-09 broader parity is
  pending. JSON-12 bounded corrupt/large API/CLI/HTTP recovery is PASS.
- Baseline063CI completed cancelled:3.10 exceeded45minutes per annotation; both
  Rust and3.12 passed. Full tests remain; finite60minutes and25slowest timings are
  configured for the next run. Two local units can now publish, not release/tag.

- Latest core subset195passed; new35cases pass on current/floor stacks. Bool/
  noninteger layer indices no longer choose targets or leak TypeError. Core hashes
  agree across process environments and guarded core effects remain dependency-free.
  The publication hold protected baseline063CI until it completed.

- Latest native19tests passed/3helpers ignored and14controlled output boundaries
  passed. Empty render artifacts no longer commit; spec/PNG/redo/recovery checks
  cover missing optional effects and fault paths. RUST-03 is PASS, but timeout
  descendant ownership remains partial in RUST-04. Prior6preview cases retain scope.

- Latest data/JSON subset **291 passed**, floor subset **61 passed/201warnings**;
  native **16 passed/1helper ignored** includes additive-capability coverage.
  Raw group masks no longer string-coerce mixed IDs. Earlier broad results below
  predate later renderer changes; the current JSON-09/12 status is recorded above.

- Latest optional full run: **3423 passed,2 OS skips,1 warning**, before a QA-only
  contour API adjustment and minimum-environment banner. Corrected72P0 cases
  separately passed on both stacks; do not treat the prior run as a later rerun.
- Minimum53files were covered exactly once in8batches: **2573 passed,25 optional
  skips**. This is not a single ordered run. A real no-dependency wheel install
  outside the repository passed core and console/module CLI checks.
- Earlier history199/browser32 and other focused receipts retain their own scope.
- Phase12 isolated all-extra Rust smoke passes locally. Last native-unit run
  **15 passed,1 helper ignored** and browser/HTTP are earlier phase11 receipts.
  Form/JSON/chunked body probes cover39sequential cases with server-PID lifetime
  peak observations, not native-renderer-child/whole-app CPU/memory/concurrent
  limits. Compiler **1.99.0** is not MSRV verification. The earlier Windows
  transport abort cause is not claimed fixed.
- Ruff/Pyright, generated-contract sync and clean sdist-to-wheel checks passed.
- [Portable verification receipts](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/verification_receipts.json)
  preserve path-redacted result summaries, environment/source fingerprints and
  original-log hashes. Raw logs remain local; the summary is not a fresh run.
- [Adapter receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/data_shape_verification.json) and latest
  [missing/state receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/missing_state_verification.json)
  record source hashes, command scopes, results and cursor samples.
- [Editor-boundary receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/editor_boundary_verification.json)
  records the latest13 successful commands and shared state hashes, retaining
  limits and prior failed-run notes rather than erasing them.
- [Codec/path receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/codec_path_verification.json) records
  24 models/272 fields, typed Python→Rust→Python round-trips and redacted child
  argv from a separate Windows venv. Later Linux/Windows proof is in phase14.
- [Table/SQL receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/table_sql_verification.json) records
  real optional-library versions, format/ownership scopes and cleanup of the
  isolated venv, without changing project packages/locks.
- [Body-boundary receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/body_boundary_verification.json)
  preserves framing/size/status/state and corrected worker-PID observations.
- [Temporal/CI receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/temporal_ci_verification.json) records
  precision and CI dependency fixes. Published359277c CI had successful Python
  jobs but failed Linux Rust smoke/cancelled Windows; remote rerun is pending.
- [Scalar/provenance receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/scalar_provenance_verification.json)
  records explicit unsupported-value rejection and the non-shadowed test recorder.
  Linux914a402 failed provenance; later781f3f5 Rust jobs succeeded on both OSes.
- [History-policy receipt](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/history_policy_verification.json)
  records current document/no-op/replay/UI checks. Remote781f3f5 Linux/Windows
  Rust jobs and Python3.12 passed; Python3.10 cancelled, so the full workflow
  was cancelled. Remote success is not retroactive proof of the later UI fix.
- [P0 completion evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/completion_p0_verification.json)
  connects independent numeric/geometry/export references, floor batches, installed
  artifacts and baseline92238f3 CI success. Incomplete attempts are not counted.
- [Data/JSON policy evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/data_json_policy_verification.json)
  connects group identity, empty/singleton/order and structural JSON checks.
- [Bridge/preview evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/bridge_preview_verification.json)
  records bounded failure output and native preview/session contracts.
- [Bridge fault evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/bridge_fault_verification.json) records
  isolated failure injection and baselinefe4449d CI cancelled(3.10 cancelled;
  both Rust/3.12 passed), not proof of the later artifact guard.
- [Core boundary evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/core_boundary_verification.json)
  records reference/type failures, cross-process hashes and current/floor checks.
- [JSON semantics evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/json_semantics_verification.json)
  records139field meanings, marker forwarding, bounded input recovery and CI timeout.
- [Installed matrix evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/installed_matrix_verification.json)
  connects actual extras, wheel/source hashes, outside CLI and bounded Windows paths.
- [Isolation/source editor evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/isolation_source_editor_verification.json)
  separates lock, fresh-range drift, isolated backend and actual matching-source startup.
- [Windows TMP boundary evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/windows_tmp_boundary_verification.json)
  records interpreter/capture/environment controls and the same-interpreter bridge result.
- [File/sink evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/file_sink_verification.json) records owned
  staging, route policies, offline sink controls and separate CI budget exhaustion.
- [CI floor-split evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/ci_floor_split_verification.json)
  records unchanged scope/prerequisites and local runner/critical-subset checks.
- [Privacy/advisory evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/privacy_audit_verification.json)
  records default synthetic log probes, exact lock snapshots and audit limitations.
- [Remote floor/native evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/remote_floor_verification.json)
  retains completed-job log hashes, skip scopes and source-based symlink inference.
- [Descendant cleanup evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/descendant_cleanup_verification.json)
  records controlled Windows timeout/failure/recovery plus limits and pre-change CI.
- [Performance evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/performance_verification.json) retains
  stage median/p95, repeat counts and separate Python allocation/profile caveats.
- [Current remote cleanup](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/remote_cleanup_verification.json) checks
  exact source/MSRV/controlled cases on both OSes without all-job completion claims.
- [Render-token evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/render_token_verification.json) retains
  explicit normalization, CLI/codec/rawUI scopes and the remaining all-field gap.
- [History-cost evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/history_cost_verification.json) retains
  completed/stopped targets, exact budgets/RSS scopes and checkpoint-error tests.
- [Owned-concurrency evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/concurrent_render_verification.json)
  records exact serial/concurrent bytes, current/floor checks and ownership limits.
- [Session-resource evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/session_resource_verification.json)
  separates current RSS/handle/Figure/cache observations from observer self-growth.
- [Output/reference evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/output_reference_verification.json)
  retains hashes, compiler/JUnit/sidecar cases and actual PDF font/URI inspection.
- [String-context evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/string_boundary_verification.json)
  records exact HTML/SVG values, compiled trusted TeX and current warning categories.
- [Platform-guard evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/platform_guard_verification.json)
  records the exact failed CI step and separate current platform checks.
- [Preset geometry evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/preset_geometry_verification.json)
  retains exact file boxes, TeX-unit definitions and current size/font priorities.
- [Layout-boundary evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/layout_boundary_verification.json)
  retains before/after bounds, actionable-warning and CLI/rollback controls.
- [Font-boundary evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/font_boundary_verification.json)
  retains actual family/glyph/bbox diagnostics without font binaries or broad promises.
- [Mixed-guide evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/mixed_guide_verification.json) and
  [visual baseline](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/mixed_guides_baseline.png) retain bounds and renderer events.
- [Style/DPI evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/style_dpi_verification.json) retains rc/hash
  comparisons, physical padding measurements and explicit low-DPI residuals.
- [Palette-report evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/palette_report_verification.json)
  retains final RGB pairs, model/representation conditions and boundary measurements.
- [Encoding/print evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/encoding_print_verification.json) and
  [comparison](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/one_column_encoding.png) retain patterns/settings/limits.
- [Output lifecycle evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/output_lifecycle_verification.json)
  retains OS failure cases and bounded ownership/RSS/handle measurements.
- [Generated-drift evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/generated_drift_verification.json)
  retains real checker failure/recovery and registry coverage.
- [Review preparation](REVIEW_PREPARATION.md) and [inventory](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/preparation_audit_verification.json)
  retain fixture consumers, evidence boundaries and contract conflict decisions.
- [Projection/colour evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/projection_colour_verification.json)
  retains independent coordinates, explicit domains and unsupported-case boundaries.
- [Regression-boundary evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/regression_degenerate_verification.json)
  retains before/after values, normalized design condition/rank and closed-form OLS.
- [Histogram normalization evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/histogram_normalization_verification.json)
  retains independent bins/mass/area and current scoped warning classifications.
- [KDE integral evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/kde_integral_verification.json)
  retains exact moments, finite-support mass and explicit singular/clip boundaries.
- [Distribution/jitter evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/distribution_jitter_verification.json)
  retains hand summaries, paired rows, profile equations and process/RNG/hash scope.
- [Observation-pair evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/observation_pairs_verification.json)
  retains original indices, required-role columns, exact means and rejection policies.
- [Axis-domain evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/axis_domain_verification.json)
  retains per-panel settings, log outcomes and the actual backend warning limit.
- [Overlay/alpha evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/overlay_alpha_verification.json) and
  [limited comparison](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/annotation_alpha.png) retain actual pixel/style boundaries.
- [Coordinate-frame evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/coordinate_frame_verification.json)
  retains axis-specific metadata, actual browser drag and previous-state boundaries.
- [Response-order evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/response_order_verification.json)
  retains actual delivery/commit/DOM/pixel timelines and internal generation limits.
- [Shared-session evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/shared_session_verification.json)
  retains request/commit order, allowed outcomes and final cache/spec equivalence.
- [Scaled-preview evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/scaled_preview_verification.json)
  retains actual viewport/DPR settings, pointer/data values and original DPI/state.
- [Editor-recovery evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/editor_recovery_verification.json)
  retains spec/PNG/history/error hashes, source-file preservation and export recovery.
- [Machine/error evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/machine_error_verification.json)
  retains actual route/status/type/error tables and numeric field context boundaries.
- [Keyboard/access evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/keyboard_access_verification.json)
  retains Tab counts, real zero-pointer journey and semantic/focus-review limits.
- [Editor-asset evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/editor_asset_verification.json)
  retains served/compiled hashes, controlled mismatch outcomes and incomplete smoke.
- [Layer-budget evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/layer_budget_verification.json)
  retains total-across-panels limits, pre-copy/decode assertions and real HTTP cache.
- [Effect-budget evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/effect_budget_verification.json)
  retains DPI/source separation, native preflight, tight/atomic output and recovery.
- [Structure-expansion evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/structure_expansion_verification.json)
  retains pre-decode/pre-construction limits, accepted boundaries and guarded costs.
- [Resource evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/resource_amplification_verification.json) and
  [pinch UI evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/browser_pinch_activation_verification.json)
  retain bounded outcomes, private payload fingerprints and current CI limits.
- [History/provenance evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/history_improvement_verification.json)
  and [manifest recipe](OUTPUT_PROVENANCE.md) retain replay/memory/gesture/privacy limits.
- [Documentation evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/documentation_review_verification.json)
  and [interim review](REVIEW_DECISION.md) retain additions/compatibility exceptions/gaps.
- [CI path/matrix evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/ci_path_matrix_verification.json)
  separates real passes, tool-absence skips, required-case failures and job scopes.
- [E2E performance evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/e2e_performance_verification.json)
  and [workload guide](PERFORMANCE.md) separate startup/JSON/render/HTTP/cache scopes.
- [State/mutation evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/state_mutation_verification.json)
  retains exact bounded grammar, independent checks, shrunk traces and failure reasons.
- [Visual-contract evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/visual_contract_verification.json)
  records numeric oracles, meaningful/zero diffs, fixed-env hashes and author approval.
- [Supply-chain evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/supply_chain_verification.json)
  separates exact old-release integrity/identity, permissions and current runtime scope.
- [150-ID review tracker](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/REVIEW_CHECKLIST_STATUS.md): **PASS139/RUNNING6/OPEN4/
  DEFERRED1**. CI-01 awaits a new integrated run; release-only CI-07 is deferred. Unchecked items are not silently considered verified.

Earlier feature/minimum/browser receipts have their own scope and predate later
changes. They do not validate this entire combined worktree. A full Python /
minimum-version matrix, Rust MSRV, Linux/TeX, dependency security audit,
performance and release provenance gates remain incomplete or deferred.

See [the implementation plan](V1_1_PLAN.md), [feature coverage](FEATURE_COVERAGE.md)
and [Unreleased changelog](../CHANGELOG.md) for supported subsets and limitations.
