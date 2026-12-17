#!/usr/bin/env python3
"""
Builds the discovery-evaluation corpus.

Outputs (written next to this file):
  sample_corpus.sql   files + current versions + the VISIBLE graph edges
  hidden_links.csv    ground-truth links that are deliberately NOT in the graph
  corpus_files.csv    id,name for every document

Design:
  22 documents about a fictional payments platform.
  14 links are loaded into the graph (visible).
  12 links are held out (hidden) and must be recovered from text alone.
  2 documents (onboarding, marketing) are lexical distractors, unlinked.

IMPORTANT: this is a SYNTHETIC fixture written by the author of the
system. It exercises the pipeline end to end; it is not evidence of
accuracy on real documents, and thresholds must never be tuned on it.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))

DOCS = [
 # (name, document_type, description, content)
 ("Charge API Specification", "specification", "Public API for creating charges and refunds.",
"""# Charge API Specification
The public Charge API creates and manages card payments for merchants.
POST /v2/charges creates a charge. The request requires amount, currency, source_token and an idempotency_key header. The response returns charge_id and charge_state, where charge_state is one of requires_action, succeeded or failed.
POST /v2/refunds creates a refund against an existing charge_id and returns refund_id.
All calls must carry a bearer authorization_token. Rate limit responses use HTTP 429 with a retry_after_seconds header."""),

 ("Merchant Authentication Design", "design", "OAuth client credentials, tokens and scopes.",
"""# Merchant Authentication Design
Merchants authenticate with OAuth client credentials. The token endpoint /oauth/token issues an authorization_token with a token_ttl_seconds lifetime of 3600.
Each token carries scopes such as charges:write and refunds:write, which are checked on every request. Revoked tokens are published to a deny list that is cached for sixty seconds.
Service to service calls use mutual TLS instead of bearer tokens. Failed authentication attempts are counted per client_id and locked after ten failures."""),

 ("Charge Service Design", "design", "Service that authorizes and records charges.",
"""# Charge Service Design
The charge service implements the public Charge API Specification. It validates each request, checks the idempotency_key against a seven day cache, and creates a charge_id.
Before authorizing with the card network the service obtains a risk_score and a fraud_decision for the payment. Declined decisions end the flow with charge_state failed.
Every successful authorization posts a ledger_entry_id through the ledger service. The service publishes charge_state changes as events and reports the charge_error_rate metric every minute."""),

 ("Ledger Service Design", "design", "Double entry ledger for all money movements.",
"""# Ledger Service Design
The ledger records every money movement as balanced double entry postings. Each posting creates a ledger_entry_id inside a journal identified by journal_id.
Journals are append only and immutable. Corrections are made with reversing entries, never by editing a posted row. Account balances are derived from the sum of postings and cached in account_balance for fast reads.
The ledger exposes /internal/postings to the charge and refund services and stores everything in the ledger_entries table."""),

 ("Refund Service Design", "design", "Refund approval and reversal flow.",
"""# Refund Service Design
The refund service handles POST /v2/refunds. A refund is allowed for refund_window_days after the original charge_id was captured, and can be partial or full.
Each approved refund creates a refund_id and posts reversing entries to the ledger service so that the balanced journals stay consistent. Refunds above a configured amount need manual approval.
Failures are retried with backoff and surface to merchants through the refund_state field."""),

 ("Fraud Scoring Design", "design", "Real time risk evaluation of payment attempts.",
"""# Fraud Scoring Design
The fraud engine evaluates each payment attempt in under fifty milliseconds. Inputs include device signals, velocity counters and the card country.
The engine returns a risk_score between 0 and 1 and a fraud_decision of allow, review or block. Scores above the review threshold route the payment to an analyst queue.
Rule changes are versioned with a model_version tag so that decisions can be reproduced during disputes."""),

 ("Webhook Delivery Design", "design", "Signed, retried event delivery to merchants.",
"""# Webhook Delivery Design
Merchants subscribe to events at /webhooks. Each delivery has a webhook_event_id and an HMAC signature computed with the merchant signing_secret.
Deliveries are retried with exponential retry_backoff for up to three days and are marked failed afterwards. Events are emitted when the charge service changes a charge_state, and delivery order is not guaranteed.
Merchants should deduplicate by webhook_event_id."""),

 ("Notification Service Design", "design", "Receipts and alerts to cardholders.",
"""# Notification Service Design
The notification service sends receipts and failure alerts to cardholders by email and SMS. Messages are rendered from a template_id and a locale.
It consumes events from webhook delivery and sends a receipt when a charge becomes succeeded. SMS is only used for high value payments and requires prior consent stored on the customer record.
Delivery attempts are logged with provider response codes."""),

 ("Reconciliation Job Design", "design", "Nightly matching of bank files to internal records.",
"""# Reconciliation Job Design
A nightly job compares bank settlement files with internal records. Each file is assigned a settlement_batch_id and parsed into rows.
Rows are matched against the ledger service by amount and reference. Unmatched rows are written to the settlement_exceptions table and reported to finance the next morning.
The job reads the ledger_entries table with a read replica so that it never blocks posting."""),

 ("Platform Database Schema", "schema", "Core relational schema.",
"""# Platform Database Schema
The core PostgreSQL schema holds the tables charges, refunds, ledger_entries, webhook_events and settlement_exceptions.
The charges table stores charge_id, amount, currency and charge_state. The ledger_entries table stores ledger_entry_id, journal_id, account_id and a signed amount, and is partitioned by month.
All tables use UUID primary keys and a created_at timestamp. Foreign keys are enforced for refunds and ledger_entries."""),

 ("Data Retention Policy", "policy", "How long personal and financial data is kept.",
"""# Data Retention Policy
Personal data is deleted ninety days after an account closes, controlled by retention_days. Card numbers are never stored and tokens are purged with the customer record.
Financial records follow a different rule. Posted accounting records must be kept for seven years and cannot be changed or deleted, even when the customer asks for erasure. Only the personal fields attached to them are anonymised.
The platform database tables are reviewed each quarter against this policy."""),

 ("Rate Limiting Design", "design", "Per merchant request limits.",
"""# Rate Limiting Design
Limits are applied per merchant using a token bucket. The default is requests_per_minute 600, with a burst allowance of one hundred calls.
When a bucket is empty the request is rejected with HTTP 429 and a retry_after_seconds value. Higher tiers are configured per client_id and take effect within five minutes.
Counters live in a shared cache and are enforced at the API gateway before traffic reaches any backend service."""),

 ("API Gateway Design", "design", "Edge routing, token validation and logging.",
"""# API Gateway Design
The gateway terminates TLS and routes /v2/* traffic to the charge and refund services. It validates the authorization_token on every call against the merchant authentication design before forwarding.
Request and response bodies are logged with sensitive fields masked. Each request gets a correlation_id that is passed to downstream services. Throttled calls are answered with HTTP 429 and a retry_after_seconds header.
The routes follow the Charge API Specification, and any new public route must be added there first."""),

 ("Mobile SDK Specification", "specification", "iOS and Android client libraries.",
"""# Mobile SDK Specification
The iOS and Android SDKs wrap the public charge endpoints. The SDK generates an idempotency_key per attempt and retries network failures safely.
When a charge returns charge_state requires_action the SDK opens the issuer challenge screen and polls until the state is succeeded or failed. Offline attempts are queued for up to ten minutes.
The SDK follows the Charge API Specification and adds no fields of its own."""),

 ("Web Checkout Design", "design", "Hosted checkout page.",
"""# Web Checkout Design
The hosted checkout page collects card details in an iframe and submits the payment to the public charge endpoints. Strong customer authentication is handled in a redirect that returns to the merchant.
The page reads the final charge_state and shows success, retry or failure screens. Double clicks are protected by reusing the same idempotency_key.
The contract it relies on is described in the Charge API Specification."""),

 ("Observability Runbook", "runbook", "Dashboards and alerts.",
"""# Observability Runbook
Dashboards track request latency, queue depth and the charge_error_rate metric for the charge service. An alert fires when charge_error_rate stays above two percent for five minutes, or when p99 latency exceeds eight hundred milliseconds.
On call engineers acknowledge pages within ten minutes and link the alert to the incident ticket. Logs are searchable by correlation_id."""),

 ("Release Deployment Runbook", "runbook", "Staged rollout and rollback.",
"""# Release Deployment Runbook
Releases roll out in three stages: one canary pod, ten percent of traffic, then everything. Each stage waits for healthy readiness checks.
Database migrations for the ledger tables run before the new charge service version starts, and are written to be backward compatible so a rollback never needs a restore. Feature flags are flipped only after the full rollout completes.
Rollback is a single command that redeploys the previous image."""),

 ("Incident Response Playbook", "runbook", "Severity levels, paging and review.",
"""# Incident Response Playbook
Incidents are classified from severity one to severity four. Severity one pages the incident commander immediately and opens a shared channel.
First responders check the Observability Runbook for dashboards and alert definitions, then decide whether to roll back using the steps in the Release Deployment Runbook. Customer communication goes out within thirty minutes for severity one.
A written review is due within five working days."""),

 ("Payments QA Test Plan", "test_plan", "Contract, webhook and regression coverage.",
"""# Payments QA Test Plan
Contract tests call POST /v2/charges and check charge_id, charge_state and idempotency_key replay behaviour against the Charge API Specification.
Webhook tests verify the signature header and that each webhook_event_id is delivered at least once. Refund tests cover partial and full refunds.
Regression runs execute nightly and before every release."""),

 ("Security Review Checklist", "checklist", "Controls reviewed before release.",
"""# Security Review Checklist
Reviewers confirm that every webhook consumer verifies the HMAC signature and that the signing_secret can be rotated without downtime. Secrets are stored in the vault, never in configuration files.
Access tokens must be scoped to the minimum set, and the authorization_token lifetime must stay below one hour. Tokens used for refunds need the refunds:write scope.
Findings are tracked until closed and reviewed again at each major release."""),

 # --- distractors: share vocabulary, no real dependency ---
 ("Employee Onboarding Guide", "guide", "First week for new employees.",
"""# Employee Onboarding Guide
New engineers receive a laptop, a badge and accounts for email and chat on day one. Access tokens for the build system are requested through the service desk and expire after thirty days.
The first week includes security awareness training, a tour of the office and meetings with the team lead. Questions about payroll go to the people operations team.
Remote employees receive equipment by courier."""),

 ("Marketing Site Content Plan", "plan", "Public website content.",
"""# Marketing Site Content Plan
The marketing site explains pricing, features and customer stories for online payments. Each landing page has a headline, a short checkout flow illustration and a call to action.
Copy is reviewed by legal for claims about fees and settlement times. Case studies are refreshed every quarter and page speed is measured with a lighthouse score.
The blog publishes two articles per month."""),
]

NAME_TO_N = {name: i + 1 for i, (name, *_rest) in enumerate(DOCS)}
assert len(NAME_TO_N) == len(DOCS), "duplicate document names in corpus"

# Names used by db/002_seed.sql. A corpus document with the same name would be
# indistinguishable by name and breaks name-keyed analysis.
SEED_NAMES = {"API Specification", "Authentication Design", "Payment Service Design",
              "Checkout Service Design", "Mobile Client Specification", "Database Schema",
              "QA Test Plan", "Deployment Runbook"}
assert not (set(NAME_TO_N) & SEED_NAMES), set(NAME_TO_N) & SEED_NAMES

def fid(n): return f"11000000-0000-0000-0000-{n:012d}"
def vid(n): return f"21000000-0000-0000-0000-{n:012d}"
def rid(n): return f"31000000-0000-0000-0000-{n:012d}"

# source -> target (source depends on / references target)
VISIBLE = [
 ("Charge Service Design", "Charge API Specification", "depends_on", 0.97, "Charge service implements the documented Charge API."),
 ("Charge Service Design", "Ledger Service Design", "depends_on", 0.95, "Every authorization posts to the ledger."),
 ("Refund Service Design", "Ledger Service Design", "depends_on", 0.95, "Refunds post reversing ledger entries."),
 ("Ledger Service Design", "Platform Database Schema", "depends_on", 0.93, "Ledger persists to the ledger_entries table."),
 ("API Gateway Design", "Merchant Authentication Design", "depends_on", 0.96, "Gateway validates tokens issued by authentication."),
 ("Mobile SDK Specification", "Charge API Specification", "depends_on", 0.97, "SDK wraps the public charge endpoints."),
 ("Payments QA Test Plan", "Charge API Specification", "depends_on", 0.95, "Contract tests run against the API specification."),
 ("Release Deployment Runbook", "Charge Service Design", "depends_on", 0.90, "Rollout procedure for the charge service."),
 ("Webhook Delivery Design", "Charge Service Design", "depends_on", 0.92, "Events originate from charge state changes."),
 ("Incident Response Playbook", "Release Deployment Runbook", "references", 0.85, "Rollback steps live in the deployment runbook."),
 ("Reconciliation Job Design", "Ledger Service Design", "depends_on", 0.93, "Bank rows are matched against the ledger."),
 ("Web Checkout Design", "Charge API Specification", "depends_on", 0.96, "Checkout submits to the public charge endpoints."),
 ("Notification Service Design", "Webhook Delivery Design", "depends_on", 0.90, "Receipts are triggered by delivered events."),
 ("Data Retention Policy", "Platform Database Schema", "references", 0.88, "Policy is reviewed against the database tables."),
]

# held out: must be rediscovered from text. hint is the AUTHOR's note on
# how each link is expressed in the text; it is never used for scoring.
HIDDEN = [
 ("Charge Service Design", "Fraud Scoring Design", "depends_on", "shared identifiers: risk_score, fraud_decision"),
 ("Refund Service Design", "Charge API Specification", "depends_on", "shared identifiers: /v2/refunds, refund_id"),
 ("API Gateway Design", "Charge API Specification", "depends_on", "explicit mention by title"),
 ("Rate Limiting Design", "API Gateway Design", "references", "explicit mention: 'API gateway'; shared retry_after_seconds"),
 ("Observability Runbook", "Charge Service Design", "references", "shared identifier charge_error_rate; mention 'charge service'"),
 ("Security Review Checklist", "Webhook Delivery Design", "references", "shared identifier: signing_secret"),
 ("Security Review Checklist", "Merchant Authentication Design", "references", "shared identifiers: authorization_token, refunds:write"),
 ("Reconciliation Job Design", "Platform Database Schema", "depends_on", "shared identifiers: ledger_entries, settlement_exceptions"),
 ("Payments QA Test Plan", "Webhook Delivery Design", "references", "shared identifier: webhook_event_id"),
 ("Incident Response Playbook", "Observability Runbook", "references", "explicit mention by title"),
 ("Data Retention Policy", "Ledger Service Design", "references", "semantic only: immutable accounting records, no shared identifiers"),
 ("Web Checkout Design", "Mobile SDK Specification", "references", "shared behaviour: charge_state, idempotency_key; no title mention"),
]

def q(text): return "$doc$" + text + "$doc$"

def main():
    lines = []
    lines.append("-- Generated by eval/build_corpus.py. SYNTHETIC evaluation corpus.")
    lines.append("-- 22 documents, 14 visible graph edges. The 12 hidden links are in")
    lines.append("-- hidden_links.csv and are NOT loaded into the graph.")
    lines.append("BEGIN;")
    lines.append("INSERT INTO files (id, name, description, document_type) VALUES")
    lines.append(",\n".join(
        f"('{fid(i+1)}', {q(n)}, {q(d)}, {q(t)})" for i, (n, t, d, c) in enumerate(DOCS)) + ";")
    lines.append("INSERT INTO file_versions (id, file_id, version_number, content, content_hash, is_current) VALUES")
    lines.append(",\n".join(
        f"('{vid(i+1)}', '{fid(i+1)}', 1, {q(c)}, 'sha-corpus-{i+1:02d}', TRUE)"
        for i, (n, t, d, c) in enumerate(DOCS)) + ";")
    lines.append("INSERT INTO file_relationships (id, source_file_id, target_file_id, relationship_type, confidence, evidence) VALUES")
    lines.append(",\n".join(
        f"('{rid(k+1)}', '{fid(NAME_TO_N[s])}', '{fid(NAME_TO_N[t])}', '{typ}', {conf}, {q(ev)})"
        for k, (s, t, typ, conf, ev) in enumerate(VISIBLE)) + ";")
    lines.append("COMMIT;")
    with open(os.path.join(HERE, "sample_corpus.sql"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    with open(os.path.join(HERE, "hidden_links.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["source", "target", "relationship_type", "author_hint"])
        for s, t, typ, hint in HIDDEN:
            w.writerow([s, t, typ, hint])

    with open(os.path.join(HERE, "corpus_files.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "name"])
        for i, (n, *_r) in enumerate(DOCS):
            w.writerow([fid(i + 1), n])

    # sanity: no hidden link duplicates a visible one, all names resolve
    vis = {frozenset((s, t)) for s, t, *_ in VISIBLE}
    for s, t, *_ in HIDDEN:
        assert s in NAME_TO_N and t in NAME_TO_N, (s, t)
        assert frozenset((s, t)) not in vis, f"hidden duplicates visible: {s} / {t}"
    print(f"{len(DOCS)} docs, {len(VISIBLE)} visible edges, {len(HIDDEN)} hidden links")

if __name__ == "__main__":
    main()
