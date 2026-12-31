# Claims intake desk

Read an insurance claim, check it, and send only the doubtful ones to a person. It runs on AWS, uses Claude to read, and lets plain code decide.

You can clone this repo, build the whole system in your own AWS account with Terraform, send a claim through it, and remove everything again.

- [Why this project exists](#why-this-project-exists)
- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [What is in this repo](#what-is-in-this-repo)
- [Before you start](#before-you-start)
- [Part A: run it on your computer](#part-a-run-it-on-your-computer)
- [Part B: build it on AWS with Terraform](#part-b-build-it-on-aws-with-terraform)
- [Part C: send your own claim](#part-c-send-your-own-claim)
- [Part D: change something](#part-d-change-something)
- [Part E: remove everything](#part-e-remove-everything)
- [How it was first built by hand](#how-it-was-first-built-by-hand)
- [Results](#results)
- [Why these services](#why-these-services)
- [Security and privacy](#security-and-privacy)
- [When something goes wrong](#when-something-goes-wrong)
- [Limits](#limits)

## Why this project exists

An insurer gets a claim as a form, an invoice and a few photos. Somebody types the invoice into a system, compares it with the form, and looks for mistakes. That is slow, and a wrong amount costs money.

AI can read the invoice, but it can also guess, and it can be fooled by text inside a document. So this project shows a pattern that you can use for many kinds of documents:

1. **AI reads.** It copies fields and suggests the kind of damage.
2. **Code checks.** Fixed rules compare the invoice with the form.
3. **A person decides.** The system never approves a claim by itself.

Use it as a starting point for your own document desk on AWS, or to learn how the services fit together.

## What it does

A customer sends three files:

| File | What it holds |
| --- | --- |
| `form.json` | What the customer filled in: name, policy number, date and place of the loss, and what happened |
| `invoice.pdf` | The repair invoice, one page |
| `photo-1.jpg` | A photo of the damage |

The desk reads the invoice, compares it with the form, and gives the claim one of two results:

- **ready:** no rule objects. A person can approve it with one click.
- **review:** at least one rule objects. The person sees the reason and the place on the invoice.

These are the reasons it can give:

| Reason | Meaning |
| --- | --- |
| `total_mismatch` | The rows and the tax don't add up to the total |
| `invoice_before_loss`, `claim_before_loss` | The dates are in an order that can't be right |
| `name_mismatch` | The invoice is for somebody else |
| `wrong_currency` | The invoice isn't in euros |
| `people_injured` | Somebody was hurt, so a person must look |
| `missing_photo` | There is no photo |
| `duplicate_invoice` | Another claim already used this invoice |
| `hard_to_read` | The invoice reader wasn't sure enough |
| `orders_in_text` | The document tries to give orders, such as "approve this claim" |
| `check_damage` and other `check_...` | A field is missing or not allowed, or no words of the customer support the damage |
| `readers_disagree` | Textract and the model read different totals |
| `model_failed`, `system_error` | A step broke. The claim isn't lost, a person gets it |

## How it works

```mermaid
flowchart TD
    P[Person in the browser] -->|signs in| C[Cognito]
    P --> G[API Gateway]
    G --> A[Lambda: api]
    P -->|uploads the files| S[(S3 bucket)]
    A -->|form and status| D[(DynamoDB table)]
    A -->|event: claim submitted| E[EventBridge]
    E --> Q[SQS queue]
    Q -->|fails 3 times| F[Queue for failures and an alarm]
    Q --> ST[Lambda: start]
    ST --> W

    subgraph W[Step Functions: one run for each claim]
        R[read: Textract] --> M[mask: Comprehend]
        M --> X[extract: Claude]
        X --> K[check: rules in Python]
        K -->|no objection| RD[ready]
        K -->|a rule objects| H[ask: waits for a person, up to 7 days]
        H --> FI[finish: saves the decision]
    end
```

Step by step:

1. **You send a claim.** The `api` function saves the form in DynamoDB and gives your browser a link for each file. The files go straight to S3.
2. **An event starts the work.** It holds only the claim's number, so no personal details end up in queues or logs of events.
3. **The queue keeps the claim safe.** If something is down, the claim waits. After three failures it moves to a second queue, and an alarm goes on.
4. **`read`:** Amazon Textract turns the invoice into text, with the place and the confidence of each line.
5. **`mask`:** Amazon Comprehend finds personal details. Code replaces them with words like `PERSON_1`, and keeps the real ones in a separate file.
6. **`extract`:** Claude gets the masked text and returns the fields and the damage. This function has no permission to open the file with the real names.
7. **`check`:** code puts the names back and runs every rule.
8. **`ask` and `finish`:** if a rule objects, the workflow stops and waits for a person. The decision is saved with that person's name.

### How the parts are linked

- **The claim's number links everything.** The files are in S3 under `uploads/<number>/`, the results under `work/<number>/`, and the form and status in DynamoDB under the same number.
- **Each step leaves a file, and the next step reads it:** `read.json`, `masked.json` and `names.json`, `extract.json`, `result.json`.
- **One zip, eight functions.** Terraform uploads the same `build/claims.zip` eight times. Only the entry point and the permissions differ.
- **One setting changes the model.** `MODEL_PROVIDER` decides who reads, and the rest of the code doesn't notice.

## What is in this repo

```text
claims-intake-desk/
├── app/                 the Python code
├── infra/               scripts and JSON files for AWS
│   └── terraform/       the whole system as code
├── web/index.html       the page, one file with no framework
├── packs/               30 invented claims to try
├── answers/             the right answer for each of the 30
├── tests/               103 tests that need no AWS account
├── .githooks/           stops a commit that holds a key
├── .env.example         the settings for your computer
├── requirements.txt     Python packages for the app
└── requirements-dev.txt Python packages for AWS and the tests
```

**`app/`, the code:**

| File | What it does |
| --- | --- |
| `schema.py` | The shape of a claim: which fields there are and what they may hold |
| `damage.py` | The damage questions as a tree. Each answer decides the next list |
| `rules.py` | The business rules |
| `reading.py` | Reads a claim from a folder on your computer |
| `masking.py`, `privacy.py` | Cover personal details and put them back. `privacy.py` asks Comprehend |
| `model.py` | One door for all models: `claude`, `pattern` or `off` |
| `claude_model.py` | The call to Claude |
| `pipeline.py` | One claim from start to finish, on your computer |
| `textract.py`, `places.py` | Read the invoice on AWS, and find where each value stands |
| `store.py` | Everything that is saved in S3 and DynamoDB |
| `handlers.py` | The Lambda functions of the workflow |
| `api.py` | The Lambda function behind the page |
| `submit.py` | Sends a claim from the command line |
| `run_local.py`, `score.py`, `held_out.py` | Run the claims on your computer and compare them with the right answers |
| `collect.py`, `export.py` | Score a run on AWS, and write the results as a table |

**`infra/terraform/`, the system as code:**

| File | What it builds |
| --- | --- |
| `main.tf` | The versions, the AWS account, and the word that every name starts with |
| `storage.tf` | The S3 bucket and the DynamoDB table |
| `workflow.tf` | EventBridge, the two queues and the Step Functions workflow |
| `signin.tf` | The API's address and the Cognito sign-in |
| `roles.tf` | One role for each function, with only the permissions it needs |
| `functions.tf` | The eight Lambda functions and their logs |
| `api.tf` | The page's addresses, each checked for a sign-in |
| `watch.tf` | The dashboard, the alarm and the data checks |

**`infra/`, used by Terraform and by you:**

| File | What it does |
| --- | --- |
| `package.sh` | Packs the code and its libraries into `build/claims.zip` |
| `names.sh` | Sets the AWS sign-in, the region and your account number in this Terminal window |
| `make-user.sh` | Makes a person who may sign in, and asks for the password without storing it |
| `workflow.json` | The steps of the workflow. Terraform reads it |
| `dashboard.json`, `quality-rules.txt`, `glue-table.json` | The dashboard and the data checks. Terraform reads them |
| `quality.sql` | The same data checks as a query for Athena |
| The other `.json` files and `fill.sh` | From the version built by hand. Terraform still uses the `trust-` files and `glue-policy.json` |

## Before you start

You need:

- **A Mac or Linux computer** with Python 3.13 or newer, Git and `zip`.
- **An AWS account of your own.** Use an admin user, not root, and not a company account.
- **A Claude API key** from the [Claude Console](https://platform.claude.com). You can do Part A without one.

On a Mac with [Homebrew](https://brew.sh), this installs the tools:

```bash
brew install awscli gitleaks
brew tap hashicorp/tap
brew install hashicorp/tap/terraform
```

- **awscli:** talks to AWS. It must be version 2.32 or newer, because older ones don't know `aws login`.
- **gitleaks:** looks for keys before each commit.
- **terraform:** builds the system. It must be version 1.10 or newer.

**What it costs:** an idle copy costs almost nothing. You pay for what you use: Textract, about one US cent for each invoice, is the biggest part, and Claude Haiku cost $0.0124 for 30 claims in our test. Prices change, so check them on the AWS and Claude pages, and set a small budget with an alert in AWS Billing first.

## Part A: run it on your computer

This part needs no AWS account, and it's free without a Claude key.

### 1. Get the code

```bash
git clone https://github.com/swatantra109/claims-intake-desk.git
cd claims-intake-desk
git config core.hooksPath .githooks
```

The last line switches on the check for keys. Git doesn't copy this setting, so everybody sets it after a clone.

### 2. Install the Python packages

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

A venv is a private place for this project's packages. Run the `source` line again in each new Terminal window.

### 3. Run the tests

```bash
pytest -q
```

**You should see** `103 passed`. The tests use a pretend AWS, so they cost nothing.

### 4. Run the 30 claims with no AI

```bash
MODEL_PROVIDER=pattern python -m app.run_local
python -m app.score
```

`pattern` reads with fixed patterns. It's the baseline: AI has to be better than this to be worth its price.

**You should see** `10 ready, 20 for a person`, and `Wrong claims let through 0`.

### 5. Run them with Claude

```bash
cp .env.example .env
open -e .env
```

On Linux, open `.env` in your editor instead. Put your key after `ANTHROPIC_API_KEY=` and save. Git ignores `.env`, so the key stays on your computer.

```bash
python -m app.run_local
python -m app.score
```

**You should see** far more claims as `ready`. In our run it was 19 of the 20 good ones, and still 0 wrong claims let through. Your numbers can differ a little, because a model doesn't always answer the same.

## Part B: build it on AWS with Terraform

Terraform reads the files in `infra/terraform/` and makes what they describe. You don't click anything together in the AWS console.

### 1. Sign in to AWS

```bash
aws login --profile claims
source infra/names.sh
```

- **`aws login`:** opens your browser. There is no access key to store, and the sign-in ends by itself. When it asks for a region, enter `us-east-1`.
- **`--profile claims`:** gives this sign-in its own name. Terraform looks for exactly this name.
- **`names.sh`:** sets the names for this window. Run it again in each new window.

**You should see** `Account`, your own 12-digit number and `region us-east-1`. Check the number, because everything is built there.

### 2. Give AWS your Claude key

Run this line alone. It waits: paste your key and press Enter. You won't see it on the screen.

```bash
read -r -s CLAUDE_KEY
```

Then run these:

```bash
aws ssm put-parameter --name /claims/anthropic-key --type SecureString --value "$CLAUDE_KEY"
unset CLAUDE_KEY
```

The key is now encrypted in Parameter Store, and only the function `extract` may open it. Terraform knows its name but never reads its value, because Terraform writes down everything it reads.

### 3. Pack the code

```bash
sh infra/package.sh
```

This makes `build/claims.zip`. The libraries in it are made for Lambda's computers and not for yours. Do this before Terraform, which needs the zip.

### 4. Get Terraform ready

```bash
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform validate
```

- **`init`:** downloads the part of Terraform that knows AWS. It's several hundred megabytes, and you need it once.
- **`validate`:** looks for typing mistakes without asking AWS.

### 5. Look first, then build

```bash
terraform -chdir=infra/terraform apply
```

`apply` shows its plan first and waits. **You should see** `Plan: 69 to add, 0 to change, 0 to destroy.` Then type `yes`.

At the end it prints three values: `bucket_name`, `page_address` and `people_id`. If it stops in the middle, read the error, repair the cause and run `apply` again. It goes on with what is missing.

Every name starts with `claims2`, because the first version, built by hand, was called `claims`. To use another word, add `-var name=yourword` to every `plan`, `apply` and `destroy`, and use your word in the commands below.

### 6. Make a person who may sign in

```bash
bash infra/make-user.sh handler1
```

It asks for a password twice and shows nothing while you type. You choose your own new password at the first sign-in.

### 7. Send a claim through

```bash
BUCKET=claims2-$ACCOUNT TABLE=claims2 EVENT_SOURCE=claims2.form python -m app.submit claim-001
BUCKET=claims2-$ACCOUNT TABLE=claims2 EVENT_SOURCE=claims2.form python -m app.submit claim-024
```

The three words in front tell the program to use the `claims2` system, for this one command. Send each of these claims only once, because sending it again sets its status back while the old run still waits.

Now open the page:

```bash
open "$(terraform -chdir=infra/terraform output -raw page_address)"
```

On Linux, use `xdg-open` in place of `open`. Sign in as `handler1` and wait about a minute, then press **Refresh**.

**You should see** `claim-001` as `ready`, and `claim-024` as `review` with the reason `invoice_before_loss`. Open claim-024, look at the dates, and return it.

You now have the whole system running.

## Part C: send your own claim

On the page, choose the three files and press **Send claim**. Any folder in `packs/` works as an example.

For your own claim, write a `form.json` like this:

```json
{
  "policyholder": {
    "first_name": "Ravi",
    "last_name": "Menon",
    "address": "4 Harbour Road, Eastport",
    "email": "ravi.menon@example.com"
  },
  "policy_number": "PL-20401",
  "third_parties": [],
  "claim_date": "2026-10-03",
  "loss_at": "2026-10-02T09:07:00",
  "place": "Market Square, Eastport",
  "people_injured": 0,
  "description": "A pipe burst behind the kitchen wall."
}
```

- **The name must be the same as on the invoice.** Otherwise you get `name_mismatch`.
- **`third_parties`:** up to four other people, each with a first and last name.
- **`description`:** what happened, in the customer's own words. The damage must be supported by these words.
- **The invoice:** a PDF with one page, in English and in euros. **The photo:** a JPG.

Please use invented data only.

## Part D: change something

| You want to | Change this | Then run |
| --- | --- | --- |
| Add or change a rule | `app/rules.py`, and a test in `tests/test_rules.py` | `pytest -q`, `sh infra/package.sh`, `apply` |
| Add a kind of damage | The tree in `app/damage.py` | The same |
| Accept another currency | `HOME_CURRENCY` in `app/rules.py` | The same |
| Use another Claude model | `MODEL_ID` in `infra/terraform/functions.tf` | `apply` |
| Switch the AI off | `MODEL_PROVIDER = "off"` in `functions.tf` | `apply`. Every new claim goes to a person |

`apply` means `terraform -chdir=infra/terraform apply`. It changes only what is different. After a change to the model, the prompt or a rule, run the 30 claims and `app.score` again, and compare the numbers before you use it.

## Part E: remove everything

```bash
terraform -chdir=infra/terraform destroy
aws ssm delete-parameter --name /claims/anthropic-key
```

**You should see** 69 parts to destroy. Read the names, then type `yes`. This also deletes the claims and the files in the bucket, and it can't be undone.

Terraform keeps its memory in `infra/terraform/terraform.tfstate`. Never delete that file while the system exists, and never put it on GitHub. `.gitignore` already leaves it out.

## How it was first built by hand

The first version was built one service at a time with the AWS command line, to understand each part. **You don't need to do this.** Terraform now does all of it:

| By hand, in this order | Now in |
| --- | --- |
| A private S3 bucket that deletes files after 30 days | `storage.tf` |
| Reading an invoice with Textract, masking with Comprehend | `app/`, with permissions in `roles.tf` |
| A DynamoDB table for forms and status | `storage.tf` |
| The Claude key in Parameter Store | Still by hand, so that the key never gets into Terraform's file |
| Roles, the zip and the Lambda functions | `roles.tf`, `functions.tf` |
| The Step Functions workflow | `workflow.tf` |
| The event, the queue and the queue for failures | `workflow.tf` |
| The API, the sign-in and the page | `signin.tf`, `api.tf` |
| The user | `make-user.sh`, so that no password gets into Terraform's file |
| The dashboard, the alarm, tracing and the data checks | `watch.tf`, `functions.tf`, `workflow.tf` |

The Terraform version is also a little stricter. Each function has its own role, where seven of them shared one before, and the bucket refuses connections without encryption.

## Results

30 invented claims: 20 good ones and 10 with something wrong. One run each, on 31 December 2026.

| | Patterns, no AI | Claude Haiku 5.5 | Claude Opus 5.6 | Haiku on AWS |
| --- | --- | --- | --- | --- |
| Fields and damage read right | 77.0% | 95.9% | 96.7% | 95.9% |
| Good claims that need no correction | 10 of 20 | 19 of 20 | 20 of 20 | 19 of 20 |
| Bad claims caught, with the right reason | 10 of 10 | 10 of 10 | 10 of 10 | 10 of 10 |
| **Wrong claims let through** | **0** | **0** | **0** | **0** |
| Model cost for all 30 | $0 | $0.0120 | $0.3524 | $0.0124 |

The model in use is Haiku. It let nothing through either, and it costs about 29 times less than Opus.

## Why these services

| Choice | Why | When I would choose something else |
| --- | --- | --- |
| Step Functions, not an AI agent | The steps are always the same, and it can wait days for a person | The next step depends on what was found |
| SQS in front of the workflow | Claims wait safely when something is down | The order of the messages matters: Kinesis |
| Textract and a model, not a model alone | Textract gives a confidence and a place for each value | A test shows no difference |
| Comprehend before the model | The model doesn't need real names | The documents aren't in English or Spanish |
| DynamoDB, not Aurora | One look-up by the claim's number | Reports that join many tables |
| Parameter Store, not Secrets Manager | The Claude key can't change by itself anyway | A secret that AWS can rotate |
| Terraform, not CDK or CloudFormation | It's known in many companies, also outside AWS | A team that is only on AWS and writes Python: CDK |

## Security and privacy

- **No keys in the repo.** The hook in `.githooks/` stops a commit that holds one.
- **The model never gets the form's names, addresses, emails or policy number.** They are masked first. Masking can miss a name that stands only in the free text, and remarks about health in the description do go to the model.
- **The masked text leaves AWS,** because it goes to the Claude API.
- **Photos stay in AWS** while `SEND_PHOTOS` is `no`, because masking works on text only.
- **Everything but the empty page needs a sign-in.** Only an admin can add people.
- **The form, the files and the results are deleted after about 30 days.** Corrections that a person makes stay longer, and so does the list of invoice numbers.
- **Not built in:** more than one role for people, a customer login, and a backup of the data. A real insurer needs all three.

## When something goes wrong

| What you see | What to do |
| --- | --- |
| `aws: ... Invalid choice` after `aws login` | Your AWS command line is too old. Run `brew upgrade awscli` |
| `ExpiredToken`, or `failed to get shared config profile, claims` | Run `aws login --profile claims` again |
| Terraform can't find `build/claims.zip` | Run `sh infra/package.sh` first |
| `package.sh` can't find `python` | Run `source .venv/bin/activate` |
| `command not found: terraform` | Install it, see [Before you start](#before-you-start) |
| Every claim ends with `system_error` | Open the run in Step Functions and look at the orange step. `AuthenticationError` means that the Claude key is wrong |
| The alarm `claims2-failed` is on | Look at the log of `claims2-start`, repair the cause, then use **Start DLQ redrive** in the SQS console |
| Glue Data Quality says `maximum concurrent compute capacity ... 0` | New AWS accounts can have this limit. Everything else works without it |
| The commit stops with `gitleaks is not installed` | Run `brew install gitleaks` |

## Limits

- 30 invented claims. It was never tested with documents of real customers.
- Invoices with one page, in English and in euros.
- It checks that the customer's words are quoted, not that they really show the cause. So a wrong kind of damage can still get through to the person who approves.
- It doesn't decide whether a claim is covered by the policy, and it doesn't look for fraud.

A learning project by [swatantra109](https://github.com/swatantra109). It isn't a product, and it isn't connected to any insurer.
