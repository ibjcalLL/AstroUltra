# AstroUltra GitHub Pages website

This folder contains the public, static AstroUltra website preview.

## Free hosting
The website is deployed using GitHub Pages and GitHub Actions. It does not require a cloud account, payment card, paid subscription, or server VM.

## Important limitations
GitHub Pages serves static files only. It does not run the AstroUltra Python backend, authentication, SQLite database, Destini AI service, Razorpay verification, or live astrology calculations. Those features must not be represented as available on this static site.

## Enable Pages once
After merging the Pages setup pull request:
1. Open repository **Settings → Pages**.
2. Under **Build and deployment**, select **GitHub Actions** as the source.
3. Open **Actions** and confirm the **Deploy AstroUltra website to GitHub Pages** workflow succeeds.
4. The site URL will be shown in the workflow deployment environment and Settings → Pages.

No paid services or billing secrets are used by this workflow.
