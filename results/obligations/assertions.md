# JUnit assertion audit on three public source exports

The baseline used read-only SQL over active Java files at generation
`46abc5f25cc1c10777b0e682214788d239b985038e58bbcac231038cc2f09ad9`.
No graph, compiler, model or test runner participated. The measurements concern
the extractor alone. A row proposes an example to resolve and replay.
It provides no evidence that the test ran or that the target has a defect.

## Baseline before inheritance support

| Repository and revision | Java files | Under `/test/` | Files with assertion calls | Calls | Files yielding cases | Cases |
|---|---:|---:|---:|---:|---:|---:|
| Guava `5c71d2a15435399fa62508d807d5cc83506f7496` | 1,696 | 628 | 318 | 10,126 | 0 | 0 |
| Commons Lang `29ccc7665f3bc5d84155a3092ab2209a053324e6` | 500 | 251 | 198 | 18,582 | 0 | 0 |
| Commons Numbers `73b603d2c2e0a421a87d1ba085d62674889f87c7` | 281 | 122 | 111 | 3,638 | 7 | 48 |

The first scan called `extract(path, source)` on all 2,477 active Java files.
An independent tree-sitter traversal counted method invocations named
`assertEquals`, `assertTrue`, or `assertFalse` under a literal `/test/` path.
All 1,001 of those files parsed. The names include other frameworks, custom
helpers, object assertions, parameterized tests and calls inside loops. The
counts describe potential demand. They cannot serve as a recall denominator.

All 48 rows were JUnit 5. I inspected their assertion lines and corresponding
declarations. Forty-seven rows had integer expectations and one had a boolean
expectation. Nineteen rows had one input and 29 had two.

| Commons Numbers test | Rows | What the source showed |
|---|---:|---|
| `ArithmeticUtilsTest` | 24 | Lines 408–411 successfully recover a local final base of −21 in two multiline calls. Lines 267–268 repeat 263–264. Line 519 passes −1 to a method taking a long. The remaining 23 rows involve overloaded names with integer signatures present. |
| `PartitionTest` | 11 | Lines 551–552 and 570–578 refer to two package-private static integer methods in the examples benchmark module. Keep these separate from production library evidence. |
| `PrimesTest` | 6 | Lines 94–99 exercise the single integer argument of `Primes.nextPrime`. The subsequent nested loop is outside the supported subset. |
| `FactorialTest`, `StirlingTest`, `UserGuideTest` | 1, 2, 3 | The extracted expectations use small integer literals. `Factorial.java:225` and `Stirling.java:125,193` declare long returns. Strict integer replay should skip all six. |
| `ComplexEdgeCaseTest` | 1 | **False owner** at line 576. The extractor assumes a same-package `org.apache.commons.numbers.complex.Math`. No such source is present. The call is a floating-point `Math.atan2` setup check. A resolver must decline it. |

Only 46 distinct tuples of owner, method, input and expected value remain
after ignoring the two repeated examples. Preserve original lines for audit
and avoid interpreting repetitions as independent corroboration.

## Blind spots observed in source

* Guava has 369 test-path files declaring a class that extends `TestCase`.
  `ObjectsTest.java:30–34` uses an unannotated public test method, a class
  annotation and inherited assertions. The actual arguments to the target
  are boxed. `IntMathTest.java:58–67` also requires loop and branch handling.
* 177 of Commons Lang's 213 test-path files with an explicit Jupiter Test
  import declare a subclass of `AbstractLangTest`. `BooleanUtilsTest.java:103–107`
  supplies three straightforward literal calls. Its parent declares an
  `@AfterEach` method checking a registry. Expanding these examples requires
  inspecting inherited names and keeping any lifecycle assumptions explicit.
* In Commons Numbers, `ArithmeticUtilsTest.java:39–53` uses mutable locals.
  The extractor accepts the direct zero case and skips examples depending on
  those locals. Reaching them safely requires tracking writes and control flow.
  Fifty-two test-path files contain the text `@ParameterizedTest`.

## Follow-up with parent resolution and JUnit 3

I repeated the read-only scan on the same generation using the optional
parent lookup and checked each proposed method with the static resolver.
The original baseline is available at commit `60199fa`.

| Repository | Test classes yielding cases | Rows | Distinct tuples | Static int arguments and int or boolean result |
|---|---:|---:|---:|---:|
| Guava | 1 | 4 | 4 | 0 |
| Commons Lang | 2 | 6 | 6 | 6 |
| Commons Numbers | 7 | 48 | 46 | 40 |

The signature column counts rows before deduplication. It checks only that
the resolver finds a static declaration with the requested argument count,
integer parameters and a compatible primitive result. Whether the body,
downstream calls or runtime conditions are supported requires further checks.

* Guava's `ImmutableCollectionTest.java:28–30,39` now yields four JUnit 3
  examples. The receiver is a nested class. The extractor emits
  `ImmutableCollection.Builder` without the package, and the resolver reports
  `missing owner` on all four. Keep these visible as unsupported until nested
  types can be resolved. Direct JUnit 3 recognition requires the explicit
  `junit.framework.TestCase` import, a public unannotated class and public
  zero-argument void methods beginning with `test`.
* Commons Lang now yields the three examples at
  `BooleanUtilsTest.java:105–107`, the three-argument calls at lines 112–113
  and the equal-bounds call at `RandomUtilsTest.java:412`. Each has a matching
  static signature. The parent must resolve uniquely. Its declared names
  are checked for collisions. A further superclass, interfaces, generic
  parameters or class annotations exclude the parent. The extractor never
  runs lifecycle methods and cannot establish test reachability.
* Commons Numbers retains all 48 observations. The resolver reports
  `missing owner` for the Math call and `no exact int signature` for
  `isPowerOfTwo(long)`. The six long returns remain outside the final column.

Two developments would address the observed limitations without relying on
repository names. Resolve nested classes and implicit platform types through
the inventory before treating a receiver as a package. Then add a narrowly
bounded analysis of local variables assigned exactly once before an assertion,
with explicit rejection of branches and reassignment. Test both changes on
new projects. These exports have already informed development.

### Reproduce the follow-up on the pinned local database

```sh
.venv/bin/python - <<'PY'
import collections, sqlite3
from lab.enterprise.assertions import extract
from lab.enterprise.catalog import pin
from lab.enterprise.contract_java import Resolver, Unsupported

db = sqlite3.connect("file:private/obligations/java.sqlite?mode=ro", uri=True)
db.row_factory = sqlite3.Row
gen, cfg = pin(db)
assert gen == "46abc5f25cc1c10777b0e682214788d239b985038e58bbcac231038cc2f09ad9"
resolver = Resolver(db, gen, cfg)
stats = collections.defaultdict(collections.Counter)
seen = collections.defaultdict(set)
for repo, path, source in db.execute(
    """select repo,path,source from files join blobs using(blob)
       where gen=? and active=1 and path like '%.java' order by path""", (gen,)
):
    rows = list(extract(path, source, parent_lookup=resolver.parent_source))
    stats[repo]["files"] += bool(rows)
    stats[repo]["rows"] += len(rows)
    for row in rows:
        key = row["target"], row["method"], tuple(row["input"]), row["expected"]
        seen[repo].add(key)
        try:
            _, _, method = resolver.resolve(key[0], key[1], len(key[2]))
        except Unsupported as reason:
            stats[repo][str(reason)] += 1
        else:
            stats[repo][method.child_by_field_name("type").text.decode()] += 1
for repo in stats:
    print(repo, len(seen[repo]), stats[repo])
db.close()
PY
```
