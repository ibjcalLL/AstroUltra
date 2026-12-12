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

## Android background alert delivery (Stage 15)
Android builds use a native AlarmManager receiver. When a signed-in customer opens or refreshes the wellness dashboard, enabled reminders are synchronized into private on-device preferences and scheduled locally. The receiver posts the notification, schedules the next selected weekday, and supports a 10-minute snooze action. A boot/time/time-zone receiver reloads the stored schedule and recalculates upcoming alarms.

The app requests notification permission and opens Android's exact-alarm settings when needed. On Android 12+ exact alarms may require user approval; if approval is absent, the native scheduler uses an inexact idle-capable fallback and reports that mode in the dashboard. After granting access in Settings, return to AstroUltra and refresh the Wellness dashboard to reschedule using exact alarms. Android battery controls and force-stop behavior remain OS-controlled: force-stopping the app can prevent alarms until the user launches it again. Exact delivery, reboot recovery and OEM battery behavior must be validated on physical devices for each supported Android version before commercial release.

Reminder titles, types, times, weekdays, timezone and duration are stored only in the app's private SharedPreferences for native delivery. The cloud account remains the source of truth; dashboard refresh resynchronizes schedules. Account deletion clears the local native schedule.

## Music and consultation
AstroUltra stores only a user-supplied HTTPS music link and opens it externally; it does not stream, host or license music. Consultation submissions are requests, not confirmed bookings. Staff must confirm availability separately.

## Storage and privacy
Set `WELLNESS_DB_PATH` to a persistent protected database path or use the shared persistent data volume. Account deletion purges wellness reminders, preferences and consultation requests.
