# Recover Gemini Batch analysis results

- **Status** Complete
- **Started** 2026-11-21

- [x] Diagnose the rejected outputs using the existing provider job and the saved checkpoint.
- [x] Send the provider's explicit structured response schema and bound output tokens. Preserve job identifiers and safe counts when responses fail validation.
- [x] Recover usable results from the completed provider job without submitting another paid request.
- [x] Verify retry compatibility, verify the changelog locally, and archive the recovery.

Google completed all 25 requests in the original batch. Thirteen reached the output limit and twelve returned malformed analysis. Six windows were recoverable and validated against their original transcript windows, bringing the saved total to 27 of 46. The local worker has the updated request format for the remaining 19 windows.

Passed 43 focused backend tests and four frontend changelog tests. The Gemini SDK accepted the schema, and the local changelog rendered the new entry. The user's next Retry generation will be the first live submission using the updated request format.
