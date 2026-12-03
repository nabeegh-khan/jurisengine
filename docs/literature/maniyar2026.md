# Maniyar, Singh, Reddy (2026)

*Enhancing Legal LLMs through Metadata-Enriched RAG Pipelines and Direct Preference Optimization.* arXiv 2603.19251. UMass Amherst.

Read: results.

Findings
- Adding document name and jurisdiction to chunks cut retrieval from the wrong document by 18.7 points at k=16.
- DPO training: refusal with correct context fell from 53.2% to 1.5%; refusal with wrong context rose from 87.3% to 99.3%.

Limits: the same table reports span recall of 123.3%, above 100%, so the paper's numbers are not used in any JurisEngine claim.
