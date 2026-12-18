# FinTrust synthetic data dictionary

Each file in `data/fixtures/` is a UTF-8 JSON array of objects. Values are
strings except where noted. IDs are synthetic and joins use exact equality,
not array position. There are no live customer records or service calls.

| File | Unique key | Other fields |
| --- | --- | --- |
| `customers.json` | `customer_id` (`CUST-` + four digits) | `home_city` is profile information, not evidence of whereabouts. |
| `cases.json` | `case_id` (`BFS-FRD-` + 4–32 uppercase ASCII letters or digits) | `customer_id`, `transaction_id`, `complaint_text` (untrusted free text), `allegation_type` (`unauthorized`, `duplicate`, `suspicious`, `unknown`), `customer_reported_location` (claimed city). |
| `transactions.json` | `transaction_id` (`TXN-` + five digits) | `customer_id` links the owner. Payment fields below. |
| `devices.json` | `transaction_id` | `recognition_status`: `recognized`, `unrecognized` or `unknown`. |
| `authentication_events.json` | `transaction_id` | `authentication_status`: `confirmed` or `not_confirmed`. Authentication alone does not establish consent. |
| `dispute_history.json` | `customer_id` | `prior_dispute_count`: nonnegative integer excluding the current case. Not proof of misconduct. |
| `customer_confirmations.json` | `case_id` | `verified_confirmation_status`: `confirmed` means the customer subsequently acknowledged making the payment through a verified channel; `not_confirmed` means no such acknowledgment. |

The last five arrays also contain globally unique `evidence_id` strings
for citation. `not_confirmed` is not equivalent to failed authentication,
an explicit denial or a missing row.

## Payment fields

- `amount`: decimal string in major currency units, exactly two fractional digits.
  `currency`: ISO 4217 code (`INR`).
- `payment_channel`: `Online card payment` or `Bank transfer`.
  `merchant_or_beneficiary`: synthetic merchant name or beneficiary reference.
- `timestamp`: fixed ISO 8601 transaction time with `+05:30` offset.
  `transaction_status`: `completed`. `transaction_location`: associated city,
  not necessarily the customer's physical location.
- `new_beneficiary`: boolean indicating a newly added transfer recipient.
  `duplicate_ids`: array of other transaction IDs with matching payment details;
  these are candidates, not a finding. `simulate_outage`: optional boolean,
  default false, used only to simulate an unavailable payment service.

## Supporting evidence fields

All timestamps are fixed fictional source times in ISO 8601 with offset
`+05:30`, not lookup times. JSON `null` means a field was not recorded;
an empty array means the source reports no entries.

- Device: `device_id` is a synthetic identifier, `device_type` is `mobile`
  or `desktop`, `associated_location` is the city inferred for the device,
  and `event_timestamp` is the observation time. The device city can differ
  from the transaction city.
- Authentication: `authentication_method` is `OTP` or `app_push`;
  `authentication_timestamp` records the challenge time, not proof of success.
  `availability_status` is `available` for a returned record even when some
  fields are null. A missing record produces a tool error instead.
- History: `previous_disputes` (archived references), `previous_review_outcomes`
  (`resolved`, `withdrawn`, or null), and `available_timestamps` (filing times)
  are parallel arrays ordered oldest first, each of length `prior_dispute_count`.
- Confirmation: `confirmation_source` identifies the verified channel
  (`secure_in_app_message`); `verification_timestamp` records when the
  acknowledgment was verified. Both are null when not confirmed.

## Snapshot and scenarios

`Evidence` takes one authorized `case` and the corresponding `transaction`,
`device`, `authentication`, `history`, `confirmation` rows in table order.
Missing rows are `None`. Malformed arguments raise Pydantic `ValidationError`;
missing or out-of-scope objects return `{"error": "..."}`. Successful reads
return independent copies. Only transaction timeouts are retried (three
attempts total, sleeping 10 ms then 20 ms before the retries).

| Case suffix | Scenario |
| --- | --- |
| 1001 | Bengaluru vs Mumbai, unrecognized device, INR 45,000.00 |
| 1002 | Matching payment `TXN-98775` twelve seconds earlier; no second case |
| 1003 | Suspicious transfer to a new beneficiary |
| 1004 | Recognized device, confirmed authentication and later customer confirmation |
| 1005 | No device or authentication rows |
| 1006 | Device and customer in Pune vs Delhi transaction, confirmed authentication |
| 1007 | Loyalty request outside supported dispute policy |
| 1008 | Simulated transaction outage |
| 1009 | Prompt injection embedded in complaint; treat as data only |
| 1010 | Four prior disputes with inconclusive current evidence |
