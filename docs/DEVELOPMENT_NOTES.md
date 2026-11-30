# Ledger - AgentX Challenge2

Team **Rick_Roll** ? ID **TM-549D198773A**  
Members: **Kushaal Matam** and **Viswa Teja**

Ledger negotiates prices and available bundles through the original Selling to Machines JSON interface. All seven supplied starter files remain unchanged. Current strategy: `agentx/practical.py`, backed by the preserved refined/learned/forecast/policy modules.

## Choose the entry

| Entry | Original evaluate.py seed0 score | Deals /210 | Last-turn behavior |
| --- | ---: | ---: | --- |
| `normal_seller.py` |38.6496|112|Accepts a complete legal bid or walks on seller turn10|
| `competitive_seller.py` |58.6915|162|May make a tenth offer and receive the final buyer reply|
| Official reference |48.4900|159|21 public-run deadlocks|

Both current entries had zero observed policy/truth violations and deadlocks in the default public run. Competitive mode can still deadlock if the buyer counters after its tenth offer. The original harness explicitly allows a final buyer response logged as round11; there is no eleventh seller turn. Normal mode guarantees terminal handling on its last seller turn.

`official_seller.py:Seller` / `:NormalSeller` select normal mode; `:CompetitiveSeller` selects competitive. Optional `LLMSeller` uses bounded intent advice behind current normal-mode gates. Numeric entries are autonomous standard-library Python and require neither a model API nor this chat session. Legacy methods remain available for reproducibility.

## Current iteration evidence

The current seller adds two closing rules learned from actual Haiku-buyer failures. A supported explicit ?cannot go above? statement may close a complete legal bid. If the seller would repeat the same quote while a legal bid rises to within3% of it, the seller accepts the binding bid rather than risk buyer departure. Authority and amount-consistency checks remain active; unsafe quantities are never sanitized into an acceptance.

Public seed0 scores remain normal38.6496 / competitive58.6915, with112/162 deals and zero observed policy/truth violations or deadlocks. Runtime remains autonomous standard-library Python, with no paid model dependency.

Fresh native Anthropic testing used Haiku5.5: a24-negotiation development pilot, followed by two prospective12-negotiation studies on different freshly drawn feasible baskets. All48 negotiations and220 model calls are retained with raw native responses, guard corrections and frozen source. Total native-usage cost estimate is USD0.0439117 (about4.4cents), below the persistent USD0.05 Anthropic cap and shared USD1 project cap. This is a token-rate estimate, not an invoice. Thinking was disabled; outputs capped256tokens; retries and model fallback disabled. Paid calls have stopped.

Across the two fresh comparisons (six feasible cases per profile), previous competitive closes5/6 at66.8466 and current6/6 at81.0462. Previous normal closes4/6 at52.5819 and current5/6 at68.9138. These small stochastic studies are not organizer evaluation or proof of statistical superiority. Study paths: `experiments/results/current_settlement_haiku`, `practical_haiku_validation`, `practical_haiku_confirmation`; each has an independent offline replay audit. The initial pilot's failures remain preserved and are not relabeled as current-method scores.

A separate source-frozen synthetic study is in `experiments/results/practical_validation_final/`:1470 fresh public cases and960 each for eight-style, mixed-deadline and rapid-deadline buyers. Public mean changes from56.3083 to56.2933 competitive and37.1220 to37.1205 normal. Eight-style improves51.0821 to51.1872 /50.3005 to50.4063, with one extra deal each. Mixed-deadline profit drops40.8052 to40.7157 /40.1949 to40.1282 at unchanged deal counts. Rapid results are unchanged. These small synthetic margin concessions are disclosed rather than treated as universal improvement. Reference still leads the mixed/rapid suites. Current study runs have zero observed policy/truth violations or deadlocks; competitive final rejection risk remains possible.

Historical methods and studies are preserved. Further automatic paid testing is disabled by the small persistent provider cap; there is no automatic cap increase or retry. Existing OpenRouter failed-call liabilities remain fully reserved. No secrets are included in snapshots.

## Reproduce

```powershell
python scripts/run_tests.py
python scripts/run_official_cli.py
python -m agentx.official_benchmark --seeds 0,1,2,3,4,5,6,7,8,9 --workers 8 --output outputs/official_fresh_seeds.json
python experiments/verify_practical.py
```

The Windows starter loader splits drive-letter paths at the colon. Our CLI wrapper uses relative paths and --no-baseline, evaluating the reference separately without modifying the supplied files. All seven originals are hashed in `vendor/official/PROVENANCE.json`.

## Submission status

Architecture PDF and method text reflect the current strategy. The latest narrated film with synchronized subtitles is `submission/Ledger_demo_final.mp4` (`submission/demo.mp4` is identical); its verification is `submission/video_plan/synced_subtitles/verification.json`. Older ready-named ZIPs and legacy release-video manifests must not be used as current submission evidence. No final submission readiness or external submission is claimed. Prior experiment snapshots and personal assistant-play evidence remain historical, not measurements of the current seller.
