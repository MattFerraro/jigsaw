# Dual-Jigsaw Research Findings

This file records computational and structural results obtained while implementing the dual-image jigsaw specification. Thresholds are the current defaults:

\[
D_P\ge 0.80,\qquad D_E\ge 0.70,\qquad L/N\le 0.25.
\]

Assemblies are counted modulo declared orientation-preserving whole-board rotations. Individual pieces may rotate by \(0^\circ\), \(90^\circ\), \(180^\circ\), or \(270^\circ\), but may not flip.

## Finding 1: the fixed-orientation lower bound was misleadingly large

With fixed piece orientations, directional flat-edge subclasses pin many pieces. In particular, the four corner pieces are pinned individually, and any boundary or interior subclass of size one is also pinned. This makes the \(80\%\) displacement requirement impossible on the small fixed-orientation boards originally proposed.

Allowing individual rotation removes those directional subclasses. The invariant populations become only:

- four corner pieces;
- \(2m+2n-8\) non-corner boundary pieces; and
- \((m-2)(n-2)\) interior pieces.

A corner may therefore migrate to any corner in the appropriate rotation, and a boundary piece may migrate to any non-corner boundary cell.

## Finding 2: all three nontriviality tests are necessary

The regression fixture `examples/exact_two_trivial_3x4.json` has exactly two assemblies obtained by swapping two interior pieces. Its metrics are:

| Metric | Measured | Required | Result |
|---|---:|---:|---|
| Piece displacement \(D_P\) | 0.1667 | \(\ge0.80\) | fail |
| Adjacency distance \(D_E\) | 0.5217 | \(\ge0.70\) | fail |
| Largest preserved component \(L/N\) | 0.8333 | \(\le0.25\) | fail |

The adjacency distance is surprisingly substantial for such a trivial swap. Adjacency distance alone is therefore not a sufficient definition of global difference; displacement and the preserved-component bound provide independent protection.

## Finding 3: the current symbolic-model minimum is 2x5

Under the complementary connector model—equal profile class, opposite polarity—and allowing individual quarter-turn rotations, exhaustive exclusion of the smaller boards followed by constructive search at \(2\times5\) gives:

| Board | Pieces | Result |
|---|---:|---|
| \(2\times2\) | 4 | Cannot meet the adjacency or preserved-component thresholds. |
| \(2\times3\) | 6 | Cannot meet displacement or preserved-component thresholds after quotienting whole-board rotation. |
| \(2\times4\) | 8 | Eight target pairs pass the metrics, but none can be isolated to exactly two solution orbits by any connector labeling in the current model. |
| \(3\times3\) | 9 | Cannot meet the configured metrics. |
| \(2\times5\) | 10 | A passing exact-two construction exists. |

For the \(2\times4\) negative result, each of the eight metric-passing target pairs was assigned its maximally selective forced connector system. Every such system admitted at least one unintended solution orbit. Any other valid complementary-label assignment can only merge forced connector components and add compatibilities, so it cannot remove those unintended assemblies.

One \(2\times5\) construction has intended piece orders:

```text
Assembly A          Assembly B
0 1 2 3 4           0 2 6 1 5
5 6 7 8 9           4 8 3 7 9
```

Pieces moved from the opposite boundary side use the corresponding \(180^\circ\) rotation. Its certified measurements are:

- two solution orbits;
- four raw solutions before quotienting whole-board \(180^\circ\) rotation;
- \(D_P=0.80\);
- \(D_E=0.9167\);
- two shared adjacencies out of thirteen;
- \(L/N=0.20\); and
- five connector classes.

This is a computational minimum within the implemented abstract model, not yet a proof about every conceivable mechanical connector system. An independent proof checker and archived solver certificate remain desirable.

## Current design constraint: both dimensions at least three

The \(2\times5\) construction is mathematically valid but has no interior pieces and is visually strip-like. The project now imposes

\[
m\ge3,\qquad n\ge3.
\]

The \(3\times3\) board is already excluded by the nontriviality thresholds. Consequently, the next and smallest unresolved board is \(3\times4\), with twelve pieces partitioned into four corners, six boundary pieces, and two interior pieces.

## Finding 4: a nontrivial exact-two 3x4 construction exists

A systematic prescribed-pair search with \(m,n\ge3\) found a successful \(3\times4\) construction. It examined 10,202 class-respecting target orders and exactly analyzed 219 orientation-specific connector systems before finding the first witness; the search then terminated because existence had been established. The target assemblies are:

```text
Assembly A              Assembly B
p0  p1  p2  p3          p3  p1  p7  p0
p4  p5  p6  p7          p9  p6  p5  p2
p8  p9 p10 p11         p11  p4 p10  p8
```

Assembly B uses rotations, in row-major order,

```text
270   0 270  90
 90 180 180  90
 90 270   0 270
```

The initially synthesized puzzle used eight maximally selective connector classes. Exhaustive coarsening—including every meaningful relative polarity inversion—reduced this to **two connector classes** while preserving the exact solution set. All 128 one-class polarity assignments induced from this target's eight forced components were checked and failed, so two classes are minimal for this particular target pair. A different \(3\times4\) target pair might conceivably work with one class.

Exhaustive assembly analysis over every boundary-compatible piece placement and all four individual rotations found four raw assemblies forming exactly two orbits under whole-board \(180^\circ\) rotation.

| Metric | Measured | Required | Result |
|---|---:|---:|---|
| Piece displacement \(D_P\) | 0.8333 | \(\ge0.80\) | pass |
| Adjacency distance \(D_E\) | 0.9697 | \(\ge0.70\) | pass |
| Shared adjacencies | 1 of 17 | — | — |
| Largest preserved component \(L/N\) | 0.1667 | \(\le0.25\) | pass |
| Average Manhattan displacement | 1.8333 cells | — | — |
| Connector classes | 2 | — | minimal for this target |

The complete reproducible artifacts are:

- `examples/exact_two_nontrivial_rotatable_3x4.json`;
- `examples/exact_two_nontrivial_rotatable_3x4_a.json`; and
- `examples/exact_two_nontrivial_rotatable_3x4_b.json`.

This establishes existence at the smallest board size permitted by the new \(m,n\ge3\) design constraint: \(3\times3\) is excluded by the metrics, while \(3\times4\) succeeds.

## Finding 5: an exact-two nontrivial 10x10 construction exists

Connector-profile minimization was explicitly removed as a design objective. For large puzzles, the synthesis now assigns one unique profile to every forced port component and retains all of them. Target search instead maximizes the number of components and penalizes long components, because a component containing many ports creates many interchangeable tab/socket pairings.

The \(10\times10\) search used:

- a row-major identity assembly A;
- classwise derangement of four corners, 32 non-corner boundary pieces, and 64 interior pieces;
- free rotations of all pieces consistent with their flat signatures;
- 200 random initial candidates with deterministic seed `20260815`; and
- 2,500 class-preserving swap and interior-rotation mutations.

The winning candidate occurred at hill-climbing iteration 2,316. Its two forced port matchings decompose into 39 independent profile components. The largest contains 36 physical ports; the complete component-size vector is retained in the candidate report.

### Nontriviality measurements

| Metric | Measured | Required | Result |
|---|---:|---:|---|
| Piece displacement \(D_P\) | 0.94 | \(\ge0.80\) | pass |
| Orientation-aware displacement | 0.95 | — | — |
| Adjacency distance \(D_E\) | 0.9349 | \(\ge0.70\) | pass |
| Shared adjacencies | 22 of 180 | — | — |
| Largest preserved piece component \(L/N\) | 0.04 | \(\le0.25\) | pass |
| Average Manhattan displacement | 6.12 cells | — | — |
| Unique connector profiles | 39 | unconstrained | retained |

All distances are minimized over the square board's \(C_4\) whole-puzzle rotation group.

### Exactness result

The two intended assemblies are valid and inequivalent. Each has a four-member orbit under whole-board rotation. After all eight known raw assemblies were blocked, OR-Tools CP-SAT 9.15.6755 returned `INFEASIBLE` for the existence of any additional assembly. Thus the shape-label model has exactly two solution orbits while allowing every individual piece to rotate through all four quarter turns.

The saved certification run completed its decisive infeasibility query in approximately 0.25 seconds after model construction. A control regression test applies the same blocking API to a known four-orbit puzzle and confirms that it finds an additional solution rather than falsely reporting infeasibility.

### Reproducible artifacts

- `examples/exact_two_nontrivial_rotatable_10x10.json` — 100 pieces and 39 connector profiles;
- `examples/exact_two_nontrivial_rotatable_10x10_a.json` — intended assembly A;
- `examples/exact_two_nontrivial_rotatable_10x10_b.json` — intended assembly B; and
- `examples/exact_two_nontrivial_rotatable_10x10_report.json` — metrics, search parameters, component sizes, and certification metadata.

This is an exact combinatorial certificate within the implemented complementary-profile model. It is not yet a manufacturing certificate: 39 nominal symbolic profiles must still be embedded into distinguishable, tolerance-robust physical curves.

## Status of claims

- **Verified by regression tests:** assembly validity, free rotation, boundary invariance, symmetry-orbit counting, metric calculations, maximal-profile synthesis, and positive and negative additional-solution queries.
- **Established by exhaustive computational search in the current model:** the metric failures below eight pieces and the \(2\times4\) connector-label obstruction.
- **Established constructively in the current model:** exact-two nontrivial puzzles at \(2\times5\), \(3\times4\), and \(10\times10\).
- **Independently rechecked by two implemented analyzers at small size:** the \(3\times4\) result.
- **Exactly excluded by CP-SAT after blocking the intended orbits:** every additional solution of the saved \(10\times10\) candidate.
- **Not yet a physical claim:** symbolic profiles still require geometric realization and tolerance verification.
- **Next engineering question:** construct 39 robustly distinguishable complementary edge curves and generate vector outlines for the 100 physical pieces.

## Finding 6: generation scales to 1,000 pieces; exact-two certification remains open

The first 1,000-piece experiment used a conventional (25\times40) rectangle:
four corners, 122 other boundary pieces, 874 interior pieces, 1,935 internal
adjacencies, and 3,870 non-flat physical ports. Several implementation changes
were made before attempting exact analysis:

- `Puzzle` now caches its piece-id index instead of rebuilding it on every
  connector lookup;
- assembly duplicate detection is linear-time rather than quadratic;
- a structured generator deranges short horizontal interior chunks while
  independently deranging corners and other boundary pieces;
- a union-find scorer evaluates forced port-component structure without fully
  materializing a puzzle at every hill-climbing step; and
- a connector-indexed exact solver searches only placements carrying a demanded
  complementary profile on the connected assembly frontier.

The indexed solver is independently regression-tested on both sides of the
decision problem. It re-certifies the saved 100-piece exact-two puzzle in about
0.013 seconds on the development machine, and it finds an additional assembly
for a known multi-solution control puzzle.

### Initial structured 25x40 candidate

The deterministic short-chunk construction (chunk width four, seed `20260816`)
was generated, synthesized, and scored in well under a tenth of a second. It had:

| Metric | Measured | Required | Result |
|---|---:|---:|---|
| Piece displacement (D_P) | 0.998 | (ge0.80) | pass |
| Orientation-aware displacement | 0.998 | — | — |
| Adjacency distance (D_E) | 0.7936 | (ge0.70) | pass |
| Shared adjacencies | 662 of 1,935 | — | — |
| Largest preserved piece component (L/N) | 0.008 | (le0.25) | pass |
| Average Manhattan displacement | 21.914 cells | — | — |
| Unique connector profiles | 660 | unconstrained | retained |

Its weakness was structural: despite the 660 profiles, one forced profile
component contained 2,234 ports. CP-SAT spent a one-minute budget in model
processing without branching, and the indexed solver explored 65,536 nodes in
120 seconds without finding a third solution or exhausting the search. This is
an **unknown**, not evidence of exactness.

### Component-capped 25x40 candidate

A second search mixed whole-chunk, individual-interior, and boundary-class swaps
while prioritizing the reduction of large port components. The saved deterministic
run produced 667 profiles, a largest port component of 184, (D_P=0.997),
(D_E=0.8044), 633 shared adjacencies, and a largest preserved piece component of
8/1,000. The indexed solver then found an explicit third valid assembly in about
0.17 seconds after 2,308 search nodes. This candidate is conclusively rejected.

### Attempted compositional scaling

Copies of the certified 10x10 and 3x4 mechanisms were also considered as
macro-blocks. A direct rectangular tiling is not valid in the current physical
boundary model: a side that was flat on the boundary of a small witness becomes
an internal connector at a macro-block seam, and the second assembly may rely on
the other former flat side after rotation. The target-boundary validator correctly
rejected these constructions before solver time was spent.

This compositional direction is abandoned. A final 1,000-piece construction
must be intrinsically global, not a collection of smaller dual puzzles embedded
or weakly synchronized inside a larger rectangle.

### Monolithic coordinate-coupled 25x40 candidate

A subsequent construction acts on all 1,000 pieces through a single permutation
of the 25 row coordinates and 40 column coordinates. The four outer coordinate
indices remain fixed to preserve the true boundary classes. A purely separable
version was rejected immediately: the exact solver found a legal three-column
cycle applied uniformly to all rows. A monotone counterexample-guided search then
rejected 86 explicit additional assemblies. At every revision it selected a new
interior quarter-turn site that minimized the largest resulting forced port
component. The 86 retained sites mix physical horizontal and vertical ports and
prevent the row and column choices from switching independently.

The resulting reproducible candidate is stored parametrically in
`examples/monolithic_25x40_candidate_parameters.json`. It is explicitly marked
`uncertified_candidate`; it is not presented as an exact-two result.

| Metric | Measured | Required | Result |
|---|---:|---:|---|
| Piece displacement \(D_P\) | 0.996 | \(\ge0.80\) | pass |
| Adjacency distance \(D_E\) | 0.9498 | \(\ge0.70\) | pass |
| Shared adjacencies | 185 of 1,935 | — | — |
| Largest preserved piece component \(L/N\) | 0.006 | \(\le0.25\) | pass |
| Average Manhattan displacement | 17.43 cells | — | — |
| Unique connector profiles | 257 | unconstrained | retained |
| Largest forced port component | 134 ports | — | — |

Four independent one-minute searches with randomized branch orders found no
third solution. Next, the search was partitioned by the four possible pieces in
the northwest corner. Every disjoint corner branch survived a separate 90-second
run; the strongest run explored 9,170,944 nodes. Since none of the four branches
was exhausted, the exactness status remains `unknown`. This candidate supersedes
the earlier 17-site/398-port version.

Row-major traversal proved much faster than dynamic MRV on this coordinate
construction. Four additional two-minute row-major searches found no third
assembly; the strongest traversed 49,641,472 nodes.

The checkpointed certifier then split the candidate into 85 disjoint depth-three
MRV branches and searched each branch using the faster row-major traversal. The
complete pass visited 140,398,592 nodes in 425 aggregate CPU-seconds without
finding an additional assembly. All 85 branches timed out rather than proving
infeasible, so this large negative search is strong falsification evidence but
still not a certificate. The hash-bound branch manifest is retained as
`examples/monolithic_25x40_partition_report.json` and can be resumed safely.

### Conclusion

The data model, synthesis, metrics, and specialized search machinery all handle
1,000 pieces. What has **not** been established is an exact-two 1,000-piece
puzzle. The most promising current direction is the monolithic coordinate-coupled
candidate, coupled with finer proof partitioning and counterexample-guided target
revision. Candidate search must continue to include fast third-solution rejection
in its optimization loop rather than optimizing profile statistics alone.
