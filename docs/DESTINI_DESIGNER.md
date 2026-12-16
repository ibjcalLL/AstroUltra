# Destini Designer

## Experience

Destini Designer is AstroUltra's multilingual astrology assistant. It supports English, Bengali and Hindi. The original 200 curated FAQ entries remain available for guest mode and seed the shared server knowledge base.

Signed-in customers use a server-side conversational AI service. It can handle follow-up questions, maintain conversation context, and restore conversations on another device after the same customer signs in. Conversation and approved FAQ data are held in the central Destini database configured for the API deployment.

## Backend provider configuration

Set these variables in the backend's protected environment or secret manager:

- `DESTINI_LLM_API_KEY`: provider credential; never put this in Android/Kivy code, app settings, Git or customer-visible API responses.
- `DESTINI_LLM_MODEL`: the provider's model identifier.
- `DESTINI_LLM_BASE_URL`: optional HTTPS OpenAI-compatible chat-completions URL. Defaults to the OpenAI chat-completions endpoint.
- `DESTINI_DB_PATH`: optional shared database path. Defaults to `ASTRO_DATA_DIR/destini_cloud.db`.

The provider key and model must both be configured. Without them, the API returns HTTP 503 and does not silently pretend that a local FAQ answer is a generative response. Provider requests are made only from the backend over HTTPS with a bounded timeout and response size.

Use persistent storage and a single shared database or a properly shared database service for all API instances. A separate SQLite file on each ephemeral application instance will not synchronize knowledge or conversation history between devices. For multi-instance production deployments, migrate this storage layer to a managed relational database and apply migrations before scaling.

## Cloud chat API

- `POST /destini/chat`: authenticated customer chat. Accepts `message`, `language` (`en`, `bn`, `hi`) and optional `conversation_id`.
- `GET /destini/conversations`: list the signed-in customer's recent conversations.
- `GET /destini/conversations/{conversation_id}`: restore a conversation owned by the signed-in customer.
- `DELETE /destini/conversations/{conversation_id}`: delete one conversation and its messages.
- `GET /destini/export`: download a portable JSON export of the signed-in customer's conversations, messages and submitted moderation questions.

The server scopes every conversation lookup and deletion to the authenticated customer. Requests are bounded to 4,000 characters, context is limited to recent turns, and chat requests are rate-limited per customer. Guest users can still access the local curated FAQ mode; cloud AI requires a verified signed-in account.

## Moderation and shared knowledge

Unmatched customer questions are placed in a shared moderation queue. They are not added to the knowledge base automatically. Administrators authenticate through the existing private admin OTP session and use:

- `GET /admin/destini/pending`: list pending, approved or rejected submissions.
- `POST /admin/destini/pending/{id}/review`: approve or reject a submission.
- `GET /admin/destini/knowledge`: inspect shared FAQ metadata.

Approval requires a question and answer in all three supported languages. The approved FAQ is immediately available to all signed-in users of the same backend database. Rejected questions remain out of active knowledge. Review content before approval; do not train on private, abusive, misleading or unverified submissions.

## Privacy and security

Conversation messages are stored on the backend and sent to the configured AI provider to generate replies. Choose a provider and account configuration whose data handling terms meet your privacy requirements; tell customers this in the product privacy notice before launch. Never send passwords, OTPs, bank details, card data or government identity numbers to Destini. Do not ask customers to provide such information in chat.

Customer account deletion also purges that customer's Destini messages, conversations, pending prompts and rate-limit rows. Customers can export their Destini conversation history and submitted questions as JSON, or delete individual conversations. Protect the shared database with restricted file permissions, encrypted disks/backups, access controls, monitoring and a tested retention/backup policy. For production multi-instance scale, use a managed database rather than local ephemeral storage.

## Safety

Destini presents astrology as a cultural and reflective tradition, not a scientifically guaranteed prediction method. It must not diagnose, recommend medication, provide legal advice or direct investments. It should not pressure users to buy gemstones, yantras, mantras, rituals or paid remedies, and must not promise guaranteed outcomes. Health, legal and financial matters should be referred to qualified professionals.

## Yantra and Mantra remedy navigation

The app displays differently colored **Yantra Remedy** and **Mantra Remedy** shortcuts in its persistent header and footer on every screen. Each opens an informational page explaining the traditional practice and reminding users that it is optional and not a guaranteed cure or substitute for professional support.
