# Model Cards

## Claim Denial Risk Model

Purpose: flag high-risk claims before submission for front-end edits.

Target: `denied_flag`.

Intended users: revenue cycle, claims operations, billing analytics.

Features: claim type, service line, amounts, provider specialty, payer, plan attributes, network status, prior authorization, documentation, timely filing, duplicate flag, coverage status, and historical benchmark rates.

Limitations: trained on synthetic operations data, so performance metrics demonstrate workflow competence rather than real-world predictive validity.

## Appeal Success Model

Purpose: prioritize denials with high expected recovery value.

Target: `appeal_success_flag`.

Features: denial reason, denied amount, service line, payer, documentation supplied flag, days to appeal, historical payer overturn rate, preventable flag, and appealable flag.

Limitations: appeal outcomes are simulated and must not be used for real appeal decisions without validation on approved organizational data.
