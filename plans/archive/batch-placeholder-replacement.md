# Batch placeholder replacement

## Goal

Let users replace unresolved mention placeholders across all selected clips and connected accounts in the Review & Publish Clips dialog.

## Implementation

- Collect distinct mention placeholders from the selected publish rows.
- Show one replacement input per placeholder and an explicit apply action.
- Replace all occurrences in selected rows' titles and captions so existing publish validation recognizes them as resolved.
- Add localized copy and focused UI coverage.
- Record the user-visible change in the changelog.

## Verification status

- Tests and lint were not run in this implementation pass.
- Manually reviewed the state updates and confirmed replacements use the existing placeholder matcher, so publish validation reflects the edited rows.
