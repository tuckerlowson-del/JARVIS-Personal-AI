package com.jarvis.personalai.ui

import android.graphics.Bitmap
import android.app.Activity
import android.content.pm.ActivityInfo
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.activity.compose.BackHandler
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.data.GameProfileStore
import com.jarvis.personalai.network.JarvisClient
import com.jarvis.personalai.network.LinkState
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject
import kotlin.math.abs

@Composable
fun RemoteScreen(client: JarvisClient, linkState: LinkState, bitmap: Bitmap?, streamStats: JSONObject?, gameProfiles: GameProfileStore, onNotice: (String) -> Unit, onFullscreenChange: (Boolean) -> Unit = {}) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val view = LocalView.current
    var fullscreen by remember { mutableStateOf(false) }
    androidx.compose.runtime.DisposableEffect(fullscreen) {
        val activity = context as? Activity
        val window = activity?.window
        val controller = window?.let { WindowCompat.getInsetsController(it, view) }
        if (fullscreen) {
            activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
            controller?.hide(WindowInsetsCompat.Type.systemBars())
            controller?.systemBarsBehavior = androidx.core.view.WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        } else {
            controller?.show(WindowInsetsCompat.Type.systemBars())
            activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
        onFullscreenChange(fullscreen)
        onDispose {
            controller?.show(WindowInsetsCompat.Type.systemBars())
            activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
            onFullscreenChange(false)
        }
    }
    BackHandler(enabled = fullscreen) { fullscreen = false }
    val capabilities by client.capabilities.collectAsState()
    val audioActive by client.audioEnabled.collectAsState()
    var profile by remember(gameProfiles.activeGameId()) { mutableStateOf(gameProfiles.profile().streamProfile) }
    var resolution by remember { mutableStateOf("360p") }
    var jpegQuality by remember { mutableStateOf(45) }
    var menuExpanded by remember { mutableStateOf(false) }
    var resolutionMenuExpanded by remember { mutableStateOf(false) }
    var qualityMenuExpanded by remember { mutableStateOf(false) }
    var inputActive by remember { mutableStateOf(false) }
    var activeWindow by remember { mutableStateOf("Not checked") }
    var remoteText by remember { mutableStateOf("") }
    val activeGameName = gameProfiles.activeGameName()
    val gameInput = remember(gameProfiles.activeGameId()) { gameProfiles.profile() }
    val screen = capabilities?.optJSONObject("screen")
    val screenWidth = screen?.optInt("width", bitmap?.width ?: 640) ?: (bitmap?.width ?: 640)
    val screenHeight = screen?.optInt("height", bitmap?.height ?: 360) ?: (bitmap?.height ?: 360)
    val actualFps = streamStats?.optDouble("actual_display_fps")?.takeIf { it > 0 } ?: streamStats?.optDouble("actual_fps") ?: 0.0
    val bitrate = streamStats?.optDouble("bitrate_kbps") ?: 0.0
    val currentResolution = streamStats?.optJSONObject("resolution")
    val resolutionText = currentResolution?.let { "${it.optInt("width")}×${it.optInt("height")}" } ?: "—"

    LaunchedEffect(linkState) {
        if (linkState != LinkState.CONNECTED) inputActive = false
        if (linkState == LinkState.CONNECTED) {
            while (client.linkState.value == LinkState.CONNECTED) {
                try {
                    client.request("capabilities.get")
                    val windows = client.request("games.active").optJSONArray("windows")
                    val last = if (windows != null && windows.length() > 0) windows.optJSONObject(windows.length() - 1) else null
                    activeWindow = last?.let { "${it.optString("title", "Untitled window")} · ${it.optString("process", "unknown")}" } ?: "No X11 window detected"
                } catch (error: Exception) {
                    activeWindow = "Window detection unavailable"
                    onNotice(error.message ?: "Could not read desktop capabilities.")
                }
                delay(10_000)
            }
        }
    }

    fun request(method: String, params: JSONObject = JSONObject()) {
        scope.launch {
            try { client.request(method, params) }
            catch (error: Exception) { onNotice(error.message ?: "Remote request failed.") }
        }
    }

    Column(Modifier.fillMaxSize().then(if (fullscreen) Modifier else Modifier.padding(14.dp)), verticalArrangement = Arrangement.spacedBy(if (fullscreen) 0.dp else 10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(if (fullscreen) "JARVIS Remote" else "Remote desktop", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
            OutlinedButton(onClick = { fullscreen = !fullscreen }) { Text(if (fullscreen) "Exit full screen" else "Full screen") }
            Box {
                OutlinedButton(onClick = { menuExpanded = true }) { Text(if (profile == "standard") "30 FPS target" else "60 FPS target") }
                DropdownMenu(expanded = menuExpanded, onDismissRequest = { menuExpanded = false }) {
                    DropdownMenuItem(text = { Text("Standard · 30 FPS target") }, onClick = { profile = "standard"; menuExpanded = false })
                    DropdownMenuItem(text = { Text("High · 60 FPS target") }, onClick = { profile = "high"; menuExpanded = false })
                }
            }
        }
        Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
            Row(Modifier.padding(horizontal = 12.dp, vertical = 9.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Text("Actual ${actualFps.toInt()} FPS", color = JarvisAccent)
                Text(resolutionText, color = JarvisMuted)
                Text("${bitrate.toInt()} kb/s", color = JarvisMuted)
                Text(if (streamStats?.optBoolean("active") == true) "Live" else "Stopped", color = JarvisMuted)
            }
        }
        Text("Active window: $activeWindow", color = JarvisMuted, style = MaterialTheme.typography.bodySmall, maxLines = 2)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.weight(1f)) {
                OutlinedButton(onClick = { resolutionMenuExpanded = true }, modifier = Modifier.fillMaxWidth()) { Text("$resolution capture") }
                DropdownMenu(expanded = resolutionMenuExpanded, onDismissRequest = { resolutionMenuExpanded = false }) {
                    listOf("360p", "540p").forEach { option ->
                        DropdownMenuItem(text = { Text(option) }, onClick = { resolution = option; resolutionMenuExpanded = false })
                    }
                }
            }
            Box(Modifier.weight(1f)) {
                OutlinedButton(onClick = { qualityMenuExpanded = true }, modifier = Modifier.fillMaxWidth()) { Text("JPEG $jpegQuality") }
                DropdownMenu(expanded = qualityMenuExpanded, onDismissRequest = { qualityMenuExpanded = false }) {
                    listOf(30, 45, 60).forEach { option ->
                        DropdownMenuItem(text = { Text("$option · ${if (option == 30) "smaller" else if (option == 60) "sharper" else "balanced"}") }, onClick = { jpegQuality = option; qualityMenuExpanded = false })
                    }
                }
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth().background(JarvisBackground), contentAlignment = Alignment.Center) {
            if (bitmap == null) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Default.Visibility, contentDescription = null, tint = JarvisAccent)
                    Text(if (linkState == LinkState.CONNECTED) "Start a screen session to view the desktop." else "Connect to the desktop first.", color = JarvisMuted)
                }
            } else {
                Image(
                    bitmap = bitmap.asImageBitmap(),
                    contentDescription = "Live desktop screen. Tap to click, long press for right click, drag to scroll.",
                    modifier = (if (fullscreen) Modifier.fillMaxSize() else Modifier.fillMaxWidth().aspectRatio(bitmap.width.toFloat() / bitmap.height.toFloat())).pointerInput(bitmap, inputActive, screenWidth, screenHeight) {
                        awaitEachGesture {
                            val down = awaitFirstDown(requireUnconsumed = false)
                            var last = down.position
                            var travelY = 0f
                            var moved = false
                            var lastRemoteMove = 0L
                            val startedAt = down.uptimeMillis
                            while (true) {
                                val event = awaitPointerEvent()
                                val change = event.changes.firstOrNull { it.id == down.id } ?: break
                                val delta = change.position - last
                                last = change.position
                                if (abs(delta.x) + abs(delta.y) > 1f) {
                                    moved = true
                                    travelY += delta.y
                                    if (inputActive && change.uptimeMillis - lastRemoteMove >= 100) {
                                        val x = (change.position.x / size.width.coerceAtLeast(1) * screenWidth).toInt().coerceIn(0, screenWidth - 1)
                                        val y = (change.position.y / size.height.coerceAtLeast(1) * screenHeight).toInt().coerceIn(0, screenHeight - 1)
                                        scope.launch {
                                            try { client.request("input.send", JSONObject().put("action", "move").put("x", x).put("y", y)) }
                                            catch (error: Exception) { onNotice(error.message ?: "Pointer move failed.") }
                                        }
                                        lastRemoteMove = change.uptimeMillis
                                    }
                                    if (abs(travelY) > 42f && inputActive) {
                                        val direction = if (travelY < 0) "down" else "up"
                                        scope.launch {
                                            try { client.request("input.send", JSONObject().put("action", "scroll").put("direction", direction).put("clicks", 1)) }
                                            catch (error: Exception) { onNotice(error.message ?: "Scroll failed.") }
                                        }
                                        travelY = 0f
                                    }
                                }
                                if (!change.pressed) {
                                    if (!moved && inputActive) {
                                        val x = (down.position.x / size.width.coerceAtLeast(1) * screenWidth).toInt().coerceIn(0, screenWidth - 1)
                                        val y = (down.position.y / size.height.coerceAtLeast(1) * screenHeight).toInt().coerceIn(0, screenHeight - 1)
                                        val button = if (change.uptimeMillis - startedAt > 550) "right" else "left"
                                        scope.launch {
                                            try { client.request("input.send", JSONObject().put("action", "click").put("x", x).put("y", y).put("button", button)) }
                                            catch (error: Exception) { onNotice(error.message ?: "Click failed.") }
                                        }
                                    }
                                    break
                                }
                            }
                        }
                    },
                )
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Button(enabled = linkState == LinkState.CONNECTED, onClick = {
                request("stream.start", JSONObject().put("profile", profile).put("resolution", resolution).put("quality", jpegQuality))
            }, modifier = Modifier.weight(1f)) { Text("Start view") }
            OutlinedButton(enabled = linkState == LinkState.CONNECTED, onClick = { request("stream.stop") }, modifier = Modifier.weight(1f)) {
                Icon(Icons.Default.Stop, contentDescription = null)
                Text("  Stop")
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedButton(enabled = linkState == LinkState.CONNECTED, onClick = {
                scope.launch {
                    try {
                        client.request(if (inputActive) "control.stop" else "control.start")
                        inputActive = !inputActive
                    } catch (error: Exception) { onNotice(error.message ?: "Could not change input control state.") }
                }
            }, modifier = Modifier.weight(1f)) { Text(if (inputActive) "Stop input" else "Enable input") }
            OutlinedButton(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", "Escape")) }, modifier = Modifier.weight(1f)) { Text("Escape") }
            OutlinedButton(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", "Tab")) }, modifier = Modifier.weight(1f)) { Text("Tab") }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(
                value = remoteText,
                onValueChange = { remoteText = it.take(500) },
                enabled = inputActive,
                modifier = Modifier.weight(1f),
                label = { Text("Type on desktop") },
                maxLines = 2,
            )
            Button(enabled = inputActive && remoteText.isNotBlank(), onClick = {
                val value = remoteText
                request("input.send", JSONObject().put("action", "type").put("text", value))
                remoteText = ""
            }) { Text("Send") }
        }
        if (activeGameName.isNotBlank()) {
            Text("Game controls · $activeGameName", color = JarvisAccent, style = MaterialTheme.typography.labelLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", gameInput.left)) }) { Text("← ${gameInput.left}") }
                OutlinedButton(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", gameInput.up)) }) { Text("↑ ${gameInput.up}") }
                OutlinedButton(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", gameInput.down)) }) { Text("↓ ${gameInput.down}") }
                OutlinedButton(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", gameInput.right)) }) { Text("→ ${gameInput.right}") }
                Button(enabled = inputActive, onClick = { request("input.send", JSONObject().put("action", "key").put("key", gameInput.action)) }) { Text(gameInput.action) }
            }
        }
        Text("Keep JARVIS open during a remote session. The Dell may not sustain the selected FPS target.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedButton(enabled = linkState == LinkState.CONNECTED, onClick = {
                if (audioActive) {
                    client.stopAudio()
                    scope.launch { try { client.request("audio.stop") } catch (error: Exception) { onNotice(error.message ?: "Could not stop audio.") } }
                } else {
                    try {
                        client.startAudio()
                        scope.launch {
                            try { client.request("audio.start") }
                            catch (error: Exception) { client.stopAudio(); onNotice(error.message ?: "Desktop audio is unavailable.") }
                        }
                    } catch (error: Exception) {
                        client.stopAudio()
                        onNotice(error.message ?: "Android audio output is unavailable.")
                    }
                }
            }, modifier = Modifier.weight(1f)) { Text(if (audioActive) "Mute desktop audio" else "Hear desktop audio") }
            Text("Uses system audio; no microphone recording.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
        }
    }
}
