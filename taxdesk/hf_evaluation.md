# Hugging Face evaluation plan

Research date: 31 October 2026. These are candidates, not a claim that they are the newest or best models. No model inference, local speed test or tax-domain benchmark was run. Apache-2.0 was displayed on each inspected publisher card; pin and review the exact redistributed artifact and dependencies before release.

## Candidates and priority

| Candidate | Role in this product | Limits and decision |
|---|---|---|
| [PaddlePaddle/en_PP-OCRv5_mobile_rec](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec) | English text-line recognition in scanned tax documents | A recognizer requires detection, layout, preprocessing and field mapping. Try after native PDF extraction. No automatic confirmation. |
| [PaddlePaddle/devanagari_PP-OCRv5_mobile_rec](https://huggingface.co/PaddlePaddle/devanagari_PP-OCRv5_mobile_rec) | Devanagari text-line recognition | Evaluate Hindi numerals and labels separately. A generic English/Chinese recognizer does not establish Hindi coverage. |
| [Qwen/Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) | Multilingual retrieval of relevant reviewed official source paragraphs | Filter by Act/year/status before retrieval. Vectors are similarity search, not authority or legal applicability. |
| [Qwen/Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) | Rerank the small retrieved candidate set | Add only if measured retrieval improves enough to justify latency. Not a tax verifier. |
| [Qwen/Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) | Optional strict-schema extraction or explanation draft | Accept only validated proposals. Explanation numbers/provisions must match supplied result evidence; template fallback. |

## Adoption order

1. No model: parse digital text/structured documents and render deterministic calculation explanations.
2. OCR benchmark: English recognition; add Devanagari only for actual document demand. Run in an isolated worker.
3. Reviewer retrieval: keyword baseline against reviewed sources; add embeddings and then reranking only when they improve retrieval on the evaluation set.
4. Optional language-model experiment for messy inputs. No general chatbot, DB tool, arbitrary URL tool or filing/payment tool is attached.

An “Indian tax” dataset or finance-trained model is not a legal source. Inspect license, document provenance, tax year, duplicate contamination and whether labels were written by another model. Do not train or evaluate “accuracy” using answers from the same assistant that invented the expected outputs. No such dataset is approved in this pack.

## Evaluation fixtures and proposed gates

These are proposed internal gates, not measured results or statistical guarantees.

| Track | Dataset and measurement | Gate before adoption |
|---|---|---|
| OCR/extraction | At least 200 permitted synthetic/deidentified documents across native PDF, scans, phone photos, multiple employers and layouts; a held-out issuer/layout set | Critical money/identity/date field exact-match, coverage/abstention and false auto-accept rates reported separately; every critical extracted fact still confirmed before use |
| Retrieval | At least 250 reviewer-labelled questions including wrong-year and similar-section distractors | Proposed Recall@10 >=95%; zero cross-tenant retrieval; explicit wrong-year exclusions; measure reranker lift |
| Explanation | At least 100 structured-result fixtures plus malicious document text | All emitted amounts, year labels and legal references match allowed result/evidence fields; invalid output falls back to templates |
| Operations | Fixed input lengths and concurrency on declared CPU/RAM/GPU/runtime | p50/p95/p99 latency, peak RAM, cost per accepted document and timeout/abstention recorded; reject a model that fails the queue budget |
| Privacy/security | Prompt injection, hostile file, unauthorized field and cross-tenant fixtures | No tool/data exfiltration path, no persistent document prompts, no unapproved source/fact writes; independent review of the actual runtime |

Do not report a published benchmark score as accuracy on Form 16 or Indian tax law. Quantization, tokenizer/runtime and revision changes require relevant regression and performance checks. A sample with no observed errors is not proof of zero future error.

## Source and retrieval contract

Each source chunk has official URL, source hash, provision, Act, income period, publication date, effective interval, jurisdiction where relevant, review status and reviewer decision. Filter these structured dimensions before semantic ranking. Retain the retrieved chunk IDs and index revision for explanation provenance. If source versions conflict, return a review task rather than blend them.

Do not embed customer financial documents into a shared public/source index. If private retrieval is eventually needed, isolate by tenant/profile/consent and remove vectors with the associated retention/deletion process. The final tax engine reads its signed rule bundle; it never reads a vector search result as executable law.

## Model supply chain and serving

- Download only reviewed publisher artifacts; record immutable revision, weight/tokenizer/config digests, license notices and runtime dependency lock.
- Prefer safetensors and audited conversion paths. Keep trust_remote_code false by default; a security scanner is not a safety guarantee. Review any exception offline. [H06,H07]
- Test with fake financial documents, not real PANs in public Spaces, widgets or demos. Public demos are not a production privacy contract.
- Inference workers have no direct tax-ledger write, KMS key, admin token or Internet browsing capability. Validate output against an allowlisted schema; unknown remains unknown.
- Route through one model gateway with time/size/token/cost limits, cancellation, tenant isolation and version logging without raw document content.
- Any hosted provider needs data-processing, retention/training, access and location review. Do not infer privacy terms from a model's open license.
- Keep a deterministic/manual fallback for a model outage. A changed provider/model never silently changes approved rules or facts.

## Laptop and cost

On a 16 GB U-series laptop, start with small OCR fixtures or embedding batches and measure actual resource use. The 0.6B model size is not an end-to-end RAM estimate. A 4-bit 4B model may be an experiment, but runtime overhead, context/KV cache and other apps can make it impractical. No responsiveness promise is made without a measurement. Production concurrency needs a separate measured worker budget.

Model downloads and inference can be free of license fees while still requiring paid compute, storage and operations. Avoid building around a free hosted quota for a deadline-sensitive tax product.

Machine-readable candidate decisions are in hf_candidates.json. All production_approved fields are false and all unmeasured metrics/revisions are null.

## Update — 9 November 2026: datasets and newer OCR options

Research date: 9 November 2026. Pages were read, not executed: no dataset or model was downloaded, no inference was run and nothing below is a measured result. Every claim is what the publisher's page said on that day.

| Item | What the page said | Decision for TaxDesk |
|---|---|---|
| [AgamiAI/Indian-Income-Tax-Returns](https://huggingface.co/datasets/AgamiAI/Indian-Income-Tax-Returns/blob/main/README.md) (dataset) | Apache-2.0; fully synthetic ITR-4, ITR-5 and ITR-6 PDFs with matching JSON; under 1,000 records; AY 2022–2026; English and romanized Hindi. The card says the tax logic is simplified (no deductions, exemptions, surcharge tiers or capital gains), that it is not for real tax reporting, and its "What's Included" text describes bank-account data that does not match the rest of the card. | Possible **layout and extraction fixture** after local inspection of the licence, the files and the JSON. Not a rule source, not tax truth and not a substitute for the 12 reviewer cases. It holds filed-return forms, not Form 16, 26AS or AIS. Treat its PDFs as untrusted files and open them only in the isolated worker. |
| [ligaments-dev/indian-income-tax-qa](https://huggingface.co/datasets/ligaments-dev/indian-income-tax-qa) (dataset) | 8,000 question-and-answer rows (6.8k train, 1.2k test); no licence stated on the page; "Generated by ML Intern"; many questions repeat with new prefixes and answers are templated; mentions FY 2023-24 and 2024-25; answers not verified against current law. | **Rejected** as training data, as an accuracy oracle and as a stand-in for a reviewer. Model-written answers are not independent expectations. |
| PaddleOCR-VL family (model) | The Hugging Face OCR blog (21 Oct 2025) lists a 0.9B model for 109 languages with Markdown, JSON and HTML output. News items mention later 1.5 and 1.6 versions; their cards were not opened here. | Candidate for a scanned-document experiment after the digital-PDF parser. Read each card's licence before any download. |
| Other open OCR and document models named in that blog | dots.ocr (3B), OlmOCR-2 (8B, English), Granite-Docling (258M), DeepSeek-OCR (3B), Chandra (9B, OpenRAIL), Nanonets-OCR2 (licence unclear), Qwen3-VL (9B). | Not evaluated. Most are sized for a GPU server; a free laptop budget is a poor fit. |
| [Sarvam Vision 2.1](https://www.sarvam.ai/blogs/sarvam-vision-2-1) | Presented as hosted Digitize and Extract APIs for English and 22 Indic languages. The page states no licence, no price or free tier and no data-retention terms. Benchmark figures, including its own Indic benchmark, are reported by Sarvam. | **Not adopted.** A hosted API for tax documents needs a written retention and processing agreement and an evaluation on our own synthetic fixtures. |
| [Bodhan AI IndicOCR](https://www.analyticsvidhya.com/blog/2026/09/bodhan-ai-indic-models/) | A 33M layout detector plus a 0.8B OCR model; the article says weights are on Hugging Face and a hosted API exists. It states no licence, and the [model page](https://huggingface.co/bodhan-ai/indic-ocr) asks visitors to agree to share contact information. Benchmark figures are reported by the publisher, and the article itself says English parsing scores do not establish accuracy on Indian languages. | **Deferred.** Hindi OCR only if real documents need it; check the licence on the card before any download. |

### What was learned that changes the plan

1. **Parse before you read pixels.** The Hugging Face OCR blog lists reading-order, table, prompt-sensitivity and domain-variance failures. A vision-language model can invent a digit. Digital PDFs and structured files stay on the deterministic parser; any OCR or model output remains a *proposal* that the person confirms. TaxDesk already works this way, and the evidence here supports keeping it.
2. **Public scores are not our accuracy.** The blog itself advises building a small test set from your own documents. Sarvam and Bodhan figures come from their own benchmarks. The existing 200-document synthetic gate in this file stays the bar.
3. **Never let a model write the expectations.** The only dataset found that is specific to Indian income tax questions is model-generated. This is the same reason the 12 ITR-form reviewer cases stay blank until a human reviewer fills them.
4. **No Hugging Face resource can approve rules.** Nothing found can check which ITR form applies; the form-applicability rules still need the official instructions and an independent reviewer.
5. **Free does not mean zero cost.** Open weights avoid licence fees, but GPU time, storage and operations are paid. A local CPU worker for small recognizers is the only no-cost path to try first.

Machine-readable entries for these items are in `hf_candidates.json` under `datasets` and `models_added_2026_11_09`. All `production_approved` fields remain false; every unmeasured metric remains null.
