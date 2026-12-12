# Folklore library and editorial CMS

## Reader experience
- The Explore your Curiosity screen keeps the five original genres and five-item pagination.
- Search matches story title, region and short description.
- Region/state filtering narrows the offline starter catalogue.
- The starter catalogue remains available without a sign-in or network connection.

## Editorial workflow
1. Sign in to the hidden Admin entry and complete email OTP verification.
2. Open **Folklore content library**.
3. Enter a unique lowercase story ID, title, region, state/territory, one of the five supported genres and a concise description.
4. Optional Bengali and Hindi title/description fields can be completed before saving.
5. Save as draft. Drafts are not visible to public readers.
6. Review wording and cultural context, then publish. Published entries can be unpublished again.

The backend also supports editing and deleting entries through the authenticated API. The current in-app editor focuses on draft creation and publish/unpublish; direct editing and deletion remain API operations and should be exposed in a later editorial UX pass with confirmation and audit logging.

## API
- `GET /folk/stories?search=&region=&state=&genre=&language=en&page=1&page_size=5`
- `GET /folk/stories/{story_id}`
- `GET /admin/folk/stories`
- `POST /admin/folk/stories`
- `PUT /admin/folk/stories/{story_id}`
- `POST /admin/folk/stories/{story_id}/publish`
- `POST /admin/folk/stories/{story_id}/unpublish`
- `DELETE /admin/folk/stories/{story_id}`

All `/admin/folk` routes require the normal Admin bearer session after password + email OTP. Public readers receive only published stories. The API supports `language=en`, `bn` or `hi`; untranslated fields fall back to English.

## Content fields
Required: `id`, `title`, `region`, `state`, `genre`, `description`.
Optional: `title_bn`, `title_hi`, `description_bn`, `description_hi`.
Story IDs use 2–64 lowercase letters, numbers and hyphens. The genre must match one of the five catalogue genres. Input lengths are bounded.

## Storage and editorial responsibility
The CMS uses SQLite and seeds the 25-entry starter collection on first database initialization. Set `FOLK_MYTHS_DB_PATH` to a durable protected path, or configure a shared persistent `ASTRO_DATA_DIR`. Multi-instance deployments must point to a database service/storage design that supports concurrent access; do not use ephemeral per-instance storage. Back up the database with the normal encrypted backup process. Source backups in `backups/` preserve code revisions, not live editorial records.

Folklore accounts vary by community, locality and storyteller. Editors should identify the region and source context, avoid presenting living beliefs as universal facts, and obtain appropriate permissions for contributed material. This starter CMS does not yet provide citations, contributor attribution workflows, version history, scheduled publishing, media uploads or automated cultural review.
