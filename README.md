# TurnTrial

TurnTrial turns a small API into a guided conversation and tests it against other ways to ask for the same thing. This is an offline engineering prototype. The default gateway records requests in memory. It cannot contact a retailer or invoke a registered function.

Install from the checkout with `uv sync --frozen`. The repository, distribution and Python import now share the name `turntrial`. The prototype used the repository and import `converse` and the distribution `converse-bench`.

## Two requests across client APIs

[Client types and source links](reports/clients.md) · [Coverage and exclusions](reports/scope.md) · [Results](reports/dialogues.md)

The expanded benchmark covers 36 operations under 27 service labels from 20 repositories. Each of 18 conversations contains two independent requests in sequence. The second becomes visible only after the first receipt. We repeat each conversation with different wording, four interfaces and six submission limits. That gives 864 sessions on 18 goal pairs. This does not test simultaneous intent resolution or execution chains.

| Four submissions available | Familiar wording, both goals | Rephrased, both goals |
|---|---:|---:|
| Menu | 7/18 | 7/18 |
| Form | 18/18 | 18/18 |
| Local rules with menu fallback | 16/18 | 0/18 |
| Local rules with grouped fallback | 16/18 | 0/18 |

The four-submission limit makes the menu look worse than it is. Each pair needs two operation choices plus one answer per field. Only seven pairs have just two fields between them. With eight submissions the menu completes 18/18 in both conditions. The simulator always chooses correctly.

The local parser recognized none of the 36 rephrased openings. For example, it expects “Street View at 0, -78.45” and misses “Is there street imagery at latitude zero, longitude -78.45?” That is a gap in this particular grammar. After two misses, a pair costs two extra messages on top of the menu. All 18 pairs finish within ten submissions, or six with grouped fallback. The form finishes in four submissions by design because the simulator knows which operation to select and all its inputs. No human ease or naturalness score follows from these numbers.

For example, the user asks for a walk from Union Station to Millennium Park. The local rule extracts both place names and asks about alternatives. The expected boolean is false. Another request asks for the status of OCR task 000421. Its ID must stay a string. Tests reject invalid date ranges, out-of-range coordinates, non-scalar fields and invalid choices. The [catalog](examples/catalog.yaml) is separate from the [goal scripts](examples/requests.json) and [alternative wording](examples/rephrasings.json).

Run `make dialogues` for the integration tests and simulation. It uses the same isolated Understudy setup as `make patience`. Results go to runs/dialogues. The rows include per-reply local processing times in milliseconds. They omit user wait, network latency and actual service processing. Costs and naturalness remain unknown. Run `make check-sources` in the sibling workspace with R and checkmate installed for the additional client checks. The included fixtures require no live credentials.

## How much patience does each interface require?

[Understudy results](reports/patience.md) cover 12 lookup goals across nine services. Each goal has four phrasings. The simulator selects the intended operation when shown a menu, knows the required values and stops after a specified number of submissions. A form collects the fields together. A menu asks for them one at a time. Both begin with an operation choice.

| Interface | Completed within two submissions | Within three | Mean characters at five |
|---|---:|---:|---:|
| Menu | 32/48 | 40/48 | 13.33 |
| Form | 48/48 | 48/48 | 13.33 |
| Message, then menu on failure | 23/48 | 40/48 | 50.79 |
| Message, then menu and form on failure | 23/48 | 48/48 | 50.79 |

**Offer the form up front for these lookups.** For someone who already sent a message, grouping the remaining questions into a form rescued eight tasks at the three-submission limit. The simulated user can always find the correct menu item. This assumption favors the structured interfaces. There was no browser or human participant.

For message entry followed by a form, a hit takes one submission and a miss takes three. If the hit rate is p, mean submissions are 3 − 2p. Beating a two-submission form requires more than 50% hits. Removing explicit commands leaves 11/36 hits (31%). A future interpreter would need at least 19/36 on the same mix to beat the form by this measure, assuming every accepted call is correct. This calculation ignores time spent reading, typing and searching the menu.

### What a tool check misses

In a separate test the simulated user changes one character in an identifier. For example, Zenodo record 1234567 becomes 1234560. A call to the correct operation with the wrong identifier can get a successful mock receipt. The evaluator checks the exact typed arguments, attempt count and receipt in addition to Understudy's required tool and terminal state. Across 384 stress sessions including controls, 138 passed those two Understudy checks with incorrect arguments. The script forces errors to test detection. Their prevalence in real traffic is unknown.

[The new fixtures](examples/multi.json) adapt get-weather-data at c4b22be (daily, daily range and hourly range) and python-espncricinfo at e77ca5b (a match within a series). The wrappers require the end date and series ID for these specific tasks even where the underlying client permits omission. The tests use mock lookups. The 960 submission-limit sessions reuse 48 phrasings across four interfaces and five limits. The 384 stress sessions reuse the 12 named requests across interfaces, review settings and error scripts. Neither count represents independent users.

Run `make patience` with uv for the Python 3.12 simulation and integration tests. It uses the sibling Understudy checkout when available and otherwise installs the published release in an isolated environment. Set `UNDERSTUDY=understudy==0.5.0` to force the published version. The [adapter](examples/patience.py) uses a deterministic simulator backend. No provider credentials are needed. The run writes manifest.json, trials.jsonl and report.md in runs/patience. Each row includes the action sequence, stopping reason, submission count and exact-call checks. The integration tests disable sockets and regenerate the report from those rows.

## Original eight-client comparison

Start with the menu visible for a one-field lookup. On these fixtures it took two actions to choose the operation and give the identifier. Local extraction took one turn when it recognized the entire opening. Otherwise it took three, because the user had to start over with the menu.

| Interface | Correct mock calls | User turns | Choices | Typed characters |
|---|---:|---:|---:|---:|
| Message first, labeled fields | 32/32 | 80 | 24 | 1,453 |
| Message first, local rules | 32/32 | 66 | 17 | 1,381 |
| Menu first, same TurnTrial agent | 32/32 | 64 | 32 | 324 |
| Independent menu adapter | 32/32 | 64 | 32 | 324 |

The local rules resolved 15 openings. With this mix they need more than 16 of 32 to beat a two-turn menu. On the eight requests naming a service, they used ten turns versus sixteen for the visible menu. They missed all eight paraphrases and all eight corrections. The visible menu takes fewer typed characters but requires finding an option among eight. We did not measure search time, ease or abandonment.

Each of eight operations has **one** synthetic goal expressed four ways. Users always answer a recognized question. A turn is one user message or control submission. A choice is a menu selection or switch. Characters count opening text, typed field values and literal confirmations. The transcript track also has 24 no-action cases. Both parsers abstained on all 24 after development. Earlier, the local parser returned the second ID in seven of eight comparisons such as `Cricinfo player 35320 versus Cricinfo player 253802`. The regression now requires one complete clause. These examples are public development data.

The returns case tests a different problem. A customer changes a replacement to a refund and then changes the quantity. With the fixture grammar the customer took four turns and typed 92 characters. With the guided controls the customer took eight turns and typed 47 characters. Both recorded one mock refund for line B, quantity 2. A single scripted conversation cannot establish which interface people prefer.

## Reproduce

Use Python 3.11 or newer. Dependency installation may require network access.

```sh
uv sync --frozen
make ci
make demo
.venv/bin/python -c 'from turntrial.bench import Report; print(Report.load("runs/clients").markdown())'
```

Tests disable sockets. The demo needs no credentials. It writes manifest.json, coverage.json, trials.jsonl, events.jsonl and report.md beneath runs/clients, runs/transcript and runs/returns. Reuse of those paths replaces the previous demo. Timings vary. In the transcript experiment, exact means the ordered operations, qualified values, missing fields, unresolved mentions and dispositions matched. Interactive success requires exactly one correct attempt, the expected final mock balance, a matching receipt and fresh confirmation for a write. The simulator accepts only the current goal. A timeout after submission leaves an unknown outcome. Use agent.resume with its dispatch ID to consult the in-memory receipt.

## What came from the clients

[Fixture rows](examples/clients.json) record source revisions, exposed names, argument patterns, sample values and messages. [The builder](examples/run.py) creates eight scalar wrappers in one shared catalog. These are hand-selected subsets. An 8/8 compile result measures those wrappers only. Full client inventories and setup minutes remain unmeasured.

| Client | Operation modeled | Offline check |
|---|---|---|
| data-tally | Dataverse DOI, Zenodo concept record, Hugging Face dataset | Real collect, URL builder and response parser with fixture transport |
| package-tally | Pepy package badge, CRAN logs totals | Real collect and response parser with fixture transport |
| tuber | get_video_stats | One video ID from the vector argument |
| python-espncricinfo | Player | One string player ID |
| wayback | WaybackClient.search | URL only |

With data-tally and package-tally beside this checkout, run `.venv/bin/python examples/check_clients.py`. The expected count of 7 is synthetic. The five integration checks are separate from scoring. The other three APIs have no client execution check.

## Try a service

```python
import json
from pathlib import Path
from turntrial import Agent
from turntrial.extract import returns

case = json.loads(Path("examples/returns.json").read_text())
context = case["public"] | case["world"]
agent = Agent.from_openapi("examples/returns.yaml", "examples/overlay.yaml",
                           context=context, interpreter=returns)
print(agent.compile_report())
print(agent.parse([{"id": "u1", "role": "user",
                    "text": "Replace one chair from order 182371."}], context))
agent.run()
```

In the terminal choose refundItem, enter 182371, choose B and enter 1. At review enter body.quantity=2, then yes. With no overlay only getOrder is ready for the mock. Both POST operations need an explicit effect. The overlay enables three mock operations and zero live operations.

For typed functions use `Agent.from_functions({"lookup": lookup})`. Keyword arguments are qualified as query fields. Optional annotations permit null. A Python default permits omission. Only register trusted functions because Python resolves their annotations.

## Extend the comparison

A local interpreter takes text, the current draft and the public operation catalog. It returns None or an edit such as `{"kind":"select","operation":"player","values":{"query.player_id":"35320"}}`. See [the grammar](src/turntrial/extract.py). The runtime validates the edit. Only a user reply to the current confirmation token can approve a write. An application must authenticate its own turns. Resolver and validator functions live in the HOOKS registry in [runtime.py](src/turntrial/runtime.py). Only use pure snapshot lookups.

For a separate interactive system pass a factory taking a mock gateway to Benchmark.compare. The adapter implements reset(public) and step(turn). Return an action dictionary with kind and token. Menu responses include choices, field prompts include field, and confirmations include operation and arguments. Send calls to gateway.execute and return its receipt. See [the independent adapter](examples/direct.py). The optional start method displays a menu before user input. A transcript adapter implements parse(messages, public). Benchmark.load reads one case file or a directory of *.case.json and *.case.yaml files. Adapters run in process and must be trusted. Run untrusted systems separately.

The optional [LiteLLM adapter](src/turntrial/models.py) uses structured output for initial selection only. Install with `uv sync --frozen --extra models`. It requires an explicit provider/model, a positive per-turn dollar budget and a conservative per-token price. Budget screening is an estimate. The user message goes to the configured provider, so use approved synthetic inputs only. No paid inference was run. Local compute, integration cost and provider performance remain unknown.

## Limits

This build targets the regression examples. It handles local OpenAPI scalar requests, a subset of Python signatures and English controls. It does not implement the entire proposed v0.1 contract. Missing pieces include full dialect conformance, arbitrary response projections, explicit empty optional bodies, comprehensive evidence spans and replay, durable dispatch, production identity and permissions, hard provider and process isolation, general multi-intent resolution and launch decisions. Reports describe this fixed inventory. There is no held-out pilot, external benchmark score, RowVoi experiment, human trial or deployment evidence. A useful next test would sample real openings before choosing aliases and randomize whether the menu is visible.
