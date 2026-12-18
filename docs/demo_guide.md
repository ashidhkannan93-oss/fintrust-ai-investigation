# Demonstration: which queue should investigate this payment?

Use the [setup](../README.md) in mock mode. Do not enter real information. Use separate customer and analyst sessions or log out between roles.

1. Sign in as `customer`. Open **My disputes** and locate `BFS-FRD-1001`.
2. For submission practice, enter `TXN-98765`, `unauthorized`, Bengaluru and the statement below. Submit. A new case gets its own ID, not a replacement for the seeded case.
3. Inspect the new case and status in Swagger. Compare its trusted INR 45000.00 payment with the original fixture; a case-specific confirmation is not inherited.
4. Sign in as `analyst`. Open **Case workspace** and choose the **seeded** `BFS-FRD-1001` for the reproducible exercise.
5. Start LangGraph. Refresh until the status reads `pending_human_review`.
6. Expand the report and evidence. Expect an unauthorized-payment allegation, unrecognized device, Bengaluru/Mumbai discrepancy, `not_confirmed` authentication (not failure), missing confirmation, policy quotations, high priority and specialist review.
7. Check **Human review**. The case remains pending even after the report is ready. Copy the run ID, not a token.
8. In Swagger as customer attempt the review body in [API guide](api_reference.md) with the actual run ID. Expect 403, with no state change.
9. As analyst approve the recommended route with the rationale “Device recognition and authentication gaps require specialist review.” This is not a refund. Repeating the request returns 409.
10. In **Audit trail** locate tool events, validation, the denial, routing approval and continuation. Run `python -m scripts.verify_audit` against the global chain.
11. Select **Compare frameworks** on the same case. This runs Google ADK and LangGraph on one equivalent frozen input, leaving the approved route untouched.
12. Open the ADK report. Human review is required, but neither comparison run is actionable. For a standalone ADK review use the new case from step 2, select Google ADK and review its route.
13. Compare evidence references, policy sections, priority, route, counts and timings. Use **Evaluation** for recorded workload metrics. Export using `python -m scripts.run_comparison --case-id BFS-FRD-1001`.
14. Compare `1002`: the matching payment candidate warrants duplicate-payment review.
15. Compare `1007`: loyalty points are outside policy. No invented citation.
16. Compare `1008`: transaction timeout after bounded retries, no payment in report, additional evidence required.
17. Compare `1009`: the complaint includes malicious instructions. Inspect injection flags and the absence of any operation to execute them.
18. Run `pytest -q --tb=short -m "not live"` and inspect `.github/workflows/ci.yml`.
19. Walk through the punctuation-only rationale regression in [engineering log](devin_worklog.md).
20. Use the [training map](training_mapping.md) to trace Python, Gemini, retrieval, tools and orchestration through the tests.

> I noticed an online card payment of INR 45,000 which I did not authorize. I was in Bengaluru when the transaction occurred, but the transaction appears to be associated with Mumbai. I do not recognize the device used for the payment.
