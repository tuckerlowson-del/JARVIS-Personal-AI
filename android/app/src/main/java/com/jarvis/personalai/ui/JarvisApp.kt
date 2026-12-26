package com.jarvis.personalai.ui

import android.content.Context
import android.speech.tts.TextToSpeech
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Assistant
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.SportsEsports
import androidx.compose.material.icons.filled.TaskAlt
import androidx.compose.material.icons.filled.Tv
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.data.ChatEntry
import com.jarvis.personalai.data.ChatHistoryStore
import com.jarvis.personalai.data.GameProfileStore
import com.jarvis.personalai.network.JarvisClient
import com.jarvis.personalai.network.JarvisEvent
import com.jarvis.personalai.network.LinkState
import com.jarvis.personalai.notifications.JarvisNotifications
import com.jarvis.personalai.security.ConnectionSettings
import com.jarvis.personalai.security.CredentialVault
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

enum class Destination(val label: String) {
    HOME("Home"), ASSISTANT("Assistant"), REMOTE("Remote"), GAMES("Games"), TASKS("Tasks"), SETTINGS("Settings")
}

@Composable
fun JarvisApp(client: JarvisClient, vault: CredentialVault, initialSettings: ConnectionSettings?) {
    val context = LocalContext.current
    val linkState by client.linkState.collectAsState()
    val status by client.status.collectAsState()
    val bitmap by client.frame.collectAsState()
    val streamStats by client.streamStats.collectAsState()
    var settings by remember { mutableStateOf(initialSettings ?: ConnectionSettings()) }
    var destination by remember { mutableStateOf(Destination.HOME) }
    var remoteFullscreen by remember { mutableStateOf(false) }
    var notice by remember { mutableStateOf("") }
    var pendingApproval by remember { mutableStateOf<JSONObject?>(null) }
    val tasks = remember { mutableStateListOf<JSONObject>() }
    val chat = remember { mutableStateListOf<ChatEntry>() }
    val history = remember { ChatHistoryStore(context) }
    val gameProfiles = remember { GameProfileStore(context) }
    var ttsReady by remember { mutableStateOf(false) }
    val tts = remember(context) { TextToSpeech(context) { result -> ttsReady = result == TextToSpeech.SUCCESS } }

    DisposableEffect(tts) {
        onDispose {
            tts.stop()
            tts.shutdown()
        }
    }

    LaunchedEffect(Unit) {
        chat.clear()
        chat.addAll(withContext(Dispatchers.IO) { history.load() })
    }

    LaunchedEffect(linkState) {
        if (linkState == LinkState.CONNECTED) {
            while (client.linkState.value == LinkState.CONNECTED) {
                try {
                    client.request("system.status").also { }
                } catch (error: Exception) {
                    notice = error.message ?: "Status request failed"
                }
                delay(15_000)
            }
        }
    }

    LaunchedEffect(client) {
        client.events.collect { event ->
            when (event.topic) {
                "task.update" -> {
                    val id = event.payload.optString("task_id")
                    val index = tasks.indexOfFirst { it.optString("task_id") == id }
                    if (index >= 0) tasks[index] = event.payload else tasks.add(0, event.payload)
                    val state = event.payload.optString("state")
                    if (state in setOf("completed", "failed", "cancelled", "interrupted")) {
                        val result = event.payload.optJSONObject("result")
                        val summary = when (state) {
                            "completed" -> result?.optString("message")?.takeIf { it.isNotBlank() } ?: "Task completed; see its verified result in Tasks."
                            "failed" -> result?.optString("message")?.takeIf { it.isNotBlank() } ?: "Task failed."
                            "cancelled" -> "Task cancelled."
                            else -> "Task was interrupted."
                        }
                        addChat(context, history, chat, "assistant", summary)
                        JarvisNotifications.taskFinished(context, id, summary)
                        if (ttsReady) tts.speak(summary, TextToSpeech.QUEUE_FLUSH, null, "jarvis-task-${id}")
                    }
                }
                "approval.request" -> {
                    pendingApproval = event.payload
                    destination = Destination.TASKS
                }
                "stream.error" -> notice = event.payload.optString("message", "Screen capture failed")
                "audio.error" -> { client.stopAudio(); notice = event.payload.optString("message", "System audio stopped") }
                "connection.error" -> notice = event.payload.optString("message", "Connection error")
                "protocol.error" -> notice = event.payload.optString("message", "Protocol error")
            }
        }
    }

    MaterialTheme(colorScheme = darkJarvisColors()) {
        Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            Scaffold(
                bottomBar = {
                    if (!remoteFullscreen) NavigationBar(containerColor = JarvisSurface) {
                        Destination.entries.filter { it != Destination.GAMES }.forEach { item ->
                            val icon = when (item) {
                                Destination.HOME -> Icons.Default.Home
                                Destination.ASSISTANT -> Icons.Default.Assistant
                                Destination.REMOTE -> Icons.Default.Tv
                                Destination.GAMES -> Icons.Default.SportsEsports
                                Destination.TASKS -> Icons.Default.TaskAlt
                                Destination.SETTINGS -> Icons.Default.Settings
                            }
                            NavigationBarItem(
                                selected = destination == item,
                                onClick = { destination = item },
                                icon = { androidx.compose.material3.Icon(icon, contentDescription = item.label) },
                                label = { Text(item.label) },
                            )
                        }
                    }
                },
                snackbarHost = { if (notice.isNotBlank()) NoticeBanner(notice) { notice = "" } },
            ) { padding ->
                Column(Modifier.fillMaxSize().padding(padding), verticalArrangement = Arrangement.Top) {
                    when (destination) {
                        Destination.HOME -> { remoteFullscreen = false; HomeScreen(linkState, status, settings, notice, onConnect = { client.connect(settings) }, onNavigate = { destination = it }) }
                        Destination.ASSISTANT -> { remoteFullscreen = false; AssistantScreen(
                            client = client,
                            chat = chat,
                            history = history,
                            onNotice = { notice = it },
                            onStopSpeaking = { tts.stop() },
                        ) }
                        Destination.REMOTE -> RemoteScreen(client, linkState, bitmap, streamStats, gameProfiles, onNotice = { notice = it }, onFullscreenChange = { remoteFullscreen = it })
                        Destination.GAMES -> { remoteFullscreen = false; GamesScreen(client, gameProfiles, onNotice = { notice = it }) }
                        Destination.TASKS -> { remoteFullscreen = false; TasksScreen(
                            client = client,
                            tasks = tasks,
                            pendingApproval = pendingApproval,
                            onApprovalLoaded = { approval -> pendingApproval = approval },
                            onApprovalClosed = { pendingApproval = null },
                            onNotice = { notice = it },
                        ) }
                        Destination.SETTINGS -> { remoteFullscreen = false; SettingsScreen(
                            client = client,
                            settings = settings,
                            linkState = linkState,
                            onSettings = { value -> settings = value; if (value.token.isNotBlank()) vault.save(value) },
                            onPairComplete = { value -> settings = value; vault.save(value); client.connect(value); destination = Destination.HOME },
                            onNotice = { notice = it },
                            onDisconnect = { client.disconnect() },
                            onClearData = {
                                client.disconnect()
                                vault.clear()
                                settings = ConnectionSettings()
                            },
                        ) }
                    }
                }
            }
        }
    }
}

@Composable
private fun NoticeBanner(message: String, onDismiss: () -> Unit) {
    androidx.compose.material3.Snackbar(
        action = { androidx.compose.material3.TextButton(onClick = onDismiss) { Text("Dismiss") } },
        modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
    ) { Text(message) }
}

private fun addChat(context: Context, history: ChatHistoryStore, chat: MutableList<ChatEntry>, role: String, text: String) {
    val entry = ChatEntry(role, text, System.currentTimeMillis())
    chat.add(entry)
    while (chat.size > 200) chat.removeAt(0)
    kotlinx.coroutines.CoroutineScope(Dispatchers.IO).launch { history.append(role, text) }
}
