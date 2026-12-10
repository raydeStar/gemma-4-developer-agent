# Gemma 4 parser trigger table

Original vLLM 0.19.1 functions, offline and unchanged. Two argument orders per string case. Each cell is exact round trips / 2; quoted JSON keys are also incompatible with this custom parser.

| Pattern | Special-token quotes | JSON-quoted values, bare keys | JSON object keys + values |
|---|---:|---:|---:|
| plain | 2/2 | 0/2 | 0/2 |
| colon | 2/2 | 0/2 | 0/2 |
| comma | 2/2 | 0/2 | 0/2 |
| opening-brace | 2/2 | 0/2 | 0/2 |
| closing-brace | 2/2 | 0/2 | 0/2 |
| dict-colon-comma | 2/2 | 0/2 | 0/2 |
| quotes | 2/2 | 0/2 | 0/2 |
| backslashes | 2/2 | 0/2 | 0/2 |
| regex | 2/2 | 0/2 | 0/2 |
| multiline | 2/2 | 0/2 | 0/2 |
| literal-delimiter | 0/2 | 0/2 | 0/2 |

## Arrays

| Input pattern | Outcome | Exact round trip |
|---|---|---|
| special-strings | RETURNED | True |
| json-strings | RETURNED | False |
| backticked-json | TIMEOUT | False |
| json-bracket-in-string | RETURNED | False |
| special-bracket-in-string | RETURNED | True |
| nested-arrays | RETURNED | True |

A colon inside a bare value alone is not a split point. Bare values stop at commas, closing braces, or closing brackets; subsequent key scanning stops at the next colon. This can turn code and a following parameter name into one malformed key. JSON quotation marks and backslash escapes are not decoded by these functions. Special-token quoting protects punctuation and newlines, except a literal delimiter embedded in the string itself.

Malformed array items can leave the cursor on a closing bracket forever. Each case runs in a disposable subprocess with a two-second wall timeout; the harness never imports vLLM or initializes a model.

Trace arguments have already been parsed. These repros demonstrate the mechanism, but cannot reconstruct the exact raw token sequence of a historical call without a raw generation dump. No claim is made about future same-version wheel builds.
