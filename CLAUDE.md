# PII Redaction Tool

## Project Overview

CLI tool that redacts Personally Identifiable Information (PII) from text files in 8 languages. Uses Amazon Bedrock Guardrails as the primary PII detection engine (fast, deterministic) with LLM fallback for Chinese (Traditional).

**Target languages**: English, Chinese (Simplified), Chinese (Traditional), Dutch, Italian, Korean, Portuguese (Brazil), Spanish.

## Tech Stack

- **Python 3.10+** (uses `X | Y` union type syntax)
- **boto3/botocore** >= 1.35.0 — Bedrock Converse API + Guardrails ApplyGuardrail API
- **langdetect** >= 1.0.9 — language auto-detection
- **pytest** — test framework

## Running

```bash
source ../.venv/bin/activate

pii-redactor sample_input.txt
pii-redactor sample_input.txt -o redacted.txt --verbose
pii-redactor samples/sample_es.txt --language es
pytest tests/ -v
```

Requires AWS credentials configured (env vars, `~/.aws/credentials`, or IAM role).

## Architecture

Src layout (`src/pii_redactor/`) with `pii-redactor` CLI entry point.

```
src/pii_redactor/
  config.py       — PII_REDACTION_MAP, MODELS, GUARDRAILS_TAG_MAP, Guardrail ID
  language.py     — detect_language(), use_guardrails(), normalize_language()
  chunking.py     — chunk_text() — paragraph-boundary splitting
  guardrails.py   — redact_with_guardrails() — Bedrock Guardrails ApplyGuardrail API
  llm.py          — redact_with_bedrock() — Bedrock Converse API (LLM fallback)
  processor.py    — process_file() — orchestration: detect → route → chunk → redact
  cli.py          — main() — argparse CLI entry point
```

## Key Patterns — Follow These

1. **Data-driven PII config**: All PII types defined in `PII_REDACTION_MAP` in `config.py`. Never hardcode PII categories elsewhere.

2. **Guardrails tag mapping**: `GUARDRAILS_TAG_MAP` in `config.py` maps Guardrails `{TYPE}` placeholders to our `[TAG]` format. Add new mappings here when Guardrails adds PII types.

3. **Dual-engine routing**: `use_guardrails()` in `language.py` decides the engine. Guardrails for supported languages, LLM for zh-TW and unknown languages.

4. **Retry with exponential backoff**: Both engines retry transient errors 3 times (1s/2s/4s). Botocore internal retry disabled (`max_attempts: 0`).

5. **Chunk-then-reassemble**: Large texts split by `chunk_text()` on `\n\n` boundaries, processed per-chunk, joined back.

6. **Structured logging**: Use `logging` module, never `print()` for status.

## Conventions

- Use `from __future__ import annotations` in every module
- Type hints on all function signatures
- Constants as module-level `UPPER_SNAKE_CASE` in `config.py`
- Error messages should suggest actionable fixes
- CLI flags follow GNU conventions
- Tests in `tests/` using pytest

## Guardrail Configuration

- **Guardrail ID**: Configurable via `PII_GUARDRAIL_ID` env var (default: `gep9e0nbn3yl`)
- **Version**: Configurable via `PII_GUARDRAIL_VERSION` env var (default: `1`)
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
