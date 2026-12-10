# Required-key loss detail

Companion to TRIGGERS.md. Both field orders are tested; JSON quote characters alone are retained even when all required keys survive.

| Pattern | JSON-value cases losing a required key | Required keys lost across both orders |
|---|---:|---|
| plain | 0/2 | none |
| colon | 0/2 | none |
| comma | 2/2 | new_string, old_string |
| opening-brace | 0/2 | none |
| closing-brace | 2/2 | new_string, old_string |
| dict-colon-comma | 2/2 | new_string, old_string |
| quotes | 2/2 | new_string, old_string |
| backslashes | 0/2 | none |
| regex | 0/2 | none |
| multiline | 2/2 | new_string, old_string |
| literal-delimiter | 0/2 | none |
