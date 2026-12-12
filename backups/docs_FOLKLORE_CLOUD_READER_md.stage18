# Cloud folklore reader

## Mobile reader
The Explore your Curiosity catalogue uses the public cloud endpoints when an API base URL is configured. It forwards search text, region, selected genre, page and language to the backend. It keeps the offline 25-story starter catalogue available when the cloud cannot be reached.

- Catalogue: `GET /folk/stories?search=&region=&state=&genre=&language=en&page=1&page_size=5`
- Detail: `GET /folk/stories/{story_id}?language=en`

The reader supports `en`, `bn` and `hi` in the catalogue and detail screen. Missing translations fall back to English. No sign-in is required for published content.

## Admin publishing to readers
New stories remain drafts. After an administrator publishes a story in the existing CMS, the public API includes it on the next reader refresh. The reader does not cache drafts and does not expose editorial endpoints.

## Configuration and limitations
Set `ASTRO_API_BASE_URL` to the public HTTPS API host. A signed-in session reuses its configured API client. A guest uses the environment-provided API base. If neither is available, the offline starter collection remains usable.

This is language selection, not machine translation. Editors must provide Bengali and Hindi translations and review them before publication. The story-detail view currently displays the CMS short description and cultural context; long-form chapter content, citations, source attribution and illustrations require a future content-schema/editor upgrade.
