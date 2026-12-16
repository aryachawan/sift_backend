# Sift Implementation Plan

> **Project:** Sift, a fact-checking application
> **Stack:** FastAPI backend · Next.js frontend
> **Source of truth:** `context.md` (product spec). This plan covers sequencing and status. Build logs go in the Implementation Log at the bottom.
> **Modes:** General and Medical. Mode is a request-time parameter that applies across every phase.

---

## Status Overview

| Phase | Name | Status |
|:---:|---|:---:|
| 0 | Foundation & Setup | Not Started |
| 1 | Ingestion & Normalization | Not Started |
| 2 | Claim Extraction | Not Started |
| 3 | Claim Review & Editing | Not Started |
| 4 | Claim Canonicalization | Not Started |
| 5 | Agentic Verification (LangGraph) | Not Started |
| 6 | Result Aggregation | Not Started |
| 7 | Background Jobs & Progress Polling | Not Started |
| 8 | Frontend (Next.js) | Not Started |
| 9 | Rate Limiting & Route Protection | Not Started |
| 10 | Evaluation, Testing & Deployment | Not Started |

**Legend:** Not Started · In Progress · Done

---

## Phase 0: Foundation & Setup

**Goal:** Establish the configuration, schema, and conventions that every later phase depends on.

**Tasks**

- Set up the project structure: routers, services (ingestion, extraction, verification), repositories (Supabase), and schemas (Pydantic).
- Load all configuration from `.env` using `python-dotenv`, including `MAX_VIDEO_SIZE_MB`, `MAX_AUDIO_SIZE_MB`, `MAX_VIDEO_DURATION_MINUTES`, `MAX_AUDIO_DURATION_MINUTES`, `ASR_MAX_FILE_SIZE_MB`, `CLAIM_EXTRACTION_STRATEGY`, `CLAIM_EXTRACTION_THRESHOLD`, `CLAIM_EDIT_VALIDATOR`, `WHISPER_MODEL`, and LLM provider and model settings.
- Add the `mode` parameter (`general` / `medical`) to request schemas and pass it through every stage.
- Reconcile the Supabase schema with the code by confirming the actual `submissions` and `claims` columns.
- Make the status enum consistent. The spec currently uses both `completed` and `done`, and both `claims_ready` and `verification_pending`. Pick one set and use it everywhere.
- Add the schema changes needed for later phases: a verification results table linked to claims, a `pipeline_version` column for cache invalidation, and indexes on `(raw_url, mode)`, `(text_hash, mode)`, and `(content_hash, mode)`.
- Define a standard error model (error code, message, HTTP status) so that limit violations, unsupported URLs, and download failures are propagated consistently.
- Set up structured logging with a submission ID on every log line.
- Set up a Groq LLM client behind an interface, so the provider and model ID can be swapped without touching graph logic.

---

## Phase 1: Ingestion & Normalization

**Goal:** Accept text, audio, video files, and video URLs, validate them, and produce normalized text plus a submission record. Cache hits should return early.

### 1.1 Input Acceptance

- Text endpoint, rejecting empty and whitespace-only input
- Audio upload endpoint (MP3 and other supported formats)
- Video upload endpoint (`.mp4`)
- Video URL endpoint

### 1.2 Validation

Validation runs before any expensive work.

- **URL:** accept only HTTP and HTTPS, check the hostname against an allowlist (YouTube, Instagram, Facebook), and reject malformed URLs. This must run before `yt-dlp` is invoked.
- **Size:** check against `MAX_VIDEO_SIZE_MB` and `MAX_AUDIO_SIZE_MB`.
- **Format:** check the actual content (for example, with FFprobe), not just the file extension.
- **Duration:** check against `MAX_VIDEO_DURATION_MINUTES` and `MAX_AUDIO_DURATION_MINUTES`.
- **Decodability:** confirm the file can be decoded.
- **Errors:** return clear, specific messages for each failure, including private, restricted, and unavailable URLs.

### 1.3 Cache Lookup

The lookup is moved earlier in the pipeline so that cache hits skip expensive work.

- For URLs, look up `raw_url + mode` before downloading.
- For text, compute the text hash and look up `text_hash + mode`.
- For uploads, compute the SHA-256 hash and look up `content_hash + mode`.
- Return the existing result only when the submission is `done`. Never reuse `failed` or incomplete submissions.
- Compare `pipeline_version` against the current version and reprocess if they differ.

> **Note:** A URL cache hit skips download and transcription entirely. Hashing an uploaded file still requires reading it.

### 1.4 Media Processing (Cache Miss)

- Download with `yt-dlp` into a temporary directory, then check the downloaded file size.
- Inspect metadata and duration with FFprobe.
- Extract audio with FFmpeg and convert it to mono 16 kHz WAV.
- Check the prepared audio against `ASR_MAX_FILE_SIZE_MB`.
- Send the audio to Groq Whisper (`whisper-large-v3-turbo`) and receive the transcript.
- Delete temporary video and audio files in a `finally` block, so cleanup happens even on failure.

### 1.5 Persistence

- Insert the submission with `input_type`, `mode`, `raw_url`, `raw_text`, hashes, and `status = processing`.
- Set `status` to `claims_ready` after extraction (Phase 2), or to `failed` with the error reason.

---

## Phase 2: Claim Extraction

**Goal:** Turn normalized text into a list of candidate, verifiable claims using one of two configurable strategies.

### 2.1 Sentence Splitting

- Split on `.`, `!`, and `?`.
- Handle abbreviations and decimal numbers so they are not split incorrectly.
- Record the source span for each sentence.

### 2.2 NLP Strategy (`nlp`)

- Run each sentence through `facebook/bart-large-mnli` zero-shot classification against factual and non-factual labels.
- Keep sentences whose factual score is at or above `CLAIM_EXTRACTION_THRESHOLD` (default 0.65).

> **Note:** BART scores are not calibrated probabilities. Treat the threshold as a tunable setting, not a guarantee.

### 2.3 Hybrid Strategy (`hybrid`)

- Pass the BART candidates to a Groq LLM.
- Ask the LLM to filter and refine the list, returning strict JSON.
- Validate the JSON against a schema. Retry once on failure, then fall back to the NLP result.
- The LLM must not judge truth, retrieve evidence, or produce verdicts.

### 2.4 Mode-Aware Extraction

- **General:** broad factual-claim labels and prompts.
- **Medical:** labels and prompts tuned to health claims, including diseases, medicines, nutrition and supplements, procedures, vaccines, preventive care, research findings, and public-health recommendations.

> **Note:** Mode-specific behaviour counts as done only after it is reflected in the code and covered by tests.

### 2.5 Persistence

- Insert each candidate into `claims` with `claim_text` and `original_claim_text` set to the same value, plus `original_span`, `included = true`, and `is_manual = false`.
- Set the submission status to `claims_ready`.

---

## Phase 3: Claim Review & Editing

**Goal:** Let the user refine the candidate list before anything is verified.

### 3.1 Review Endpoints

- List claims for a submission, showing original text, current text, edited flag, included flag, and manual flag.
- Include or exclude a claim. Exclusion never deletes it.
- Edit a claim's current text. `original_claim_text` is never modified.
- Restore a claim's current text to `original_claim_text`.
- Add a manual claim with `is_manual = true`.
- Delete a manual claim. Automatic claims are only excluded, never deleted.

### 3.2 Edit and Manual-Claim Validation

- Run `CLAIM_EDIT_VALIDATOR` (`bart` by default, or `hybrid`) on every new or edited claim.
- The validator checks that the text is a checkable factual statement. It does not check whether the statement is true.
- Reject or warn on non-claims such as opinions, questions, greetings, and fragments. Decide which behaviour applies in the UI and document the criteria.

### 3.3 Confirmation

- The confirm endpoint takes the final set of included claims, using `claim_text` for each, and rejects the request if there are none.
- Mark excluded claims as not for verification.
- Set the submission status to `verifying` and enqueue the verification job (Phase 7).

---

## Phase 4: Claim Canonicalization

**Goal:** Rewrite each confirmed claim as a self-contained statement that can be searched.

> **Added:** This stage was missing from the original plan. The spec requires it before verification.

- Resolve pronouns and references using the surrounding transcript, for example turning "it" into the named medicine.
- Add missing context and make each statement a standalone, independently checkable proposition.
- Use the LLM only for this step. Keep everything else deterministic.
- Store the output as `verified_claim` on the verification record. Never overwrite `claim_text` or `original_claim_text`.
- If canonicalization fails, fall back to `claim_text` and record that the fallback was used.

---

## Phase 5: Agentic Verification (LangGraph)

**Goal:** For each confirmed claim, gather evidence from mode-specific sources, assess it, and produce a verdict, a confidence score, and an explanation.

### 5.1 Tools

**General mode**
- Tavily Search (LangGraph-compatible tool)
- Google Fact Check Tools API

**Medical mode**
- `search_pubmed`: ESearch to find PMIDs, then EFetch and ESummary, returning normalized records
- WHO retrieval
- `search_icmr`: a custom tool. Start by investigating official ICMR site search and document retrieval, since no public API is confirmed.

Every tool returns normalized evidence records with `source_name`, `source_url`, `title`, `authors`, `publication_date`, `retrieved_at`, `content` or `abstract`, `publication_type`, `source_identifier`, and `relevance_metadata`.

### 5.2 Graph

- Use a deterministic mode router to select the toolset from `mode` before any retrieval. Do not search every source for every claim.
- Nodes: receive claim → canonicalize → generate queries → retrieve → normalize and deduplicate → assess evidence → conditional retry → verify → generate verdict and confidence → generate explanation → assemble.
- Bound the retrieval loop with a maximum number of rounds and a maximum number of tool calls per claim. If the limit is reached without sufficient evidence, exit with **Cannot Say**.
- Use deterministic code for URL, hash, deduplication, and metadata steps. Reserve LLM calls for query generation, evidence assessment, verification, and explanation.

### 5.3 Evidence Assessment

- Score source authority, relevance to the claim, recency, publication type, and whether the evidence directly addresses the claim.
- **Medical mode:** give extra weight to study design (systematic reviews and meta-analyses, RCTs, observational studies, case reports), sample size, and stated limitations.
- Detect and record contradicting evidence. Never report only supporting sources.

### 5.4 Verdict, Confidence, and Explanation

- **Verdicts:** Supported, Not Supported, Cannot Say.
- Prefer Cannot Say when evidence is weak, conflicting, or insufficient. In Medical mode this is the default under uncertainty.
- **Confidence** reflects evidence strength and consistency, not the LLM's self-reported certainty. The methodology is still open, so document the approach once chosen. Medical mode uses stricter thresholds.
- **Explanation** directly addresses the claim, explains the verdict, summarizes the evidence, notes limitations, and cites the sources used.
- **Guardrail:** the LLM must not invent citations, titles, authors, or URLs. Verify that every cited source appears in the retrieved evidence set.

### 5.5 Persistence

- Write the verdict, confidence, explanation, evidence (JSONB or a related table), `verified_claim`, and `verified_at` to the verification results, linked to the claim.
- Set the submission status to `done` when all claims finish, or to `failed` if a claim errors. Record partial results where possible.

---

## Phase 6: Result Aggregation

**Goal:** Assemble one response per submission that the frontend can render directly.

- Build a result payload with submission metadata (input type, mode, source URL, transcript).
- For each claim, include original text, current text, edited flag, manual flag, verdict, confidence, explanation, supporting evidence, contradicting evidence, and source references.
- Return cached and freshly computed results in the same response shape.
- List excluded claims separately so the user can see what was not verified.
- Return a clear status for in-progress, failed, and partially completed submissions.

---

## Phase 7: Background Jobs & Progress Polling

**Goal:** Keep long operations (download, transcription, extraction, retrieval, verification) from blocking requests.

> **Added:** This phase was missing from the original plan.

- Start with FastAPI background tasks for the first working version. Decide later whether Redis with Celery, RQ, or Arq is needed.
- Each stage updates the submission `status`, which the frontend reads.
- Provide a polling endpoint that returns status, current stage, and per-claim progress during verification.
- Make jobs idempotent so that a retry does not create duplicate submissions or claims. The unique indexes help enforce this.
- Set a timeout for each stage. When it expires, mark the submission `failed` with a reason.

---

## Phase 8: Frontend (Next.js)

**Goal:** Give the user a clear path through the whole flow.

> **Added:** This phase was missing from the original plan. It can start in parallel once the Phase 1 and Phase 3 endpoints exist.

### 8.1 Setup

- Next.js with the App Router, TypeScript, Tailwind CSS, and shadcn/ui
- Global header with the General / Medical segmented control
- No login, signup, profile, or user-dashboard UI, as specified

### 8.2 Screens

- **Input selection:** text, audio, video file, or video URL
- **Ingestion:** progress indicator and specific error messages
- **Claim review:** list with original and current text clearly distinguished, include and exclude toggles, inline editing, restore to original, add and delete manual claims, labels showing automatic or manual origin, and a confirm button
- **Verification:** progress view driven by polling
- **Results:** each claim with its text, verdict, confidence, explanation, supporting and contradicting evidence, and source links

### 8.3 Design

- Clean, readable, responsive layout
- Clear processing states and accessible colour contrast
- No decorative dashboard elements or profile UI

---

## Phase 9: Rate Limiting & Route Protection

**Goal:** Protect expensive endpoints (downloads, transcription, LLM calls, search APIs) without user accounts.

- IP-based rate limiting on submission and verification endpoints
- Stricter, separate limits for endpoints that trigger paid API calls
- A global daily or monthly budget guard for Groq, Tavily, and Google Fact Check quotas, so one abusive client cannot exhaust shared keys
- API keys stay server-side only and are never exposed to the frontend
- CORS restricted to the frontend origin
- Request body size validated before the full file is read
- `429` responses include a `Retry-After` header

---

## Phase 10: Evaluation, Testing & Deployment

**Goal:** Show that extraction and verification quality is good enough, then ship.

> **Added:** This phase was missing from the original plan. The spec asks for comparable extraction strategies and calibrated confidence, so it needs measurement.

### Testing

- **Unit:** URL validation, file limits, hashing, cache lookup, edit and restore, inclusion logic, mode routing
- **Integration:** each input type end to end, with external APIs mocked

### Evaluation

- **Extraction:** build a small labelled set of transcripts for each mode and compare `nlp` and `hybrid` on precision and recall. Use the results to pick the default and tune the threshold.
- **Verification:** build a labelled claim set per mode, measuring verdict accuracy and how often Medical mode returns Cannot Say when it should.
- **Cache isolation:** confirm General and Medical results are never shared.

### Deployment

- Backend hosting with FFmpeg installed
- Environment configuration for all services
- A process for updating `yt-dlp`, since platform changes break downloads

---
