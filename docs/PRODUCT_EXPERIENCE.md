# AstroUltra Stage 22 — Premium Product Experience

## Visual direction
AstroUltra uses a cosmic-luxury visual system: midnight-indigo surfaces, violet primary actions, warm-gold highlights, soft lavender panels, rounded cards, readable contrast and a restrained use of decorative symbols. The intent is premium and welcoming rather than visually noisy.

## Navigation
The persistent navigation provides Home, Explore, My Space, Destini and Profile. Account-only destinations redirect unauthenticated visitors to sign-in. The Explore dashboard groups the product into clear journeys rather than presenting a long list of unrelated controls.

## Customer dashboards
- Home: product introduction and direct paths to core experiences.
- My Space: personalized greeting and quick access to comparative readings, Destini, wellness, library, profile and account controls.
- Explore: organized discovery tiles for astrology/KP, numerology, palmistry, remedies, Destini and wellness.
- Destini: remains the multilingual conversational assistant.
- Wellness: remains a dedicated routines and consultation workspace.

## Administrator command centre
The administrator dashboard groups customer operations, payments, Destini content moderation and consultation management. It retains the hidden administrator identity and OTP-protected session model.

## Commercial conversion principles
- Keep a useful free entry path and clearly label paid features.
- Show plan price, duration, included features, renewal/expiry and refund terms before checkout.
- Never claim a payment succeeded until the server verifies the provider signature and captured payment.
- Do not use fabricated urgency, guaranteed predictions, fake testimonials or hidden fees.
- Add analytics only with transparent privacy notice and data minimization.
- The existing Razorpay backend supports plan listing, order creation and server-side verification; a polished in-app checkout handoff and entitlement-aware feature gating remain a separate integration/QA item.

## Known release gates
- Stage 22 changes the Kivy customer and admin navigation and presentation; it does not make the whole product production-ready.
- Physical Android-device accessibility, navigation and checkout testing remain required.
- Swiss Ephemeris licensing must be resolved before proprietary commercial distribution or public service.
- Forecasts and traditional interpretations must be presented as reflective, not guaranteed outcomes.
