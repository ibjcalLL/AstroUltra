# Wellness Dashboard

## Customer features
- Yoga, meditation, meditation music and mantra timing reminders.
- User-controlled reminder name, local 24-hour time, timezone, weekdays and duration.
- Dashboard list and deletion of saved reminders.
- HTTPS meditation-music link preferences; playback opens the customer's selected provider externally.
- Yoga/meditation consultation requests with preferred date, time, timezone and optional notes. Requests remain pending until an Admin reviews them. The Admin dashboard can confirm or decline requests; a customer request is never automatically treated as a confirmed booking.

## API
- `GET /wellness/dashboard`
- `POST /wellness/reminders`
- `DELETE /wellness/reminders/{reminder_id}`
- `PUT /wellness/preferences`
- `POST /wellness/consultations`
- `GET /wellness/alerts/due`
- `GET /admin/wellness/consultations?status=requested` (Admin)
- `POST /admin/wellness/consultations/{consultation_id}/review` (Admin; status `confirmed` or `declined`)

All routes require a valid customer bearer session. Reminder and consultation records are scoped to the authenticated customer. Valid timezone names are IANA identifiers such as `Asia/Kolkata`. Reminder weekdays use 0=Monday through 6=Sunday.

## Alert delivery limitation
The mobile client checks the due-alert endpoint every 30 seconds while the app is active and attempts to display a local notification through Plyer. OS notification permission and device settings apply. This is not a guaranteed background alarm: force-stopping the app, aggressive battery optimization, or missing notification permission can prevent delivery. A production-grade background alarm requires native Android exact-alarm scheduling and runtime permission handling, which is a separate release task.

## Music and consultation
AstroUltra stores only a user-supplied HTTPS music link and opens it externally; it does not stream, host or license music. Consultation submissions are requests, not confirmed bookings. Staff must confirm availability separately.

## Storage and privacy
Set `WELLNESS_DB_PATH` to a persistent protected database path or use the shared persistent data volume. Account deletion purges wellness reminders, preferences and consultation requests.
