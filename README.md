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

# Verbose output with stats
python pii_redactor.py sample_input.txt -o redacted.txt --verbose
```

## Available Models

| Key | Model ID | Notes |
|-----|----------|-------|
| `kimi-k2-thinking` (default) | `moonshot.kimi-k2-thinking` | 1T-param MoE reasoning model |
| `kimi-k2.5` | `moonshotai.kimi-k2.5` | Newer, supports image input |

## PII Types Detected

- Full names
- Email addresses
- Phone numbers
- Social Security Numbers (SSN)
- Credit card numbers
- Bank account / routing numbers
- Physical addresses
- Dates of birth
- Passport numbers
- Driver's license numbers
- IP addresses
- Usernames and passwords / credentials
- Medical record numbers

## Redaction Placeholders

Each PII type is replaced with a bracketed label:

| PII | Replaced with |
|-----|---------------|
| Name | `[NAME]` |
| Email | `[EMAIL]` |
| Phone | `[PHONE]` |
| SSN | `[SSN]` |
| Credit card | `[CREDIT_CARD]` |
| Bank account | `[BANK_ACCOUNT]` |
| Address | `[ADDRESS]` |
| Date of birth | `[DOB]` |
| Passport | `[PASSPORT]` |
| Driver's license | `[DRIVERS_LICENSE]` |
| IP address | `[IP_ADDRESS]` |
| Credential | `[CREDENTIAL]` |
| Medical record | `[MEDICAL_RECORD]` |

## Example

**Input (`sample_input.txt`):**
```
Customer: John Doe, john.doe@example.com, SSN: 123-45-6789
```

**Output:**
```
Customer: [NAME], [EMAIL], SSN: [SSN]
```
