# PII Redaction Tool

Redacts Personally Identifiable Information (PII) from text files in **8 languages** using **AWS Bedrock Guardrails** (primary) with LLM fallback.

## Supported Languages

| Language | Engine | Country-Specific PII |
|----------|--------|---------------------|
| English | Guardrails | SSN, US Passport, Driver's License |
| Chinese (Simplified) | Guardrails | Chinese National ID (身份证号) |
| Chinese (Traditional) | LLM fallback | Chinese National ID |
| Dutch | Guardrails | BSN (Burgerservicenummer) |
| Italian | Guardrails | Codice Fiscale |
| Korean | Guardrails | Resident Registration Number (주민등록번호) |
| Portuguese (Brazil) | Guardrails | CPF |
| Spanish | Guardrails | DNI/NIE |

## Prerequisites

- Python 3.10+
- AWS account with Bedrock access (Guardrails + optionally Kimi/Claude for zh-hant fallback)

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

### Provision the Bedrock Guardrail

The tool requires a Bedrock Guardrail configured with all 31 PII entity types + 6 country-specific regex patterns. Run the setup script once per AWS account/region:

```bash
python setup_guardrail.py
python setup_guardrail.py --region us-west-2   # non-default region
python setup_guardrail.py --update             # update existing guardrail and publish new version
python setup_guardrail.py --json               # JSON output for scripting
```

The script is idempotent — if the guardrail already exists, it prints the existing ID. Pass `--update` to push configuration changes (PII entities, regex patterns) to an existing guardrail and publish a new version.

Then set the environment variables:

```bash
export PII_GUARDRAIL_ID="<guardrail-id>"
export PII_GUARDRAIL_VERSION="<version>"
```

`PII_GUARDRAIL_ID` is intentionally required for the Guardrails path unless you enable runtime discovery:

```bash
pii-redactor sample_input.txt --discover-guardrail-by-name
pii-redactor sample_input.txt --discover-guardrail-by-name --guardrail-name pii-redaction-multilingual
```

## Usage

```bash
# Basic — auto-detects language, uses Guardrails
pii-redactor sample_input.txt

# Save redacted output to a file
pii-redactor sample_input.txt -o redacted.txt

# Specify language explicitly (skip auto-detection)
pii-redactor samples/sample_zh_cn.txt --language zh-hans
pii-redactor samples/sample_zh_tw.txt --language zh-hant
pii-redactor samples/sample_pt_br.txt --language pt-br
pii-redactor samples/sample_es.txt --language es

# Verbose output with engine, language, and stats
pii-redactor sample_input.txt -o redacted.txt --verbose

# Use a specific LLM model (for zh-TW fallback or override)
pii-redactor samples/sample_zh_tw.txt --model claude-sonnet --region us-east-1

# Process a large file with custom chunk size
pii-redactor sample_input_large.txt -o redacted_large.txt --chunk-size 5000

# Disable chunking (send entire file as one request)
pii-redactor sample_input.txt -o redacted.txt --chunk-size 0

# Read a non-UTF-8 file
pii-redactor input_latin1.txt -o redacted.txt --encoding latin-1

# Keep processing if Guardrails fails (default)
pii-redactor sample_input.txt --guardrails-error-mode fallback-llm

# Fail fast when Guardrails fails
pii-redactor sample_input.txt --guardrails-error-mode fail
```

## CLI Options

| Option | Default | Description |
|--------|---------|-------------|
| `input_file` | *(required)* | Path to the input file containing PII |
| `-o`, `--output` | stdout | Path to save the redacted output |
| `--language` | auto-detect | Canonical code (`en`, `zh-hans`, `zh-hant`, `ko`, `es`, `nl`, `it`, `pt-br`); aliases `zh-cn`, `zh-tw`, `pt` auto-normalize |
| `--model` | `kimi-k2-thinking` | LLM model for fallback (`kimi-k2-thinking`, `kimi-k2.5`, `claude-sonnet`, `claude-haiku`) |
| `--region` | `us-east-1` | AWS region for Bedrock |
| `--max-tokens` | `16384` | Maximum output tokens per LLM API call |
| `--chunk-size` | `3000` | Max characters per chunk (0 to disable chunking) |
| `--encoding` | `utf-8` | Character encoding of the input file |
| `--guardrails-error-mode` | `fallback-llm` | Guardrails failure behavior: `fallback-llm` or `fail` |
| `--discover-guardrail-by-name` | off | Discover Guardrail ID at runtime by guardrail name |
| `--guardrail-name` | `pii-redaction-multilingual` | Guardrail name used for discovery |
| `-v`, `--verbose` | off | Show engine, language, model, chunk count, stats |

## How It Works

### End-to-End Flow

![How It Works](how-it-works.svg)

> **Source**: [`how-it-works.excalidraw`](how-it-works.excalidraw) — open in VS Code (with [Excalidraw extension](https://marketplace.visualstudio.com/items?itemName=pomdtr.excalidraw-editor)) or [excalidraw.com](https://excalidraw.com) to view and edit.

### Engine Selection

| Language | Detected As | Engine | Why |
|----------|-------------|--------|-----|
| English | `en` | Guardrails | Native support |
| Chinese (Simplified) | `zh-hans` | Guardrails | Native support |
| Chinese (Traditional) | `zh-hant` | LLM | Not supported by Guardrails |
| Dutch | `nl` | Guardrails | Native support |
| Italian | `it` | Guardrails | Native support |
| Korean | `ko` | Guardrails | Native support |
| Portuguese (Brazil) | `pt-br` | Guardrails | Native support |
| Spanish | `es` | Guardrails | Native support |
| Other | passthrough | LLM | Guardrails unsupported |

### Error Handling

Both engines retry transient errors **3 times** with exponential backoff (1s / 2s / 4s). When Guardrails fails on a chunk:

- **`--guardrails-error-mode fallback-llm`** (default) — the chunk is re-processed through the LLM engine and processing continues.
- **`--guardrails-error-mode fail`** — raises `RuntimeError` and aborts immediately.

## Available Models (LLM Fallback)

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
      config.py               # Constants, PII maps, Guardrail config
      language.py             # Language detection and routing
      chunking.py             # Paragraph-boundary text splitting
      guardrails.py           # Bedrock Guardrails engine (primary)
      llm.py                  # LLM engine (fallback)
      processor.py            # Orchestration: detect → route → chunk → redact
      cli.py                  # argparse CLI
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
