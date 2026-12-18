# What the historical reviewers could see

The three passes together received credit for 8 of 28 targets after retries. Of the 20 remaining cases, **all 20 had the patch anchors in the assigned region**. The clearest loss from the scoring rule was Lang45. All three reviewers described the failure and cited a later statement outside the allowed distance.

## Method

I rebuilt the historical prompts with `scripts.expand_cases.build("history")`, checked the plan against [history-plan.json](history-plan.json), and verified the SHA-256 of each prompt against all 552 attempt records for 534 assignments. I used the latest attempt per assignment and the frozen [target descriptions](history-targets.tsv) and [grades](history-review.json). I inspected the numbered input and supporting excerpts at each missed target, the patch and trigger records, and the findings elsewhere in the same buggy file. Trigger records describe the observed failures. I did not execute those tests.

* Each of the 20 buggy files had a single assignment region containing all its change anchors, including the surviving line at a deletion. I checked the numbered source text for every anchor in each pass. Those 60 replies comprised 43 bug verdicts, 16 clean and one uncertain. The four incomplete assignments in the wider study were all on Collections14.
* Each snapshot supplied one production file. No test files, external classes or build metadata were in the snapshots. Both additional passes included same-file supporting excerpts for 17 of 20 regions. Cli5, Mockito22 and Jsoup86 already fit in a single region.
* Across all regions of the 20 buggy files, 9 of 93 findings fell within three lines of a change. Those nine were on Gson1 (2), JacksonCore14 (3) and Jsoup86 (4). None described both the target cause and effect. Other findings can describe real issues. This analysis does not measure their precision.

## Case review

Each case appears once, grouped by the strongest explanation suggested by the evidence. Item numbers are one-based indices into the frozen plan. Line numbers refer to the buggy file. These are retrospective judgments. More context might help, but this study did not test that intervention.

### Local evidence supported a concrete failure hypothesis (7)

| Case | Item | Evidence available to the reviewer |
|---|---:|---|
| Cli25 | 7 | Lines 822–835 cap indentation at width minus one and prepend it on every continuation. The extended context includes the wrap search and fallback. An overlong option leaves one column for text. |
| Cli9 | 23 | Lines 311–322 build a plural missing-options message and append consecutive names with no delimiter. The exact comma-space convention requires a formatting expectation. |
| Time14 | 104 | Lines 209–216 mention month-day input and reconstruct it at instant zero before adding months. In a Gregorian chronology that starts the calculation in 1970, a non-leap year, so February 29 can fail before the addition. |
| Gson1 | 123 | Lines 51–55 and 80–99 show a field can reach the type-variable branch with a concrete class and throw before looking up a generic superclass. Finding `123.2.2` instead used a parameterized child reaching a different exception at the index lookup. |
| JacksonCore16 | 151 | Lines 29–34 describe a parser already on a token. Lines 104–112 always advance. The connected excerpt also shows delegate replacement at 144–151. |
| JacksonCore14 | 157 | Lines 272–285 say to prevent shrinking, yet reject equal-length replacements and report ownership for smaller ones. The three nearby findings concern a null original buffer. |
| JacksonCore7 | 162 | Lines 152–171 check the name flag on field writes but clear it and permit a colon on every object value. A value before any name exposes the invalid transition. The generator output itself was outside the file. |

### Behavior visible, decisive expectation absent or conflicting (4)

| Case | Item | Missing expectation |
|---|---:|---|
| Cli5 | 19 | Line 36 dereferences the string directly. The helper's contract gives no null-in, null-out promise. |
| Collections23 | 33 | Lines 51–55 promise and create a new wrapper. The identity requirement when wrapping an already unmodifiable trie appears in the test. |
| Gson15 | 115 | Lines 495 and 529 differ on lenient handling of nonfinite values. Both overloads document finite inputs, leaving the expected double behavior ambiguous without the leniency contract. |
| Mockito22 | 149 | Lines 12–18 call `equals` even on identical non-array references. The expectation that this must work with a throwing implementation needs a caller contract or test. |

### A specific link in the failure path was absent (8)

| Case | Item | Missing evidence |
|---|---:|---|
| Lang6 | 57 | Lines 35–46 require code-point counts and 85–95 advance accordingly. The concrete CSV translator's consumed count for a surrogate pair was unavailable. |
| Math74 | 89 | Lines 245–253 show absolute-only scaling. The inherited step initializer, intended relative scaling and polynomial evaluation budget were absent. |
| JxPath21 | 98 | Line 152 delegates to `ValueUtils.getLength`. Neither its null semantics nor the map inequality consumer appeared. |
| Mockito5 | 133 | Line 91 names a JUnit-related exception. Its inheritance and the required classpath without JUnit were absent. |
| Mockito7 | 140 | Lines 375–405 show registration calls and a mapping lookup. The registration helpers were outside the supplied excerpts. Finding `140.1.1` traced a null lookup but assumed an unmapped method variable without establishing the raw nested bound that causes it. |
| Jsoup51 | 167 | Line 300 checks ASCII letters. The tokenizer's use for tag recognition and the required non-ASCII behavior were unavailable. |
| Jsoup26 | 173 | Line 43 passes the document body directly into traversal. The document and parser behavior that leaves a frameset without a body was absent. |
| Jsoup86 | 177 | Lines 78–79 compare a node count then access an element. The separate element-list semantics and script parse producing only non-element nodes were absent. Nearby findings concerned the input substring and declaration recognition. |

### Correct behavior described outside the scoring window (1)

Lang45 item 66 has a deletion anchor at line 616. Findings `66.1.1`, `66.2.1` and `66.3.1` cite lines 623, 622 and 622. They supply a too-large lower bound, trace how it raises the upper bound beyond the string length, and predict the substring exception. These lines are six or seven lines from the anchor. The original three-line rule and all reported scores remain unchanged.

For a future held-out comparison, predefine a second adjudication of causal matches across the method and measure it alongside the existing localization rule. Separately compare isolated files with dependencies and pre-existing tests from the same revision, withholding future regression tests, patches and trigger labels. The one-file experiment cannot estimate whole-repository retrieval or prove why a model missed a particular case.
