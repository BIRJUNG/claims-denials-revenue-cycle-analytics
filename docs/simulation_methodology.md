# Simulation Methodology

The MVP creates a transparent claim-level operations layer because public TC-PUF denial data is aggregate. The simulation is deterministic where business rules are clear, and probabilistic only after deterministic denial checks have been applied.

## Deterministic Denial Hierarchy

1. Inactive member coverage -> Eligibility or coverage terminated
2. Duplicate claim -> Duplicate claim
3. Timely filing failure -> Timely filing
4. Prior authorization required but missing -> Prior authorization missing
5. Documentation required but missing -> Missing documentation
6. Out-of-network service on a closed-network plan -> Out-of-network service
7. High medical necessity review service with mismatch flag -> Medical necessity
8. Remaining claims receive calibrated probabilistic denial assignment

## Calibration

The target denial rate is selected by fallback order:

1. Plan benchmark
2. Issuer benchmark
3. State benchmark
4. National benchmark

The MVP targets simulated denial rates within +/- 2 percentage points for sufficiently populated plan groups.

## Appeals

Appeal probability is higher for high-dollar, appealable, preventable, documentation, prior authorization, and medical necessity denials. Appeal success is lower for eligibility, non-covered benefit, and timely filing denials unless a simulated exception exists.

## Revenue Leakage

Expected recovery value is calculated as:

```text
denied_amount * expected_recovery_probability * expected_recovery_percentage
```

Priority scores combine expected recovery, recovery probability, appealability, preventability, and aging.
