package org.astrotrinity.ultra;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.net.Uri;
import java.util.Calendar;
import java.util.TimeZone;
import org.json.JSONArray;
import org.json.JSONObject;

public final class WellnessAlarmScheduler {
    static final String PREFS = "astro_wellness";
    static final String KEY_SCHEDULE = "reminders";
    static final String ACTION_FIRE = "org.astrotrinity.ultra.WELLNESS_FIRE";
    static final String ACTION_SNOOZE = "org.astrotrinity.ultra.WELLNESS_SNOOZE";
    static final String ACTION_SNOOZE_FIRE = "org.astrotrinity.ultra.WELLNESS_SNOOZE_FIRE";
    static final String CHANNEL = "wellness_reminders";

    private WellnessAlarmScheduler() {}

    public static boolean canScheduleExactAlarms(Context context) {
        if (Build.VERSION.SDK_INT < 31) return true;
        AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        return manager != null && manager.canScheduleExactAlarms();
    }

    public static void sync(Context context, String json) {
        try {
            JSONArray next = new JSONArray(json);
            SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            JSONArray previous = new JSONArray(prefs.getString(KEY_SCHEDULE, "[]"));
            for (int i = 0; i < previous.length(); i++) {
                JSONObject item = previous.optJSONObject(i);
                if (item != null) cancel(context, item.optString("id", ""));
            }
            prefs.edit().putString(KEY_SCHEDULE, next.toString()).apply();
            for (int i = 0; i < next.length(); i++) {
                JSONObject item = next.optJSONObject(i);
                if (item != null) scheduleNext(context, item);
            }
        } catch (Exception ignored) { }
    }

    static int requestCode(String id) {
        return (id == null ? "" : id).hashCode() & 0x7fffffff;
    }

    static PendingIntent pending(Context context, JSONObject item, String action) throws Exception {
        Intent intent = new Intent(context, WellnessAlarmReceiver.class);
        intent.setAction(action);
        intent.putExtra("id", item.optString("id", ""));
        intent.putExtra("kind", item.optString("kind", "meditation"));
        intent.putExtra("title", item.optString("title", "Wellness practice"));
        intent.putExtra("local_time", item.optString("local_time", "06:30"));
        intent.putExtra("timezone", item.optString("timezone", "Asia/Kolkata"));
        intent.putExtra("days", item.optString("days", "[]"));
        intent.putExtra("duration_minutes", item.optInt("duration_minutes", 20));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(context, requestCode(item.optString("id", "")), intent, flags);
    }

    static void cancel(Context context, String id) {
        if (id == null || id.isEmpty()) return;
        try {
            AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            for (String action : new String[]{ACTION_FIRE, ACTION_SNOOZE, ACTION_SNOOZE_FIRE}) {
                Intent intent = new Intent(context, WellnessAlarmReceiver.class);
                intent.setAction(action);
                int flags = PendingIntent.FLAG_NO_CREATE;
                if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
                int code = requestCode(id) + (ACTION_SNOOZE.equals(action) ? 1 : 0);
                PendingIntent operation = PendingIntent.getBroadcast(context, code, intent, flags);
                if (operation != null) {
                    if (manager != null) manager.cancel(operation);
                    operation.cancel();
                }
            }
        } catch (Exception ignored) { }
    }

    static void scheduleNext(Context context, JSONObject item) {
        try {
            String id = item.optString("id", "");
            String zone = item.optString("timezone", "Asia/Kolkata");
            JSONArray days = item.optJSONArray("days");
            if (days == null) {
                String encodedDays = item.optString("days", "[]");
                days = new JSONArray(encodedDays);
            }
            if (id.isEmpty() || days.length() == 0) return;
            TimeZone tz = TimeZone.getTimeZone(zone);
            Calendar now = Calendar.getInstance(tz);
            long current = System.currentTimeMillis();
            String[] hm = item.optString("local_time", "06:30").split(":");
            int hour = Integer.parseInt(hm[0]), minute = Integer.parseInt(hm[1]);
            long trigger = 0;
            for (int offset = 0; offset <= 7; offset++) {
                Calendar candidate = (Calendar) now.clone();
                candidate.add(Calendar.DAY_OF_YEAR, offset);
                candidate.set(Calendar.HOUR_OF_DAY, hour);
                candidate.set(Calendar.MINUTE, minute);
                candidate.set(Calendar.SECOND, 0);
                candidate.set(Calendar.MILLISECOND, 0);
                int weekday = (candidate.get(Calendar.DAY_OF_WEEK) + 5) % 7;
                boolean selected = false;
                for (int j = 0; j < days.length(); j++) if (days.optInt(j, -1) == weekday) selected = true;
                if (selected && candidate.getTimeInMillis() > current + 1000) {
                    trigger = candidate.getTimeInMillis();
                    break;
                }
            }
            if (trigger == 0) return;
            AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            PendingIntent operation = pending(context, item, ACTION_FIRE);
            if (manager == null) return;
            if (Build.VERSION.SDK_INT >= 23 && canScheduleExactAlarms(context)) {
                manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, trigger, operation);
            } else if (Build.VERSION.SDK_INT >= 23) {
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, trigger, operation);
            } else {
                manager.setExact(AlarmManager.RTC_WAKEUP, trigger, operation);
            }
        } catch (SecurityException denied) {
            try {
                AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
                if (manager != null) manager.setAndAllowWhileIdle(
                    AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + 60000,
                    pending(context, item, ACTION_FIRE));
            } catch (Exception ignored) { }
        } catch (Exception ignored) { }
    }

    static void scheduleSnooze(Context context, JSONObject item) {
        try {
            AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            if (manager == null) return;
            PendingIntent operation = pending(context, item, ACTION_SNOOZE_FIRE);
            long trigger = System.currentTimeMillis() + 10 * 60 * 1000L;
            if (Build.VERSION.SDK_INT >= 31 && !canScheduleExactAlarms(context)) {
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, trigger, operation);
            } else if (Build.VERSION.SDK_INT >= 23) {
                manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, trigger, operation);
            } else {
                manager.setExact(AlarmManager.RTC_WAKEUP, trigger, operation);
            }
        } catch (SecurityException denied) {
            try {
                AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
                if (manager != null) manager.setAndAllowWhileIdle(
                    AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + 10 * 60 * 1000L,
                    pending(context, item, ACTION_SNOOZE_FIRE));
            } catch (Exception ignored) { }
        } catch (Exception ignored) { }
    }

    static JSONObject fromIntent(Intent intent) throws Exception {
        JSONObject item = new JSONObject();
        item.put("id", intent.getStringExtra("id"));
        item.put("kind", intent.getStringExtra("kind"));
        item.put("title", intent.getStringExtra("title"));
        item.put("local_time", intent.getStringExtra("local_time"));
        item.put("timezone", intent.getStringExtra("timezone"));
        item.put("days", intent.getStringExtra("days"));
        item.put("duration_minutes", intent.getIntExtra("duration_minutes", 20));
        return item;
    }

    static void showNotification(Context context, JSONObject item, boolean snoozed) {
        try {
            NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager == null) return;
            if (Build.VERSION.SDK_INT >= 26) manager.createNotificationChannel(
                new NotificationChannel(CHANNEL, "Wellness reminders", NotificationManager.IMPORTANCE_HIGH));
            String kind = item.optString("kind", "meditation");
            String title = item.optString("title", "Wellness practice");
            String message = title + " · " + item.optInt("duration_minutes", 20) + " minute session";
            Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(context, CHANNEL) : new Notification.Builder(context);
            builder.setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("AstroTrinity · " + kind.substring(0, 1).toUpperCase() + kind.substring(1))
                .setContentText(snoozed ? "Snoozed reminder: " + message : message)
                .setAutoCancel(true).setPriority(Notification.PRIORITY_HIGH);
            if (!snoozed) {
                Intent snooze = new Intent(context, WellnessAlarmReceiver.class);
                snooze.setAction(ACTION_SNOOZE);
                snooze.putExtras(fromIntentExtras(item));
                int flags = PendingIntent.FLAG_UPDATE_CURRENT;
                if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
                PendingIntent snoozePending = PendingIntent.getBroadcast(
                    context, requestCode(item.optString("id", "")) + 1, snooze, flags);
                builder.addAction(android.R.drawable.ic_lock_idle_alarm, "Snooze 10 min", snoozePending);
            }
            manager.notify(requestCode(item.optString("id", "")), builder.build());
        } catch (Exception ignored) { }
    }

    private static Bundle fromIntentExtras(JSONObject item) throws Exception {
        Bundle bundle = new Bundle();
        bundle.putString("id", item.optString("id", ""));
        bundle.putString("kind", item.optString("kind", "meditation"));
        bundle.putString("title", item.optString("title", "Wellness practice"));
        bundle.putString("local_time", item.optString("local_time", "06:30"));
        bundle.putString("timezone", item.optString("timezone", "Asia/Kolkata"));
        bundle.putString("days", item.optString("days", "[]"));
        bundle.putInt("duration_minutes", item.optInt("duration_minutes", 20));
        return bundle;
    }

    static void rescheduleStored(Context context) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        sync(context, prefs.getString(KEY_SCHEDULE, "[]"));
    }
}
