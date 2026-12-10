# Panels

- dev8.txt: the 8 permitted dev-v2 tasks used since 2026-10-07.
- dev24.txt: dev8, then the usable tasks of the screen split (experiment-split-v1), then the remaining dev-pool tasks in SHA-256(instance_id) order until 24. Built from metadata only.
- fresh-order.txt: dev-pool fastapi/rich tasks outside dev24, SHA-256(instance_id) order (63).
- fresh63-part1..3.txt: that list split into 3 x 21 for local mapping.

## coinflip8.txt (2026-10-09)

Tasks with mixed outcomes for `ext-budgetfit-v5` on the new runtime (swegemma 0.2.10), the only tasks
that can discriminate variants on 8-task Kaggle runs:
fastapi_9425 (Kaggle 3/4), fastapi_5624 (1/4), rich_4079 (2/4), rich_3777 (1/4; local map pass),
fastapi_14873 (Kaggle 1/2; local pass), fastapi_14419 (Kaggle 0/2; local pass), rich_3052 (Kaggle 0/2; local pass),
rich_3468 (Kaggle 0/2; local pass). None is bench-blocked by missing test wheels.
Local-map passes with no Kaggle data yet (candidates to add): fastapi_14360, 14361, 14372, 14458, 14459, 9555,
rich_2725, 3006, 3067, 3718 (check FastAPI ones for missing test wheels before using on Kaggle).
