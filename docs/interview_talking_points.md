# Interview Talking Points

## 60-Second Pitch

I built a claims denials and revenue cycle intelligence platform using CMS public benchmark concepts, synthetic claim records, provider references, and focused hospital price transparency-style rates. Because public denial data is aggregate, I created a transparent simulated claim-level denial workflow calibrated to public benchmark patterns. The platform tracks denial rates, appeal outcomes, recovery opportunity, payer friction, service-line denial patterns, underpayment variance, and operational work queues.

## SQL

- Built bronze, silver, gold, mart, ML, and data quality schemas in DuckDB.
- Modeled issuer, plan, member, provider, service, denial reason, claim, denial, appeal, contract rate, and revenue leakage tables.
- Created denial rate, appeal performance, payer scorecard, service-line denial, underpayment, and work queue marts.
- Used deterministic business rules before calibrated residual probabilities for denial simulation.

## Analytics And ML

- Built a claim denial risk model for pre-bill edits.
- Built an appeal success model for prioritizing recovery opportunities.
- Exported model metrics, scores, and feature importance.
- Evaluated models with ROC-AUC, PR-AUC, precision@K, and recall@K.

## Healthcare Operations

- Separated preventable and non-preventable denials.
- Used expected recovery value rather than denied amount alone for appeal prioritization.
- Included payer friction scoring to support managed care and contracting conversations.
- Kept price transparency matching conservative through confidence scoring.
