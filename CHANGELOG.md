# Changelog

## [3.0.0] - 2026-02-25

### Added
- **GPT OSS Safeguard 20B engine** — New default engine that classifies PII via `openai.gpt-oss-safeguard-20b` (Converse API) with span-based replacement. Handles all 8 languages without Guardrails provisioning or language routing.
- **Span-based replacement** (`--gpt-oss-match-mode span-only`, default) — Model returns character offsets (`start`/`end`), replacer validates spans against source text before replacing. `text-find` mode available as compatibility fallback.
- **`ClassificationResult` dataclass** — Structured result from GPT OSS classification with status, entities, raw text, stop reason, and error message. Enables granular error handling (api_error, parse_error, truncated, empty_response).
- **`--engine` CLI flag** — Select `gpt-oss` (default) or `guardrails`. Also configurable via `PII_ENGINE` env var.
- **`--gpt-oss-error-mode`** — `fail` (default, fail-closed) or `fallback-llm`. Controls behavior when GPT OSS API/parse/truncation errors occur.
- **`--gpt-oss-match-mode`** — `span-only` (default, validated offsets) or `text-find` (str.find compatibility).
- **`--gpt-oss-max-tokens`** — Configurable max output tokens for GPT OSS responses (default: 4096).
- **`types.py` module** — `PiiEntity` dataclass (with optional `start`/`end` spans), `ClassificationResult`, `GPT_OSS_TAG_MAP` for mapping GPT OSS entity types to `[TAG]` format.
- **`replacer.py` module** — `replace_entities_by_span()` for validated span replacement + `replace_entities()` for text-find fallback. Both with overlap deduplication and right-to-left replacement.
- **`gpt_oss.py` module** — `classify_pii()` returns `ClassificationResult`, `redact_with_gpt_oss()` with Converse API, JSON parsing with multiple fallback strategies, and retry logic.
- **Multi-content batching for Guardrails** — `redact_batch_with_guardrails()` sends all chunks in a single `apply_guardrail()` call. Batch failures retry per-chunk before falling back to LLM.
- **boto3 client reuse** — Single `bedrock-runtime` client created per `process_file()` call, passed to engine functions.
- **GPT OSS audit logging** — `--verbose` shows entities_returned, entities_valid, entities_dropped_invalid_span, chunks_fallback_llm per run.
- **84 new tests** — `test_types.py`, `test_replacer.py`, `test_gpt_oss.py`, plus updated processor tests for both engines. Total: 153 tests.

### Changed
- **Default engine changed to GPT OSS** — Simpler out-of-box experience (no Guardrails provisioning required). Users can opt into `--engine guardrails` for 5x cost savings at high volume.
- **`guardrails.py` accepts client parameter** — `redact_with_guardrails()` now accepts an optional `client` param for client reuse (backward compatible).
- **`GUARDRAIL_VERSION` defaults to `None`** — Resolves to `"DRAFT"` at runtime instead of hardcoded `"1"`. Discovery uses the version from the API response.
- **Processor refactored for two-engine routing** — `process_file()` now accepts `engine` parameter and routes accordingly. Guardrails path uses batch API with per-chunk fallback on failure.

## [Unreleased] - 2026-02-25

### Added
- **Guardrails operational controls** — Added `--guardrails-error-mode {fail,fallback-llm}` (default `fallback-llm`) plus `--discover-guardrail-by-name` and `--guardrail-name`.
- **Guardrail update support** — `setup_guardrail.py --update` pushes configuration changes (PII entities, regex patterns) to an existing guardrail and publishes a new version.
- **Integration-focused tests** — Added processor orchestration tests (routing + fallback), guardrail config discovery tests, and custom regex regression tests.

### Changed
- **Deterministic language detection** — `langdetect` now runs with deterministic seed and confidence-based detection (`detect_langs`) plus script heuristics to avoid zh-Hant misrouting.
- **Canonical language codes standardized** — Internal/public codes now use `zh-hans`, `zh-hant`, and `pt-br`; aliases (`zh-cn`, `zh-tw`, `pt`, etc.) normalize automatically.
- **Guardrail configuration safety** — Removed hardcoded default Guardrail ID; `PII_GUARDRAIL_ID` must be provided or guardrail discovery enabled.
- **Guardrails error messaging** — Validation/resource/permission failures now return actionable diagnostics.
- **Country-specific regex hardening** — Dutch BSN regex now requires BSN context; Spanish regex now supports DNI and NIE.
- **Placeholder semantics** — Updated Guardrails `{AGE}` mapping from `[DOB]` to `[AGE]`.

## [2.0.0] - 2026-02-25

### Added
- **Multilingual PII redaction** — Support for 8 languages: English, Chinese (Simplified), Chinese (Traditional), Dutch, Italian, Korean, Portuguese (Brazil), Spanish.
- **Amazon Bedrock Guardrails engine** — Primary PII detection using `ApplyGuardrail` API. Sub-second, deterministic, cost-effective. Supports 31 built-in PII entity types.
- **Language auto-detection** — Automatic language detection via `langdetect` library. New `--language` CLI flag for manual override.
- **Country-specific PII types** — 6 custom regex patterns: Chinese National ID (`[CHINESE_ID]`), Korean RRN (`[KOREAN_RRN]`), Italian Codice Fiscale (`[CODICE_FISCALE]`), Dutch BSN (`[BSN]`), Brazilian CPF (`[CPF]`), Spanish DNI (`[DNI]`).
- **Claude model support** — Added `claude-sonnet` and `claude-haiku` as model options for LLM fallback path.
- **Modular package structure** — Refactored from single file into `pii_redactor/` package with separate modules for config, language detection, chunking, guardrails engine, LLM engine, processor, and CLI.
- **Unit test suite** — 54 tests covering chunking, language detection, config validation, tag remapping, and env var override. Run with `pytest tests/ -v`.
- **Multilingual sample files** — 7 sample input files in `samples/` directory, one per target language, with realistic PII including country-specific IDs.
- **Guardrail setup script** — `setup_guardrail.py` provisions the Bedrock Guardrail with all 31 PII types + 6 custom regex patterns. Idempotent, supports `--region` and `--json` flags.
- **Environment variable configuration** — Guardrail ID and version can be overridden via `PII_GUARDRAIL_ID` and `PII_GUARDRAIL_VERSION` environment variables, enabling multi-account deployment.

### Changed
- **Dual-engine architecture** — Guardrails (primary) for 7 languages + LLM fallback for Chinese Traditional and unsupported languages. Engine selection is automatic based on detected language.
- **PII_REDACTION_MAP expanded** — From 14 to 20 PII categories including country-specific types.
- **LLM system prompt enhanced** — Explicitly multilingual, instructs redaction of names in all contexts (structured and narrative text).
- **Model registry renamed** — `KIMI_MODELS` → `MODELS` to reflect broader model support.

## [Unreleased] - 2026-02-24

### Added
- **Large file chunking** — Input text is now split into chunks on paragraph boundaries before processing. Each chunk is sent as a separate API call and results are reassembled. Configurable via `--chunk-size` (default: 3000 chars, set to 0 to disable).
- **Retry logic with exponential backoff** — Transient API errors (throttling, service unavailable, timeouts) and network-level errors (`ReadTimeoutError`, `ConnectionError`) are retried up to 3 times with 1s/2s/4s delays. Non-retryable errors still fail immediately.
- **Output truncation detection** — The `stopReason` field in the Bedrock API response is now checked after every call. If the model output was truncated (`max_tokens`), a clear error is raised instead of returning silently incomplete results.
- **Configurable max output tokens** — New `--max-tokens` CLI argument (default: 16384) allows tuning the per-call output token limit. Increased from the original 8192 to accommodate the Kimi K2 thinking model's reasoning token overhead.
- **Encoding support** — New `--encoding` CLI argument (default: `utf-8`) for reading non-UTF-8 files. Decode errors now produce a clear message suggesting the flag.
- **Structured logging** — Replaced all `print()` calls with Python's `logging` module. Default level is `INFO`; `--verbose` switches to `DEBUG` for model/region/stats details.
- **Large test file** — Added `sample_input_large.txt` (398 lines, ~16.8K chars) with diverse PII types for testing chunking behavior.

### Changed
- **Single source of truth for PII categories** — `PII_CATEGORIES` list and hardcoded `SYSTEM_PROMPT` replaced with a unified `PII_REDACTION_MAP` dictionary mapping category descriptions to placeholder tags. The system prompt is now generated dynamically from this map.
- Added missing placeholder for "URLs containing personal info" (`[PERSONAL_URL]`).
- **Increased Bedrock client read timeout** from the default 60s to 300s. The Kimi K2 thinking model's reasoning chain can take longer than 60s to generate, causing spurious `ReadTimeoutError` failures.
- **Disabled botocore's built-in retry** (`max_attempts: 0`) on the Bedrock client to avoid stacking retries (botocore's internal 5-attempt retry on top of our application-level 3-attempt retry).

### Removed
- Unused `json` import.
- `verbose` parameter from `process_file()` (logging configuration handles verbosity globally).
