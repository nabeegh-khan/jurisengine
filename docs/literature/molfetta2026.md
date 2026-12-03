# Molfetta, Cocchieri, Ragazzi, Bartolini, Patella, Moro (2026)

*Sycophants in the Courtroom: Are LLMs Fragile to Juridical Authority and Evolving Legal Standards?* ACL 2026.

Read: conclusion and limitations; introduction excerpt.

Findings
- Names non-existent statute hallucinations and jurisdictional conflation as failure modes that multiple-choice benchmarks miss.
- In law, reliable context can repair answers, but misleading citations pull models away from correct beliefs; larger models rationalise false authority more readily.

Limits: multiple choice with oracle context, EU law; not end-to-end RAG.

For JurisEngine: supports never letting the model see another jurisdiction's text, and the "section 999" probe (a cited section that does not exist should be refused).
