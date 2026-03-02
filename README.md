# PII Redaction Tool

Redacts Personally Identifiable Information (PII) from text files in **8 languages** using a two-engine architecture:

- **GPT OSS Safeguard 20B** (default) — classify PII + local replace. Just works with AWS credentials.
- **AWS Bedrock Guardrails** (opt-in) — fast, deterministic, cheapest per-character at high volume.

## Supported Languages

| Language | GPT OSS Engine | Guardrails Engine |
|----------|---------------|-------------------|
| English | Yes | Yes |
| Chinese (Simplified) | Yes | Yes |
| Chinese (Traditional) | Yes | LLM fallback |
| Dutch | Yes | Yes |
| Italian | Yes | Yes |
| Korean | Yes | Yes |
| Portuguese (Brazil) | Yes | Yes |
| Spanish | Yes | Yes |

## Prerequisites

- Python 3.10+
- AWS account with Bedrock access
- For the Guardrails engine: Bedrock Guardrail provisioned via `setup_guardrail.py`

## Setup

```bash\
python3 -m venv path/to/venv
source path/to/venv/bin/activate
pip install -e . 
pip install -e '.[dev]' 
```

Configure AWS credentials (one of):

```bash
# Option 1: Environment variables
export AWS_ACCESS_KEY_ID=your_key
export AWS_SECRET_ACCESS_KEY=your_secret
export AWS_DEFAULT_REGION=us-east-1

# Option 2: AWS CLI
aws configure

# Option 3: IAM role (automatic on EC2/ECS/Lambda)
```

### Guardrails Engine Setup (optional)

Only needed if you want to use `--engine guardrails`:

```bash
python setup_guardrail.py
python setup_guardrail.py --region us-west-2   # non-default region
python setup_guardrail.py --update             # update existing guardrail
```

Then set the environment variables:

```bash
export PII_GUARDRAIL_ID="<guardrail-id>"
# Optional: pin a published version. If unset, discovery/runtime uses latest discovered or DRAFT.
export PII_GUARDRAIL_VERSION="<version>"
```

## Usage

```bash
# GPT OSS engine (default) — works out of the box
pii-redactor sample_input.txt
pii-redactor sample_input.txt -o redacted.txt --verbose

# Specify language explicitly
pii-redactor samples/sample_zh_cn.txt --language zh-hans
pii-redactor samples/sample_zh_tw.txt --language zh-hant
pii-redactor samples/sample_es.txt --language es

# GPT OSS strict/fallback controls
pii-redactor sample_input.txt --gpt-oss-error-mode fail
pii-redactor sample_input.txt --gpt-oss-error-mode fallback-llm --model claude-haiku
pii-redactor sample_input.txt --gpt-oss-match-mode text-find

# Guardrails engine — cheapest at high volume
pii-redactor sample_input.txt --engine guardrails
pii-redactor sample_input.txt --engine guardrails --discover-guardrail-by-name

# Process a large file with custom chunk size
pii-redactor sample_input_large.txt -o redacted_large.txt --chunk-size 5000

# Disable chunking
pii-redactor sample_input.txt -o redacted.txt --chunk-size 0

# Read a non-UTF-8 file
pii-redactor input_latin1.txt -o redacted.txt --encoding latin-1
```

## CLI Options

| Option | Default | Description |
|--------|---------|-------------|
| `input_file` | *(required)* | Path to the input file containing PII |
| `-o`, `--output` | stdout | Path to save the redacted output |
| `--engine` | `gpt-oss` | PII engine: `gpt-oss` or `guardrails` (also: `PII_ENGINE` env var) |
| `--language` | auto-detect | Language code (`en`, `zh-hans`, `zh-hant`, `ko`, `es`, `nl`, `it`, `pt-br`) |
| `--model` | `kimi-k2-thinking` | LLM model for guardrails engine fallback |
| `--region` | `us-east-1` | AWS region for Bedrock |
| `--max-tokens` | `16384` | Maximum output tokens per LLM API call (guardrails fallback only) |
| `--gpt-oss-max-tokens` | `4096` | Maximum output tokens for GPT OSS responses |
| `--gpt-oss-error-mode` | `fail` | GPT OSS failure behavior: `fail` (strict fail-closed) or `fallback-llm` |
| `--gpt-oss-match-mode` | `span-only` | GPT OSS replacement mode: `span-only` (validated offsets) or `text-find` (compatibility) |
| `--chunk-size` | `3000` | Max characters per chunk (0 to disable chunking) |
| `--encoding` | `utf-8` | Character encoding of the input file |
| `--guardrails-error-mode` | `fallback-llm` | Guardrails failure behavior: `fallback-llm` or `fail` |
| `--discover-guardrail-by-name` | off | Discover Guardrail ID at runtime (guardrails engine only) |
| `--guardrail-name` | `pii-redaction-multilingual` | Guardrail name for discovery |
| `-v`, `--verbose` | off | Show engine, language, model, chunk count, stats |

## How It Works

### Architecture Overview

The diagram below shows both engine pipelines side by side. The engine is selected **before processing** via `--engine` (or `PII_ENGINE` env var) — this is a configuration choice, not a runtime decision based on input data.

![PII Redaction Tool v3 — How It Works](how-it-works.svg)

> **Editable source**: [`how-it-works.excalidraw`](how-it-works.excalidraw) — open in VS Code (with [Excalidraw extension](https://marketplace.visualstudio.com/items?itemName=pomdtr.excalidraw-editor)) or [excalidraw.com](https://excalidraw.com) to view and edit.

### Engine Comparison

| Concern | GPT OSS (default) | Guardrails (opt-in) |
|---------|-------------------|---------------------|
| Setup | Just AWS credentials | Provision guardrail + set env vars |
| Languages | All 8, no routing | 7 native + LLM fallback for zh-TW |
| Cost (1B chars/mo) | ~$515 | ~$100 |
| Latency per 1K chars | 3-7s | 0.4s |
| Architecture | Classify → local replace | API does detection + replacement |

### GPT OSS Safeguard Engine (default) — Left side of diagram

```
Input → chunk_text() → GPT OSS Safeguard 20B → PiiEntity list → replacer.py → Reassemble → Output
                          (Converse API)                       (span replace by default)
```

1. **chunk_text()** — Split input on paragraph boundaries (`\n\n`), respecting `--chunk-size` (default 3000 chars).
2. **GPT OSS Safeguard 20B** — Each chunk sent via Bedrock Converse API. Returns structured JSON with spans: `{"entities": [{"type": "NAME", "text": "John", "start": 12, "end": 16}]}`.
3. **PiiEntity list** — Parsed into `PiiEntity(pii_type, matched_text, start, end)` objects with tag mapping via `GPT_OSS_TAG_MAP`.
4. **replacer.py** — In `span-only` mode (default), applies validated span replacements only. `text-find` mode is available for compatibility.
5. **Reassemble chunks** — Join redacted chunks back together.

No language detection or routing needed — the model handles all 8 languages natively.

### Guardrails Engine (opt-in) — Right side of diagram

```
Input → detect_language()/--language override → resolve_guardrail_config() + chunk_text() → Route
  ├─ use_guardrails()==True  → apply_guardrail() batch (retry per chunk on batch failure) → _remap_tags() → Reassemble
  └─ use_guardrails()==False → redact_with_bedrock()                                      → Reassemble
```

1. **detect_language() / `--language` override** — Detect dominant language (with script heuristics) or use explicit language from CLI.
2. **resolve_guardrail_config() + chunk_text()** — Resolve Guardrail ID/version (env or name discovery) and split input into chunks.
3. **Route by language** — `use_guardrails()` routes supported languages to Guardrails, and `zh-hant`/unsupported paths to LLM.
4. **Execution paths**:
   - **4a. apply_guardrail()** — Multi-content batching for Guardrails-supported languages; if batch fails and `--guardrails-error-mode=fallback-llm`, retries per chunk and falls back chunk-wise as needed.
   - **4b. redact_with_bedrock()** — LLM path for `zh-hant` and Guardrails fallback scenarios.
5. **_remap_tags() (Guardrails only)** — Converts Guardrails `{GUARDRAIL_TYPE}` placeholders to our `[TAG]` format.
6. **Reassemble chunks** — Join redacted chunks back together.

### Error Handling

All engines retry transient errors **3 times** with exponential backoff (1s / 2s / 4s).

For the GPT OSS engine:
- **`--gpt-oss-error-mode fail`** (default) — fail-closed; any API/parse/truncation error aborts with non-zero exit.
- **`--gpt-oss-error-mode fallback-llm`** — failed chunks are re-processed through the LLM engine.

For the Guardrails engine:
- **`--guardrails-error-mode fallback-llm`** (default) — batch failures retry per chunk; only failed chunks are re-processed through the LLM engine.
- **`--guardrails-error-mode fail`** — raises `RuntimeError` and aborts immediately.

## Available Models (Guardrails Engine LLM Fallback)

| Key | Model ID | Notes |
|-----|----------|-------|
| `kimi-k2-thinking` (default) | `moonshot.kimi-k2-thinking` | 1T-param MoE reasoning model |
| `kimi-k2.5` | `moonshotai.kimi-k2.5` | Newer, supports image input |
| `claude-sonnet` | `us.anthropic.claude-sonnet-4-6-v1` | Strong multilingual + CJK support |
| `claude-haiku` | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | Fast, cost-effective |

## PII Types Detected

### Universal (all languages)

| PII Category | Placeholder |
|-------------|-------------|
| Full names | `[NAME]` |
| Email addresses | `[EMAIL]` |
| Phone numbers | `[PHONE]` |
| Physical addresses | `[ADDRESS]` |
| IP addresses | `[IP_ADDRESS]` |
| URLs | `[PERSONAL_URL]` |
| Credit card numbers | `[CREDIT_CARD]` |
| Bank account numbers | `[BANK_ACCOUNT]` |
| Usernames | `[CREDENTIAL]` |
| Passwords | `[CREDENTIAL]` |
| Ages | `[AGE]` |
| SSN (US) | `[SSN]` |
| Passport numbers | `[PASSPORT]` |
| Driver's license | `[DRIVERS_LICENSE]` |
| Medical records | `[MEDICAL_RECORD]` |

### Country-Specific

| PII Category | Placeholder | Format |
|-------------|-------------|--------|
| Chinese National ID | `[CHINESE_ID]` | 18 digits (e.g., 110101199003076578) |
| Korean RRN | `[KOREAN_RRN]` | 6-7 digits (e.g., 920830-1234567) |
| Italian Codice Fiscale | `[CODICE_FISCALE]` | 16 alphanumeric (e.g., BNCGPP75L22H501X) |
| Dutch BSN | `[BSN]` | Context + 9 digits (e.g., `BSN: 123456789`) |
| Brazilian CPF | `[CPF]` | 11 digits with dots/dash (e.g., 123.456.789-09) |
| Spanish DNI/NIE | `[DNI]` | `12345678Z` or `X1234567L` |

## Project Structure

```
PII-Redaction/
  pyproject.toml              # Package config (src layout)
  setup_guardrail.py          # One-time Bedrock Guardrail provisioning
  src/
    pii_redactor/             # Main package
      __init__.py
      config.py               # Constants, engines, PII maps, model registry
      types.py                # PiiEntity dataclass, GPT OSS tag mapping
      replacer.py             # Local find-and-replace for GPT OSS entities
      gpt_oss.py              # GPT OSS Safeguard engine (default)
      language.py             # Language detection and routing
      chunking.py             # Paragraph-boundary text splitting
      guardrails.py           # Bedrock Guardrails engine (opt-in)
      llm.py                  # LLM engine (guardrails fallback)
      processor.py            # Engine routing and orchestration
      cli.py                  # argparse CLI with --engine flag
  tests/                      # Unit tests (pytest)
  samples/                    # Multilingual sample input files
```

## Running Tests

```bash
pip install -e '.[dev]'
pytest tests/ -v
```

## Example

**Input (Spanish):**
```
Cliente: Maria Garcia Lopez, correo: maria.garcia@correo.es, DNI: 12345678Z
```

**Output:**
```
Cliente: [NAME], correo: [EMAIL], DNI: [DNI]
```
