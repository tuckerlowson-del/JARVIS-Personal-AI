package com.jarvis.personalai.ui

import android.Manifest
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Send
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.data.ChatEntry
import com.jarvis.personalai.data.ChatHistoryStore
import com.jarvis.personalai.network.JarvisClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

@Composable
fun AssistantScreen(
    client: JarvisClient,
    chat: androidx.compose.runtime.snapshots.SnapshotStateList<ChatEntry>,
    history: ChatHistoryStore,
    onNotice: (String) -> Unit,
    onStopSpeaking: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val listState = rememberLazyListState()
    var input by remember { mutableStateOf("") }
    var activeTaskId by remember { mutableStateOf("") }

    fun sendText(value: String) {
        val text = value.trim()
        if (text.isEmpty()) return
        input = ""
        val user = ChatEntry("user", text, System.currentTimeMillis())
        chat.add(user)
        scope.launch(Dispatchers.IO) { history.append("user", text) }
        scope.launch {
            try {
                val result = client.request("tasks.create", JSONObject().put("text", text))
                activeTaskId = result.optString("task_id")
                val status = result.optString("state", "created")
                val message = "Task $status · ${activeTaskId.take(10)}. JARVIS will show the returned result here."
                chat.add(ChatEntry("assistant", message, System.currentTimeMillis()))
                withContext(Dispatchers.IO) { history.append("assistant", message) }
            } catch (error: Exception) {
                val message = error.message ?: "The request failed."
                chat.add(ChatEntry("assistant", message, System.currentTimeMillis()))
                withContext(Dispatchers.IO) { history.append("assistant", message) }
                onNotice(message)
            }
        }
    }

    val speechResult = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val transcript = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (!transcript.isNullOrBlank()) sendText(transcript) else if (result.resultCode == android.app.Activity.RESULT_OK) onNotice("Speech recognition returned no transcript.")
    }
    val microphonePermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) {
            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
                .putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to JARVIS")
            try { speechResult.launch(intent) } catch (_: Exception) { onNotice("Android speech recognition is unavailable on this device.") }
        } else onNotice("Microphone permission is needed for push-to-talk.")
    }

    LaunchedEffect(chat.size) {
        if (chat.isNotEmpty()) listState.animateScrollToItem(chat.lastIndex)
    }

    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Assistant", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
            IconButton(onClick = onStopSpeaking) { Icon(Icons.Default.Stop, contentDescription = "Stop speech") }
            IconButton(onClick = { microphonePermission.launch(Manifest.permission.RECORD_AUDIO) }) { Icon(Icons.Default.Mic, contentDescription = "Push to talk") }
        }
        Text("Push to talk starts Android speech recognition. JARVIS does not keep the microphone open.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
        LazyColumn(state = listState, modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (chat.isEmpty()) {
                item { Text("Try ‘status’, ‘open Firefox’, or ask a configured AI provider to plan a task.", color = JarvisMuted, modifier = Modifier.padding(top = 24.dp)) }
            }
            items(chat) { entry ->
                ChatBubble(entry)
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = input,
                onValueChange = { input = it },
                modifier = Modifier.weight(1f),
                placeholder = { Text("Ask JARVIS") },
                maxLines = 4,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { sendText(input) }),
            )
            IconButton(onClick = { sendText(input) }, enabled = input.isNotBlank()) {
                Icon(Icons.Default.Send, contentDescription = "Send request")
            }
        }
        if (activeTaskId.isNotBlank()) {
            Button(onClick = {
                scope.launch {
                    try { client.request("tasks.cancel", JSONObject().put("task_id", activeTaskId)); onNotice("Cancel request sent.") }
                    catch (error: Exception) { onNotice(error.message ?: "Could not cancel the task.") }
                }
            }) { Text("Cancel current task") }
        }
    }
}

@Composable
private fun ChatBubble(entry: ChatEntry) {
    val user = entry.role == "user"
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = if (user) JarvisCard else JarvisSurface),
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(if (user) "YOU" else "JARVIS", color = JarvisAccent, style = MaterialTheme.typography.labelSmall)
            Text(entry.text, color = MaterialTheme.colorScheme.onSurface)
        }
    }
}
