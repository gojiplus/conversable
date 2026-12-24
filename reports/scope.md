# Which client operations are represented?

The [inventory](clients.md) links the 36 selected operations to client sources. Discovery included local Python and R functions, provider registries, package descriptions, endpoint references, and GitHub repository listings. The search covered gojiplus and neighboring projects including recite, geosensing, themains, notnews, outside-edge, soodoku, appeler, in-rolls and finite-sample. A repository can contain many services. A service can appear in multiple repositories.

The benchmark asks whether a conversation produced the right **typed request**. A service label groups related client operations. For example, the title lookup calls Crossref and can fall back to DataCite. That counts once. A working historical client signature does not establish current access or service availability.

All 36 projections compiled for mock use. This denominator includes only the selected projections. There is no estimate of the fraction of all operations in the original repositories that can be compiled automatically. Each projection uses a synthetic query binding. Its field names and types describe the user-facing subset, not the upstream HTTP method, path or authentication.

## Evidence levels

- The five original offline integration checks run the collection and parsing code in data-tally and package-tally with fixture responses.
- The additional Python checks use wikifuse for two Wikipedia requests and one Wikidata request, archive_news_cc for a TV query including date order, and softverse for the Crossref to DataCite fallback. These are separate checks of client behavior. The TV client expects Python date objects, so the test converts ISO text before calling it.
- R checks exercise the tubern group query, date validator and virustotal analysis path. The group query passes a named character vector to the transport. Its response is a list. The analysis client rejects numeric IDs.
- Other operations reflect source inspection and fixture-level checks. ABBYY, Captricity and Clarifai come from historical GitHub snapshots. Their services were never contacted.

## Other client families found

| Source | Additional interfaces or data | Why these remain outside the scored lookups |
|---|---|---|
| batchlane, museclient, rdomains | OpenAI, Anthropic, Gemini, Mistral, Fireworks, Groq, Together, DeepInfra, Meta Muse and model-backed classification | Nested messages, batch state, metering and provider-specific output require a separate simulator. |
| know-your-ip, virustotal | RDAP, MaxMind, AbuseIPDB, Shodan, Censys, APIVoid, reputation reports and scanning | Provider-specific responses and permissions. Only the coordinate timezone and synthetic analysis status tasks are included. |
| tuber, tubern | Video and playlist changes, uploads, multi-metric reports, paging, group edits | Writes, media, vectors, and report compatibility rules require distinct goals and backend fixtures. |
| diversion, streetsight, geo-sampling, venue-sampling | Multi-stop routes, panoramas, OpenStreetMap and Overpass geometry, venue records | Ordered lists, spatial objects, binary output or multi-step search. |
| advertiser, ghostsky, bskycleanup, datasky, dv | Bluesky and Dataverse posting, removal and uploads | Authorization and mutation semantics. Only a read of repository mentions and selected dataset reads are modeled. |
| pip-fund, softverse, anekanta, wikifuse | Paginated archives, file trees, citation collection, article merging | The suite checks the proposed lookup. It does not download, persist, merge or score returned content. |
| abbyyR, captr, clarifai | Document submission, OCR processing, image and video vectors | Historical contracts. The selected lookups and singleton URL are fixtures only. |
| gringotts, foliolab, ybar | Payment, project deployment and fieldwork application integrations | Host identities, account state, uploads and writes need dedicated fixtures. |

The table records exclusions encountered during discovery. It is not a census of every network call in private repos, forks, research scripts or vendor SDKs.
