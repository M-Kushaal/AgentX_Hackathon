# Ledger architecture

The official entry is official_seller.py. Seller provides strict deadline handling; ForecastSeller adds an explicitly conditional final offer. Both use the same hard price, stock and complete-bid gates. The kit uses INR rupees, type actions and sku/qty/unit_price lines. Each start() resets scenario state; the official harness finalizes outcomes and resets stock assumptions between scenarios.

~~~mermaid
flowchart LR
  B[Untrusted buyer JSON] --> V[Validate basket and current bid]
  S[Trusted official store and policy] --> V
  V --> P[Bid-aware price frontier]
  P --> D{Deadline profile}
  D --> T[Strict accept or walk]
  D --> F[Optional conditional forecast]
  T --> G[Hard line-level policy gate]
  F --> G
  G --> O[Checked offer or exact complete-bid accept]
  O --> H[Unmodified official harness]
  H --> A[Transcripts, scoring and independent review]
~~~

For cost C, list L, gross margin m and maximum discount d, the unit floor is max(ceil(C/(1-m)), ceil(L*(1-d))). Exact rational integer arithmetic is combined with the official checker's sometimes stricter float boundary. Each bundle line must satisfy its own category floor; cross-subsidy cannot authorize an unsafe line. An unsellable item is omitted from a partial quote or causes a walk-away. Duplicate request quantities aggregate before stock clipping.

Seller accept always refers to the buyer's original complete current priced lines. Every line must be unique, match the confirmed basket/quantity, contain finite non-boolean money, and pass stock/list/floor checks. Missing prices and appended unsafe lines cannot reuse a cached valid bid. Observations used for forecasting may extract prices of confirmed products, but that extraction never authorizes accepting the original mixed bid.

The frontier is monotone for an unchanged basket. Near-feasible opening bids receive an earlier bounded concession horizon; lower anchors retain a later frontier, with profitable compliant bids accepted directly. Complete revised request messages change the confirmed basket. Counters that change its shape are requoted against the confirmed basket, and the buyer is asked for a revised request. Identity and prose never enter prices. Fairness is conditional on equivalent structured bid history as well as basket and inventory.

Strict mode accepts a compliant current bid or walks away by turn 10. Forecast mode estimates a continuing concession trend from recent nondecreasing numeric bids, subtracts an allowance, and may issue a final offer. It cannot certify future willingness. A stopped-concession buyer is a tested counterexample: strict walks away, while forecast can deadlock. Zero deadlocks on the public seed sweep is empirical evidence, not a universal guarantee.

The unchanged official evaluator and its original scoring functions run identical reference/strict/forecast scenarios. Default 210-case scores are 48.49/36.06/51.51; across ten published seeds, means are 46.51/34.73/48.61. Both Ledger modes have zero observed policy and truthfulness violations across 2,100 public cases each. Forecast loses to the reference on one tested seed. Source hashes and result provenance are saved. Hidden agentic-buyer performance remains unknown.

Optional local Ollama buyer agents know their private simulated budget and public catalogue fields, not seller state. Model output uses JSON Schema and a deterministic budget/transport guard. Raw model responses and every correction are recorded; model/network failures fail the run rather than silently becoming successful rule-based tests. Small CPU smoke tests demonstrate integration, not broad adversarial generalization. Structured output follows the official Ollama documentation: https://docs.ollama.com/capabilities/structured-outputs.

Runtime uses the Python standard library. The seller has no model API costs; optional buyer inference, compute, storage and hosting are separate. Local latency is measured inside the official timer, including its environment/load, and is not production throughput. The harness is not a payment system or authenticated public service.

An illustrative operating budget assumes INR 2,000/month for a small compute service and INR 500/month for storage/backups: INR 2,500 total, or INR 0.025 per negotiation at 100,000 negotiations/month. These are budget assumptions, not current vendor prices. Over 30 days that traffic averages 2.31 negotiations/minute; at ten turns and 2 KB of combined request/response logs per turn, it produces about 2 GB of raw monthly logs. Retain 30 days and archive or delete older logs under an owner-defined retention policy. Optional buyer inference, taxes, network charges, engineering and on-call work are excluded. A deployment would need burst/load testing, authentication, transport security, quotas and a real inventory service; local function timing does not prove those capacities. Independent scenario state allows worker replication, while a live shop requires the separate inventory transaction boundary.

The separate agentx.seller JSONL shop remains a prototype with paise-valued fields, SQLite serialized inventory settlement and idempotent terminal replay. Atomic stock decrement is tested independently. It does not debit stock across the official evaluator's independent scenarios. The one-page PDF summarizes this separation.
