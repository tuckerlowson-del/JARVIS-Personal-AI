package com.jarvis.personalai.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.OpenInNew
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.network.LinkState
import com.jarvis.personalai.security.ConnectionSettings
import org.json.JSONObject

@Composable
fun HomeScreen(
    linkState: LinkState,
    status: JSONObject?,
    settings: ConnectionSettings,
    notice: String,
    onConnect: () -> Unit,
    onNavigate: (Destination) -> Unit,
) {
    Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Text("JARVIS", style = MaterialTheme.typography.headlineLarge, color = JarvisAccent)
        Text("Personal AI · desktop command centre", style = MaterialTheme.typography.bodyMedium, color = JarvisMuted)
        Card(colors = CardDefaults.cardColors(containerColor = JarvisCard), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Desktop connection", style = MaterialTheme.typography.titleMedium)
                val stateText = when (linkState) {
                    LinkState.CONNECTED -> "Connected"
                    LinkState.CONNECTING -> "Connecting…"
                    LinkState.WAITING_FOR_PC -> "Waiting for the Dell to connect…"
                    LinkState.ERROR -> "Connection needs attention"
                    LinkState.DISCONNECTED -> "Offline"
                }
                Text(stateText, color = if (linkState == LinkState.CONNECTED) JarvisAccent else JarvisMuted)
                Text(
                    if (settings.hostDeviceId.isBlank()) "Pair your phone in Settings to connect."
                    else if (settings.relayUrl.isNotBlank()) "Remote relay configured · ${settings.relayUrl.substringAfter("//").substringBefore('/') }"
                    else settings.directUrl.ifBlank { "Direct desktop address not set" },
                    color = JarvisMuted,
                    style = MaterialTheme.typography.bodySmall,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = onConnect, enabled = settings.token.isNotBlank() && linkState != LinkState.CONNECTING) { Text("Connect") }
                    OutlinedButton(onClick = { onNavigate(Destination.SETTINGS) }) { Text("Pair / settings") }
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            MetricCard("CPU", status?.optDouble("cpu_percent")?.let { "${it.toInt()}%" } ?: "—", Modifier.weight(1f))
            val memory = status?.optJSONObject("memory")?.optDouble("percent")
            MetricCard("Memory", memory?.let { "${it.toInt()}%" } ?: "—", Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            val stream = status?.optJSONObject("stream")
            MetricCard("Live view", if (stream?.optBoolean("active") == true) "${stream.optDouble("actual_fps").toInt()} FPS" else "Stopped", Modifier.weight(1f))
            MetricCard("Paired phones", "${status?.optInt("paired_device_count", 0) ?: 0}", Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton(onClick = { onNavigate(Destination.ASSISTANT) }, modifier = Modifier.weight(1f)) {
                androidx.compose.material3.Icon(Icons.Default.Mic, contentDescription = null)
                Text("  Assistant")
            }
            OutlinedButton(onClick = { onNavigate(Destination.REMOTE) }, modifier = Modifier.weight(1f)) {
                androidx.compose.material3.Icon(Icons.Default.OpenInNew, contentDescription = null)
                Text("  Remote")
            }
            OutlinedButton(onClick = { onNavigate(Destination.GAMES) }, modifier = Modifier.weight(1f)) { Text("Games") }
        }
        if (notice.isNotBlank()) Text(notice, color = MaterialTheme.colorScheme.error)
        Text("JARVIS only reports task results after the desktop agent returns them.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun MetricCard(label: String, value: String, modifier: Modifier = Modifier) {
    Card(modifier = modifier, colors = CardDefaults.cardColors(containerColor = JarvisSurface)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text(label, color = JarvisMuted, style = MaterialTheme.typography.labelMedium)
            Text(value, style = MaterialTheme.typography.titleLarge)
        }
    }
}
