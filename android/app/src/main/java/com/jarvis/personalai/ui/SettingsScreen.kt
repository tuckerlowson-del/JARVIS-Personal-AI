package com.jarvis.personalai.ui

import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.data.ChatHistoryStore
import com.jarvis.personalai.network.JarvisClient
import com.jarvis.personalai.network.LinkState
import com.jarvis.personalai.security.ConnectionSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

private val capabilityOptions = listOf(
    "apps.launch" to "Launch applications",
    "games.launch" to "Launch games",
    "browser.open" to "Open public websites",
    "browser.fetch" to "Read bounded public text pages",
    "files.list" to "List approved folders",
    "files.search" to "Search approved folders",
    "files.read" to "Read approved text files",
    "files.create" to "Create approved text files",
    "files.copy" to "Copy approved files",
    "files.move" to "Move approved files",
    "stream.view" to "View the desktop screen",
    "input.control" to "Control the desktop during a session",
    "tasks.create" to "Submit assistant tasks",
    "memory.set" to "Save user-approved memory",
    "memory.delete" to "Delete saved memory",
    "wol.send" to "Send a configured Wake-on-LAN packet",
)

@Composable
fun SettingsScreen(
    client: JarvisClient,
    settings: ConnectionSettings,
    linkState: LinkState,
    onSettings: (ConnectionSettings) -> Unit,
    onPairComplete: (ConnectionSettings) -> Unit,
    onNotice: (String) -> Unit,
    onDisconnect: () -> Unit,
    onClearData: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var directUrl by remember(settings.directUrl) { mutableStateOf(settings.directUrl) }
    var fingerprint by remember(settings.fingerprint) { mutableStateOf(settings.fingerprint) }
    var relayUrl by remember(settings.relayUrl) { mutableStateOf(settings.relayUrl) }
    var wolMac by remember(settings.wolMac) { mutableStateOf(settings.wolMac) }
    var wolBroadcast by remember(settings.wolBroadcast) { mutableStateOf(settings.wolBroadcast) }
    var code by remember { mutableStateOf("") }
    var deviceName by remember(settings.deviceName) { mutableStateOf(settings.deviceName) }
    var pairing by remember { mutableStateOf(false) }
    var capabilities by remember { mutableStateOf<Set<String>>(emptySet()) }
    var devices by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var memoryItems by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var memoryKey by remember { mutableStateOf("") }
    var memoryValue by remember { mutableStateOf("") }
    var providerConfigured by remember { mutableStateOf<Boolean?>(null) }
    var showDelete by remember { mutableStateOf(false) }
    var waking by remember { mutableStateOf(false) }
    val context = androidx.compose.ui.platform.LocalContext.current
    val history = remember(context) { ChatHistoryStore(context) }

    fun updateSettings() {
        onSettings(settings.copy(directUrl = directUrl.trim(), fingerprint = fingerprint.trim(), relayUrl = relayUrl.trim(), deviceName = deviceName.trim().ifBlank { "Android phone" }, wolMac = wolMac.trim(), wolBroadcast = wolBroadcast.trim()))
    }

    fun sendWakePacket() {
        waking = true
        scope.launch {
            try {
                val bytes = withContext(Dispatchers.IO) { com.jarvis.personalai.network.WakeOnLan.send(wolMac.trim(), wolBroadcast.trim()) }
                if (settings.token.isNotBlank()) client.connect(settings.copy(wolMac = wolMac.trim(), wolBroadcast = wolBroadcast.trim()))
                onNotice("Wake-on-LAN packet sent on this local network ($bytes bytes). JARVIS will confirm only after the desktop reconnects.")
            } catch (error: Exception) {
                onNotice(error.message ?: "Wake-on-LAN could not send the packet.")
            } finally { waking = false }
        }
    }


    LaunchedEffect(linkState) {
        if (linkState == LinkState.CONNECTED) {
            try {
                val caps = client.request("capabilities.get")
                providerConfigured = caps.optBoolean("ai_provider_configured")
                val granted = caps.optJSONArray("granted_capabilities") ?: JSONArray()
                capabilities = (0 until granted.length()).mapNotNull { granted.optString(it).takeIf(String::isNotBlank) }.toSet()
                val found = client.request("devices.list").optJSONArray("devices") ?: JSONArray()
                devices = (0 until found.length()).mapNotNull { found.optJSONObject(it) }
                val saved = client.request("memory.list").optJSONArray("items") ?: JSONArray()
                memoryItems = (0 until saved.length()).mapNotNull { saved.optJSONObject(it) }
            } catch (error: Exception) { onNotice(error.message ?: "Could not load device settings.") }
        }
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Settings and security", style = MaterialTheme.typography.headlineSmall)
        Card(colors = CardDefaults.cardColors(containerColor = JarvisCard), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Pair this phone", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                OutlinedTextField(value = directUrl, onValueChange = { directUrl = it; updateSettings() }, label = { Text("Desktop address (https://host:47825)") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                OutlinedTextField(value = fingerprint, onValueChange = { fingerprint = it; updateSettings() }, label = { Text("TLS SHA-256 fingerprint from the Dell") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                OutlinedTextField(value = deviceName, onValueChange = { deviceName = it; updateSettings() }, label = { Text("This phone's name") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                OutlinedTextField(value = code, onValueChange = { code = it }, label = { Text("One-time pairing code") }, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth(), singleLine = true)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Button(enabled = !pairing && code.isNotBlank() && directUrl.isNotBlank() && fingerprint.isNotBlank(), onClick = {
                        pairing = true
                        scope.launch {
                            try {
                                val paired = client.pairDirect(directUrl, fingerprint, code, deviceName)
                                val withRelay = paired.copy(relayUrl = relayUrl.trim().ifBlank { paired.relayUrl }, wolMac = wolMac.trim(), wolBroadcast = wolBroadcast.trim())
                                code = ""
                                onPairComplete(withRelay)
                                onNotice("Phone paired with the desktop.")
                            } catch (error: Exception) {
                                onNotice(error.message ?: "Pairing failed.")
                            } finally { pairing = false }
                        }
                    }) { Text(if (pairing) "Pairing…" else "Pair phone") }
                    if (settings.token.isNotBlank()) OutlinedButton(onClick = { onDisconnect() }) { Text("Disconnect") }
                }
                Text("The agent prints a single-use code and certificate fingerprint. The phone token is encrypted with Android Keystore.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
            }
        }

        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Remote access", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                OutlinedTextField(value = relayUrl, onValueChange = { relayUrl = it; updateSettings() }, label = { Text("Optional relay URL (https://… or wss://…)") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                Text("For use away from home, configure the same relay origin on the desktop agent. The agent connects out over WSS; no router port forwarding is used.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
            }
        }

        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Wake this PC", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                Text("Sends a broadcast from your phone on the same local network. BIOS or adapter support must already be enabled; a packet is not proof the PC woke.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(value = wolMac, onValueChange = { wolMac = it; updateSettings() }, label = { Text("Dell Ethernet MAC address") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                OutlinedTextField(value = wolBroadcast, onValueChange = { wolBroadcast = it; updateSettings() }, label = { Text("Local IPv4 broadcast (255.255.255.255 or 192.168.1.255)") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                Button(enabled = !waking && wolMac.isNotBlank(), onClick = { sendWakePacket() }) { Text(if (waking) "Sending…" else "Send wake packet") }
            }
        }

        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("AI provider", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                Text(when (providerConfigured) { true -> "Configured on the desktop. The key is not stored in this app."; false -> "No provider key configured. Deterministic desktop commands still work."; null -> "Connect to check desktop configuration." }, color = JarvisMuted)
            }
        }

        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("User memory", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                Text("Memory is stored separately from task history. The desktop rejects values that look like credentials.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
                if (memoryItems.isEmpty()) Text("No saved memory.", color = JarvisMuted)
                memoryItems.forEach { item ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(item.optString("key"), style = MaterialTheme.typography.labelLarge)
                            Text(item.optString("value"), color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
                        }
                        TextButton(onClick = {
                            val key = item.optString("key")
                            scope.launch {
                                try {
                                    client.request("memory.delete", JSONObject().put("key", key))
                                    memoryItems = memoryItems.filterNot { it.optString("key") == key }
                                } catch (error: Exception) { onNotice(error.message ?: "Could not delete memory.") }
                            }
                        }) { Text("Delete") }
                    }
                }
                OutlinedTextField(value = memoryKey, onValueChange = { memoryKey = it }, label = { Text("Memory key") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                OutlinedTextField(value = memoryValue, onValueChange = { memoryValue = it }, label = { Text("Preference or project context") }, modifier = Modifier.fillMaxWidth(), minLines = 2, maxLines = 4)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(enabled = linkState == LinkState.CONNECTED && memoryKey.isNotBlank() && memoryValue.isNotBlank(), onClick = {
                        scope.launch {
                            try {
                                client.request("memory.set", JSONObject().put("key", memoryKey).put("value", memoryValue))
                                memoryItems = (memoryItems.filterNot { it.optString("key") == memoryKey } + JSONObject().put("key", memoryKey).put("value", memoryValue))
                                memoryKey = ""
                                memoryValue = ""
                            } catch (error: Exception) { onNotice(error.message ?: "Could not save memory.") }
                        }
                    }) { Text("Save memory") }
                    OutlinedButton(enabled = linkState == LinkState.CONNECTED, onClick = {
                        scope.launch {
                            try {
                                val exported = client.request("memory.export").optJSONArray("items")?.toString(2).orEmpty()
                                context.startActivity(android.content.Intent.createChooser(android.content.Intent(android.content.Intent.ACTION_SEND).setType("application/json").putExtra(android.content.Intent.EXTRA_TEXT, exported), "Export JARVIS memory"))
                            } catch (error: Exception) { onNotice(error.message ?: "Could not export memory.") }
                        }
                    }) { Text("Export") }
                }
            }
        }

        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("Approved capabilities", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                Text("Enable only the tools you want JARVIS to use. File deletion and other consequential actions still need exact approval.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
                capabilityOptions.forEach { (name, label) ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(label, modifier = Modifier.weight(1f))
                        Switch(
                            checked = name in capabilities,
                            enabled = linkState == LinkState.CONNECTED,
                            onCheckedChange = { enabled ->
                                scope.launch {
                                    try {
                                        val params = if (enabled) JSONObject().put("enable", JSONArray().put(name)).put("disable", JSONArray()) else JSONObject().put("enable", JSONArray()).put("disable", JSONArray().put(name))
                                        val result = client.request("settings.capabilities", params)
                                        val updated = result.optJSONArray("capabilities") ?: JSONArray()
                                        capabilities = (0 until updated.length()).mapNotNull { updated.optString(it).takeIf(String::isNotBlank) }.toSet()
                                    } catch (error: Exception) { onNotice(error.message ?: "Could not update permission.") }
                                }
                            },
                        )
                    }
                }
            }
        }

        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Paired devices", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                if (devices.isEmpty()) Text("Connect to list and revoke paired phones.", color = JarvisMuted)
                devices.forEach { device ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(device.optString("name", "Android device"))
                            Text(device.optString("device_id"), color = JarvisMuted, style = MaterialTheme.typography.labelSmall)
                        }
                        TextButton(onClick = {
                            val id = device.optString("device_id")
                            scope.launch {
                                try {
                                    client.request("devices.revoke", JSONObject().put("device_id", id))
                                    devices = devices.filterNot { it.optString("device_id") == id }
                                    onNotice("Paired device revoked.")
                                } catch (error: Exception) { onNotice(error.message ?: "Could not revoke device.") }
                            }
                        }) { Text("Revoke") }
                    }
                }
            }
        }

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            OutlinedButton(onClick = {
                scope.launch {
                    val transcript = withContext(Dispatchers.IO) { history.load().joinToString("\n\n") { "${it.role.uppercase()}: ${it.text}" } }
                    try {
                        context.startActivity(android.content.Intent.createChooser(android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain").putExtra(android.content.Intent.EXTRA_TEXT, transcript), "Export JARVIS chat"))
                    } catch (error: Exception) { onNotice(error.message ?: "Could not export chat history.") }
                }
            }, modifier = Modifier.weight(1f)) { Text("Export chat") }
            OutlinedButton(onClick = { showDelete = true }, modifier = Modifier.weight(1f)) { Text("Delete local data") }
        }
    }

    if (showDelete) {
        AlertDialog(
            onDismissRequest = { showDelete = false },
            title = { Text("Delete local JARVIS data?") },
            text = { Text("This clears chat history and this phone's encrypted token. If connected, JARVIS will also revoke this phone on the desktop. Desktop files and desktop memory are not deleted.") },
            confirmButton = {
                Button(onClick = {
                    scope.launch {
                        if (linkState == LinkState.CONNECTED && settings.pairedDeviceId.isNotBlank()) {
                            try { client.request("devices.revoke", JSONObject().put("device_id", settings.pairedDeviceId)) } catch (_: Exception) { }
                        }
                        withContext(Dispatchers.IO) { history.clearHistory() }
                        onClearData()
                        onNotice("Local JARVIS data cleared and this phone's pairing was revoked when the desktop was connected.")
                        showDelete = false
                    }
                }) { Text("Clear data") }
            },
            dismissButton = { TextButton(onClick = { showDelete = false }) { Text("Cancel") } },
        )
    }
}
