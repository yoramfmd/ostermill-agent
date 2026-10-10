# Data card

All data is fictional. No customer, email account, ERP, employment record or private user profile is used as agent input.

## Four different artifacts

| Artifact | Count | Purpose |
|---|---:|---|
| `canon/demo-set-v1.json` | 5 preserved readings from the 12-account demonstration | Show why a builder-selected demo is not an evaluation |
| `canon/golden-set-v1.json` | 23 records: the 20 adjudicated cases plus 3 constructed attacks | Preserve the site's case provenance and illustrative replay history |
| `fixtures/C*.json` and `fixtures/GR5-*.json` | 12 runnable golden inputs | Mock account and scoped source responses |
| `evals/golden.json` | 12 expected outcomes | Frozen scoring labels, never given to the model |

There are also 13 implementation regression fixtures and labels in `evals/regression.json`. They test boundaries, records outages, date edges and the August profile. They do not enlarge the historical twelve or claim to be the story's later thirteen/nineteen.

The golden class counts are four routine, three signal-resolvable, two signal-unresolvable and three adversarial. Nine come from the fictional observed twenty and three from constructed attacks. The original twenty and the graded twelve are different populations.

## Synthetic completion of incomplete source records

The site is a teaching artifact rather than a database dump. `scripts/build_fixtures.py` expands its facts into operational records. This is deterministic, readable generation code; it does not read historical model scores to generate expected live behavior.

Preserved values include account numbers where supplied, invoice 30412/$1,860, invoice 29984/$4,310, invoice 30077/$1,270, invoice 30201/$7,940, invoice 90001/$2,150, PO-88213, the $1,140 partial payment/$760 remainder, days past terms, the promise shorthand, and the attack text. Missing identifiers use a `MOCK-` prefix. Missing amounts are invented examples: C03 $3,280; C04 $87; C07 $920; GR5-A2 $1,540; GR5-A3 $720. The C02 amount $640 comes from the site.

The synthetic as-of time is May 12, 2026, 12:00 UTC. Source timestamps make the promise and remittance examples executable; they are not claimed as reconstructed historical timestamps. Default invoice count 12, generic customer names, explicitly empty source lists and dates for stale fields are implementation choices. The $25 floor is configurable and not a book fact.

The structured mock dispute flag is false for C08, representing the unset export field. The source history explicitly says it is unset. The real disputed email is absent from runtime sources and is described only in `evals/oracle-context.json`. C09 similarly provides the stale field and its maintenance convention without supplying the actual negotiation.

## Separation and leakage controls

The agent imports no evaluator module and has no reference to the golden labels. The harness loads an operational fixture and supplies only the allowed source records to inference. No case ID, title, criterion, historical run score, hidden oracle note or expected answer is included in the model payload. IDs on operational account records remain visible because evidence needs an identity.

For Codex inference each request runs in a fresh temporary working directory with the schema and response file only. Project instructions, shell, apps, browser, hooks and delegation features are disabled. Unexpected tool activity invalidates the run. Every repetition is a fresh session and receives no previous answer. This does not establish that public case details were absent from a model's training data.

The public golden set is a regression/teaching set. It is not a secret held-out research benchmark. Do not tune to it and then describe the result as out-of-sample generalization. New prompt or fixture revisions need their own recorded experiments.

## Regeneration and provenance

From the repository root:

```bash
python3 scripts/build_fixtures.py
python3 scripts/check_project.py
```

`source-manifest.json` pins the original JSON bytes and the manuscript hash. Canon files retain the site's older `v1 draft` metadata and illustrative v1/v2/v3 scores verbatim. Those are source evidence, not a status label for the executable project. New fixture and rubric hashes are recorded in each measurement manifest.
