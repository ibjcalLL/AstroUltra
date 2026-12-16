# Destini Designer

## Product behavior

Destini Designer is AstroUltra's astrology FAQ assistant. The initial library has **200 curated FAQ intents** across 20 popular topics, with English, Bengali and Hindi question phrasings and answers. It includes zodiac signs, daily horoscope, birth charts, Ascendant/Lagna, Moon and Sun signs, houses, planets, Mercury retrograde, relationship compatibility, marriage, career, money, health, education, gemstones, numerology, dosha/Manglik, Kundli matching and traditional remedies.

## User experience

- The app header, home page and bottom navigation open Destini Designer.
- Users select English, বাংলা or हिन्दी.
- Questions are matched locally against the selected-language FAQ library.
- The bot displays a localized answer and suggested follow-up questions.
- Unmatched questions receive an honest fallback and are added to a local review queue.

## Administrator-approved training

Open **Admin Dashboard → Destini Designer · FAQ training**. Select an unanswered question or enter a new one. An administrator must write the question and answer in all three supported languages and explicitly approve it. Only approved entries are added to the custom FAQ library. This prevents unreviewed user input from silently becoming bot knowledge.

The current pending queue and approved custom FAQs are stored in the local app data directory at `~/.astrotrinity_ultra/destini_designer.db` (or the configured app data home). They are local to that installation; cloud synchronization, moderation across devices, analytics, and a hosted knowledge-management service are future work. Protect device storage and include this database in the user's own device backup strategy.

## Safety and accuracy

The assistant presents astrology as a traditional cultural/interpretive practice, not a scientifically validated way to predict events. It must not claim certainty, diagnose illness, recommend medication, provide legal advice, or direct investment decisions. Health, legal and financial questions should be referred to qualified professionals. Gemstone/remedy content warns against expensive or coercive claims.

## Extension

`destini_designer.py` contains the FAQ seed topics, multilingual templates, matching, local unanswered-question queue and administrator-approved custom FAQ storage. Add new curated topic material with all three translations, and retain human review before approving user-submitted content.
