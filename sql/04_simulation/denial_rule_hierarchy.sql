-- Business hierarchy used by claims_denials_rcm.simulate_denials.
CASE
  WHEN coverage_status = 'Inactive' THEN 'ELIG'
  WHEN duplicate_claim_flag THEN 'DUP'
  WHEN NOT timely_filing_flag THEN 'TIMELY'
  WHEN prior_auth_required_flag AND NOT prior_auth_present_flag THEN 'AUTH'
  WHEN documentation_required_flag AND NOT documentation_present_flag THEN 'DOC'
  WHEN network_status = 'Out-of-network' AND closed_network_flag THEN 'OON'
  WHEN medical_necessity_review_flag AND diagnosis_procedure_mismatch_flag THEN 'MEDNEC'
  ELSE NULL
END
