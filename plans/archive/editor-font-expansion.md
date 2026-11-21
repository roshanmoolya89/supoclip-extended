# Plan: Editor Font Expansion (Montserrat-Variable-wght)

- **Status**: Completed
- **Created**: 2026-11-18
- **Owner**: Agent
- **Target Branch**: main

## 1. Context & Objectives
Clips rendered with the `misfitz_campaign` template use `Montserrat-Variable-wght` for animated captions and brand styling. However, the clip studio / editor previously only recognized a fixed set of four fonts (`TikTokSans-Regular`, `TikTokSans-Bold`, `Poppins-ExtraBold`, `THEBOLDFONT`) in `CaptionStyle.font`.

As a result:
1. When opening a `misfitz_campaign` clip in the editor, `initial_caption_style` in `editor_service.py` could not match `Montserrat-Variable-wght` against `EDITOR_FONTS` and fell back to `TikTokSans-Regular`.
2. The canvas preview did not match the generated or rendered output for misfitz clips.
3. The editor inspector dropdown did not provide Montserrat as a selectable caption font.
4. Saving or validating an `EditDocument` with `captions.font = "Montserrat-Variable-wght"` failed schema validation.

This task expands `CaptionStyle.font` across backend and frontend to support `Montserrat-Variable-wght`, integrates it into the editor inspector dropdown, and verifies font loading, canvas preview, and render pipeline consistency.

## 2. Requirements & Scope
- [x] Add `"Montserrat-Variable-wght"` to `CaptionStyle.font` Literal in `backend/src/editor_document.py`.
- [x] Add `"Montserrat-Variable-wght"` to `FONTS` in `backend/src/services/ai_edit_service.py`.
- [x] Ensure `initial_caption_style` preserves `font: "Montserrat-Variable-wght"` when a task uses `caption_template: "misfitz_campaign"`.
- [x] Add `"Montserrat-Variable-wght"` to `CaptionStyle["font"]` union type in `frontend/src/lib/editor/document.ts`.
- [x] Add Montserrat option (`Montserrat-Variable-wght`) to `Inspector` font dropdown in `frontend/src/components/editor/inspector.tsx`.
- [x] Verify font loading and rendering in canvas via `loadEditorFont` and ASS subtitle generation via `write_ass`.
- [x] Add comprehensive automated tests (unit tests in backend and frontend).

## 3. Architecture & Technical Design
- **Backend Schema (`CaptionStyle`)**:
  - `font: Literal["TikTokSans-Regular", "TikTokSans-Bold", "Poppins-ExtraBold", "THEBOLDFONT", "Montserrat-Variable-wght"] = "Poppins-ExtraBold"`
  - `EDITOR_FONTS = set(get_args(CaptionStyle.model_fields["font"].annotation))` in `editor_service.py` dynamically inherits `Montserrat-Variable-wght`.
  - `write_ass(path, doc, width, height)` passes `font_family=style.font` down to `build_assemblyai_ass_subtitles` which matches `backend/fonts/Montserrat-Variable-wght.ttf`.
- **Frontend Type & Components**:
  - `document.ts`: `CaptionStyle.font` type union includes `"Montserrat-Variable-wght"`.
  - `inspector.tsx`: `<SelectItem value="Montserrat-Variable-wght">Montserrat</SelectItem>`.
  - `render.ts`: `loadEditorFont("Montserrat-Variable-wght")` requests `/api/fonts/Montserrat-Variable-wght`, which fetches `Montserrat-Variable-wght.ttf` from the backend font registry.

## 4. Implementation Steps
- [x] Step 1: Update backend `CaptionStyle` in `backend/src/editor_document.py` and `FONTS` in `backend/src/services/ai_edit_service.py`.
- [x] Step 2: Update frontend `CaptionStyle` in `frontend/src/lib/editor/document.ts` and dropdown in `frontend/src/components/editor/inspector.tsx`.
- [x] Step 3: Add backend tests in `test_editor_service.py`, `test_editor_document.py`, and `test_ai_edit.py`.
- [x] Step 4: Add frontend tests verifying font support in `document.test.ts` or `render-text.test.ts`.
- [x] Step 5: Verify type checks (`pnpm exec tsc --noEmit`), lint, and run backend + frontend test suites.

## 5. Verification & Testing
- [x] Backend unit tests: `pytest backend/tests/unit/test_editor_service.py backend/tests/unit/test_editor_document.py backend/tests/unit/test_ai_edit.py` (86 passed).
- [x] Frontend unit & type checks: `pnpm exec tsc --noEmit` (0 errors) and `vitest run src/lib/editor src/components/editor` (73 passed).
- [x] Full quality check: `make check` (eslint + typecheck clean).
- [x] Changelog verification: `vitest run src/lib/changelog.test.ts` (4 passed).

## 6. Changelog & Documentation
- [x] Update `CHANGELOG.md` with user-visible improvements under `## 2026-11-18`.
