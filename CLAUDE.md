# PII Redaction Tool

## Project Overview

CLI tool that redacts Personally Identifiable Information (PII) from text files in 8 languages. Two-engine architecture: **GPT OSS Safeguard 20B** (default, classify → local replace) and **AWS Bedrock Guardrails** (opt-in, cheapest per-character).

**Target languages**: English, Chinese (Simplified), Chinese (Traditional), Dutch, Italian, Korean, Portuguese (Brazil), Spanish.

## Tech Stack

- **Python 3.10+** (uses `X | Y` union type syntax)
- **boto3/botocore** >= 1.35.0 — Bedrock Converse API + Guardrails ApplyGuardrail API
- **langdetect** >= 1.0.9 — language auto-detection (guardrails engine only)
- **pytest** — test framework

## Running

```bash
source ../.venv/bin/activate

# GPT OSS engine (default) — just works with AWS creds
pii-redactor sample_input.txt
pii-redactor sample_input.txt -o redacted.txt --verbose

# Guardrails engine — requires guardrail provisioning
pii-redactor sample_input.txt --engine guardrails --discover-guardrail-by-name

pytest tests/ -v
```

Requires AWS credentials configured (env vars, `~/.aws/credentials`, or IAM role).

## Architecture

Src layout (`src/pii_redactor/`) with `pii-redactor` CLI entry point. Two self-contained engines, config-selected via `--engine`.

```
src/pii_redactor/
  config.py       — ENGINES, MODELS, PII maps, GUARDRAILS_TAG_MAP, GPT_OSS_MODEL_ID, error/match modes
  types.py        — PiiEntity(pii_type, matched_text, start, end), ClassificationResult, GPT_OSS_TAG_MAP
  replacer.py     — replace_entities_by_span() (default) + replace_entities() (text-find fallback)
  gpt_oss.py      — classify_pii() → ClassificationResult, redact_with_gpt_oss() — GPT OSS engine
  language.py     — detect_language(), use_guardrails(), normalize_language()
  chunking.py     — chunk_text() — paragraph-boundary splitting
  guardrails.py   — redact_with_guardrails(), redact_batch_with_guardrails()
  llm.py          — redact_with_bedrock() — Bedrock Converse API (guardrails LLM fallback)
  processor.py    — process_file() — engine routing, client reuse, orchestration
  cli.py          — main() — argparse CLI entry point with --engine flag
```

### GPT OSS Engine (default)

```
Input → chunk_text() → GPT OSS Safeguard 20B (Converse API) → ClassificationResult → replacer.py → Output
```

- Handles ALL 8 languages with a single model — no language routing needed
- No Guardrails setup required — just AWS credentials with Bedrock access
- Model returns `{"entities": [{"type": "NAME", "text": "John", "start": 6, "end": 10}]}`
- Default `span-only` mode: validates offsets against source text, replaces only verified spans
- `text-find` mode: `str.find()` fallback for compatibility (finds all occurrences)
- `classify_pii()` returns `ClassificationResult` with status (ok/no_pii/truncated/parse_error/api_error/empty_response)
- `--gpt-oss-error-mode fail` (default): fail-closed, aborts on any error
- `--gpt-oss-error-mode fallback-llm`: re-processes failed chunks through LLM engine

### Guardrails Engine (opt-in)

```
Input → detect_language() → Guardrails (7 langs) / Kimi LLM (zh-TW) → tag remap → Output
```

- Requires guardrail provisioning (`setup_guardrail.py` + `PII_GUARDRAIL_ID`)
- Language routing: Guardrails for 7 supported languages, Kimi/configurable LLM for zh-TW
- Multi-content batching: sends all chunks in one `apply_guardrail()` call

## Key Patterns — Follow These

1. **Data-driven PII config**: All PII types defined in `PII_REDACTION_MAP` in `config.py`. Never hardcode PII categories elsewhere.

2. **Tag mapping**: `GUARDRAILS_TAG_MAP` in `config.py` maps Guardrails `{TYPE}` → `[TAG]`. `GPT_OSS_TAG_MAP` in `types.py` maps GPT OSS type names → `[TAG]`.

3. **Two-engine routing**: `--engine` flag selects GPT OSS (default) or Guardrails. Within the Guardrails engine, `use_guardrails()` in `language.py` routes by language.

4. **Retry with exponential backoff**: All engines retry transient errors 3 times (1s/2s/4s). Botocore internal retry disabled (`max_attempts: 0`).

5. **Chunk-then-reassemble**: Large texts split by `chunk_text()` on `\n\n` boundaries, processed per-chunk, joined back.

6. **Structured logging**: Use `logging` module, never `print()` for status.

7. **Client reuse**: Single boto3 `bedrock-runtime` client created in `processor.py`, passed to engine functions.

## Conventions

- Use `from __future__ import annotations` in every module
- Type hints on all function signatures
- Constants as module-level `UPPER_SNAKE_CASE` in `config.py`
- Error messages should suggest actionable fixes
- CLI flags follow GNU conventions
- Tests in `tests/` using pytest

## Guardrail Configuration (guardrails engine only)

- **Guardrail ID**: Configurable via `PII_GUARDRAIL_ID` env var
- **Version**: Configurable via `PII_GUARDRAIL_VERSION` env var (default: `None` → resolves to `DRAFT`)
- **Setup script**: `setup_guardrail.py` — provisions guardrail in any AWS account/region
- **Region**: `us-east-1`
- **PII types**: 31 built-in + 6 custom regex (Chinese ID, Korean RRN, Codice Fiscale, BSN, CPF, DNI)
- **API**: `bedrock-runtime.apply_guardrail()` with `source='OUTPUT'`

## PII Placeholder Tags

Universal: `[NAME]`, `[EMAIL]`, `[PHONE]`, `[SSN]`, `[CREDIT_CARD]`, `[BANK_ACCOUNT]`, `[ADDRESS]`, `[DOB]`, `[PASSPORT]`, `[DRIVERS_LICENSE]`, `[IP_ADDRESS]`, `[PERSONAL_URL]`, `[MEDICAL_RECORD]`, `[CREDENTIAL]`

Country-specific: `[CHINESE_ID]`, `[KOREAN_RRN]`, `[CODICE_FISCALE]`, `[BSN]`, `[CPF]`, `[DNI]`

## Do Not

- Do not remove or rename existing PII placeholder tags
- Do not use botocore's built-in retry (we manage retries at application level)
- Do not use `print()` for status output — use `logger.info()` / `logger.debug()`
- Do not add dependencies beyond boto3, langdetect, and pytest

## Current State (v3.0.0, 2026-02-25)

- **Version**: 3.0.0 — two-engine architecture complete and tested
- **Tests**: 153 passing (`pytest tests/ -v`)
- **GPT OSS engine**: default, span-based replacement with `ClassificationResult` structured output
- **Guardrails engine**: opt-in, multi-content batching with per-chunk fallback on batch failure
- **Diagrams**: `how-it-works.svg` + `how-it-works.excalidraw` — both show two-engine side-by-side architecture with config box at top, span-based replacement in GPT OSS lane
- **Committed & pushed**: `0005508` on `main` — up to date with `origin/main`
- **No known issues** — all tests pass, SVG/Excalidraw validate cleanly
- **Next steps**: No pending work. Ready for E2E testing against live Bedrock or next feature.
