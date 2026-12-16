# AstroUltra

AstroUltra (AstroTrinity Ultra) is a Kivy-based Android/desktop client with an optional FastAPI service. The current product foundation combines customer accounts, administrator operations, paid-access plumbing, Destini Designer, wellness tools and multi-method astrology, KP, numerology and palmistry comparisons.

## Current capabilities

- **Accounts and security:** customer registration, email verification, sign-in, profile, password recovery, session revocation and self-service account deletion; separate hidden-identity administrator password + email OTP authentication.
- **Admin console:** customer search and account actions, Destini FAQ moderation, consultation review and Razorpay activation controls.
- **Payments:** Razorpay order creation, server-side signature/payment verification, signed webhook processing and fixed-duration premium entitlements. These are one-time 30/365-day passes, not auto-renewing subscriptions.
- **Destini Designer:** English, Bengali and Hindi FAQ mode; signed-in cloud conversational AI; shared approved FAQ moderation; conversation history/export/deletion; Yantra and Mantra remedy navigation.
- **Yoga and wellness:** customer-configured Yoga, meditation, music and mantra reminders; consultation requests; Android AlarmManager scheduling and notification/snooze support.
- **Guest tools:** local name numerology and life-path numerology.
- **Explore your Curiosity:** the original 25-entry offline starter dashboard, five genres and five entries per page. The later folklore CMS and cloud-reader stages are intentionally excluded from this AstroUltra release line and are reserved for a separate app.

## Astrology calculation scope

Stage 21 adds an initial ephemeris-based comparative chart engine: six astrology frameworks, five KP calculation layers, five numerology methods and five manual-observation palmistry approaches. Panchang, full divisional-chart coverage, Vimshottari period timelines, transit forecasting, synastry/compatibility and detailed event-question judgement remain separate future modules. Destini Designer remains the conversational assistant, not a substitute for chart calculations. Astrology and palmistry interpretations are traditional/reflective, not guaranteed predictions.

## All-in-One Comparative Predictions

The signed-in customer dashboard includes six astrology methods, five KP methods, five numerology methods and five palmistry methods, with a cross-discipline comparison and one-second birth-time sensitivity report. See [Comparative Prediction Workspace](docs/COMPARATIVE_PREDICTION.md) for supported methods, inputs, limitations and the mandatory Swiss Ephemeris licensing decision before commercial/public release.

## Run locally

Install backend dependencies:

```bash
python -m pip install -r requirements.txt
```

Run the API in a development environment after configuring the required administrator, SMTP and customer OTP settings:

```bash
ASTROTRINITY_SERVER=1 python astrotrinity.py
```

The API listens on `ASTRO_API_HOST` (default `127.0.0.1`) and `PORT` (default `8000`). Health check: `GET /health`. Interactive API docs are disabled in the app configuration.

Install Kivy separately for desktop development, then run:

```bash
python astrotrinity.py
```

For a deployed customer app, set `ASTRO_API_BASE_URL` to the public HTTPS API origin. Plain HTTP is accepted only for localhost development.

## Android build

The Android entry point is `main.py`; Buildozer settings are in `buildozer.spec`. AstroUltra v9.0.0 uses Kivy’s app-private `user_data_dir` for Android databases instead of relying on `Path.home()`. GitHub Actions workflow `.github/workflows/build-auto.yml` builds a debug APK for pull requests affecting Android/app build files, on configured release branches, or by manual dispatch. A successful workflow uploads the APK as an artifact. A workflow definition is not proof that an APK has built; check the actual run and test the artifact on physical devices.

## Deployment and configuration

- Copy `.env.example` as a reference only; replace placeholders in a protected secret manager, not in Git.
- Follow [Deployment and release gates](docs/DEPLOYMENT.md).
- Follow [Authentication setup](docs/AUTHENTICATION.md), [Customer accounts and billing](docs/CUSTOMER_ACCOUNTS.md), [Destini Designer](docs/DESTINI_DESIGNER.md), [Wellness](docs/WELLNESS_DASHBOARD.md) and [Security](docs/SECURITY.md).
- Use HTTPS, persistent protected storage, edge rate limits, monitoring, encrypted backups and a tested restore process.
- Keep Razorpay credentials on the backend. Merchant KYC and settlement-bank verification happen only in the official Razorpay dashboard. AstroUltra must never collect bank logins, card data, UPI PINs or OTPs.

## Release status

Feature work is maintained on draft pull requests and is not automatically merged into `main`. The current release-readiness branch consolidates documentation/configuration and repairs the Android build workflow; it does not certify live SMTP, Razorpay, AI-provider, Android device or production deployment behavior. Before public launch, complete every applicable item in [the release checklist](docs/DEPLOYMENT.md#release-checklist).


## Premium product experience

Stage 22 introduces a cosmic-luxury visual system, persistent five-destination navigation, customer discovery and personal dashboards, and a grouped administrator command centre. See [Product Experience](docs/PRODUCT_EXPERIENCE.md) for the design system, conversion principles and remaining release gates.


Stage 23 adds a customer Premium destination with server-priced plan discovery, active entitlement display and secure order creation. In-app hosted checkout and payment callback verification are still release gates; an order is never treated as a paid transaction.
