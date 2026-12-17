"""Deterministic fixtures shared by the scoring tests (ported from ScoringFixtures.java)."""

PAYMENT_V1 = """\
# Payment Service Design
The Payment Service implements /payments.
It returns payment_intent_id and payment_status.
Clients must send an idempotency_key with every request.
Refunds are issued through /refunds and the settlement job runs nightly.
Retries use exponential backoff with a maximum of five attempts.
"""

# One misspelled word. Nothing else changes.
PAYMENT_TYPO_FIX = PAYMENT_V1.replace("exponential", "exponetial")

# Formatting only: emphasis, extra blank lines, bullet markers.
PAYMENT_COSMETIC = """\
# Payment Service Design

The **Payment Service** implements `/payments`.

It returns payment_intent_id and payment_status.
Clients must send an idempotency_key with every request.
Refunds are issued through /refunds and the settlement job runs nightly.
Retries use exponential backoff with a maximum of five attempts.
"""

# The contract is rewritten: new endpoint, new fields, new auth.
PAYMENT_REWRITE = """\
# Payment Service Design
The Payment Service now exposes /v2/charges instead of the old endpoint.
Responses carry charge_id and charge_state, and authorization_token replaces
idempotency_key. Clients authenticate with signed requests and webhook callbacks
report asynchronous capture results through /webhooks.
"""

QA_PLAN = """\
QA validates Payment Service behavior.
Tests cover /payments, payment_intent_id, payment_status, and idempotency_key.
"""

UNRELATED_DOC = """\
The onboarding handbook describes laptop setup, badge access and the first
week schedule for new engineers joining the platform organisation.
"""
