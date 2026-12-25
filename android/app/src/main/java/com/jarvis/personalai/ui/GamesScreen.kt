package com.jarvis.personalai.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.data.GameInputProfile
import com.jarvis.personalai.data.GameProfileStore
import com.jarvis.personalai.network.JarvisClient
import com.jarvis.personalai.network.LinkState
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun GamesScreen(client: JarvisClient, profileStore: GameProfileStore, onNotice: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    val linkState by client.linkState.collectAsState()
    var games by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedId by remember { mutableStateOf(profileStore.activeGameId()) }
    var selectedName by remember { mutableStateOf(profileStore.activeGameName()) }
    var profile by remember(selectedId) { mutableStateOf(profileStore.profile(selectedId)) }
    var streamMenu by remember { mutableStateOf(false) }

    LaunchedEffect(linkState) {
        if (linkState == LinkState.CONNECTED) {
            try {
                val items = client.request("games.list").optJSONArray("games") ?: JSONArray()
                games = (0 until items.length()).mapNotNull { items.optJSONObject(it) }
            } catch (error: Exception) { onNotice(error.message ?: "Could not discover desktop games.") }
        }
    }

    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Games", style = MaterialTheme.typography.headlineSmall)
        Text("Launch a discovered game and configure its remote keys. Enable Game Launch in Settings first.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
        if (games.isEmpty()) Text(if (linkState == LinkState.CONNECTED) "No installed games were found." else "Connect to the desktop to discover games.", color = JarvisMuted)
        LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(games, key = { it.optString("id") }) { game ->
                val id = game.optString("id")
                val name = game.optString("name", "Unknown game")
                Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(name, style = MaterialTheme.typography.titleMedium)
                        Text(game.optString("generic_name", game.optString("id")), color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(enabled = linkState == LinkState.CONNECTED, onClick = {
                                selectedId = id
                                selectedName = name
                                profileStore.selectGame(id, name)
                                profile = profileStore.profile(id)
                                scope.launch {
                                    try {
                                        val result = client.request("games.launch", JSONObject().put("game_id", id))
                                        onNotice(if (result.optBoolean("verified")) "$name launched." else "$name launch was requested; the desktop did not verify it.")
                                    } catch (error: Exception) { onNotice(error.message ?: "Could not launch $name. Enable Game Launch in Settings.") }
                                }
                            }) { Text("Launch") }
                            OutlinedButton(onClick = {
                                selectedId = id
                                selectedName = name
                                profileStore.selectGame(id, name)
                                profile = profileStore.profile(id)
                            }) { Text(if (id == selectedId) "Selected" else "Use controls") }
                        }
                    }
                }
            }
        }
        if (selectedId.isNotBlank()) {
            Card(colors = CardDefaults.cardColors(containerColor = JarvisCard), modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Controls · $selectedName", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Text("Stream preset", modifier = Modifier.weight(1f))
                        androidx.compose.foundation.layout.Box {
                            OutlinedButton(onClick = { streamMenu = true }) { Text(if (profile.streamProfile == "standard") "30 FPS" else "60 FPS") }
                            DropdownMenu(expanded = streamMenu, onDismissRequest = { streamMenu = false }) {
                                DropdownMenuItem(text = { Text("Standard · 30 FPS target") }, onClick = { profile = profile.copy(streamProfile = "standard"); streamMenu = false })
                                DropdownMenuItem(text = { Text("High · 60 FPS target") }, onClick = { profile = profile.copy(streamProfile = "high"); streamMenu = false })
                            }
                        }
                    }
                    KeyRow("Up", profile.up) { profile = profile.copy(up = it) }
                    KeyRow("Down", profile.down) { profile = profile.copy(down = it) }
                    KeyRow("Left", profile.left) { profile = profile.copy(left = it) }
                    KeyRow("Right", profile.right) { profile = profile.copy(right = it) }
                    KeyRow("Action", profile.action) { profile = profile.copy(action = it) }
                    Button(onClick = {
                        try { profileStore.saveProfile(selectedId, profile); onNotice("Controls saved for $selectedName.") }
                        catch (error: Exception) { onNotice(error.message ?: "Could not save the game controls.") }
                    }) { Text("Save game controls") }
                }
            }
        }
    }
}

@Composable
private fun KeyRow(label: String, value: String, onChange: (String) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
        Text(label, modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
        androidx.compose.foundation.layout.Box {
            OutlinedButton(onClick = { expanded = true }) { Text(value) }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                GameProfileStore.SAFE_KEYS.forEach { key -> DropdownMenuItem(text = { Text(key) }, onClick = { onChange(key); expanded = false }) }
            }
        }
    }
}
