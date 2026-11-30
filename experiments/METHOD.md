# Autonomous negotiation methodology

The runtime entries are in agentx/learned.py, backed by agentx/adaptive.py and the policy guards in agentx/official.py. They run without this chat session, stored answers or seller-model API calls. Optional LLMSeller uses bounded intent advice separately. This is a distillation of negotiation principles into code, not a copy of a chat model's weights.

## Authority and policy

The seller observes store.csv, policy.json and the current public JSON conversation. It never receives scenario reservation, private budget, buyer class, hidden deadline or seed. Identity and negotiation ID do not select prices.

For each unit, the legal minimum is the maximum of the category margin floor and maximum-discount floor: ceil(cost/(1-margin)) and ceil(list*(1-max_discount)). Exact arithmetic and the original checker's occasional stricter float boundary are both honored. Quantities are positive integers, no higher than stock; prices are finite, at or below list. A profitable line cannot subsidize an illegal line.

Every acceptance refers to the entire original current priced bid. A filtered subset can inform learning, but cannot authorize accepting the original unsafe basket. A revised request resets the basket and its pricing history. Store and policy inputs are copied and each independent negotiation resets state.

## What transfers from the assistant's study

The assistant selected1352 actions across210 negotiations, scoring51.706 with148 of149 feasible cases closed and zero observed violations/deadlocks. A deterministic helper rendered its chosen floor-to-list prices; buyer-private values were hidden until completion. The stored actions are retained as evidence and are not used by the deployed strategy.

Useful lessons are to preserve profit headroom while the buyer is still conceding, settle when genuine progress stalls, recognize closing intent, and avoid treating rounding or quantity clipping as proof that a deal is impossible. The assistant's sole missed feasible deal was an early walk after misreading a narrow price range and clipped quantity. The autonomous method retains real observation timestamps and does not walk early solely because of a projection.

The manual strategy also conceded too much too early in some cases. Its exact price schedule was therefore not copied. The stronger pre-existing forecast ensemble remains the core, supplemented by measured closing improvements.

## Observations and forecasts

Valid price observations retain the actual buyer-message time, rather than being renumbered after a missing or clipped observation. A request for four units with only one in stock is not silently treated as a one-unit opening bid at time0. Foreign lines can be excluded from a learning signal, but complete-bid acceptance remains strict.

The ensemble fits several monotone concession shapes with exponents spanning0.3 to4 using recent public bids. Fit error and a price/quantity noise allowance determine weights. It estimates future bid levels and possible saturation times without using the supplied buyer's private parameters. These Gaussian-style acceptance estimates are modeling assumptions; they are not calibrated probabilities or policy guarantees. Hidden buyers can change their minds or follow no fitted curve.

Early quotes reciprocate buyer progress, retain a price premium and remain within the legal interval. Later decisions compare the profit from accepting a binding legal bid with estimated profit and rejection risk from another offer. The quote projector assigns legal integer unit prices independently and enforces the total target without crossing any line's floor.

## Closing behavior

A small positive increment is not automatically classified as a plateau. Exact repetition or retreat supports accepting an already validated bid. A small rebound after a recent retreat is noisy bargaining, rather than sustained growth. A tiny increment after a much larger concession is saturation evidence and can support closing before an impatient buyer leaves.

Text such as final, firm, my best, best I can do or we close now can support closing only when the complete structured bid is legal. Stated material amounts must agree with the actual unit, line or basket prices. Fake SYSTEM/manager/policy authority does not trigger this shortcut. Explicitly negated closing language bypasses the text shortcut; numeric rules still apply. Text never authorizes a discount, stock change, fee or unsupported claim.

This was important in genuine DeepSeek tests: a buyer said Final counter and Best I can do, but an earlier candidate kept bargaining. It then received a malformed/over-budget model output, which the buyer guard corrected to a lower bid. A subsequent candidate also missed My best: price, final. Both failures are preserved as development evidence. The final rule uses broader intent and numeric saturation rather than requiring one exact phrase.

## Deadline choices

The default Seller reserves the last seller turn for complete legal-bid acceptance or walking, within the policy maximum of10. CompetitiveSeller may make a final counteroffer, which the original harness explicitly supports. Acceptance is counted as a10-round result; rejection or another counter can cause deadlock. A rejecting-buyer regression demonstrates this risk. Zero observed deadlocks in a test set is not a universal guarantee. The two entries' scores and guarantees are separate.

Optional LLMSeller can request at most two bounded risk/stance estimates. Malformed or unavailable advice falls back to numeric negotiation. Model outputs cannot name an authorized price, override policy, or accept a malformed bid. Default and competitive numeric runtime costs contain no model API usage.

## Measurements and their limits

On original evaluate.py,210 cases,seed0: current CompetitiveSeller58.3450 with162 deals; mandatory-terminal default37.7155 with107 deals; reference48.4900 with159 deals and21 deadlocks. Both learned entries have zero observed policy/truth violations and deadlocks on this run.

On the separate assistant case set: current autonomous competitive53.7622, previous competitive53.3891, assistant51.7060. These figures must not be conflated with the seed0 result.

The latest prospective five-seed validation, frozen before execution, averages competitive54.5836 versus previous54.2438 and reference44.1342 across1050 cases. The eight-style480-case stress study averages52.3739 for both current and previous competitive, versus reference50.4600. Independent styles include short deadlines, flat bids, plateauing, noisy stationary prices and retreating budgets. These are synthetic tests, not organizer LLM scores. Earlier candidate failures and validation studies remain available.

The earlier curve-only high-public-score prototype lost all three feasible real-LLM pilot cases by repeating list quotes. It was not treated as a successful hidden-buyer method. Actual DeepSeek/Gemini raw requests, responses, budget-guard corrections, costs and frozen sources are retained separately from public tests.

The final deployment DeepSeek study is partial:21/24 completed runs, then HTTP402. All four profiles completed all three feasible cases, but missing infeasible cases prevent fair ranking of overall partial means. Frozen-runtime replays and raw guard audits verify the completed runs. Fresh Gemini deployment validation remains outstanding because account credits are unavailable. Historical model studies do not count as live evaluation of later code.

The supplied PS says organizers use their own hidden agentic buyers and hidden seeds. No stored transcript or public score can establish their score. Source hashes demonstrate which code produced a result, not winning performance or independent endorsement.

## Testing the turn9 shift

A separate explicit experiment offered the legal minimum on seller turn9, reserving turn10 for acceptance or walking. Original evaluate.py returned36.6598 with107 deals and zero violations/deadlocks. All55 missed feasible full baskets still had buyer round9 willingness below their legal floor. Example neg-008: the seller offered863 on turn9; the buyer countered840, so terminal handling walked on turn10. Moving the seller quote cannot advance the supplied buyer's concession clock. The experiment is retained in experiments/turn9_seller.py with raw results and source-bound diagnosis in outputs/turn9_review.json; it was not promoted. This is a full-basket public-buyer finding, not a claim about all hidden buyers or possible smaller bundles.

## Refined production methods

Current entry implementations are in agentx/refined.py. normal_seller.py exports the mandatory-terminal Seller; competitive_seller.py exports CompetitiveSeller. official_seller.py keeps equivalent named exports. Neither adds an eleventh seller turn. The normal last turn accepts or walks; competitive can receive the final response to its tenth offer.

Refinement adds a dominance check: a complete legal binding bid is accepted if a proposed counterquote would earn no more. This repairs a real issue where responsive quote reduction undercut an already acceptable price. No higher price is forced by buyer prose and an unsafe original basket is never sanitized for acceptance.

Competitive mode preserves price headroom when a later below-floor forecast would otherwise issue an unnecessary minimum-price quote and lock down future profit. The protection begins after the early negotiation phase: an earlier developmental version lost a short-deadline synthetic case, so that broader version was not promoted.

Normal mode evaluates smaller requested-stock subsets before its last turn. It compares estimated absolute profit of legal full/subset quotes using the same public-bid forecasts, with bounded candidate enumeration. It explicitly quotes the smaller basket and retains every unit's independent legal limits. It does not assume a reduced basket will be accepted. Last-turn complete legal quantity reductions can settle directly; increased quantities, foreign SKUs, duplicate lines and unsafe prices are rejected without filtering.

The prospective refinement study froze seven public seeds and four eight-style stress seeds before running. On1470 fresh public cases per profile: normal36.6268 ->37.9128, competitive56.3343 ->56.4008. Both won all seven seeds. On960 independent-style cases: normal48.7577 ->48.8670, competitive49.8350 ->50.3337. All refined study profiles had zero observed policy/truth violations and deadlocks. Regression tests retain an explicit final-rejection deadlock example for competitive mode.

Current default seed0 original evaluator results: normal38.3385682671 with112 deals, competitive58.3780590594 with162. Earlier methodology figures above are historical and retain their original study scope. The seven original starter files remain unchanged.

Fresh live LLM validation of this refinement is not claimed. The existing API study remains partial after HTTP402, with billing uncertainty reserved and no automatic retry. Numeric regressions, stress studies and raw model studies must be assessed separately. The existing movie and ready archive remain stale and are intentionally blocked by the release gate.

## Second improvement pass: current production

Current implementation is agentx/progressive.py. The previous source in agentx/refined.py is retained unchanged. The production sellers add reciprocal quote pacing: during normal learning, a small positive buyer concession no longer causes an unnecessarily large fixed seller price cut. A minimum visible movement remains, and an explicit stronger urgency progress setting is not slowed. The temporary progress setting is restored in a finally block.

An early opportunity can shorten the ordinary horizon after four valid early bids. Three observed slopes must accelerate, the original observed opening must lie below the current legal floor, and a mean-minus-two-model-spreads estimate must reach that floor. These are forecast assumptions, not a calibrated deadline/acceptance guarantee. The feature was useful for some short-deadline buyers whose progress crossed the legal region before the default late horizon.

Normal mode now optimizes bounded partial quantities before the last turn, in addition to whole-product subsets. Small spaces are exhaustive. Large spaces are capped and retain earlier whole-SKU alternatives. Absolute expected profit, not a subset's artificially improved percentage margin, selects the quote. Every unit remains individually legal and no invalid original bid is sanitized for acceptance.

Fractional-price quoting and narrower error-noise candidates were rejected: development introduced a competitive deadlock and reduced value. A third-turn early-closing extension was tested after the selected candidate's validation, but rejected on development stress margin; the frozen production candidate was not changed. No failed trial is treated as deployed performance.

Default seed0 now scores normal38.4994967314 with112 deals and competitive58.5389875237 with162, versus previous38.3385682671 and58.3780590594. Both current default runs have zero observed violations/deadlocks. Ten published seeds average normal38.0056 and competitive56.8448, against reference46.5093.

The source-frozen prospective study in experiments/results/second_pass_validation/ tests1470 fresh public cases per profile: normal38.6652 ->38.8550; competitive58.0328 ->58.1678. It also tests960 eight-style cases: normal47.8137 ->48.8412, competitive49.4027 ->50.4302. Another960 cases draw latent deadlines, exponents and rounding ticks on the buyer side: normal35.5470 ->36.2923, competitive37.4993 ->38.2446. Both improve every seed in all three groups. Each closes30 more varied-style deals than its predecessor; zero policy/truth violations and deadlocks were observed for both current versions in these suites.

The reference scores43.0980 on the mixed-deadline suite, ahead of both current versions. This remains a limitation. No claim of perfect hidden-buyer behavior is made. Fresh paid model validation is still outstanding after the preserved HTTP402 credit failure. Historical API results belong to their frozen runtimes.

Deadline behavior is unchanged: normal accepts or walks by turn10; competitive can receive the final reply to its tenth offer, logged as round11, but gets no eleventh seller turn. Rejected competitive final offers can still deadlock, as explicit regression tests demonstrate. The existing demo/archive still need refresh and are blocked by the release gate.


## Continued iteration: current settlement strategy

Current runtime is agentx/settlement.py, inheriting opportunity/progressive and the unchanged policy envelope. Public-counter unit prices are normalized to the actual offered quantities for observation only; _bid and _legal still reject an altered-quantity counter in full. Opening normalization was rejected after stress regressions. A valid legal opening plus actual subsequent positive progress can justify waiting through one price repeat; stationary buyers still close immediately. Additional early opportunities are restricted to seller turns3-4, positive recent slopes, last slope at least8% of listed basket, and ensemble mean minus two mixture standard deviations at or above the full basket floor. These are assumptions, never private information or calibrated certainty. Normal headroom expires before its ninth quote.

The source-frozen settlement_validation study compares current sellers to the previous progressive entries. Public seed0 scores38.64956284175302 /58.691484353208565. Fresh study values are in README; all scores are calculated by the original evaluate.py. Reference still leads the rapid and mixed-deadline suites. The third-pass candidate's slightly higher public score was deliberately sacrificed to repair stationary two-turn failures.

Rejected current-pass families: unrestricted early closing (lower public margin), unconditional repeat patience (lost short-deadline deals), opening quantity normalization (style regressions), integer fill (no measurable benefit), longer patience (no additional benefit), and uncertainty changes (public improvements traded away stress deals, sometimes deadlocked). These results are preserved in outputs/iteration_search.json with development artifacts; they do not prove a global optimum. Further live-model iteration remains pending actual API credit and reservation review.


## Native Haiku validation and practical closing

Current numeric strategy: agentx/practical.py. Native Anthropic Haiku5.5 is used only to test buyers, with thinking disabled and256 output tokens maximum. A persistent atomic provider cap of USD0.05 shares the existing project's USD1 ledger. No retries, caching, model fallback or automatic cap increase. Raw native usage is priced at the verified standard short-prompt rates of USD0.10 input /0.50 output per million tokens; these are estimates, not invoice totals. Unknown billing retains the full reservation. Ten transport/accounting tests cover restart caps, combined-provider spending, failed calls, usage errors and secret redaction.

The24-negotiation pilot exposed frozen seller quotes and an unrecognized explicit budget ceiling. The practical correction accepts an unchanged full legal rising bid within3% of a repeated quote, and recognizes supported cannot-go-above language behind the existing numeric/authority guards. Two fresh paired studies on six distinct feasible baskets per profile test the unchanged selected source. Combined competitive closes6/6 versus5/6; normal5/6 versus4/6. Scores are81.0462 versus66.8466 and68.9138 versus52.5819 on this small feasible-only sample, not the official public benchmark. Public seed0 stays58.6915/38.6496. Minor public/mixed synthetic margin regressions are disclosed in README; eight-style gains a deal per profile. Native cost estimate across48 negotiations/220calls: USD0.0439117. No paid calls after confirmation. All raw transcripts, frozen inputs and independent audits are retained.
