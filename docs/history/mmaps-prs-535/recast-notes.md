# Recast-internal changes: not TrinityCore PRs, and do they fit recastnavigation/recastnavigation?

TrinityCore vendors `dep/recastnavigation` (plus `recastnavigation.diff` and `recastnavigation_2_area_merge.diff`
local patches), so a change to Recast's own functions is not a TC PR: it would go to upstream
recastnavigation and reach TC only through a dependency update, or as a new patch file next to those two. The
experiment kept all three as separate `*_fast` files in `Generator/` and called them from `TileBuilder`; none is in
the `pr/*` branches. No network was available while writing this, so what is said about upstream's current code is
the roadmap evidence (the earlier source read, "upstream main already rewrote rcFilterLedgeSpans"), not a fresh read.

## G10 - `rcFilterLedgeSpansFast` (experiment commit `89e2945647`)
What: same decision as TC's vendored `rcFilterLedgeSpans`, with early exits. A span becomes `RC_NULL_AREA` iff after the
4-neighbour scan `minh < -walkableClimb` or `asmax - asmin > walkableClimb`; `minh` only decreases and
`[asmin, asmax]` only widens, and the scan reads only `smin/smax` (never `area`), so stopping once either condition is
true gives the same area. A neighbour column scan also stops when `top - nbot <= walkableHeight` (nothing later can pass
the gap test). 20000 random heightfields compared against the original: 0 mismatches. Win: `rcFilterLedgeSpans` was
34 % of a dense tile (dense 17.63 -> 15.35 s together with F6), invisible in the full run.
Relation to upstream: upstream main has since rewritten `rcFilterLedgeSpans` with different semantics (not
output-identical to the version TC vendors), so our early-exit version is an optimisation of the OLD function and does
not apply to the new one as is. It would have to be redone against the rewritten function (the monotonicity argument may
carry over but must be re-proven with a differential test) and would then be an output-neutral speedup of upstream's new
behaviour, which is a different thing from what TC needs: TC still needs byte-identical meshes on its current Recast
copy, and moving to upstream's new filter changes the mmaps (a separate, deliberate decision with a regeneration).
Verdict: does not fit upstream as is; keep local (or drop: it is a few percent of a dense tile and nothing of the full run).

## F6 - heightfield and compact heightfield reuse across sub-tiles (`9a4c343394`)
What: `rcResetHeightfield` (same postcondition as `rcCreateHeightfield` on a fresh heightfield but keeps the spans array
and span pools, re-threading the free list) and `rcBuildCompactHeightfieldReuse` (a copy of `rcBuildCompactHeightfield`
with the three buffer allocations replaced by reuse of the previous sub-tile's buffers, grown when too small), held in
a per-ADT `SubTileScratch`. ASan+UBSan on 3000 random fields: 0 diffs.
Relation to upstream: the idea (reuse a heightfield across tiles, avoid per-tile allocation churn) is a plausible
upstream feature request, but our form is a copy of an internal build function, which upstream would not take. A
mergeable shape would be an API that lets the caller hand in pre-allocated storage, or "reset" helpers on the
types; both are API additions that need a maintainer's agreement first (open an issue before a PR). An alternative
that needs no Recast change at all: install a pooling/arena allocator with `rcAllocSetCustom` for the generator, which
removes the same churn. Verdict: only as an issue/discussion upstream; the TC-side substitute is the allocator hook.

## G11 - `rcRasterizeTrianglesFast` (`27c409b11e`)
What: copies of `rasterizeTri`/`dividePoly`/`addSpan` with identical float expressions, the axis fixed at compile time and
no remainder polygon for the last row/column. Byte-identical; dense tile 15.35 -> 14.86 s, full run 16.70 -> 16.38 min
(2 %). Sharing one rasterized heightfield per ADT instead was rejected: sub-tile cell edges differ by an ulp from
ADT-origin edges and edge cells absorb clamped geometry, and the border overlap factor (8100/6400 = 1.27) caps the
saving at ~21 % of rasterization even if it were exact.
Relation to upstream: a hand-copied, template-specialised rasterizer is a poor upstream fit (it forks hot code, upstream's
rasterizer has been reworked since and our float-identity argument is against the version TC vendors), and the measured
gain is 2 % of the full run. Verdict: not worth proposing; keep out of TC and out of upstream Recast.
