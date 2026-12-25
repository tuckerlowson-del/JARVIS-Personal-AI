package com.jarvis.personalai

import android.os.Bundle
import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.jarvis.personalai.notifications.JarvisNotifications
import com.jarvis.personalai.network.JarvisClient
import com.jarvis.personalai.security.CredentialVault
import com.jarvis.personalai.ui.JarvisApp

class MainActivity : ComponentActivity() {
    private lateinit var client: JarvisClient
    private val notificationPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        JarvisNotifications.createChannel(this)
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        val vault = CredentialVault(applicationContext)
        client = JarvisClient()
        setContent {
            JarvisApp(client = client, vault = vault, initialSettings = vault.load())
        }
    }

    override fun onDestroy() {
        client.disconnect()
        super.onDestroy()
    }
}
