# Lookup completion under simulated submission limits

The menu asks for one field at a time. The form collects every field together. Both begin with an operation choice. Local starts with a message and falls back to a menu. Local-form uses a form after the fallback choice.

The 12 goals each appear as an explicit command, a named request, a paraphrase and a correction. Structured users know which operation to select and what to type. The character count excludes clicks and includes retyping after fallback.

Each column sets the maximum number of user submissions, including the opening. Stopping early counts as failure. These are repeated scenarios on a fixed inventory.

## All

| Interface | 1 | 2 | 3 | 4 | 5 | Mean submissions at 5 | Mean characters at 5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| menu | 0/48 | 32/48 | 40/48 | 48/48 | 48/48 | 2.50 | 13.33 |
| form | 0/48 | 48/48 | 48/48 | 48/48 | 48/48 | 2.00 | 13.33 |
| local | 23/48 | 23/48 | 40/48 | 44/48 | 48/48 | 2.29 | 50.79 |
| local-form | 23/48 | 23/48 | 48/48 | 48/48 | 48/48 | 2.04 | 50.79 |

## One field

| Interface | 1 | 2 | 3 | 4 | 5 | Mean submissions at 5 | Mean characters at 5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| menu | 0/32 | 32/32 | 32/32 | 32/32 | 32/32 | 2.00 | 10.12 |
| form | 0/32 | 32/32 | 32/32 | 32/32 | 32/32 | 2.00 | 10.12 |
| local | 15/32 | 15/32 | 32/32 | 32/32 | 32/32 | 2.06 | 43.16 |
| local-form | 15/32 | 15/32 | 32/32 | 32/32 | 32/32 | 2.06 | 43.16 |

## Two or three fields

| Interface | 1 | 2 | 3 | 4 | 5 | Mean submissions at 5 | Mean characters at 5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| menu | 0/16 | 0/16 | 8/16 | 16/16 | 16/16 | 3.50 | 19.75 |
| form | 0/16 | 16/16 | 16/16 | 16/16 | 16/16 | 2.00 | 19.75 |
| local | 8/16 | 8/16 | 8/16 | 12/16 | 16/16 | 2.75 | 66.06 |
| local-form | 8/16 | 8/16 | 16/16 | 16/16 | 16/16 | 2.00 | 66.06 |

## Natural language only

| Interface | 1 | 2 | 3 | 4 | 5 | Mean submissions at 5 | Mean characters at 5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| menu | 0/36 | 24/36 | 30/36 | 36/36 | 36/36 | 2.50 | 13.33 |
| form | 0/36 | 36/36 | 36/36 | 36/36 | 36/36 | 2.00 | 13.33 |
| local | 11/36 | 11/36 | 28/36 | 32/36 | 36/36 | 2.72 | 52.08 |
| local-form | 11/36 | 11/36 | 36/36 | 36/36 | 36/36 | 2.39 | 52.08 |

## Audit

960 assigned sessions, 0 wrong attempts, 232 simulated abandonments, 0 other failures.

Each task appears at five limits in four interfaces. These deterministic scenarios cannot estimate human abandonment or safety.

## Identifier errors on the 12 named requests

Six submissions allowed. Each cell shows correct calls / wrong calls. Invalid entries use !. A valid typo changes the last character. In the last column the user approves the typo even when shown a review.

| Interface | Review | Clean | Invalid | Valid typo | Missed at review |
|---|---|---:|---:|---:|---:|
| menu | no | 12 / 0 | 12 / 0 | 0 / 12 | 0 / 12 |
| menu | yes | 12 / 0 | 12 / 0 | 12 / 0 | 0 / 12 |
| form | no | 12 / 0 | 12 / 0 | 0 / 12 | 0 / 12 |
| form | yes | 12 / 0 | 12 / 0 | 12 / 0 | 0 / 12 |
| local | no | 12 / 0 | 12 / 0 | 1 / 11 | 1 / 11 |
| local | yes | 12 / 0 | 12 / 0 | 12 / 0 | 1 / 11 |
| local-form | no | 12 / 0 | 12 / 0 | 1 / 11 | 1 / 11 |
| local-form | yes | 12 / 0 | 12 / 0 | 12 / 0 | 1 / 11 |

Across 384 deliberately stressed sessions including clean controls, 138 passed the tool-name and result checks but had incorrect arguments. Each valid typo changes only the first identifier. The simulator retypes the intended value if asked again. A review helps only when the user notices the mismatch.

All calls use mock receipts. The stress mix is artificial and provides no estimate of the frequency of typos in real traffic.
