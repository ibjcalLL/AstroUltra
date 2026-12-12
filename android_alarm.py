"""Android-native recurring wellness alarm bridge.

The backend remains the source of truth. This module copies only the signed-in
customer's enabled reminder schedule into app-private Android preferences.
"""
import json
import re

_ALLOWED_KINDS = {"yoga", "meditation", "music", "mantra"}


def normalize_reminders(reminders):
    normalized = []
    for item in reminders or []:
        if not isinstance(item, dict) or not item.get("enabled", True):
            continue
        reminder_id = str(item.get("id") or item.get("reminder_id") or "").strip()
        kind = str(item.get("kind", "")).strip().lower()
        title = str(item.get("title", "Wellness practice")).strip()[:80]
        local_time = str(item.get("local_time", "")).strip()
        timezone = str(item.get("timezone", "Asia/Kolkata")).strip()
        days = item.get("days", [])
        try:
            duration = int(item.get("duration_minutes", 20))
        except (TypeError, ValueError):
            continue
        if not reminder_id or kind not in _ALLOWED_KINDS:
            continue
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", local_time):
            continue
        if not timezone or len(timezone) > 80:
            continue
        if not isinstance(days, list) or not days or any(type(d) is not int or d < 0 or d > 6 for d in days):
            continue
        if len(set(days)) != len(days) or not 1 <= duration <= 180:
            continue
        normalized.append({
            "id": reminder_id, "kind": kind, "title": title or "Wellness practice",
            "local_time": local_time, "timezone": timezone,
            "days": sorted(days), "duration_minutes": duration,
        })
    return normalized


def _android_activity():
    try:
        from kivy.utils import platform
    except ImportError:
        return None
    if platform != "android":
        return None
    from jnius import autoclass
    return autoclass("org.kivy.android.PythonActivity").mActivity


def sync_reminders(reminders):
    schedule = normalize_reminders(reminders)
    activity = _android_activity()
    if activity is None:
        return {"supported": False, "message": "Native reminders are available in the Android app."}
    from jnius import autoclass
    scheduler = autoclass("org.astrotrinity.ultra.WellnessAlarmScheduler")
    scheduler.sync(activity, json.dumps(schedule, ensure_ascii=False))
    exact = bool(scheduler.canScheduleExactAlarms(activity))
    mode = "exact" if exact else "inexact fallback"
    return {
        "supported": True, "count": len(schedule), "exact": exact,
        "message": "Android reminders synchronized: {} active ({})".format(len(schedule), mode),
    }


def clear_reminders():
    return sync_reminders([])


def request_notification_permission():
    activity = _android_activity()
    if activity is None:
        return {"supported": False, "granted": False}
    from android.permissions import request_permissions
    request_permissions(["android.permission.POST_NOTIFICATIONS"])
    return {"supported": True, "requested": True}


def request_exact_alarm_access():
    activity = _android_activity()
    if activity is None:
        return {"supported": False, "granted": False}
    from jnius import autoclass
    scheduler = autoclass("org.astrotrinity.ultra.WellnessAlarmScheduler")
    granted = bool(scheduler.canScheduleExactAlarms(activity))
    if not granted:
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        intent = Intent("android.settings.REQUEST_SCHEDULE_EXACT_ALARM")
        intent.setData(Uri.parse("package:" + activity.getPackageName()))
        activity.startActivity(intent)
    return {"supported": True, "granted": granted, "settings_opened": not granted}
