# Changelog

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
