# PII Redaction Tool

Redacts Personally Identifiable Information (PII) from text files using **AWS Bedrock Kimi K2**.

## Prerequisites

- Python 3.10+
- AWS account with Bedrock access
- Kimi K2 model enabled in your AWS Bedrock console (Model Access → request access)

## Setup

```bash
pip install -r requirements.txt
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

## Usage

```bash
# Print redacted output to stdout
python pii_redactor.py sample_input.txt

# Save redacted output to a file
python pii_redactor.py sample_input.txt -o redacted.txt

# Use a specific model and region
python pii_redactor.py sample_input.txt --model kimi-k2.5 --region us-west-2

# Verbose output with model details and stats
python pii_redactor.py sample_input.txt -o redacted.txt --verbose

# Process a large file with custom chunk size
python pii_redactor.py sample_input_large.txt -o redacted_large.txt --chunk-size 5000

# Disable chunking (send entire file as one request)
python pii_redactor.py sample_input.txt -o redacted.txt --chunk-size 0

# Read a non-UTF-8 file
python pii_redactor.py input_latin1.txt -o redacted.txt --encoding latin-1

# Increase max output tokens for large chunks
python pii_redactor.py sample_input.txt -o redacted.txt --max-tokens 24576
```

## CLI Options

| Option | Default | Description |
|--------|---------|-------------|
| `input_file` | *(required)* | Path to the input file containing PII |
| `-o`, `--output` | stdout | Path to save the redacted output |
| `--model` | `kimi-k2-thinking` | Model to use (`kimi-k2-thinking` or `kimi-k2.5`) |
| `--region` | `us-east-1` | AWS region for Bedrock |
| `--max-tokens` | `16384` | Maximum output tokens per API call |
| `--chunk-size` | `3000` | Max characters per chunk (0 to disable chunking) |
| `--encoding` | `utf-8` | Character encoding of the input file |
| `-v`, `--verbose` | off | Show debug details (model, region, chunk count, stats) |

## Available Models

| Key | Model ID | Notes |
|-----|----------|-------|
| `kimi-k2-thinking` (default) | `moonshot.kimi-k2-thinking` | 1T-param MoE reasoning model |
| `kimi-k2.5` | `moonshotai.kimi-k2.5` | Newer, supports image input |

## Large File Handling

Files are automatically split into chunks on paragraph boundaries (double newlines) before being sent to the model. Each chunk is processed as a separate API call and the results are reassembled. This prevents hitting the model's context window or output token limits.

- Default chunk size is 3000 characters — tune with `--chunk-size`
- Set `--chunk-size 0` to disable chunking and send the entire file in one call
- Each chunk gets independent retry logic (up to 3 retries with exponential backoff)
- If a chunk's output is truncated, the tool raises an error instead of returning incomplete results

## Retry Behavior

Transient API errors are retried automatically with exponential backoff (1s, 2s, 4s delays):

- **Retried**: `ThrottlingException`, `TooManyRequestsException`, `ServiceUnavailableException`, `InternalServerException`, `ModelTimeoutException`, `ReadTimeoutError`, `ConnectionError`
- **Not retried**: `AccessDeniedException`, `ValidationException`, `NoCredentialsError`, and other non-transient errors

## PII Types Detected

| PII Category | Placeholder |
|-------------|-------------|
| Full names | `[NAME]` |
| Email addresses | `[EMAIL]` |
| Phone numbers | `[PHONE]` |
| Social Security Numbers (SSN) | `[SSN]` |
| Credit card numbers | `[CREDIT_CARD]` |
| Bank account numbers | `[BANK_ACCOUNT]` |
| Physical addresses | `[ADDRESS]` |
| Dates of birth | `[DOB]` |
| Passport numbers | `[PASSPORT]` |
| Driver's license numbers | `[DRIVERS_LICENSE]` |
| IP addresses | `[IP_ADDRESS]` |
| URLs containing personal info | `[PERSONAL_URL]` |
| Medical record numbers | `[MEDICAL_RECORD]` |
| Usernames and passwords | `[CREDENTIAL]` |

## Example

**Input (`sample_input.txt`):**
```
Customer: John Doe, john.doe@example.com, SSN: 123-45-6789
```

**Output:**
```
Customer: [NAME], [EMAIL], SSN: [SSN]
```
