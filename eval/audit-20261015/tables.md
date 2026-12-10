## Stability (core = v5c A, v5c B, v5d B)

always 12, never 32, flaky 10; reachable (any arm/run incl. editguard A and sanity12) 22

| task | v5c A | v5c B | v5d B | eg A | v5c S | v5a S | class |
|---|---|---|---|---|---|---|---|
| marshmallow_1810 | Y | Y | Y | Y | . | Y | always |
| pvlib_1154 | Y | Y | Y | Y | Y | Y | always |
| pvlib_1224 | Y | Y | Y | Y | - | - | always |
| pvlib_1349 | Y | Y | Y | Y | - | - | always |
| pvlib_1589 | Y | Y | Y | Y | - | - | always |
| pvlib_1738 | Y | Y | Y | Y | - | - | always |
| pydicom_1000 | Y | Y | Y | Y | Y | Y | always |
| pydicom_800 | Y | Y | Y | . | - | - | always |
| sqlfluff_2419 | Y | Y | Y | Y | Y | . | always |
| sqlfluff_2573 | Y | Y | Y | Y | Y | Y | always |
| sqlfluff_4753 | Y | Y | Y | Y | - | - | always |
| sqlfluff_5206 | Y | Y | Y | . | - | - | always |
| marshmallow_1524 | . | . | Y | . | . | . | flaky |
| marshmallow_1702 | Y | Y | . | . | . | Y | flaky |
| pvlib_1160 | . | . | Y | . | Y | . | flaky |
| pvlib_1165 | Y | . | Y | Y | - | - | flaky |
| pvlib_1193 | Y | . | . | . | - | - | flaky |
| pvlib_1606 | . | Y | Y | . | - | - | flaky |
| pydicom_1050 | Y | . | . | Y | Y | Y | flaky |
| pydicom_965 | Y | . | . | Y | - | - | flaky |
| sqlfluff_4151 | Y | Y | . | . | - | - | flaky |
| sqlfluff_4834 | Y | Y | . | Y | - | - | flaky |
| pvlib_1140 | . | . | . | . | . | . | never |
| pvlib_1213 | . | . | . | . | - | - | never |
| pvlib_1218 | . | . | . | . | - | - | never |
| pvlib_1653 | . | . | . | . | - | - | never |
| pvlib_1707 | . | . | . | . | - | - | never |
| pvlib_1737 | . | . | . | . | - | - | never |
| pvlib_1782 | . | . | . | . | - | - | never |
| pvlib_1832 | . | . | . | . | - | - | never |
| pvlib_1852 | . | . | . | . | - | - | never |
| pydicom_1033 | . | . | . | . | . | . | never |
| pydicom_1139 | . | . | . | . | - | - | never |
| pydicom_1413 | . | . | . | . | - | - | never |
| pydicom_793 | . | . | . | . | - | - | never |
| pydicom_816 | . | . | . | . | - | - | never |
| pydicom_900 | . | . | . | . | - | - | never |
| pydicom_901 | . | . | . | . | - | - | never |
| pydicom_933 | . | . | . | . | - | - | never |
| pydicom_938 | . | . | . | . | - | - | never |
| pydicom_958 | . | . | . | . | - | - | never |
| pydicom_996 | . | . | . | . | - | - | never |
| sqlfluff_2509 | . | . | . | . | . | . | never |
| sqlfluff_2625 | . | . | . | . | - | - | never |
| sqlfluff_2641 | . | . | . | . | - | - | never |
| sqlfluff_2998 | . | . | . | . | - | - | never |
| sqlfluff_3354 | . | . | . | . | - | - | never |
| sqlfluff_3411 | . | . | . | . | - | - | never |
| sqlfluff_3435 | . | . | . | . | - | - | never |
| sqlfluff_4041 | . | . | . | . | - | - | never |
| sqlfluff_4051 | . | . | . | . | - | - | never |
| sqlfluff_4778 | . | . | . | . | - | - | never |
| sqlfluff_4997 | . | . | . | . | - | - | never |
| sqlfluff_5074 | . | . | . | . | - | - | never |

## Run B per-run rows (failures first)

| arm | task | res | term | mechanism | min | calls | 1st edit call/min | g4 A/N/streak | verdicts | pytest | --check | compact | model/tool min | after PASS | src files |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v5c | marshmallow_1524 | . | budget | M1_late_edit | 4.32 | 36 | 32/3.74 | 1/16/12 | - | 0 | 1 | 2 | 4.14/0.04 | None | src/marshmallow/validate.py |
| v5c | pvlib_1140 | . | budget | M1_no_source_edit | 3.79 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 3.52/0.0 | None | - |
| v5c | pvlib_1160 | . | budget | M1_no_source_edit | 4.27 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 4.03/0.02 | None | - |
| v5c | pvlib_1165 | . | budget | M1_no_source_edit | 3.47 | 36 | None/None | 0/0/0 | - | 0 | 0 | 1 | 3.23/0.02 | None | - |
| v5c | pvlib_1193 | . | timeout | M1_no_source_edit | 8.23 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 6.83/0.02 | None | - |
| v5c | pvlib_1213 | . | submitted | M3_verify_not_PASS_at_end | 5.41 | 12 | 9/4.01 | 1/0/0 | REGRESSION | 0 | 1 | 1 | 5.0/0.22 | None | pvlib/scaling.py |
| v5c | pvlib_1218 | . | budget | M3_verify_not_PASS_at_end | 5.3 | 36 | 20/2.11 | 8/5/1 | REGRESSION | 0 | 0 | 2 | 4.27/0.77 | None | pvlib/temperature.py |
| v5c | pvlib_1653 | . | submitted | M2_false_PASS | 5.14 | 14 | 5/2.19 | 1/0/0 | FAIL,WEAK,PASS | 0 | 1 | 2 | 4.44/0.52 | 0.67 | pvlib/snow.py |
| v5c | pvlib_1707 | . | submitted | M2_false_PASS | 5.51 | 13 | 10/4.15 | 1/1/1 | PASS | 0 | 1 | 2 | 4.95/0.37 | 0.69 | pvlib/iam.py |
| v5c | pvlib_1737 | . | submitted | M2_false_PASS | 3.41 | 9 | 7/2.37 | 1/0/0 | PASS | 0 | 1 | 2 | 2.87/0.33 | 0.33 | pvlib/iotools/tmy.py |
| v5c | pvlib_1782 | . | submitted | M1_late_edit | 4.24 | 33 | 30/3.41 | 1/0/0 | PASS | 0 | 1 | 2 | 3.67/0.35 | 0.31 | pvlib/singlediode.py |
| v5c | pvlib_1832 | . | budget | M1_no_source_edit | 3.71 | 36 | None/None | 0/0/0 | - | 0 | 0 | 3 | 3.44/0.0 | None | - |
| v5c | pvlib_1852 | . | timeout | M3_verify_not_PASS_at_end | 8.21 | 36 | 18/1.76 | 4/0/0 | REGRESSION,FAIL | 0 | 0 | 4 | 6.82/0.47 | None | pvlib/pvsystem.py,pvlib/tracking.py |
| v5c | pydicom_1033 | . | budget | M1_no_source_edit | 4.69 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 4.5/0.02 | None | - |
| v5c | pydicom_1050 | . | budget | M1_late_edit | 3.36 | 36 | 30/2.19 | 1/0/0 | - | 0 | 0 | 2 | 3.17/0.02 | None | pydicom/dataelem.py |
| v5c | pydicom_1139 | . | submitted | M2_false_PASS | 1.4 | 12 | 8/0.78 | 1/0/0 | WEAK,MALFORMED_CALL,MALFORMED_CALL,PASS | 1 | 1 | 0 | 1.05/0.2 | 0.25 | pydicom/valuerep.py |
| v5c | pydicom_1413 | . | budget | M1_no_source_edit | 4.35 | 36 | None/None | 0/0/0 | - | 0 | 0 | 3 | 4.16/0.03 | None | - |
| v5c | pydicom_793 | . | budget | M2_false_PASS | 6.58 | 36 | 15/2.19 | 4/0/0 | FAIL,MALFORMED_CALL,PASS | 0 | 1 | 3 | 6.23/0.17 | 1.45 | pydicom/values.py |
| v5c | pydicom_816 | . | budget | M1_no_source_edit | 3.39 | 36 | None/None | 0/0/0 | - | 0 | 0 | 1 | 3.23/0.02 | None | - |
| v5c | pydicom_900 | . | submitted | M2_false_PASS | 2.56 | 21 | 18/2.09 | 1/0/0 | PASS | 1 | 1 | 1 | 2.31/0.1 | 0.26 | pydicom/charset.py |
| v5c | pydicom_901 | . | submitted | M2_false_PASS | 3.21 | 11 | 8/2.25 | 1/0/0 | MALFORMED_CALL,PASS | 0 | 1 | 1 | 2.97/0.1 | 0.29 | pydicom/config.py |
| v5c | pydicom_933 | . | budget | M1_no_source_edit | 4.02 | 36 | None/None | 0/0/0 | - | 0 | 0 | 4 | 3.87/0.0 | None | - |
| v5c | pydicom_938 | . | budget | M1_no_source_edit | 4.58 | 36 | None/None | 0/0/0 | - | 1 | 0 | 3 | 4.29/0.14 | None | - |
| v5c | pydicom_958 | . | budget | M1_no_source_edit | 5.62 | 36 | None/None | 0/0/0 | - | 0 | 0 | 3 | 5.46/0.01 | None | - |
| v5c | pydicom_965 | . | budget | M1_no_source_edit | 5.5 | 36 | None/None | 0/0/0 | - | 0 | 0 | 3 | 5.32/0.03 | None | - |
| v5c | pydicom_996 | . | budget | M1_late_edit | 4.85 | 36 | 34/4.11 | 1/0/0 | PASS | 0 | 1 | 2 | 4.59/0.1 | 0.3 | pydicom/dataset.py |
| v5c | sqlfluff_2509 | . | budget | M1_late_edit | 4.86 | 36 | 34/3.77 | 1/0/0 | FAIL | 5 | 0 | 2 | 4.16/0.47 | None | src/sqlfluff/core/templaters/jinja.py |
| v5c | sqlfluff_2625 | . | submitted | M2_false_PASS | 7.2 | 26 | 13/2.73 | 2/4/3 | FAIL,PASS | 2 | 1 | 2 | 4.51/2.17 | 0.67 | src/sqlfluff/cli/commands.py |
| v5c | sqlfluff_2641 | . | budget | M1_no_source_edit | 7.72 | 36 | None/None | 0/0/0 | - | 1 | 0 | 3 | 7.38/0.18 | None | - |
| v5c | sqlfluff_2998 | . | budget | M1_no_source_edit | 4.61 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 4.39/0.0 | None | - |
| v5c | sqlfluff_3354 | . | timeout | M3_verify_not_PASS_at_end | 8.18 | 24 | 13/2.96 | 2/0/0 | FAIL,NO_VERDICT | 3 | 0 | 2 | 4.34/3.66 | None | src/sqlfluff/core/templaters/placeholder.py,src/sqlfluff/dialects/dialect_postgres.py |
| v5c | sqlfluff_3411 | . | submitted | M3_verify_not_PASS_at_end | 3.13 | 16 | 7/0.89 | 1/0/0 | FAIL,MALFORMED_CALL,UNVERIFIED_TESTS | 3 | 1 | 1 | 2.13/0.39 | None | src/sqlfluff/cli/formatters.py |
| v5c | sqlfluff_3435 | . | timeout | M3_verify_not_PASS_at_end | 8.22 | 28 | 11/3.59 | 3/2/1 | FAIL,FAIL,FAIL,NO_VERDICT | 2 | 0 | 3 | 5.96/2.03 | None | src/sqlfluff/rules/L020.py,src/sqlfluff/rules/L027.py |
| v5c | sqlfluff_4041 | . | budget | M1_no_source_edit | 4.75 | 36 | None/None | 0/0/0 | - | 6 | 0 | 2 | 4.44/0.05 | None | - |
| v5c | sqlfluff_4051 | . | budget | M3_verify_not_PASS_at_end | 6.96 | 36 | 21/3.06 | 3/2/1 | FAIL,FAIL | 0 | 0 | 3 | 5.97/0.36 | None | src/sqlfluff/cli/commands.py,src/sqlfluff/core/linter/linter.py |
| v5c | sqlfluff_4778 | . | budget | M1_no_source_edit | 3.38 | 36 | None/None | 0/0/0 | - | 0 | 0 | 3 | 3.13/0.0 | None | - |
| v5c | sqlfluff_4997 | . | submitted | M2_false_PASS | 6.14 | 31 | 24/3.72 | 2/0/0 | WEAK,PASS | 2 | 1 | 3 | 5.58/0.36 | 0.36 | src/sqlfluff/utils/reflow/config.py,src/sqlfluff/utils/reflow/respace.py |
| v5c | sqlfluff_5074 | . | budget | M1_no_source_edit | 5.28 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 4.44/0.32 | None | - |
| v5d | marshmallow_1702 | . | submitted | M1_late_edit | 5.38 | 35 | 31/4.33 | 2/2/2 | REGRESSION | 0 | 0 | 2 | 5.12/0.1 | None | src/marshmallow/fields.py |
| v5d | pvlib_1140 | . | budget | M1_late_edit | 4.32 | 36 | 30/2.38 | 1/0/0 | FAIL | 0 | 1 | 2 | 3.73/0.38 | None | pvlib/modelchain.py |
| v5d | pvlib_1193 | . | timeout | M1_late_edit | 8.28 | 29 | 27/6.79 | 1/0/0 | FAIL | 0 | 0 | 2 | 6.91/0.32 | None | pvlib/modelchain.py |
| v5d | pvlib_1213 | . | submitted | M3_verify_not_PASS_at_end | 7.55 | 20 | 8/2.96 | 2/1/1 | WEAK,WEAK,REGRESSION | 0 | 0 | 2 | 6.82/0.54 | None | pvlib/scaling.py |
| v5d | pvlib_1218 | . | budget | M1_late_edit | 5.5 | 36 | 30/3.75 | 5/2/1 | - | 0 | 0 | 3 | 5.09/0.15 | None | pvlib/temperature.py |
| v5d | pvlib_1653 | . | submitted | M2_false_PASS | 4.01 | 12 | 7/2.27 | 1/0/0 | WEAK,MALFORMED_CALL,PASS | 0 | 1 | 1 | 3.42/0.4 | 0.34 | pvlib/snow.py |
| v5d | pvlib_1707 | . | timeout | M3_verify_not_PASS_at_end | 8.19 | 20 | 18/6.58 | 1/0/0 | FAIL | 0 | 0 | 2 | 7.12/0.4 | None | pvlib/iam.py |
| v5d | pvlib_1737 | . | timeout | M3_verify_not_PASS_at_end | 8.21 | 35 | 22/3.89 | 1/0/0 | FAIL,MALFORMED_CALL,FAIL,FAIL,FAIL | 0 | 0 | 5 | 6.82/1.17 | None | pvlib/iotools/tmy.py |
| v5d | pvlib_1782 | . | submitted | M2_false_PASS | 4.81 | 32 | 25/2.84 | 1/0/0 | WEAK,PASS | 0 | 1 | 2 | 3.91/0.68 | 0.36 | pvlib/singlediode.py |
| v5d | pvlib_1832 | . | budget | M1_late_edit | 4.12 | 36 | 36/3.63 | 1/2/2 | - | 0 | 0 | 2 | 3.61/0.23 | None | pvlib/pvsystem.py |
| v5d | pvlib_1852 | . | submitted | M2_false_PASS | 3.65 | 29 | 20/1.75 | 6/0/0 | PASS | 0 | 1 | 2 | 3.2/0.24 | 0.72 | pvlib/pvsystem.py,pvlib/tracking.py |
| v5d | pydicom_1033 | . | budget | M1_no_source_edit | 5.36 | 36 | None/None | 0/0/0 | - | 0 | 0 | 4 | 5.16/0.03 | None | - |
| v5d | pydicom_1050 | . | submitted | M2_false_PASS | 4.5 | 26 | 23/3.67 | 1/0/0 | PASS | 0 | 1 | 2 | 4.22/0.11 | 0.51 | pydicom/dataelem.py |
| v5d | pydicom_1139 | . | submitted | M2_false_PASS | 1.0 | 12 | 9/0.57 | 1/0/0 | PASS | 0 | 1 | 0 | 0.75/0.1 | 0.24 | pydicom/valuerep.py |
| v5d | pydicom_1413 | . | budget | M1_late_edit | 6.99 | 36 | 30/5.26 | 2/1/1 | FAIL,FAIL | 0 | 1 | 3 | 6.08/0.75 | None | pydicom/filewriter.py |
| v5d | pydicom_793 | . | submitted | M2_false_PASS | 4.94 | 31 | 26/2.92 | 2/0/0 | REGRESSION,PASS | 2 | 1 | 2 | 4.58/0.19 | 0.42 | pydicom/values.py |
| v5d | pydicom_816 | . | budget | M1_late_edit | 4.16 | 36 | 27/2.79 | 1/0/0 | FAIL,FAIL,FAIL | 0 | 1 | 2 | 3.78/0.23 | None | pydicom/charset.py |
| v5d | pydicom_900 | . | submitted | M2_false_PASS | 3.22 | 23 | 10/1.29 | 2/0/0 | FAIL,PASS | 0 | 1 | 1 | 2.91/0.16 | 0.29 | pydicom/charset.py |
| v5d | pydicom_901 | . | submitted | M2_false_PASS | 1.73 | 8 | 5/0.96 | 1/0/0 | PASS | 0 | 1 | 0 | 1.49/0.1 | 0.5 | pydicom/config.py |
| v5d | pydicom_933 | . | budget | M1_late_edit | 3.97 | 36 | 36/2.9 | 1/0/0 | - | 0 | 0 | 2 | 3.81/0.01 | None | pydicom/dataset.py |
| v5d | pydicom_938 | . | timeout | M1_no_source_edit | 8.16 | 20 | None/None | 0/0/0 | - | 0 | 0 | 1 | 1.94/4.03 | None | - |
| v5d | pydicom_958 | . | timeout | M3_verify_not_PASS_at_end | 8.16 | 25 | 17/6.69 | 1/4/4 | FAIL | 1 | 0 | 4 | 7.83/0.17 | None | pydicom/charset.py |
| v5d | pydicom_965 | . | budget | M1_no_source_edit | 3.25 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 3.08/0.01 | None | - |
| v5d | pydicom_996 | . | budget | M1_no_source_edit | 5.55 | 36 | None/None | 0/0/0 | - | 0 | 0 | 3 | 5.36/0.03 | None | - |
| v5d | sqlfluff_2509 | . | budget | M1_no_source_edit | 5.17 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 4.95/0.0 | None | - |
| v5d | sqlfluff_2625 | . | budget | M1_late_edit | 7.71 | 36 | 33/5.17 | 1/2/2 | WEAK | 0 | 1 | 2 | 6.06/1.14 | None | src/sqlfluff/cli/commands.py |
| v5d | sqlfluff_2641 | . | budget | M1_no_source_edit | 5.89 | 36 | None/None | 0/0/0 | - | 7 | 0 | 3 | 5.59/0.14 | None | - |
| v5d | sqlfluff_2998 | . | submitted | M1_late_edit | 6.82 | 35 | 27/3.4 | 2/0/0 | FAIL,WEAK | 2 | 0 | 2 | 5.7/0.9 | None | src/sqlfluff/rules/L027.py |
| v5d | sqlfluff_3354 | . | submitted | M3_verify_not_PASS_at_end | 2.44 | 14 | 9/1.12 | 1/0/0 | UNVERIFIED_TESTS | 3 | 1 | 1 | 1.89/0.37 | None | src/sqlfluff/core/templaters/placeholder.py |
| v5d | sqlfluff_3411 | . | submitted | M3_verify_not_PASS_at_end | 3.63 | 26 | 19/1.8 | 1/0/0 | UNVERIFIED_TESTS | 2 | 1 | 1 | 2.66/0.37 | None | src/sqlfluff/cli/formatters.py |
| v5d | sqlfluff_3435 | . | budget | M1_late_edit | 5.38 | 36 | 34/4.62 | 3/0/0 | - | 1 | 0 | 2 | 5.02/0.14 | None | src/sqlfluff/rules/L020.py,src/sqlfluff/rules/L027.py |
| v5d | sqlfluff_4041 | . | budget | M3_verify_not_PASS_at_end | 6.18 | 36 | 15/2.18 | 1/0/0 | NO_VERDICT,WEAK | 0 | 0 | 3 | 5.34/0.58 | None | src/sqlfluff/core/linter/linted_file.py |
| v5d | sqlfluff_4051 | . | budget | M1_late_edit | 7.91 | 36 | 28/4.25 | 2/0/0 | FAIL | 3 | 0 | 3 | 6.06/1.21 | None | src/sqlfluff/core/linter/linter.py |
| v5d | sqlfluff_4151 | . | submitted | M2_false_PASS | 3.13 | 20 | 15/0.84 | 1/0/0 | PASS | 0 | 2 | 0 | 1.15/1.25 | 0.89 | src/sqlfluff/cli/commands.py |
| v5d | sqlfluff_4778 | . | budget | M1_late_edit | 4.74 | 36 | 36/4.31 | 1/0/0 | - | 0 | 1 | 3 | 4.49/0.01 | None | src/sqlfluff/utils/reflow/reindent.py |
| v5d | sqlfluff_4834 | . | budget | M1_late_edit | 4.84 | 36 | 30/3.4 | 3/3/3 | - | 0 | 0 | 2 | 4.04/0.03 | None | src/sqlfluff/rules/layout/LT01.py,src/sqlfluff/rules/layout/LT12.py |
| v5d | sqlfluff_4997 | . | budget | M2_false_PASS | 7.87 | 36 | 19/3.07 | 5/2/2 | FAIL,FAIL,PASS | 3 | 1 | 4 | 7.13/0.54 | 0.74 | src/sqlfluff/utils/reflow/config.py,src/sqlfluff/utils/reflow/respace.py |
| v5d | sqlfluff_5074 | . | budget | M1_no_source_edit | 4.94 | 36 | None/None | 0/0/0 | - | 0 | 0 | 2 | 3.9/0.51 | None | - |
| v5c | marshmallow_1702 | Y | budget |  | 7.36 | 36 | 31/5.86 | 3/2/1 | FAIL | 0 | 0 | 3 | 6.29/0.93 | None | src/marshmallow/fields.py |
| v5c | marshmallow_1810 | Y | submitted |  | 3.27 | 15 | 11/2.29 | 1/0/0 | WEAK,MALFORMED_CALL,PASS | 1 | 1 | 1 | 2.95/0.18 | 0.3 | src/marshmallow/fields.py |
| v5c | pvlib_1154 | Y | budget |  | 6.97 | 36 | 7/0.75 | 3/1/1 | REGRESSION,WEAK,REGRESSION | 0 | 1 | 3 | 5.44/1.27 | None | pvlib/irradiance.py,run_test_reindl.py |
| v5c | pvlib_1224 | Y | submitted |  | 1.31 | 8 | 5/0.57 | 1/0/0 | PASS | 1 | 1 | 0 | 0.79/0.32 | 0.29 | pvlib/pvsystem.py |
| v5c | pvlib_1349 | Y | submitted |  | 5.32 | 17 | 13/4.55 | 1/1/1 | PASS | 0 | 1 | 3 | 4.9/0.24 | 0.37 | pvlib/spectrum/spectrl2.py |
| v5c | pvlib_1589 | Y | submitted |  | 4.69 | 24 | 10/0.75 | 2/0/0 | PASS | 0 | 0 | 2 | 4.3/0.2 | 3.56 | pvlib/bifacial/infinite_sheds.py,pvlib/shading.py |
| v5c | pvlib_1606 | Y | submitted |  | 3.92 | 11 | 8/3.09 | 1/0/0 | PASS | 0 | 1 | 1 | 3.45/0.28 | 0.35 | pvlib/tools.py |
| v5c | pvlib_1738 | Y | submitted |  | 7.66 | 32 | 15/4.15 | 5/3/2 | FAIL,PASS | 2 | 1 | 3 | 6.91/0.55 | 1.09 | pvlib/soiling.py |
| v5c | pydicom_1000 | Y | submitted |  | 4.36 | 28 | 18/2.69 | 2/0/0 | PASS | 0 | 1 | 1 | 4.06/0.14 | 0.38 | pydicom/filereader.py |
| v5c | pydicom_800 | Y | submitted |  | 2.79 | 13 | 7/1.72 | 3/0/0 | PASS | 0 | 1 | 1 | 2.54/0.09 | 0.3 | pydicom/uid.py |
| v5c | sqlfluff_2419 | Y | submitted |  | 2.87 | 20 | 7/0.81 | 1/0/0 | UNVERIFIED_TESTS | 3 | 1 | 1 | 2.25/0.44 | None | src/sqlfluff/rules/L060.py |
| v5c | sqlfluff_2573 | Y | ended_no_submit |  | 8.22 | 35 | 24/4.17 | 2/1/1 | FAIL,FAIL,NO_VERDICT | 0 | 0 | 2 | 5.62/2.37 | None | src/sqlfluff/core/linter/linter.py |
| v5c | sqlfluff_4151 | Y | submitted |  | 5.33 | 33 | 24/1.38 | 1/2/2 | FAIL,PASS | 0 | 1 | 1 | 2.16/2.44 | 1.09 | src/sqlfluff/cli/commands.py |
| v5c | sqlfluff_4753 | Y | submitted |  | 4.55 | 23 | 8/0.47 | 4/1/1 | FAIL,FAIL,REGRESSION | 0 | 1 | 1 | 2.78/1.57 | None | src/sqlfluff/rules/layout/LT12.py |
| v5c | sqlfluff_4834 | Y | submitted |  | 7.61 | 35 | 19/2.1 | 2/1/1 | FAIL,MALFORMED_CALL,FAIL,WEAK | 0 | 1 | 1 | 3.18/3.72 | None | src/sqlfluff/rules/layout/LT12.py,src/sqlfluff/utils/reflow/sequence.py |
| v5c | sqlfluff_5206 | Y | ended_no_submit |  | 8.17 | 31 | 21/2.21 | 2/0/0 | WEAK,NO_VERDICT | 0 | 0 | 2 | 3.13/4.87 | None | src/sqlfluff/core/parser/segments/base.py |
| v5d | marshmallow_1524 | Y | submitted |  | 2.35 | 12 | 9/1.44 | 1/0/0 | PASS | 1 | 1 | 1 | 2.09/0.12 | 0.55 | src/marshmallow/validate.py |
| v5d | marshmallow_1810 | Y | submitted |  | 3.26 | 18 | 14/2.34 | 1/0/0 | PASS | 0 | 1 | 1 | 3.03/0.1 | 0.31 | src/marshmallow/fields.py |
| v5d | pvlib_1154 | Y | submitted |  | 4.11 | 13 | 6/0.81 | 2/0/0 | REGRESSION,REGRESSION,REGRESSION | 0 | 1 | 1 | 2.56/1.28 | None | pvlib/irradiance.py |
| v5d | pvlib_1160 | Y | budget |  | 3.62 | 36 | 36/2.86 | 1/0/0 | - | 0 | 0 | 2 | 3.38/0.02 | None | pvlib/tracking.py |
| v5d | pvlib_1165 | Y | budget |  | 3.58 | 36 | 34/2.59 | 1/0/0 | FAIL | 0 | 0 | 1 | 3.09/0.27 | None | pvlib/modelchain.py |
| v5d | pvlib_1224 | Y | submitted |  | 1.45 | 8 | 5/0.69 | 1/0/0 | PASS | 1 | 1 | 0 | 0.94/0.32 | 0.29 | pvlib/pvsystem.py |
| v5d | pvlib_1349 | Y | ended_no_submit |  | 8.18 | 33 | 10/3.92 | 1/0/0 | FAIL,FAIL,WEAK,FAIL,FAIL,WEAK | 0 | 0 | 5 | 6.61/1.05 | None | pvlib/spectrum/spectrl2.py |
| v5d | pvlib_1589 | Y | submitted |  | 5.42 | 30 | 12/1.01 | 3/0/0 | FAIL,FAIL,PASS | 0 | 1 | 2 | 4.7/0.53 | 0.42 | pvlib/bifacial/infinite_sheds.py,pvlib/shading.py |
| v5d | pvlib_1606 | Y | submitted |  | 2.53 | 11 | 7/1.47 | 1/0/0 | PASS | 0 | 1 | 1 | 2.11/0.24 | 0.56 | pvlib/tools.py |
| v5d | pvlib_1738 | Y | ended_no_submit |  | 8.19 | 19 | 9/4.22 | 4/1/1 | FAIL | 1 | 0 | 3 | 7.68/0.3 | None | pvlib/soiling.py |
| v5d | pydicom_1000 | Y | submitted |  | 4.57 | 35 | 29/2.86 | 1/0/0 | PASS | 0 | 1 | 2 | 4.28/0.14 | 0.59 | pydicom/filereader.py |
| v5d | pydicom_800 | Y | submitted |  | 1.92 | 8 | 6/1.49 | 1/0/0 | PASS | 0 | 1 | 0 | 1.68/0.09 | 0.32 | pydicom/uid.py |
| v5d | sqlfluff_2419 | Y | submitted |  | 4.43 | 27 | 5/0.49 | 1/0/0 | FAIL,FAIL,UNVERIFIED_TESTS | 3 | 1 | 2 | 3.14/1.13 | None | src/sqlfluff/rules/L060.py |
| v5d | sqlfluff_2573 | Y | submitted |  | 4.68 | 13 | 9/2.81 | 1/0/0 | PASS | 0 | 2 | 1 | 3.35/1.11 | 0.5 | src/sqlfluff/core/linter/linter.py |
| v5d | sqlfluff_4753 | Y | budget |  | 7.76 | 36 | 7/0.39 | 3/2/1 | FAIL,FAIL,MALFORMED_CALL,REGRESSION,PASS,FAIL,PASS | 0 | 1 | 2 | 4.52/3.05 | 2.8 | src/sqlfluff/rules/layout/LT12.py |
| v5d | sqlfluff_5206 | Y | budget |  | 4.96 | 36 | 35/4.0 | 1/0/0 | - | 5 | 0 | 3 | 4.76/0.04 | None | src/sqlfluff/core/parser/segments/base.py |
