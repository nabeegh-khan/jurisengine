# Zhao, Taranukhin, Cui, Aikenhead, Shwartz (2026)

*CanLegalRAGBench: Evaluating Retrieval-Augmented Generation on Canadian Case Law.* Natural Legal Language Processing Workshop 2026, ACL Anthology 2026.nllp-1.28; arXiv 2605.30497. University of British Columbia, Vector Institute, CIFAR AI Chair, Allard School of Law. Code and data MIT: github.com/NLP-UBC/CanLegalRAGBench.

Read: full text of the arXiv HTML (105k characters): body, limitations, ethics, references, appendices A, C and E. Not read line by line: appendix B prompt templates and the 46-row Table 12 of retrieval configurations.

What it is
- 532 expert-validated queries in plain language, grounded in Canadian case law, answered by law students and a paralegal. Seed queries generated with Gemini 2.5 Flash from real decisions, eight variations each, filtered by Gemini 2.5 Pro.
- Corpus: 588 documents, A2AJ Open Canadian Legal Data plus a private-company dataset. All provinces except Quebec (civil law). Queries: Ontario 28%, BC 22%, Alberta 22%, other 28%.

Retrieval results
- 46 configurations. Dense retrieval beats BM25 by a wide margin (best nDCG@10 0.521, Gemini Embedding 2 with iterative retrieval, against 0.163 for BM25).
- Open embedding models (Qwen, Gemma) are close to closed ones; the legal-specific Kanon 2 slightly underperforms.
- Retrieval is worse on BC and Alberta queries than on Ontario.
- Automatic metrics penalise relevant documents outside the gold set; expert review raised nDCG but kept the ranking of systems.

Generation results (temperature 0)
- At least 20% of generated claims are not supported by the retrieved documents in every setup. Groundedness 0.71 to 0.80; accuracy against gold answers 0.58 to 0.63 with oracle documents, 0.42 to 0.49 with the pipeline.
- Of sampled unsupported claims, 58% (Gemma, oracle) and 40% (Gemini, pipeline) were real hallucinations; the authors estimate a hallucination rate between 8% and 29%.
- Error types found (Tables 14 and 15): hierarchical flattening (a minority opinion treated as binding), misapplied legal tests, scope shifts ("shall not" became "may not"; "must do so if requested" became "must do so"), citing the wrong document, citing the Alberta Human Rights Code instead of the Act, using outside knowledge, and **misattributing jurisdiction: a cited BC Supreme Court case was attributed to Yukon courts to fit the query**.
- Results vary widely by province; the authors call for jurisdiction-specific systems.

Limits stated by the authors: case law only, English only, no Quebec, no statutes or regulations; temporal relevance and precedential weight ignored; LLM judge with moderate agreement (r 0.68 and 0.73 with two other judges). Verifying answers took experts over an hour per query.

For JurisEngine
- The closest benchmark in subject and country, and from the Vector Institute. It covers case law; JurisEngine answers from statute text, which this benchmark leaves out. That gap is worth naming as what JurisEngine adds.
- Every error type in Tables 14 and 15 maps to a JurisEngine control: jurisdiction misattribution to the gate; scope shifts and wrong numbers to the validator's number and wording checks; wrong document to the cited-ID check; outside knowledge to the instruction to write only from the gated sections.
- Do not quote its numbers as JurisEngine's; quote them as the field's baseline.
