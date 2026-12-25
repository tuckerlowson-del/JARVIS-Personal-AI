package com.jarvis.personalai.notifications

import android.app.NotificationChannel
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import com.jarvis.personalai.MainActivity

object JarvisNotifications {
    private const val CHANNEL_ID = "jarvis_tasks"

    fun createChannel(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val channel = NotificationChannel(CHANNEL_ID, "Task updates", NotificationManager.IMPORTANCE_DEFAULT)
            .apply { description = "Updates when a JARVIS desktop task finishes." }
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    fun taskFinished(context: Context, taskId: String, summary: String) {
        if (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val manager = context.getSystemService(NotificationManager::class.java)
        val intent = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val pending = PendingIntent.getActivity(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val notification = Notification.Builder(context, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("JARVIS task finished")
            .setContentText(summary.take(180))
            .setStyle(Notification.BigTextStyle().bigText(summary.take(1000)))
            .setContentIntent(pending)
            .setAutoCancel(true)
            .build()
        manager.notify(taskId.hashCode(), notification)
    }
}
