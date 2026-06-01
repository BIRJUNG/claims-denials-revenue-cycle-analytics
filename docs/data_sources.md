# Data Sources

This MVP is designed to run without PHI or private payer data. When public files are not present locally, the ingestion command creates deterministic synthetic/demo tables that preserve realistic grains, fields, and constraints.

| Source | URL | Refresh / Year | Grain | MVP Use | Limitation |
|---|---|---:|---|---|---|
| CMS Transparency in Coverage PUF PY2026 | https://catalog.data.gov/dataset/transparency-in-coverage-puf-py2026 | PY2026, reporting 2024 claims | Issuer / plan / state / network | Public denial, appeal, and denial reason benchmarks | Aggregate only; no claim-level adjudication events |
| TC-PUF Data Dictionary | https://www.cms.gov/files/document/transparency-coverage-puf-datadictionary-py26.pdf | 2026 | Field definition | Maps claims received, denied, appealed, upheld, overturned, and denial reason fields | Some fields are reported as text even when values are numeric |
| CMS Exchange PUFs | https://www.cms.gov/marketplace/resources/data/public-use-files | Annual | Plan / issuer | Plan attributes and market context | Marketplace scope only |
| CMS Synthetic Medicare Claims | https://data.cms.gov/collection/synthetic-medicare-enrollment-fee-for-service-claims-and-prescription-drug-event | 2023 guide | Synthetic beneficiary / claim | Claim structure reference | Synthetic Medicare-style structure, not commercial QHP claims |
| NPPES NPI Files | https://download.cms.gov/nppes/NPI_Files.html | Monthly | Provider / NPI | Provider identity and specialty mapping | Large files require filtering |
| CMS Hospital Price Transparency | https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/hospitals | Current rule | Hospital / payer / plan / service / rate | Focused underpayment sample | Files vary by hospital; matching requires confidence scoring |
| CMS HPT GitHub Templates | https://github.com/CMSgov/hospital-price-transparency | Current templates | Machine-readable file schema | Parser reference and validation concepts | Template adoption and quality vary |
| HHS HIPAA De-identification Guidance | https://www.hhs.gov/hipaa/for-professionals/special-topics/de-identification/index.html | Current guidance | Governance reference | No-PHI and de-identification documentation | Guidance, not a substitute for legal review |
| HFMA Denial Metrics Guidance | https://www.hfma.org/guidance/standardizing-denial-metrics-revenue-cycle-benchmarking-process-improvement/ | Industry guidance | KPI reference | Denial rate and claim integrity metric framing | Some details may require HFMA membership |
| KFF ACA Claims Denials 2024 | https://www.kff.org/patient-consumer-protections/claims-denials-and-appeals-in-aca-marketplace-plans-in-2024/ | 2024 claims analysis | ACA marketplace issuer / plan | Industry context and reason-code caveats | Secondary analysis; underlying source remains CMS |

## MVP Data Contract

- Real public benchmark concepts stay in benchmark tables.
- Claim-level denial, appeal, and recovery events are simulated.
- Hospital price transparency underpayment logic uses high-confidence matches only.
- All generated demo records are fictional and contain no PHI.
