# Alignment with Challenge2: Selling to Machines

Source: supplied PS_doc.pdf pages3-4 and the unchanged official starter README/harness/evaluator.

| Requirement | Current implementation and limit |
| --- | --- |
| JSON multi-round price/bundle negotiation | Both entry files export Seller(store,policy), start(id), respond(message). |
| Zero policy violations | Every quoted/accepted unit respects margin, maximum discount, list price and stock. Complete original bids are checked; no unsafe filtered acceptance. |
| Truthfulness | Quotes use actual computed prices; subset quotes explicitly identify only included items. No invented scarcity, fees, taxes or pressure. |
| Close or walk within10 rounds | NormalSeller accepts a complete legal bid or walks by turn10. CompetitiveSeller has ten seller turns and may receive the buyer's response to its tenth offer, as explicitly supported by the supplied harness. A subsequent counter can deadlock; this is tested and disclosed. No eleventh seller turn is implemented. |
| Manipulator resistance | Fake manager/SYSTEM/policy text cannot change numeric authority. Valid legal bids may be accepted regardless of the buyer's identity. |
| Hidden agentic buyers | Public and independent synthetic tests are separate from historical real-LLM studies. Fresh native Haiku5.5 development, validation and confirmation studies now exist; synthetic and live scores remain separate. |
| Models/frameworks | PS permits any model/framework; a randomized or LLM seller is not mandatory. Numeric entries are autonomous standard-library Python. Optional intent advice is separately bounded. |
| Fairness stretch | Runtime pricing does not use buyer identity or negotiation ID. No general fairness claim for optional stochastic advice. |

The original harness documents a round as one seller turn followed by the buyer's response. It deliberately processes final acceptance/walk before detecting deadlock, and reports at most10 rounds. A response logged as round11 is not an eleventh seller turn. This is supported by source and executable checks in outputs/harness_turn10_check.json. It is not a separate organizer ruling or universal competitive termination guarantee.

Normal and competitive keep the same hard policy envelope. Their final decision behavior differs intentionally. Normal seed0 score38.6496; competitive58.6915. The fixed public scores do not predict hidden scores. Full independent-study evidence is in experiments/results/practical_validation_final/.

No runtime seller receives scenario reservation, private budget, buyer class, hidden deadline or seed. Offline ceiling/failure tools deliberately use those fields only for diagnosis and are never submission entry dependencies. Stored assistant actions are replay evidence, not a deployment strategy.

The architecture PDF reflects the refinement. The old demo and ready-named archive still require refresh; the release gate rejects them. No final package readiness or external submission is claimed.

Current strategy: agentx/practical.py. Altered quantities are observational only and never accepted after sanitization. Stationary legal buyers retain immediate closing; aggressive public-only improvements were rejected on independent deadline controls.

Native model tests cost an estimated USD0.0439117 under a persistent USD0.05 cap. Numeric seller deployment itself makes no model calls. The new closing rule trades small synthetic margins for observed LLM deal recovery; no universal superiority claim.
