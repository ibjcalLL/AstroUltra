# AstroUltra

AstroTrinity Ultra is a cross-platform Kivy guest application with an optional FastAPI backend.

## Project status
The repository currently includes local guest numerology calculations, an administrator API, and a customer account API foundation. The Kivy guest interface is not yet connected to customer sign-in. Subscription billing, premium entitlements, and the complete commercial product experience remain future work.

## Backend setup
Install backend dependencies:
```bash
python -m pip install -r requirements.txt
```
Configure administrator credentials and SMTP as described in docs/AUTHENTICATION.md. Configure the separate ASTRO_CUSTOMER_OTP_PEPPER secret as described in docs/CUSTOMER_ACCOUNTS.md. Start the API:
```bash
ASTROTRINITY_SERVER=1 python astrotrinity.py
```
Do not expose the API publicly without HTTPS termination, network controls, and protected runtime secrets. See docs/SECURITY.md.

## Platform app
Install Kivy separately for desktop/Android development and run:
```bash
python astrotrinity.py
```

## Documentation
- Administrator authentication: docs/AUTHENTICATION.md
- Customer accounts API: docs/CUSTOMER_ACCOUNTS.md
- Security baseline: docs/SECURITY.md

## Customer profile and administration (Stage 3)

Customer profile fields are available through `/customer/profile`. The super-admin API provides customer search, status management, session revocation, and a customer-management audit feed. See `docs/CUSTOMER_ACCOUNTS.md` for endpoint details. These APIs are backend foundations; the Kivy screens and delegated staff accounts are not yet implemented.


## Customer app interface (Stage 4)

The Kivy app now connects to customer registration, email verification, sign-in, profile, and logout APIs. Set `ASTRO_API_BASE_URL` to a public HTTPS API origin for deployed use. Customer access tokens remain in memory and are not persisted. See `docs/CUSTOMER_ACCOUNTS.md` for current scope and limitations.


## Account lifecycle (Stage 5)

Customer sign-in now links to password recovery and signed-in users can request permanent account deletion after confirming their current password. Password reset invalidates active sessions. See `docs/CUSTOMER_ACCOUNTS.md` for endpoint behavior and data-retention considerations.


## Paid access foundation (Stage 6)

A Razorpay-backed one-time premium access flow is available as a backend foundation: server-priced checkout orders, server-side payment verification, signed webhook intake, event deduplication, refund revocation for full refunds, and time-limited entitlements. Plans are fixed-duration passes, not auto-renewing subscriptions. See `docs/CUSTOMER_ACCOUNTS.md` for required environment configuration and production limitations.


## Stage 7: administrator-controlled Razorpay activation

The super-admin API exposes `GET /admin/billing/razorpay` and `POST /admin/billing/razorpay/activation`. The activation switch is off by default, and customer checkout is blocked until an administrator enables it after configuration checks pass. The admin status response reports whether the Key ID, API secret, webhook secret and plan prices are configured; it never returns secret values.

Razorpay credentials remain backend runtime secrets (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`) and must not be entered into the mobile app or committed to Git. Test/live mode is inferred from the Key ID prefix. Enabling live payments requires an explicit admin confirmation that Razorpay has approved the merchant and verified the settlement bank account. AstroUltra does not collect or store bank-account numbers, IFSC codes, internet-banking credentials, OTPs or payment-card data. The bank account is managed only in the Razorpay merchant dashboard.


## Stage 9: in-app Razorpay payment controls

The authenticated Admin Dashboard now includes a payment settings screen. It can refresh gateway readiness, enable test checkout, explicitly attest merchant and settlement-bank verification before enabling live checkout, and disable customer checkout. The UI displays only configuration-presence flags and plan readiness; it never displays provider secrets or bank details. The server remains authoritative and rejects activation when required configuration is missing. This is a control surface, not a substitute for Razorpay merchant onboarding or live payment testing.


## Stage 10: in-app customer administration

The authenticated Admin Dashboard includes customer search by email/display name, status filters, account detail review, suspend/reactivate actions, and customer-session revocation. High-impact account actions require a second confirmation inside the app. The client uses the existing super-admin-protected API; no customer passwords, OTPs, or session tokens are displayed. Suspension revokes active sessions server-side. This is an initial operational customer console, not a complete support/ticketing or privacy-request system.


## Stage 11: Destini Designer multilingual astrology assistant

Destini Designer is the in-app astrology FAQ assistant with English, Bengali and Hindi interaction modes. Its initial curated knowledge base contains 200 FAQ intents across 20 popular astrology topics, each with localized question phrasings and answers. It runs locally without an external AI API key and offers related question suggestions.

Questions the assistant cannot confidently answer are stored in a local review queue. An authenticated administrator can open **Destini Designer · FAQ training**, review a pending question, provide question and answer text in all three languages, and approve it into the local custom FAQ library. Pending questions are not automatically treated as facts. The current training library is device-local and is not yet synchronized across user devices or a hosted backend.

Astrology responses are traditional interpretations for reflection, not guaranteed predictions. The bot does not provide medical diagnosis, legal advice, or financial recommendations. See docs/DESTINI_DESIGNER.md.


## Stage 12: Cloud Destini Designer and Yantra/Mantra remedy navigation

Signed-in customers can use Destini Designer's server-side conversational AI through `POST /destini/chat`. Conversation history is stored centrally per customer account and can be restored on another device after sign-in. The approved FAQ knowledge base is seeded from the 200 multilingual entries and is shared across all app clients connected to the same backend database.

Configure the AI provider only on the backend:
- `DESTINI_LLM_API_KEY`: provider API key (secret; never commit or put in the app).
- `DESTINI_LLM_MODEL`: provider model identifier.
- `DESTINI_LLM_BASE_URL`: optional HTTPS OpenAI-compatible chat-completions endpoint; defaults to the OpenAI API endpoint.
- `DESTINI_DB_PATH`: optional path for the shared Destini SQLite database; defaults to `ASTRO_DATA_DIR/destini_cloud.db`.

Until the provider key and model are configured, cloud chat returns a clear service-unavailable response. Guest mode continues to use the built-in local FAQ. The administrator can review the shared unanswered-question queue under Admin Dashboard → Destini Designer · FAQ training, approve a multilingual FAQ or reject the submission. Only approved entries are added to shared knowledge. Customers can export their Destini conversations and submitted questions as JSON, delete individual conversations, and request account deletion; account deletion purges that customer's Destini conversations and pending questions. Deploy the API and shared database on persistent protected storage; do not use per-instance ephemeral storage if customers need cross-device synchronization.

The app now keeps **Yantra Remedy** and **Mantra Remedy** shortcuts in distinct colors in the global header and footer on every screen. These pages describe traditional practices without promising guaranteed outcomes or replacing professional care.


## Wellness, Yoga and Meditation Dashboard

Signed-in customers can create personal Yoga, meditation, meditation-music and mantra timing reminders. Each reminder stores the customer's chosen 24-hour time, IANA timezone, weekdays and session duration. The wellness dashboard synchronizes schedules through the authenticated backend and supports reminder deletion. The app checks due reminders while it is running in the foreground; Android notification delivery depends on OS notification permission and device power settings. This first release does not claim guaranteed background alarms when the app is force-stopped.

Customers can save an HTTPS meditation-music link and open it through their selected provider; AstroUltra does not host or redistribute music. Customers can also submit a preferred Yoga or meditation consultation date/time. Requests are stored as pending; the Admin dashboard provides a review queue to confirm or decline availability. Submitting a request is not a confirmed appointment.

Wellness data is stored in the backend database configured by `WELLNESS_DB_PATH` (defaults to `ASTRO_DATA_DIR/wellness.db`) and is purged when the customer deletes their account. Use persistent shared storage for multi-instance deployments.


## Stage 15: native Android wellness reminders

Android builds include a native AlarmManager receiver for recurring Yoga, meditation, music and mantra reminders. Schedules are copied from the signed-in customer's wellness dashboard into private app preferences, then handled on-device so the API does not need to be polled at reminder time. The receiver reschedules weekly reminders after delivery and after device boot/time/time-zone changes. Notifications include a 10-minute snooze action. The app requests Android notification permission and provides a route to exact-alarm settings; when exact-alarm access is unavailable Android uses its inexact idle-capable fallback. Android may still defer inexact alarms, and a force-stop prevents delivery until the app is launched again. Real-device testing is required before claiming guaranteed delivery.


## Stage 16: Explore your Curiosity

A separate **Explore your Curiosity** dashboard introduces **Indian Folk and Regional Myths and Beliefs**. The starter collection has 25 entries across five genres: Sacred & Divine Legends; Love, Heroism & Epic Tales; Spirits & Supernatural Lore; Nature, Origins & Sacred Places; and Festivals, Rituals & Beliefs. The app displays five entries per page with genre filters and Previous/Next navigation. It is available from Home and the signed-in customer dashboard, and browsing works offline without sign-in. Descriptions are intentionally brief and identify regional context; folklore is presented as cultural tradition rather than verified supernatural fact. See docs/FOLK_MYTHS_EXPLORER.md.


## Stage 17: searchable folklore library and moderated content publishing

The **Explore your Curiosity** catalogue now supports offline text search and region/state filtering while retaining five stories per page and the five genre categories. The backend adds a persistent SQLite content library with public published-story endpoints and authenticated administrator endpoints for creating, editing, publishing, unpublishing and deleting entries.

New stories are saved as drafts and are not visible to public readers until an administrator publishes them. The admin workspace includes a draft-entry form and publish/unpublish controls. Content supports English, Bengali and Hindi title/description fields; public API clients select `language=en|bn|hi`, with English fallback when a translation is not supplied.

Configure `FOLK_MYTHS_DB_PATH` to a persistent shared database file in production (or use the protected `ASTRO_DATA_DIR` default). Back up this database separately from source control. The starter catalogue is seeded once when the CMS database is first initialized. Public APIs expose published entries only; all editorial operations require the existing Admin password + email OTP session.

See `docs/FOLKLORE_LIBRARY_CMS.md` for API routes, data fields, operational notes and editorial safeguards.


## Stage 18: cloud-connected folklore reader

The mobile **Explore your Curiosity** screen now attempts to load the published catalogue from the public `/folk/stories` API using the configured `ASTRO_API_BASE_URL` (or the API address already used by a signed-in session). It sends search, region, genre, page and reader-language filters to the server. If the cloud service is not configured or reachable, the 25-entry offline starter catalogue remains available.

Story titles open a dedicated detail screen. Readers can switch between English, Bengali and Hindi from both the catalogue and detail view. The public detail endpoint returns localized display fields and falls back to English for untranslated content. Public reader calls do not require a customer login.

Set `ASTRO_API_BASE_URL` to the production HTTPS API endpoint to enable cloud reading for guest and signed-in users. The backend must use durable shared storage for editorial content; publishing a draft makes it available to all clients on their next catalogue refresh. This stage does not auto-translate stories: administrators must supply and review Bengali/Hindi translations.
