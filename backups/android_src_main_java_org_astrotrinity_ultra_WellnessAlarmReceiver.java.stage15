package org.astrotrinity.ultra;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import org.json.JSONObject;

public class WellnessAlarmReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            JSONObject item = WellnessAlarmScheduler.fromIntent(intent);
            String action = intent.getAction();
            if (WellnessAlarmScheduler.ACTION_SNOOZE.equals(action)) {
                WellnessAlarmScheduler.scheduleSnooze(context, item);
                return;
            }
            boolean snoozed = WellnessAlarmScheduler.ACTION_SNOOZE_FIRE.equals(action);
            WellnessAlarmScheduler.showNotification(context, item, snoozed);
            if (!snoozed) WellnessAlarmScheduler.scheduleNext(context, item);
        } catch (Exception ignored) { }
    }
}
