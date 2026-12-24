# Two requests per conversation

Each session has two independent read requests. Both must match in order, including typed arguments and mock receipts. A partial session earns one matched goal if its first lookup was correct.

## What the submission limit measures

The guided menu needs two selections plus one answer per field. Only 7/18 pairs fit in four submissions. The longest takes 8. The simulated user knows which choices to make.

The example grammar fell back to the menu on 36/36 rephrased requests. Each miss costs one extra message. This measures the coverage of the patterns in this example. Other grammars can give different results.

## Named requests

| Submission cap | Interface | Full sessions | Matched goals | Wrong attempts (sessions) | Mean submissions | Mean characters |
|---:|---|---:|---:|---:|---:|---:|
| 2 | menu | 0/18 | 10/36 | 0 | 2.00 | 8.94 |
| 2 | form | 0/18 | 18/36 | 0 | 2.00 | 12.89 |
| 2 | local | 11/18 | 28/36 | 0 | 2.00 | 62.22 |
| 2 | local-form | 11/18 | 28/36 | 0 | 2.00 | 62.22 |
| 3 | menu | 0/18 | 14/36 | 0 | 3.00 | 11.61 |
| 3 | form | 0/18 | 18/36 | 0 | 3.00 | 12.89 |
| 3 | local | 15/18 | 33/36 | 0 | 2.39 | 70.17 |
| 3 | local-form | 15/18 | 33/36 | 0 | 2.39 | 70.17 |
| 4 | menu | 7/18 | 25/36 | 0 | 4.00 | 19.44 |
| 4 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 4 | local | 16/18 | 34/36 | 0 | 2.56 | 72.89 |
| 4 | local-form | 16/18 | 34/36 | 0 | 2.56 | 72.89 |
| 6 | menu | 14/18 | 32/36 | 0 | 5.11 | 27.33 |
| 6 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 6 | local | 18/18 | 36/36 | 0 | 2.67 | 74.44 |
| 6 | local-form | 18/18 | 36/36 | 0 | 2.67 | 74.44 |
| 8 | menu | 18/18 | 36/36 | 0 | 5.44 | 29.22 |
| 8 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 8 | local | 18/18 | 36/36 | 0 | 2.67 | 74.44 |
| 8 | local-form | 18/18 | 36/36 | 0 | 2.67 | 74.44 |
| 10 | menu | 18/18 | 36/36 | 0 | 5.44 | 29.22 |
| 10 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 10 | local | 18/18 | 36/36 | 0 | 2.67 | 74.44 |
| 10 | local-form | 18/18 | 36/36 | 0 | 2.67 | 74.44 |

## Same goals, different wording

| Submission cap | Interface | Full sessions | Matched goals | Wrong attempts (sessions) | Mean submissions | Mean characters |
|---:|---|---:|---:|---:|---:|---:|
| 2 | menu | 0/18 | 10/36 | 0 | 2.00 | 8.94 |
| 2 | form | 0/18 | 18/36 | 0 | 2.00 | 12.89 |
| 2 | local | 0/18 | 0/36 | 0 | 2.00 | 41.22 |
| 2 | local-form | 0/18 | 0/36 | 0 | 2.00 | 41.22 |
| 3 | menu | 0/18 | 14/36 | 0 | 3.00 | 11.61 |
| 3 | form | 0/18 | 18/36 | 0 | 3.00 | 12.89 |
| 3 | local | 0/18 | 10/36 | 0 | 3.00 | 50.17 |
| 3 | local-form | 0/18 | 18/36 | 0 | 3.00 | 54.11 |
| 4 | menu | 7/18 | 25/36 | 0 | 4.00 | 19.44 |
| 4 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 4 | local | 0/18 | 14/36 | 0 | 4.00 | 78.78 |
| 4 | local-form | 0/18 | 18/36 | 0 | 4.00 | 102.11 |
| 6 | menu | 14/18 | 32/36 | 0 | 5.11 | 27.33 |
| 6 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 6 | local | 7/18 | 25/36 | 0 | 6.00 | 108.67 |
| 6 | local-form | 18/18 | 36/36 | 0 | 6.00 | 118.44 |
| 8 | menu | 18/18 | 36/36 | 0 | 5.44 | 29.22 |
| 8 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 8 | local | 14/18 | 32/36 | 0 | 7.11 | 116.56 |
| 8 | local-form | 18/18 | 36/36 | 0 | 6.00 | 118.44 |
| 10 | menu | 18/18 | 36/36 | 0 | 5.44 | 29.22 |
| 10 | form | 18/18 | 36/36 | 0 | 4.00 | 29.22 |
| 10 | local | 18/18 | 36/36 | 0 | 7.44 | 118.44 |
| 10 | local-form | 18/18 | 36/36 | 0 | 6.00 | 118.44 |

The menu asks for one field per submission. The form groups independent fields. Both begin with a selection. Local accepts a message first and uses the menu on a miss. Local-form groups outstanding fields.

The same scripted goals recur at every cap. The local grammar was written alongside these examples. This measures behavior on known templates. It does not estimate performance on unseen requests or human satisfaction. No live results, model spending or human ratings were collected.
