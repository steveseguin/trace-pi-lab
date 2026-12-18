# Commons Numbers executable checks

These lab probes use 19 unchanged Java files from [Commons Numbers at ac4c800](https://github.com/apache/commons-numbers/tree/ac4c80086767adc4e333461b5fa37a4da085f6ea). Their SHA-256 digests match the pinned export. The test harness was written after inspecting general-pass claims. The inputs come from public APIs except for the package-private sorting test. This is a selected subset with no estimate of overall precision, severity or downstream reachability.

## Reproduction

Run from the lab root using Bash, JDK 17 and GNU coreutils. Supply a local Commons Numbers source tree at the pinned commit, or omit that argument to use the lab export under private/expand/src.

```sh
set -eo pipefail
bash results/expand/probes/run.sh /path/to/commons-numbers | diff -u results/expand/probes/observed.txt -
```

The [script](run.sh) verifies the [source hashes](sources.sha256), copies the listed files into a temporary workspace, compiles with annotation processing disabled, and runs [the fixtures](NumbersChecks.java) with default settings and with Commons Numbers DD fused multiply-add disabled. It makes no network calls. The assertions encode the observed behavior on the pinned version. A correction may cause an assertion to fail.

## Numerical discrepancies

| General job | Trigger and control | Reproduced behavior |
|---|---|---|
| 4 | Two identical one-element vectors. Both entries are 1 in the control and 1e200 in the probe. | The cosine goes from 1 to positive infinity after dot-product overflow. |
| 5 | Offset zero. The ordinary remainder of 5 by 2 is 1. Java reports zero for the remainder of Double.MAX_VALUE by Double.MIN_VALUE. | Reduce returns negative infinity, outside its stated primary interval. |
| 77 and 78 | Compare two sorted combinations sharing all but the final digit. A BigInteger calculation gives a negative comparison for all pairs. | The comparator works for n=20, k=3. For n=20, k=19 it throws ArithmeticException. The additional n=30, k=13 example reverses the order. Both reflect limited-range base-n encoding and count once. |
| 120 | Real part 1e300 with zero imaginary part, then with Double.MIN_VALUE. Math.log of Math.hypot remains about 690.776. | Complex.log returns positive infinity in its real component when the imaginary input is subnormal. |
| 184 | Euclidean norm of positive infinity and one or two zeros. Array overloads and the two-argument nonzero control return infinity. | Both fixed-arity overloads return NaN. Counted once because both multiply infinity by zero. |
| 189 | Opposite signed values of magnitude 1 and then Double.MAX_VALUE. The normalized relative difference is exactly 2 for both. | At inclusive tolerance 2, the precision comparison returns true only for the smaller scale. The subtraction overflows for the larger pair. |

## Other outcomes

- Job 60 reproduces the aliasing behavior. Sorting the keys with a separate equal copy succeeds. Passing the same array twice changes [3, 1, 2] into [2, 3, 1]. The API describes the companions as other arrays. Whether this alias is supported remains unclear.
- Job 65 fails to reproduce. The reported four-value example places 100 correctly. The helper also passes all 256 ordered four-value arrays over the integers zero through three. The inner comparison uses the original fourth value, which invalidates the reported reasoning.
- Job 166 produces NaN for the negative power 2^-1024 even though its mathematical value is representable. DD.pow(int) explicitly documents possible NaN in this range. This is a documented limitation.
