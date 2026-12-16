# SIFT — Project Context & Specifications

> **This file is the single source of truth for the Sift project.**
>
> `logs.md` tracks what has actually been built, with timestamps.
>
> This document describes the product requirements, architecture, technical decisions, database design and implementation roadmap. It must distinguish between implemented functionality, work in progress and planned functionality.
>
> **Project name:** Sift  
> **Project Configuration:** FastAPI Backend for processing + NextJS Frontend
---

# 1. Problem Statement

Short-form content such as Instagram Reels, YouTube Shorts and Facebook Shorts, along with forwarded audio messages and plain-text messages (such as WhatsApp forwards), can spread misinformation.

Sift is a fact-checking application that allows users to submit content and receive a structured analysis of the factual claims made within it.

For each submitted piece of content, Sift aims to provide:

- A list of factual **claims** identified in the submitted media or text.
- A **verdict** for each claim:
  - Supported
  - Not Supported
  - Cannot Say
- A **confidence score** associated with each verdict.
- Relevant **evidence and sources** supporting the assessment.
- A clear, plain-language **explanation** of the verdict.

The objective is not simply to generate an answer using an LLM. Sift should identify individual checkable claims, retrieve relevant evidence, assess the quality and reliability of that evidence, and produce a verdict grounded in identifiable sources.

---

# 2. Working Modes

Sift has two working modes: **General** and **Medical**.

A single UI toggle (for example, a segmented control in the header) switches the active pipeline configuration. The toggle is a request-time parameter, not a separate application.

The selected mode must be passed through the relevant stages of the pipeline and stored alongside the submission so that results are mode-specific.

| Mode | Behaviour | Primary evidence sources |
|---|---|---|
| **General** | Claim detection and verification tuned for broad topics. Evidence retrieval uses general web and fact-checking sources. | Tavily Search, Google Fact Check Tools API |
| **Medical** | Claim detection tuned to identify health and medical claims. Evidence retrieval prioritizes trusted medical and scientific sources. Verification applies stricter evidence requirements. | PubMed, WHO, ICMR custom retrieval tool |

## 2.1 General Mode

General mode is intended for claims covering broad topics, including:

- Politics and public affairs.
- Economics and finance.
- Technology.
- Science.
- History.
- Social issues.
- General news and current events.

Evidence retrieval should use general web search and existing fact-checking resources.

Primary integrations:

- **Tavily Search API:** Search the web for relevant evidence.
- **Google Fact Check Tools API:** Find existing fact-checks relevant to a submitted claim.

Additional sources may be considered as the project evolves.

## 2.2 Medical Mode

Medical mode is intended for health-related and medical claims.

The claim detection stage should be tuned to identify medical claims specifically, while the verification stage should prioritize authoritative medical evidence.

Potential claim categories include:

- Diseases and symptoms.
- Medicines and treatments.
- Nutrition and supplements.
- Medical procedures.
- Vaccines.
- Preventive healthcare.
- Clinical research findings.
- Public-health recommendations.

Primary evidence sources:

**PubMed**
- Biomedical literature database maintained by the US National Library of Medicine.
- Programmatic access through NCBI E-utilities.
- ESearch for searching article records.
- EFetch for retrieving article information and available abstracts.
- ESummary for retrieving article summaries and metadata.

**WHO**
- Official health recommendations.
- Public-health guidance.
- Disease-related information.
- Technical reports and guidelines.

**ICMR**
- Indian Council of Medical Research resources.
- Indian medical and clinical guidelines.
- Research publications and reports.
- To be integrated through a custom retrieval tool using official ICMR resources.


### Medical verification requirements

Medical verification must use a stricter evidence-assessment process.

- Prefer authoritative guidelines and high-quality scientific evidence.
- Consider the publication date and whether the evidence is still relevant.
- Distinguish randomized controlled trials, observational studies, systematic reviews, meta-analyses and case reports.
- Consider sample size and study limitations where available.
- Identify conflicting research rather than presenting only supporting evidence.
- Do not treat every PubMed-indexed article as equally reliable.
- Do not treat an official source as automatically conclusive for every individual claim.
- Prefer **Cannot Say** when the available evidence is insufficient, inconclusive or conflicting.

False negatives and cautious conclusions are preferable to confidently presenting an unsupported medical verdict.

---

# 3. User Authentication and Privacy

Sift will **not have user login or registration functionality**.

There should be:

- No signup or login pages.
- No authentication flow.
- No user accounts or user profiles.
- No profile avatar or profile menu.
- No user-specific dashboard.
- No functionality that associates processed submissions with an identified user.

The application should not store information about who processed a particular piece of content.
Supabase is used for shared submission data, claims, processing state and caching, not for user account management.

### Rate Limiting

IP-based rate limiting may be introduced to protect expensive processing endpoints without introducing user accounts.

---

# 4. End-to-End User Flow

## 4.1 Input selection

1. User opens the Sift.
2. User selects an input type:
   - Text
   - Audio
   - Video
3. User selects the working mode:
   - General
   - Medical

The selected mode is passed to the backend as a request-time parameter.

## 4.2 Supported inputs

### Video

The user can either:

- Paste a supported social-media video URL.
- Upload an `.mp4` file.

Supported URL platforms:

- YouTube / YouTube Shorts.
- Instagram / Instagram Reels.
- Facebook / Facebook videos.

The backend must validate the URL before attempting to download the media.

### Audio

The user can upload an audio file.

Supported input includes MP3 

### Text

The user can paste or type:

- WhatsApp forwarded messages.
- Social-media captions.
- Articles or snippets.
- Transcripts.
- Other text containing factual statements.

Text is passed through the ingestion stage without audio or video processing.

---

# 5. Input Validation and Media Ingestion

Input validation must happen before expensive processing begins.
The backend is responsible for validating the submitted URL or file, processing the media and producing normalized text.

## 5.1 URL validation

For video URLs:

- Only HTTP and HTTPS links are accepted.
- The hostname must belong to an explicit allowlist.
- Supported platforms are YouTube, Instagram and Facebook.
- Unsupported domains must be rejected.
- Malformed URLs must be rejected.
- URL validation must happen before invoking `yt-dlp`.

The backend currently uses `yt-dlp` for video downloads.

The application should not assume that every URL from a supported platform is downloadable. Private, restricted, unavailable or otherwise inaccessible content must produce an appropriate error.

## 5.2 File validation

Current configured limits:

| Configuration | Default | Purpose |
|---|---:|---|
| `MAX_VIDEO_SIZE_MB` | 100 MB | Maximum uploaded/downloaded video size |
| `MAX_AUDIO_SIZE_MB` | 50 MB | Maximum uploaded audio size |
| `MAX_VIDEO_DURATION_MINUTES` | 5 minutes | Maximum video duration |
| `MAX_AUDIO_DURATION_MINUTES` | 5 minutes | Maximum audio duration |
| `ASR_MAX_FILE_SIZE_MB` | 25 MB | Maximum prepared audio size for transcription |

Validation must consider:

- File size.
- File extension and supported format.
- Actual media format where possible.
- Duration.
- Whether the file can be decoded and processed.

File extensions alone should not be treated as proof that a file is valid.
if limits are exceeded proper error should be shown / propagated

## 5.3 Video processing

For uploaded or URL-based video:

1. Validate the input.
2. Download the video if the input is a URL.
3. Check the downloaded file size.
4. Use FFprobe to inspect media metadata and duration.
5. Extract the audio track using FFmpeg.
6. Convert the audio to mono, 16 kHz WAV.
7. Validate the prepared audio against the ASR file-size limit.
8. Calculate a SHA-256 hash of the downloaded media.
9. Send the prepared audio for transcription.
10. Remove temporary video and audio files.

## 5.4 Audio processing

For uploaded audio:

1. Validate the file.
2. Check file size and duration.
3. Prepare the audio in the format required by the transcription service.
4. Validate the prepared file size.
5. Calculate a SHA-256 hash.
6. Send the audio for transcription.
7. Clean up temporary files.

## 5.5 Speech-to-text

The current implementation uses Groq's Whisper transcription API.

Current default:

`WHISPER_MODEL=whisper-large-v3-turbo`

The transcription stage converts audio into normalized text.

The output of the ingestion stage should be a transcript that can be processed independently of the original media type.

## 5.6 Text processing

For text input:

- Validate that the submitted text is not empty.
- Reject blank or whitespace-only content.
- Pass the text through without unnecessary transformations.
- Calculate a text hash for duplicate detection and caching.

## 5.7 Normalized ingestion output

Regardless of the original input type, the ingestion stage should produce:

- `input_type`
- `mode`
- `raw_text` / normalized transcript
- Relevant input URL, if applicable
- Content hash
- Processing metadata

The normalized text becomes the input to the claim extraction stage.

---

# 6. Submission Management and Caching

Every accepted input is represented by a submission record in Supabase.

The submission stores the normalized text and the metadata required to track its processing.

## 6.1 Duplicate detection

The current backend uses mode-specific lookups:

| Input type | Lookup key |
|---|---|
| URL | `raw_url + mode` |
| Text | Text hash + mode |
| Uploaded media | Media hash + mode |

A result in General mode must not be reused as a result in Medical mode.

The mode is part of the cache identity.

## 6.2 Current caching limitation

In the backend described by the existing implementation overview, URL lookup currently occurs after downloading and transcribing the video.

This means a cache hit may return an existing submission, but it does not currently avoid the expensive download and transcription steps.

### Planned improvement

Move URL-based cache lookup earlier in the ingestion workflow wherever possible.

For a previously processed URL in the same mode:

1. Check whether a completed or reusable submission exists.
2. Return the existing submission where appropriate.
3. Avoid unnecessary downloading and transcription.

For uploaded media and text, hashing may still require reading or preparing the submitted input.

## 6.3 Cache considerations

- Cache identity must include the selected mode.
- Cache records must not mix General and Medical results.
- Incomplete or failed submissions should not be treated as completed results.
- Cache reuse must account for changes to the extraction or verification pipeline where necessary.
- Consider introducing pipeline/model version identifiers into cache metadata.

---

# 7. NLP — Candidate Claim Extraction

Claim extraction is a distinct stage from claim verification.

The extraction stage identifies statements that may represent factual claims.

It does not determine whether those claims are true or false.

Sift currently has two candidate extraction approaches.

## 7.1 Approach 1: NLP-based extraction

**Strategy name:** `nlp`

Current model:

`facebook/bart-large-mnli`

The model is used for zero-shot classification.

Approach:

1. Split the normalized transcript into sentences using sentence-ending punctuation (`.`, `!`, `?`).
2. Pass each sentence through BART-MNLI.
3. Classify each sentence against factual/non-factual candidate labels.
4. Compare the factual classification score against a configurable threshold.
5. Retain sentences above the threshold as candidate claims.

Current default threshold:

`CLAIM_EXTRACTION_THRESHOLD=0.65`

The output is a list of candidate claim statements with their original text and source-position information where available.

Limitations to consider:

- Simple punctuation-based sentence splitting can mishandle abbreviations and complex sentence structures.
- A sentence may contain multiple factual claims.
- Some factual claims may require context from surrounding sentences.
- Zero-shot classification scores are not guaranteed to be calibrated probabilities.
- The approach may miss implied claims or statements expressed in unusual language.

These limitations should be considered when improving the extraction pipeline.

## 7.2 Approach 2: Hybrid NLP + LLM extraction

**Strategy name:** `hybrid`

The hybrid approach combines BART-MNLI with an LLM.

Current flow:

1. BART-MNLI identifies initial candidate sentences.
2. The candidate list is passed to a Groq-hosted LLM.
3. The LLM filters and refines the candidate list.
4. The LLM returns structured JSON containing the resulting candidates.

The LLM is used to improve candidate selection and extraction quality.

It is not intended to:

- Determine whether a claim is true.
- Retrieve verification evidence.
- Generate a Supported / Not Supported verdict.
- Perform final claim canonicalization.

Those responsibilities belong to later stages.

## 7.3 Strategy configuration

Current environment variable:

`CLAIM_EXTRACTION_STRATEGY`

Allowed values:

- `nlp`
- `hybrid`

Default:

`nlp`

The strategy should remain configurable so the approaches can be compared and evaluated.

## 7.4 General and Medical extraction

The selected mode is currently accepted and stored with submissions.

However, the existing PDF's implementation overview states that the extraction code does not yet use the mode to change its prompts, labels or evidence sourcing.

Planned behaviour:

- General mode should identify broad factual claims.
- Medical mode should be tuned to identify health-related and medical claims specifically.

The mode-specific extraction behaviour is not to be considered implemented until it is reflected in the actual code and tested.

---

# 8. Claim Review and Editing

After candidate extraction, the user must be able to review the detected claims before verification begins.

This is an important part of Sift because automated extraction may produce irrelevant, incomplete or incorrectly framed statements.

## 8.1 Claim review interface

The frontend should display the extracted claims as individual editable items.

The user should be able to:

- Include a claim for verification.
- Exclude a claim from verification.
- Edit the extracted claim text.
- Restore the claim to its original extracted text.
- Add a claim manually.
- Delete a manually added claim.
- Confirm the final list of claims.

The user should be able to review all candidates before submitting the final included set for verification.

## 8.2 Original and edited claim text

The original extracted claim text must always be retained.

Editing a claim must never overwrite the original text.

Conceptually, each claim has:

- **Original claim text:** Immutable text produced by the extraction process.
- **Current claim text:** The text that will be used for verification.
- **Edited state:** Whether the current text differs from the original.

Example:

Original extracted claim:

> Drinking lemon water every morning burns belly fat.

User-edited claim:

> Does drinking lemon water every morning help reduce abdominal fat?

The original statement remains available.

The user must have a restore option that returns the current claim text to the original extracted version.

## 8.3 Claim inclusion and exclusion

Excluding a claim should not permanently delete an automatically extracted claim.

The user should be able to include it again before confirming the final claim set.

The original extraction results should remain available throughout the review stage.

## 8.4 Manual claims

The user should be able to add a new claim that was not detected by the NLP pipeline.

Manual claims should be distinguishable from automatically extracted claims.

The user should be able to delete a manually added claim.

## 8.5 Claim edit validation

The current backend supports validation of edited claims.

Current configuration:

`CLAIM_EDIT_VALIDATOR=bart`

Allowed values:

- `bart`
- `hybrid`

Default:

`bart`

The BART-based validator is the default. An optional hybrid BART/Groq validator is also described in the current implementation overview.

The validator should ensure that edited text remains suitable for factual-claim verification.

It should not determine the truth of the edited claim.

The exact validation criteria and behaviour should be documented as the implementation evolves.

## 8.6 Claim confirmation

Once the user confirms the included claims:

1. The final included set is identified.
2. The selected current claim text is passed to the next processing stage.
3. Excluded claims are not sent for verification.
4. The submission status is updated.
5. The verification pipeline is initiated.

The confirmed claim set should be the input to claim canonicalization and subsequent verification.

---

# 9. Claim Canonicalization

Canonicalization is separate from candidate extraction and claim verification.

Its purpose is to convert a selected claim into a self-contained, unambiguous statement suitable for evidence retrieval.

Examples of issues canonicalization should handle:

- Pronouns that depend on previous sentences.
- Missing context.
- Ambiguous references.
- Incomplete statements.
- Claims that need to be reframed as independently checkable propositions.

Example:

Original statement:

> It causes serious liver damage.

If the surrounding content establishes that "it" refers to a particular medicine, the canonicalized claim should explicitly name that medicine.

The original extracted claim and user-edited text must remain available. Canonicalization should produce a separate processed representation rather than destroying the user's input.

The canonicalized statement becomes the primary input to the verification workflow.

---

# 10. Fact Verification — Planned LangGraph Workflow

**Status: Planned. Not implemented in the backend described by the PDF.**

The fact-verification stage will use LangGraph.

The LLM will be responsible for reasoning over retrieved evidence, assessing whether the evidence supports the claim and generating the final explanation.

LangGraph will provide control over the verification process, including tool execution, state management, conditional transitions and bounded retrieval loops.

## 10.1 Proposed workflow

The intended high-level flow is:

1. Receive confirmed claims.
2. Canonicalize each claim.
3. Generate relevant search queries.
4. Select tools based on the active mode.
5. Retrieve evidence.
6. Normalize and deduplicate retrieved sources.
7. Assess evidence quality and relevance.
8. Determine whether additional retrieval is necessary.
9. Retrieve more evidence if needed, within a bounded limit.
10. Evaluate the claim against the evidence.
11. Generate a verdict.
12. Generate a confidence score.
13. Generate a plain-language explanation.
14. Attach supporting evidence and source references.
15. Assemble the final submission result.

## 10.2 Proposed graph structure

The exact graph implementation may evolve, but the intended conceptual structure is:

```text
START
  |
  v
Receive Confirmed Claim
  |
  v
Canonicalize Claim
  |
  v
Generate Search Queries
  |
  v
Select Tools Based on Mode
  |
  v
Retrieve Evidence
  |
  v
Normalize and Deduplicate
  |
  v
Assess Evidence
  |
  +------ Insufficient Evidence ------+
  |                                   |
  |                                   v
  |                            Generate New Queries
  |                                   |
  |                                   v
  |                              Retrieve Again
  |                                   |
  +<----------------------------------+
  |
  v
Verify Claim
  |
  v
Generate Verdict and Confidence
  |
  v
Generate Explanation and Citations
  |
  v
END
```

Retrieval loops must be bounded to prevent unnecessary API usage and excessive LLM calls.

## 10.3 Mode-based tool selection

The retrieval tools available to the agent must depend on the selected mode.

**General mode:**
- Tavily Search.
- Google Fact Check Tools API.

**Medical mode:**
- PubMed.
- WHO resources.
- ICMR custom retrieval tool.

Other medical sources may be added later.

The agent should not indiscriminately search every source for every claim.

A deterministic mode router can select the appropriate toolset before evidence retrieval.

## 10.4 Evidence assessment

Retrieved evidence must not be treated as equally reliable.

The evidence assessment stage should consider:

- Source authority.
- Relevance to the specific claim.
- Publication date and recency.
- Type of publication.
- Research methodology where applicable.
- Whether the evidence directly addresses the claim.
- Whether other sources contradict the evidence.
- Whether the evidence is sufficient to justify a verdict.

For Medical mode, the assessment should give particular importance to study design, systematic reviews, clinical guidelines and the limitations of individual studies.

## 10.5 Verdict generation

Each claim must receive one of three verdicts:

| Verdict | Meaning |
|---|---|
| **Supported** | Reliable evidence sufficiently supports the claim. |
| **Not Supported** | Reliable evidence contradicts the claim or establishes that it is inaccurate. |
| **Cannot Say** | Available evidence is insufficient, inconclusive, ambiguous or conflicting. |

The final verdict must be grounded in retrieved evidence.

The LLM must not invent citations, publications, article details or source URLs.

## 10.6 Confidence scoring

A confidence score should accompany each verdict.

The score must reflect the strength and consistency of the available evidence, not simply the LLM's self-reported certainty.

The score-generation methodology and calibration approach remain to be finalized.

For Medical mode, confidence thresholds should be stricter than General mode.

## 10.7 Explanation generation

Each claim's final result should include a readable explanation.

The explanation should:

- Directly address the claim.
- Explain why the verdict was assigned.
- Summarize the relevant evidence.
- Mention important limitations or contradictions.
- Avoid unnecessarily technical language.
- Include references to the sources used.

---

# 11. LLM and Model Infrastructure

Sift uses different AI components for different responsibilities.

## 11.1 Current model usage

| Component | Technology | Purpose |
|---|---|---|
| Speech-to-text | Groq Whisper API | Audio/video transcription |
| Candidate extraction | Hugging Face Transformers, `facebook/bart-large-mnli` | Zero-shot candidate claim classification |
| Hybrid extraction | Groq-hosted LLM | Candidate filtering and refinement |
| Claim edit validation | BART or optional Groq-backed hybrid validator | Validate edited claims |

## 11.2 LLM provider for LangGraph

The planned LangGraph verification workflow requires an LLM for tasks such as:

- Search-query generation.
- Evidence assessment.
- Claim verification.
- Explanation generation.

Groq is the preferred initial inference provider discussed for this workflow.

Using Groq means that the model inference is handled by the provider rather than requiring a dedicated GPU server for the Sift backend.

The LLM provider should be configurable and separated from the graph's business logic.

This will make it easier to switch between:

- Groq-hosted models.
- Hugging Face Inference Providers.
- A locally hosted Hugging Face model.
- Other compatible inference providers.

The model identifier should also be configurable.


## 11.3 LLM usage should be selective

Not every workflow node requires an LLM.

Operations that can be deterministic include:

- Mode routing.
- API requests.
- URL validation.
- Media validation.
- Hashing.
- Evidence deduplication.
- Metadata normalization.
- Structured response formatting.
- Database operations.

LLMs should be used where language understanding and reasoning are necessary.

---

# 12. External Tools and Integrations

## 12.1 General mode

### Tavily Search API

Purpose:
- Search for web evidence.
- Retrieve relevant pages and content.
- Find sources related to a factual claim.

Planned integration: LangGraph-compatible search tool.

### Google Fact Check Tools API

Purpose:
- Search existing fact-check articles.
- Identify previously investigated claims.
- Retrieve fact-check metadata and source references.

This can help avoid treating every claim as if it has never been investigated.

## 12.2 Medical mode

### PubMed — NCBI E-utilities

PubMed provides an official API for searching and retrieving biomedical literature.

Primary endpoints:

| Endpoint | Purpose |
|---|---|
| ESearch | Search PubMed and retrieve article IDs (PMIDs). |
| EFetch | Retrieve article records and available abstracts. |
| ESummary | Retrieve article summaries and metadata. |

Proposed integration:

A custom Python tool named `search_pubmed` should:

1. Accept a search query.
2. Search PubMed using ESearch.
3. Retrieve matching PMIDs.
4. Fetch article metadata and available abstracts.
5. Return structured evidence records.

Useful metadata:

- PMID.
- Article title.
- Authors.
- Journal.
- Publication date.
- Abstract.
- Article URL.
- Publication information.

Important limitation:

PubMed does not guarantee full-text access to every indexed article. Full-text retrieval depends on the article's availability and access rights. PubMed Central (PMC) provides access to eligible full-text articles.

### WHO

Purpose:
- Retrieve official public-health guidance.
- Retrieve disease-related recommendations.
- Find official technical publications and guidelines.

A custom retrieval implementation may be required depending on the resource.

### ICMR

Purpose:
- Retrieve Indian medical guidelines.
- Retrieve research publications and reports.
- Provide India-specific medical evidence.

The planned integration is a custom tool named `search_icmr`.

It should search official ICMR resources, retrieve relevant documents and extract useful passages with their metadata.

A general-purpose public ICMR search API has not been established in the current project specification. The initial implementation should therefore investigate official-site search and document retrieval rather than assume a ready-made API exists.

## 12.3 Tool implementation principles

Each external integration should return structured information wherever possible.

A normalized evidence record should ideally contain:

- `source_name`
- `source_url`
- `title`
- `authors`
- `publication_date`
- `retrieved_at`
- `content` or `abstract`
- `publication_type`
- `source_identifier`
- `relevance_metadata`

The exact fields will depend on the source.

The verification agent should receive normalized evidence rather than unrelated raw API responses.

---

# 13. Database Design — Supabase

Supabase PostgreSQL is used for shared application data, submissions, claims, processing status and caching.

There is no user authentication or user-profile data in the intended Sift architecture.

## 13.1 Submissions table

The submissions table stores the original submission and its processing information.

The existing backend overview confirms that submissions contain information such as:

- Submission ID.
- Input type.
- Mode.
- Raw URL, where applicable.
- Normalized text / transcript.
- Content hash or text hash, depending on input.
- Processing status.
- Creation metadata.

The following is a conceptual representation, not a verified copy of the deployed database schema:

| Field | Purpose |
|---|---|
| `id` | Unique submission identifier |
| `input_type` | Text, audio or video |
| `mode` | General or Medical |
| `raw_url` | Submitted URL, when applicable |
| `raw_text` | Normalized transcript or submitted text |
| `content_hash` | Hash used for media duplicate detection |
| `text_hash` | Hash used for text duplicate detection |
| `status` | Current submission processing state |
| `created_at` | Submission creation timestamp |

The actual deployed schema must be checked against the backend code before making migrations or assuming these are the complete fields.

Actual Supabase Definition:
create table public.submissions (
  id uuid not null default gen_random_uuid (),
  input_type text not null,
  mode text not null,
  raw_url text null,
  content_hash text null,
  raw_text text null,
  text_hash text null,
  status text not null default 'pending'::text,
  created_at timestamp with time zone null default now(),
  constraint submissions_pkey primary key (id),
  constraint submissions_input_type_check check (
    (
      input_type = any (
        array[
          'text'::text,
          'audio'::text,
          'video_url'::text,
          'video_file'::text
        ]
      )
    )
  ),
  constraint submissions_mode_check check (
    (
      mode = any (array['general'::text, 'medical'::text])
    )
  ),
  constraint submissions_status_check check (
    (
      status = any (
        array[
          'pending'::text,
          'processing'::text,
          'claims_ready'::text,
          'verifying'::text,
          'done'::text,
          'failed'::text
        ]
      )
    )
  )
) TABLESPACE pg_default;

create unique INDEX IF not exists submissions_url_mode_uidx on public.submissions using btree (raw_url, mode) TABLESPACE pg_default
where
  (raw_url is not null);

create unique INDEX IF not exists submissions_hash_mode_uidx on public.submissions using btree (content_hash, mode) TABLESPACE pg_default
where
  (content_hash is not null);

create unique INDEX IF not exists submissions_texthash_mode_uidx on public.submissions using btree (text_hash, mode) TABLESPACE pg_default
where
  (text_hash is not null);

## 13.2 Claims table

The claims table stores candidate claims associated with a submission.

The existing backend overview confirms that claim records contain information including:

- Claim text.
- Original span.
- Inclusion state.
- Original claim text.
- Manual-claim indicator.

It also notes that the draft schema in the older project context did not include all fields expected by the review implementation.

The following is a conceptual representation:

| Field | Purpose |
|---|---|
| `id` | Unique claim identifier |
| `submission_id` | Parent submission |
| `claim_text` | Current claim text |
| `original_claim_text` | Immutable original extracted text |
| `original_span` | Original location/span in the source transcript |
| `included` | Whether the claim is selected for verification |
| `is_manual` | Whether the claim was added manually |
| `created_at` | Claim creation timestamp |

The exact field names and additional columns must be confirmed against the actual code and deployed Supabase schema.

Actual 

## 13.3 Editable claim requirements

The database must preserve the original claim text independently of the user's edited version.

The implementation must support:

- Updating the current claim text.
- Retrieving the original claim text.
- Restoring the current claim text from the original.
- Including/excluding claims.
- Creating manual claims.
- Deleting manual claims.
- Confirming the included claim set.

If the existing `claim_text` and `original_claim_text` fields already provide this separation, the implementation should retain that design rather than introduce redundant columns.

## 13.4 Verification results

The final verified results must be persisted and linked to their corresponding claims.

The complete verification schema is not yet finalized.

The following fields represent the intended information that must be stored. They are proposed design fields, not confirmed existing database columns.

| Field | Purpose |
|---|---|
| `verdict` | Supported / Not Supported / Cannot Say |
| `confidence` | Confidence score |
| `explanation` | Plain-language reasoning |
| `evidence` | Supporting and contradicting evidence |
| `verified_claim` | Canonicalized claim used for verification |
| `verified_at` | Verification timestamp |

Evidence may be represented using JSONB or a separate relational table, depending on the final design.

## 13.5 Database design considerations

- All claims must belong to a submission.
- Mode must be stored with the submission.
- Cache identity must include mode.
- Original claim text must remain immutable.
- Manual and automatically extracted claims must be distinguishable.
- Verification results must be linked to the correct claim.
- No user identity should be stored.
- Avoid duplicating the same evidence unnecessarily.
- Add indexes for frequently used lookup fields.
- Ensure the deployed schema matches the actual code.

---

# 14. Backend Architecture

## 14.1 Current backend stack

The existing backend is built using:

- Python.
- FastAPI.
- Uvicorn.
- Supabase Python client.
- PostgreSQL through Supabase.
- `yt-dlp`.
- FFmpeg.
- FFprobe.
- Groq Whisper API.
- Hugging Face Transformers.
- PyTorch.
- `facebook/bart-large-mnli`.
- Groq LLM API.
- Pydantic.
- `python-dotenv`.

---

# 16. Frontend Architecture and UI Requirements

The frontend is planned using:

- Next.js.
- App Router.
- TypeScript.
- Tailwind CSS.
- shadcn/ui.

The existing backend overview describes the backend repository, not a completed frontend implementation.

## 16.1 Main application flow

The frontend should support:

1. Input-type selection.
2. Text, audio or video submission.
3. General/Medical mode selection.
4. Ingestion progress and errors.
5. Candidate claim extraction.
6. Claim review and editing.
7. Original claim restoration.
8. Manual claim creation.
9. Claim inclusion/exclusion.
10. Confirmation of claims.
11. Verification progress.
12. Final verdict and evidence presentation.

## 16.2 Claim review interface

The review interface should make the distinction between original and edited claim text clear.

The user should be able to edit the current claim text without losing the original.

Restore should return the claim to the exact originally extracted text.

The interface should also communicate whether a claim was automatically extracted or manually added.

## 16.3 Final results interface

The final results screen should present each claim separately.

Each claim should display:

- Claim text.
- Verdict.
- Confidence score.
- Explanation.
- Supporting evidence.
- Contradicting evidence, where relevant.
- Source references.

The interface should make it easy to understand why a verdict was assigned.

## 16.4 Visual design direction

The application should have a clean, natural and professional interface.

Avoid a generic AI-generated or overly robotic visual style.

Prioritize:

- Clear information hierarchy.
- Readable typography.
- Consistent spacing.
- Simple interactions.
- Clear processing states.
- Accessible colours and contrast.
- Responsive layouts.

Avoid unnecessary dashboard elements, decorative complexity and user-profile UI.

---

# 17. Processing States and Background Jobs

The current backend overview states that ingestion and extraction routes operate synchronously.

Background-job processing and frontend polling are planned, but are not confirmed as implemented.

Potential submission states include:

- `pending`
- `processing`
- `claims_ready`
- `verification_pending`
- `verifying`
- `completed`
- `failed`

These are proposed state names and should be aligned with the actual database and implementation.

## 17.1 Planned background processing

Long-running operations include:

- Video downloading.
- Audio transcription.
- Candidate extraction.
- Evidence retrieval.
- Claim verification.

These operations may need to run asynchronously.

An initial implementation could use FastAPI background tasks, with Redis and Celery, RQ or Arq considered later if required.

The frontend can retrieve processing progress through polling or another suitable update mechanism.

The final choice of background-job architecture remains open.

#