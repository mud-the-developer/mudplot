# Compatibility policy

*[한국어 문서 / Korean docs: COMPATIBILITY.ko.md](COMPATIBILITY.ko.md)*

## 4.1: new settings and redrawn figures

Every valid figure from 4.0 opens in 4.1 without conversion, and its file does
not change. Two things differ.

**New settings need 4.1.** mudplot 4.0 refuses a file that uses one of these and
names the field. Files that use none of them open in both versions.

| Setting | In the file |
| --- | --- |
| [Looks of named series](PAPER_FIGURES.md#one-look-per-method) | `theme.series_styles` |
| [Intervals](PAPER_FIGURES.md#estimates-with-intervals) | `interval` on an `errorbar` layer |
| [Numbers at supplied marks](PAPER_FIGURES.md#numbers-and-error-bars-on-bars) | `value_labels` on `bar`, `barh`, `errorbar`, `line` or `scatter` |
| [Names beside curves](PAPER_FIGURES.md#names-beside-the-curves) | `legend.location` is `"direct"` |
| Name on a reference line | `label_at` |
| [One legend, panel tags](PAPER_FIGURES.md#several-panels) | `shared_legend`, `panel_tags` |
| [Stored sizing policy](PAPER_FIGURES.md#keep-the-sizing-with-the-figure) | `layout_policy` |

The actions `SetSeriesStyles`, `SetSharedLegend`, `SetPanelTags`,
`SetLayoutPolicy`, `UpdateLayer` and `UpdateLegend` need 4.1 as well. Older
actions still replace everything they set, so a saved action list gives the same
figure.

**Some figures look different.** These changes repair faults and apply to saved
figures too. Keep an export if you need the earlier picture.

- Axis names, category names and dates wrap, turn or thin out instead of leaving
  the figure or running into each other.
- `"outside ..."` legends stand a few points from the axis names, in as many
  columns as fit. With two y axes, `"best"` looks for a place off the curves of
  both.
- Reference lines and remarks without a colour are dark grey and no longer use up
  the colour of the next series.
- Error bars and bands without a colour take the colour of the curve they belong
  to and share its legend entry.
- Bars grouped by their own category column fill the category, and a legend left
  at its defaults no longer repeats the names under them.
- Bars on a numeric axis are as wide as the spacing of the data allows, a missing
  bar keeps its place, and ticks and grid lines lie below the bars.
- Error bars on dark bars have a light edge. `line_style` on `errorbar` joins the
  points, and a single observation of a line without markers is a dot.
- Formulas use the typeface of the surrounding text. PDF files embed TrueType
  fonts instead of Type 3.

`validate()` also rejects what used to fail later or draw nothing: unknown
colours, markers, line styles and journals, text in a number column, and an order
that names no existing group. `lint` reports such a figure as `invalid-spec`.

## 3.0: unknown model fields stop a load

A valid FigureSpec **0.1** opens without conversion, including one with no `version` field. Python, command-line tools and both editors now reject unknown **model fields** before using a decoded figure. User-defined column, matrix and group-reference names are not model fields. An explicit null or unsupported version is not a missing version.

For example, v2.3.0 `migrate` could succeed with `panels[0].layers[0].lable` and omit the field. In v3 `mudplot validate SPEC` reports the path; `mudplot lint SPEC --json` returns an `unknown-field` finding. Correct `lable` to `label` **in a copy**, or move private application metadata to a separate file. `mudplot migrate SPEC -o NEW` normalizes supported input, never removes unknown fields to make it valid, and refuses to replace its source. Editors keep the open figure when they reject a draft.

If the editor rejects JSON while adding or replacing a layer, correct it in the same form and submit again. If another tab changed the figure first, the rejected text is shown separately for copying. Check the current panel and layer before reusing it; the editor does not reapply it.

`--strict-fields` remains accepted by `validate` and `lint` for scripts shared with 2.x. For **inspection only**, Python readers (`mp.from_json`, `mp.Plot.from_json`, `mp.load_spec`, `FigureSpec.from_dict`) accept `strict_fields=False` to request the old decoder. It omits unknown legacy fields: never save that object over the original. Already-strict child models still reject unknown options.

## v1.1 security support exception (Unreleased)

The owner approved a minimum-runtime change to **Python >=3.11** because the
security-fixed Pillow 13.0.0 line requires it. Rendering explicitly requires
Pillow >=13.0.0; colour/render NumPy starts at 1.23.5. Python 3.10 support ends,
but the Python API, FigureSpec/JSON, source measurements and Matplotlib defaults
remain unchanged. This is the documented security-fix exception below, not an
unannounced promise of Python 3.10 compatibility. The new `lint` command and
scientific-quality options are additive. Historical 1.0/minimum-run receipts
remain historical and do not qualify the new dependency locks.

## Stable surface

The 1.x compatibility promise covers valid use of:

- Names exported by `mudplot.__all__`, including `Plot`, `FigureSpec`, `Store`,
  actions, JSON I/O, validation, palettes, references, rendering, and TeX helpers.
- The public `Plot` builder methods, properties, and their documented arguments.
- The `mudplot` / `python -m mudplot` commands: `capabilities`, `schema`, `docs`,
  `validate`, `apply`, `render`, and `migrate`, with the existing options.
- Supported FigureSpec JSON fields and action envelopes shared by Python, Rust,
  and agents. `schemas/` and the generated [reference](REFERENCE.md) describe
  this contract; the [plot gallery](PLOT_GALLERY.md) executes every layer.

New optional arguments, exported names, layer types, and capabilities may be
added in a minor release. Consumers should discover capabilities and tolerate
additional keys instead of depending on a fixed count or JSON key order.
A removal or incompatible change requires advance deprecation in documentation
and release notes, then a new **major** package version. Runtime warnings will
also be used where practical. Security fixes and corrections that reject
invalid inputs are exceptions; their impact is recorded in the changelog.

Private underscore-prefixed implementations, editor HTML/CSS, undocumented
attributes, and upstream Matplotlib internals are not part of this promise.
The Python/Rust editors are co-versioned, loopback-only source-tree tools, not
packages in the engine wheel. Use their matching release tag. Multi-user or
remote deployment remains outside their supported scope.

## Renderer and ownership

Matplotlib is the default and canonical renderer throughout 1.x. `mp.render()`
and `Plot.render()` return an open `matplotlib.figure.Figure`; `mp.save()` and
`Plot.save()` also return an open Figure on success. The caller owns it:

```python
import matplotlib.pyplot as plt
import mudplot as mp

plot = mp.plot({"x": [0, 1, 2], "y": [1, 3, 2]}).line("x", "y").size(4, 3)
figure = plot.save("figure.pdf")
try:
    assert tuple(figure.get_size_inches()) == (4, 3)
finally:
    plt.close(figure)
```

Saving preserves the configured physical size; cropping requires `tight=True`.
Equivalent specs produce byte-identical PNG/PDF/SVG output in the **same mudplot,
Matplotlib, NumPy, font, and runtime environment**. This is not a promise of
identical bytes between versions, operating systems, or font installations.
Single-file JSON/PNG/PDF/SVG writes are atomic; PGF may produce raster sidecars
and is not a transactional multi-file bundle. Renderers fail cleanly when
numeric coordinates exceed floating-point range.

Optional future Plotly/Cairo adapters must not silently change the existing
default or the reducer/JSON contract. No speculative backend interface is
required to retain the current `FigureSpec → renderer` boundary.

Read-only and deny-delete locked Windows targets are isolated failure controls:
JSON/PNG/PDF/SVG replacement errors preserve prior bytes and remove owned staging.
Synthetic ENOSPC checks do not exhaust real storage. Successful Figures remain
open until the caller closes them; bounded caller-close/GC and handle/RSS traces
are not universal native-backend or long-session leak-freedom certificates.

## Shared axes and log domains

Figure `all`/`row`/`col` sharing follows native Cartesian axis linking: the last
panel drawn with explicit bounds updates that shared group, including inverted
bounds. Independent y/y2 settings and labels are not shared. Named `share_id`
links explicit nonadjacent axes and rejects conflicting limits/scales or mixing
with figure sharing modes. Polar/3-D and grid density axes keep their documented
separate scopes.

Legacy line/scatter log axes retain raw values and delegate nonpositive clipping
to Matplotlib's native transform. Typed statistics/native categories reject
invalid selected domains or derived interval endpoints rather than substituting
positive values. Legacy `c` normalization stays linear, independent of log
measurement axes. Typed heatmap `norm="log"` supports positive unmasked cells and
bounds; explicit masks exclude nonpositive cells without replacing raw values.
Heatmap cell axes stay linear; unsupported colour norms are rejected.

Observed Matplotlib3.8 linear constant1e308 image resampling emits two overflow
guard warnings in the floor regression; sampled pixels still match norm/RGBA and
raw values remain unchanged. Warnings-as-errors aborts export, retaining previous
bytes and cleaning owned resources. This is a documented backend warning, not a
blanket suppression, colour-data rewrite or all-extreme-range rendering promise.

## Overlays and annotation opacity

Raw bands keep boundary row order, including duplicate or unsorted x; no automatic
sorting/aggregation is implied. Grouped bars retain each observed signed value and
uncertainty at its dodged center; stackplot uses its native zero-baseline signed
cumulative definition. Existing length/error-domain validation stays explicit.

Annotation non-default alpha applies to both text and arrow on the selected axis.
Default alpha1 retains legacy opacity embedded in RGBA colours. Native artist
z-orders/clip policies remain: line2, point/band1, text/annotation3; cross-type
priority is not a new layer-order override. An off-axis or fully transparent
artist can exist without adding visible pixels. No new public zorder/clip option
or axes/figure-coordinate annotation mode is introduced here.

## Editor coordinate frames

Text/annotation anchors are data coordinates on their selected primary or y2
axes. Python editor handles use the actual rendered axis limits/scale, including
log and inverted axes, not the primary y range for every layer. Explicit title
positions use axes fractions; explicit legend anchors use figure fractions.
Changing size/DPI or selected panel does not turn one coordinate space into
another. Drag/nudge dispatch existing actions and retains ordinary undo/redo/JSON.
Non-Cartesian layer restrictions and preview geometry limits remain separate;
this does not add axes/figure annotation modes or native-editor control parity.

## Python editor response delivery

Rendering/commit remains serialized by the local session lock. HTMX HTML replies
carry an additive `X-Mudplot-View-Generation` for UI delivery ordering; a page
ignores fragments older than the latest generation it has already displayed.
Requests/actions are not dropped or turned into a new reducer/spec revision API.
Undo/reset/open/errors retain increasing reply order, not history-cursor order.
The image URL and the edit forms identify the last successful figure or panel
change. An error gets a new reply number, but keeps the same preview and form
token so the draft can be corrected without reloading.

Generation is ephemeral local view state, not authorization, persistence or live
cross-tab collaboration. Reload the page after restarting the server. Replies
without the header keep legacy handling; JSON/spec/content-type contracts remain
unchanged. Failed and delayed render cases still use the documented candidate
state/preview transaction boundary.

## Shared local editor session

Two pages and raw-action form clients share one local Store, active-panel state
and cached preview. The session lock serializes candidate render/commit; callers
must not assume FIFO fairness among simultaneous arrivals. Disjoint actions
compose without losing earlier committed fields; a same-field write follows
commit order. State/PNG stay at the previous commit until a candidate succeeds.

Pages are not live-broadcast collaborators: reload or make a subsequent request
to read changes from another tab/client. This is not independent per-tab panel
selection, remote multi-user conflict resolution or a new revision/reject API.
The Python `/action/raw` form's JSON action still uses an HTML/redirect UI
response, not an invented JSON RPC route.

## Owned effect pixel budget

Owned render/save has a40million-pixel canvas work limit, checked before native
Figure allocation and again for actual backend/output DPI and padded tight bounds.
It also applies to vector destinations because the current layout/image pipeline
can allocate at the configured DPI. Above the budget, ValueError asks callers to
reduce size/DPI explicitly; accepted output values are not downscaled or rewritten.

This is not a spec-DPI cap. Large-DPI documents remain loadable/valid and editor
previews keep their existing2000px/axis copy, preserving original DPI/state.
Failed exports retain prior single-file bytes/staging ownership and editor cache;
an explicit lower-DPI/size request can recover. The limit is work area, not encoded
file size, total RSS, CPU time or protection for caller-owned direct Matplotlib effects.
Other layer/text/JSON complexity remains a separate resource review.

## Bivariate resolution and resource scope

Hist2d supports integer or integer-pair resolutions in1..512per axis, or3..513
increasing finite edges. Hexbin gridsize is1..512. Larger values now explicitly
fail shared validation; defaults/normal counts, edge values and density semantics
are not silently clamped or rewritten. The1-D histogram limit remains10000bins.

This mitigates native bivariate grid amplification, not all computational costs.
Request bytes and capped preview pixels do not bound structure expansion or exact
export rasterization. Some resource probes still reached their private process
budget; SEC-04 remains in progress, not a complete safety/capacity certification.
Keep unusually large/untrusted work in caller-managed isolated processes.

## Automatic layout limits

With adaptive layout enabled, automatic panel titles/suptitle and named outside
legends are checked after drawing. Remaining canvas overflow or mutual overlap
emits an actionable `UserWarning` without changing the requested canvas, spec or
font size. Unbroken tokens may need explicit line breaks; enlarge the figure or
reduce text/font size when content cannot fit. Negative working rectangles are
not sent to the layout solver.

Manual/dragged text or explicit legend anchors remain caller-owned, not forcibly
moved. The warning is a measured bbox diagnostic, not universal legibility or
all-artist collision detection. Callers may promote warnings to errors; failed
single-file exports then retain the previous output and close owned Figures.

## Style ownership and preview resolution

Owned render/save restores caller rcParams after both success and failure. Repeated
style/journal output is compared with an independent process under equivalent
ambient rc settings; a different caller environment is not a byte-identity promise.

Automatic layout padding is0.02inch at every DPI (the former6pixels at300DPI).
The original spec/DPI/line widths remain independent of capped editor pixels.
Measured150/300DPI dense geometry and600→200DPI simple preview positions are within
0.02inch here, while75DPI dense geometry still has larger backend/layout residuals.
Do not infer exact all-DPI WYSIWYG from these bounds; use adequate preview resolution.

## Mixed guides

Named outside-right legends beside a secondary y-axis use measured visible tick/
label/offset-text space with a physical offset, not a fixed axes-width multiplier.
Manual anchors remain caller-owned. Constrained layout still allocates the fixed
canvas; dense combinations may need a wider figure and impossible fits warn.

Repeated explicit ungrouped point/line guides (2-D/3-D) with the same axis, x/y/z,
label and citation/href share the first legend handle. Grouped/semantic guides keep
their existing identity handling: raw `1` and `"1"`, different data columns, axes,
references and marker sources are not merged just because visible strings match.
No spec/source/style fields are rewritten by this guide policy.

## Matching editor checkout and static assets

Use the editor source checkout with its matching Python environment. Rust embeds
`dashboard/static/htmx.min.js`, shares its 0BSD license, and uses the embedded
spec/default and generated capabilities references; the engine wheel is not a
standalone dashboard/editor installation.

Release preflight detects Python/project/Rust/Cargo.lock metadata drift, but
startup does not enforce a Python package-label handshake. A label-only compatible
controlled runtime can start; incompatible spec/default or missing required
capabilities fail through actual bridge parsing/rendering. This is a documented
boundary, not proof of all historical Python/editor combinations. The focused
native browser asset/hash check is separate from an inconclusive time-bounded
attempt at the full standard browser smoke; the latter is not counted as a pass.

## Keyboard and state feedback

The Python editor's native labels/disclosures/buttons support keyboard form,
active-panel and navigation paths. Preview handles accept arrows and Shift for a
larger step with a visible focus outline. Inline errors retain escaped text and
expose `role="alert"`; the current Editor/Docs link uses `aria-current="page"`.
These semantics do not change state/action behavior or force new focus movement.

Forward-only Tab paths can be long (77–86 steps in the recorded journey). This is
bounded DOM/CSS review plus actual Chromium keyboard automation, not independent
human screen-reader/OS file-picker testing or complete accessibility certification.
No shortcut/roving-focus framework or native-editor control-parity promise is added.

## Error context and machine interfaces

Dataclass decoding errors identify public `Class.field` context, preserving their
TypeError/ValueError class, cause and existing coercion/union acceptance. Nested
class/field chains are not a new full JSON-pointer/index API or universal value
redactor. Expected types, field names and JSON line/column information are allowed
diagnostics; tested numeric errors do not echo submitted string values.

Actual machine/UI envelopes differ:

- CLI `apply` writes its JSON output file, leaves stdout empty and uses exit0/1;
  progress/errors go to stderr. `capabilities` writes a complete JSON stdout.
- Python editor forms use HTML errors/HTMX200 or ordinary303redirects, not JSON
  RPC. `/spec.json` is JSON; PNG/PDF/SVG routes retain their actual media types.
- Rust `POST /action` returns200JSONspec or400/415/422JSON`{error:string}` for
  action/transport failures. Vector exports are binary on success; a bridge
  export failure is500text/plain, not successful JSON or a partial vector file.

Clients must check status and Content-Type before decoding. Operator-supplied CLI
paths may appear in normal local progress messages; this is not a guarantee that
all pre-existing union/value/backend errors redact arbitrary confidential text.

## State and action semantics

`FigureSpec` remains a mutable dataclass/list graph. `reduce()` preserves its
inputs and performs no I/O; it is not a persistent immutable data structure.
`Plot.spec`, `Store.state`, history, dispatch results, and listener arguments
are defensive snapshots of supported spec/action data. Change state through
actions, not by mutating a returned snapshot.

Panel/layer indices are nonnegative plain integers, not bool/float aliases.
Panel-creating actions retain automatic extension for indices0..255, within a
maximum256panels/layout cells. Larger indices, AddPanel/layout expansion and raw
panel arrays explicitly fail before bulk construction/native geometry; direct
Python specs are checked by validation. Partition oversized figures rather than
expecting silent truncation. A figure supports at most1024layers TOTAL across
panels, not1024per panel. Raw arrays/AddLayer/facet or joint expansion reject
above that count before individual decode/new layer copy/bulk replication.
Accepted boundaries retain every layer and input snapshot; layer edits still
require an existing layer. Palette candidate counts are not this resource limit.
Reduction may build missing column/matrix references without effects; explicit
validation and render validation reject them before drawing.

N13 explicit panel layouts are opt-in under schema0.1: appended panel_id/placement
and panel_layout fields are omitted when absent, retaining regular-grid RGBA and
old document loading. Explicit geometry has separate bounds of256grid nodes,
1024aggregate cells and depth16, while actual panels/layers/render pixels retain
their old caps. Out-of-range index expansion in explicit mode rejects; complete
SetPanelLayout retains all old final IDs and appends explicitly new empty panels
in lexicographic ID order. All incoming refs use final IDs. SetLayout explicitly
returns to regular geometry. See [layout migration/sharing rules](PANEL_LAYOUTS.md).

Each action copies the full spec; undo/redo replay the retained history. For the
default pure reducer, Store keeps at most one preceding64-action-boundary internal
state to shorten near-tail replay. Earlier cursors fall back to the initial state;
new branches discard a cache beyond their prefix. Custom reducers keep full replay
and their existing call semantics. No history is cut and no-op/listener/snapshot
rules change. Retaining one extra supported spec is a memory tradeoff, not a hard
memory limit; large inline data and long histories still have a performance ceiling.
[Measured workload guidance](PERFORMANCE.md) separates startup/JSON/render/HTTP
costs and explicit data reduction from streaming or automatic-history-cut claims.
`mp.apply()` returns a new result without exposing partial results on failure.
`Plot.apply()` and `Store.dispatch_all()` are ordered individual dispatches,
**not batch transactions**. Listeners run after a committed transition; a
listener exception propagates and does not roll it back. The editors instead
validate and render prospective transitions before committing their state and
cached previews. `validate()` / `assert_valid()` remain the explicit contract
checks; rendering validates automatically. The Python editor starts a fresh
history on open/reset. The Rust editor retains open/reset as undoable snapshot
transitions; new successful edits clear redo in both editors. These existing
history policies differ and are not a promise of identical UI history. Rust
reset returns the editor's startup default, not the last imported document.
Neither editor binds an imported filename for automatic overwrite or tracks a
separate persistent dirty-bit/save-target feature; downloads export current state.
An equal-value action still records an event/snapshot and clears redo. Listener
and undo semantics must not be silently removed by a no-op optimization.

Legacy raw group masks use original Python values, without NumPy string dtype
inference. Strings and numbers remain separate; default numeric equality still
merges `1`, `1.0` and `True`. Explicit ordered raw semantics retain typed bool/
numeric keys. Raw null is a legacy group, unlike statistical missing-row removal;
an empty group label may be unlabeled. Display captions remain `str(key)`, so
distinct types may have identical captions; normalize ambiguous IDs before plotting.
Raw line paths retain row order and duplicate x; lineplot aggregates per x and
applies its explicit sort policy. Empty raw line/scatter can be valid, whereas
statistical layers reject no usable observations and singletons omit undefined intervals.

## C05 opt-in weights, rank components and existing-layer edits

Version1.1.0/schema0.1 and all dependency floors stay unchanged. Appended
LayerSpec.boxen and strict BoxenSpec/BoxenBandComponentsSpec/
BoxenHueComponentsSpec fields omit None; old positional constructors/ordinary
components remain valid. Existing no-C05 admission is not replaced by the new
10000 selected-positive-row/256-cell per-layer envelope. A newly requested
BoxenSpec, weights, semantics, y2 or unsupported-before flier glyph opts in.
Unweighted interpolation is corrected generally to one final rounding,
including the observed subnormal median; no special input exception or pixel
identity claim for mathematically corrected edge cases.
Canonical integer/binary-float endpoints are not pre-rounded. Unweighted tails
still use FINAL correctly-rounded numeric bounds; weighted LEFT uses exact
observed canonical bounds. Exact span metadata is only a native precision
certificate, not a replacement tail/area estimator. Requested strict ordering
that cannot survive conversion rejects; hidden tails do not invent nonconstancy.
Representable large-int scenes and true atomic views remain supported.
Shared RAW normalization follows the accepted C04 mixed-mark contract, not a
Boxen-only unit ban: one raw size domain can drive distinct body-stroke,
point-diameter and curve-stroke guides. Scalar/component flier choices retain
legacy+/x/. and the registered richer glyphs; semantic filled cycles stay separate.



Explicit relative weights use LEFT inverse ECDF, not type7/replication or a
boundary midpoint. Named depth uses physical-row Kish as a non-CI heuristic;
weighted half-open/last-closed band masses plus strict-tail mass conserve1.
Depth32 and original row IDs/order/declared clocks remain. New figure EFFECT
bounds admit actual32768band paths/1000000requested flier instances, repeated
uses included, before native allocation. Pure validation remains source-only
and does not fit full summaries; valid saved sources may exceed an effect budget.
Transparent/none styles do not discount work; hidden unrequested flier artists
need not be allocated. No sampling, global source-row cap or SLA/RAM promise.

ReplaceLayer is additive: authoritative typed LayerSpec at existing nonbool
integer panel/layer indices, no implicit creation, count/order/data change or
live-recipe detach. It follows existing reducer input isolation and editor
apply→validate/preview→commit/history. Both inspectors populate collapsed full
action JSON; failed preview retains source/PNG/history. Later explicit whole
live-template replacement supersedes cell-local edits. Existing AddLayer/
RemoveLayer remain supported. Source/effect/colour ownership is detailed in
[the reference](REFERENCE.md#letter-value-distributions).

## Optional output provenance

The [separate manifest recipe](OUTPUT_PROVENANCE.md) records canonical spec/data,
selected environment/font and output hashes without adding timestamps or history
to image bytes. It is opt-in, not a new save option/mandatory sidecar/environment
lock. It refuses an existing directory rather than overwrite it. Review before
sharing: hashes are not anonymization and primary font metadata is not all fallbacks.

## Journal and TeX sizing priority

The five `TEX_PRESETS` contain repository assumptions for typical TeX geometry,
not a fresh certification of every publisher guideline. `columns=1` uses column
width; `columns=2` uses text width, with TeX72.27pt/in converted to physical inches.
Default save preserves that canvas; SVG/PDF use72graphics points/in and raster
pixels quantize within one pixel at the requested DPI. Preview is not the only
consumer of sizing; the render and files use the same spec dimensions.

Physical size follows the last `.journal()` conventional-size / `.tex_size()` /
`.size()` action. Active journal registered rc font/linewidth keys take priority
over theme rc fields regardless of action order. `.journal(None)` clears that
style override without changing size; explicit font fields then apply. TeX sizing
sets body, label, title and tick sizes separately, so setting only body `size`
does not replace an already explicit `label_size`. No new override metadata or
render-order policy was added.

## Owned rendering concurrency

mudplot serializes its Matplotlib effects within a process with one reentrant
lock: API render/save, TeX preview, Python editor preview/placeholder/export and
site/gallery rendering. Different owned requests keep their serial state/bytes;
this is isolation, not parallel rendering throughput. Rust requests also have
session serialization and separate Python child processes.

A returned open Figure remains caller-owned after the function releases the lock.
Direct pyplot/Figure draw/save/close, Store mutations, concurrent builds targeting
the same directory and arbitrary external Matplotlib calls need caller coordination.
For parallel rendering prefer independent spawned processes; do not infer safety
for forking during threaded rendering or sharing mutable Figures.

## JSON and versions

The package/editor version and the serialized FigureSpec version are independent. A package release does not require a spec-version bump.

- Supported fields and JSON values round-trip without loss. The default loader
  rejects unknown model fields; keep custom metadata separately. In particular,
  `StatSpec` rejects unknown operations so the requested calculation cannot
  silently change. Weighted/unit resampling options are supported only in their
  documented scope.
- Optional values are not uniformly synonyms. Omission chooses the model default;
  explicit null is retained where nullable. `StatSpec.errorbar` defaults to `"ci"`
  and `LayerSpec.inner` to `"legacy"`, unlike explicit null. Explicit marker size0
  stays0 rather than becoming the automatic point size; omitted/null defaults stay
  unchanged. Where a layer accepts marker/line-style options, explicit `""` keeps
  its no-marker/no-line meaning instead of selecting the automatic encoding; it is
  not null. Layer-specific restricted styles (for example KDE/ECDF) still validate
  their own supported choices. The structural field table is not all-field UI/CLI/
  Rust parity approval; the20-case render-token fixture covers only its stated scope.
- An omitted spec version uses the current embedded default in both Python and
  Rust; explicit null or malformed versions are not omissions.
- Unknown spec versions fail explicitly. A future incompatible serialized
  shape needs a spec-version bump and migration support for previously
  supported saved files; additions with safe defaults need not change it.
- JSON is RFC-compliant: recursive duplicate keys, non-finite numbers, lone
  surrogates, non-string keys, and `$serde_json::private::Number` are rejected.
  Rust checks original decoded property names, including Unicode escapes, so
  serde's big-number adapter cannot reinterpret literal reserved-key objects.
  The reserved spelling inside an ordinary string value remains valid text.
- Integers beyond 64-bit range are preserved structurally, not guaranteed to be
  renderable at arbitrary precision. Action envelopes use a string `"type"`.
- Input adapters normalize common missing values to `null`, date/time values
  to ISO strings, and NumPy scalars to Python values. Infinity, `Decimal`, and
  unsupported objects are not silently coerced. Duplicate column names fail.
  Positional row widths must match the first row; DB result row widths must
  match cursor description. Malformed rows fail with their index/expected width
  before pivoting, never silently truncating extra values or padding short rows.
  Every record must be a mapping; strings/bytes/mappings are not positional or
  DB row sequences. Wrong row types report their index, not character/key data.
  Sparse record keys still use first-seen column order and fill missing values
  with null. Unequal column lengths remain intact at ingestion and are rejected
  by validation before rendering or an editor commit, rather than resized.
- Only recognized floating/temporal NumPy or pandas missing scalars normalize
  to null; arbitrary object self-inequality and Decimal NaNs are not sentinels.
  A scalar `.item()` conversion follows only supported plain/date representations,
  not unsupported same-type or alternating object chains. Complex/extended-
  precision unsupported values remain objects and fail strict JSON rather than
  rounding, stringifying, becoming null or recursing indefinitely. This is not
  a sandbox for caller-provided Python methods.
- NumPy datetime64 scalars/columns/rows retain their dtype until ISO conversion,
  including ns/ps/fs/as precision and NaT→null, rather than becoming epoch integers.
  Existing coarse formats and actual numeric epoch columns remain unchanged.
  Polars datetime(ns) uses its native formatter and parse/equality verification;
  a non-lossless timezone representation fails instead of emitting rounded values.
  Ambiguous 2-D datetime columns fail; pass a 2-D array as row input instead.
  Arrow temporal conversion follows upstream safe conversion rules (nanoseconds
  may require pandas); an unsupported conversion can fail rather than truncate.
- In raw line/scatter categorical x conversion, null coordinates remain missing:
  lines break and scatter rows are masked, without a fabricated `"None"` category.
  An actual string `"None"` remains a category. ISO date strings follow the same
  categorical path here, not a newly introduced continuous date-axis contract.
  Statistical layers select their usable observations separately; source rows
  and missing values remain in the spec.
- SQL values are forwarded through DB-API `params=`; mudplot does not
  interpolate them into a query. For connection+query ingestion, the adapter
  closes the cursor it creates (when close is supported), including failures.
  A caller-provided executed cursor and its connection remain caller-owned.
  The adapter does not commit or roll back; close errors propagate rather than
  silently succeeding, with an earlier failure retained as exception context.

## Font availability and Unicode

Font discovery is an optional render effect, not dependency-free core validation.
Requested font/text values stay in the spec; the backend can log missing-family,
weight fallback or missing-glyph diagnostics. Inspect those alongside the output.
A family being installed does not mean it covers every glyph: on the measured
Windows host Malgun Gothic covered Hangul but lacked U+2212, while Noto Sans KR
covered this corpus and logged a normal-weight fallback to100. DejaVu Sans reported
missing Hangul; a deliberately absent family fell back visibly in font logs.

No font binaries/downloader or automatic minus substitution is added. Tests for
selected system CJK fonts skip explicitly where unavailable, while missing-family/
glyph cases remain separate. File hashes and glyph indices identify this measured
environment, not cross-OS/font-version byte identity or universal typography.

## String contexts

HTML editor values/drafts and SVG text/href are escaped as data; a single decode
recovers the original quotes, ampersands, backslashes and Unicode, not extra
script/event nodes. Permitted Matplotlib mathematics remains mathematics.

Explicit PGF labels follow the backend's trusted TeX grammar, not universal plain
text escaping. For example raw `A & B` fails TeX measurement, while `A \\& B`,
explicit harmless macros and math compile. Caller/document TeX encoding and page
size still matter. Citation keys and hrefs have their separate strict validation;
they do not admit arbitrary TeX macros. No implicit all-format rewriting or
untrusted-TeX sandbox is introduced.

## Palette report scope

`Palette.report()` evaluates the exported8-bit HEX sRGB colours, including final
quantization, and exposes `evaluation` for representation, normal vision, selected
CVD types, Machado2009 full severity1 and the existing ΔE00≥8/L*gap≥3 thresholds.
Float `min_delta_e()`/`min_lightness_gap()` evaluate mapped float sRGB; nominal
LCH design coordinates are not output quality. Float colormaps can differ slightly
from the HEX report. Existing result keys remain, with additive conditions.

These measured flags are not universal printing/accessibility certification or a
new preset guarantee outside the documented category count. An N+1palette can pass
or fail its actual metrics. Deterministic farthest-point sampling uses `hue_start`
and first remaining candidate on exact ties; no RNG seed parameter is added.

## Greyscale and redundant patterns

Greyscale is a linear-sRGB relative-luminance display proxy using Y weights
0.2126/0.7152/0.0722, then sRGB re-encoding, not every printer/viewer prediction.
Equal nominal L* does not give categorical greyscale separation. Default hatch6,
marker8 and line-style4 cycles are finite; paired marker/dash sequences repeat
after8groups, not32. Artist and legend cues are tested together across panels.

At fixed one-column width,0.6pt strokes/2pt markers and hatches can complement
colour;6alpha.18bands still blend strongly in greyscale. Inspect the real size,
use fewer bands/categories, boundary strokes/direct labels or separate panels.
The committed comparison is an agent visual review of synthetic renderings,
not printer/observer testing or accessibility certification.

## Polynomial numerical limits

Legacy and typed polynomial fits normalize predictor and response units before
covariance calculation, then restore original units. This prevents a small/large
response from silently collapsing or losing its confidence band. The interval is
still the documented normal-approximation **mean-fit** band, not a prediction
interval. Rank warnings, arithmetic faults and nonfinite predictions are fit
errors with causes, not a pseudoinverse fallback or a fabricated valid band.
Finite computation at extreme units does not guarantee Matplotlib can lay out
ticks or display those axis ranges. Missing/constant/insufficient inputs keep
existing explicit validation; no new model assumptions or schema fields.

## Dependencies and distribution

The declarative/state/JSON core has no required third-party dependencies.
Colour operations require NumPy; rendering requires NumPy and Matplotlib.
Missing dependencies at public colour/render/save/preview, CLI render and palette
Matplotlib-adapter boundaries raise an install hint for `mudplot[color]` or
`mudplot[render]`. Only the expected missing module is relabelled; unrelated
transitive/compiled-import errors keep their original diagnosis and exception cause.
The colour extra does not force Matplotlib. The browser extra installs Playwright,
not its browser binary; `playwright install chromium` remains a separate step.

On the observed Windows host(PowerShell7.6.7,LongPathsEnabled1), short cwd plus
336-character absolute file paths passed API/console/module/lock/render checks.
Console startup from a>260-character cwd failed; use a short cwd with absolute
paths. Separate controls found that the observed uv-created venv could not start
its print program with a321-character `TMP`, even with `-S`, while base Python
worked and long `TEMP` with short `TMP` worked. Pipe/file capture made no difference.
The same selected venv then passed bridge startup/open/action/PNG with short `TMP`
and long `TEMP`; no interpreter fallback is performed. Keep cwd/`TMP` short and
test the selected interpreter under the intended environment before starting the
editor. These are measured host/interpreter limits, not universal thresholds or
process-tree cleanup guarantees. No system long-path setting is changed by mudplot.
Unreleased advanced robust/logistic/LOWESS effects use the optional `regression`
extra with statsmodels>=0.14.1 (also included by all/dev), loaded only at fit time.
Ordinary polynomial/residual/log-x rendering needs no statsmodels. This extra
is tested on Python 3.10/NumPy1.23/Matplotlib3.8 with statsmodels0.14.1; it does
not change the mandatory dependency contract or already-published assets.
Unreleased clustermap uses a separate cluster extra(SciPy>=1.10, all/dev included),
verified with SciPy1.10/Python3.10/NumPy1.23/Matplotlib3.8. Pure clustering configs
and checked linkage JSON remain standard-library-only.
The 1.0 support floors are Python **3.10**, NumPy **1.23**, Matplotlib **3.8**,
and Rust **1.88** for the editor. These floors remain supported in 1.x;
a planned runtime-floor increase requires advance deprecation and a major
release. Critical security fixes may require tighter dependency bounds, with
an explicit changelog and installation notice.

GitHub releases contain a verified sdist and engine-only wheel, SHA-256
checksums, and OIDC build provenance. Published tags and assets are immutable;
corrections require a new release, not a moved tag or replaced asset. PyPI
publishing remains deferred until trusted publishing is configured.
