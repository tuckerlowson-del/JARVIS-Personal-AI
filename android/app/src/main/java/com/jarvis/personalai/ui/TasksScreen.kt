package com.jarvis.personalai.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.snapshots.SnapshotStateList
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.personalai.network.JarvisClient
import com.jarvis.personalai.network.LinkState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun TasksScreen(
    client: JarvisClient,
    tasks: SnapshotStateList<JSONObject>,
    pendingApproval: JSONObject?,
    onApprovalLoaded: (JSONObject) -> Unit,
    onApprovalClosed: () -> Unit,
    onNotice: (String) -> Unit,
) {
    val linkState by client.linkState.collectAsState()
    LaunchedEffect(linkState) {
        if (linkState == LinkState.CONNECTED) {
            try {
                val response = client.request("tasks.list")
                val items = response.optJSONArray("tasks") ?: JSONArray()
                tasks.clear()
                for (i in 0 until items.length()) items.optJSONObject(i)?.let(tasks::add)
            } catch (error: Exception) { onNotice(error.message ?: "Could not load task history.") }
            val approvals = try { client.request("approvals.list").optJSONArray("approvals") } catch (_: Exception) { null }
            if (pendingApproval == null && approvals != null && approvals.length() > 0) {
                approvals.optJSONObject(0)?.let(onApprovalLoaded)
                onNotice("A pending action needs your review.")
            }
        }
    }

    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Tasks and approvals", style = MaterialTheme.typography.headlineSmall)
        if (pendingApproval != null) ApprovalCard(client, pendingApproval, onApprovalClosed, onNotice)
        if (tasks.isEmpty()) {
            Text("Task history appears here after the desktop agent accepts a request.", color = JarvisMuted, modifier = Modifier.padding(top = 10.dp))
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(tasks, key = { it.optString("task_id") }) { task -> TaskCard(client, task, onNotice) }
            }
        }
    }
}

@Composable
private fun ApprovalCard(client: JarvisClient, request: JSONObject, onClose: () -> Unit, onNotice: (String) -> Unit) {
    val params = request.optJSONObject("params") ?: JSONObject()
    val method = request.optString("method", "Action")
    val expires = request.optDouble("expires_at", 0.0)
    Card(colors = CardDefaults.cardColors(containerColor = JarvisCard), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Approval requested", style = MaterialTheme.typography.titleMedium, color = JarvisAccent)
            Text("Action: $method")
            Text("Details: ${params.toString()}", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
            Text("This approval applies only to this exact action and expires at ${if (expires > 0) java.text.DateFormat.getTimeInstance().format(java.util.Date((expires * 1000).toLong())) else "soon"}.", color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { respond(client, request, true, onClose, onNotice) }) { Text("Approve") }
                OutlinedButton(onClick = { respond(client, request, false, onClose, onNotice) }) { Text("Reject") }
            }
        }
    }
}

private fun respond(client: JarvisClient, request: JSONObject, approved: Boolean, onClose: () -> Unit, onNotice: (String) -> Unit) {
    val payload = JSONObject()
        .put("approval_id", request.optString("approval_id"))
        .put("action_digest", request.optString("action_digest"))
        .put("approved", approved)
    kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch {
        try {
            client.request("approvals.respond", payload)
            onNotice(if (approved) "Action approved." else "Action rejected.")
            onClose()
        } catch (error: Exception) { onNotice(error.message ?: "Approval response failed.") }
    }
}

@Composable
private fun TaskCard(client: JarvisClient, task: JSONObject, onNotice: (String) -> Unit) {
    val state = task.optString("state", "unknown")
    val result = task.optJSONObject("result")
    Card(colors = CardDefaults.cardColors(containerColor = JarvisSurface), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(13.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(state.uppercase(), color = if (state == "completed") JarvisAccent else JarvisMuted, style = MaterialTheme.typography.labelMedium)
                Text(task.optString("task_id").take(10), color = JarvisMuted, style = MaterialTheme.typography.labelSmall)
            }
            Text(task.optString("input"))
            if (result != null) Text(result.optString("message", result.toString()), color = JarvisMuted, style = MaterialTheme.typography.bodySmall)
            if (state in setOf("created", "planning", "queued", "running", "awaiting_approval")) {
                OutlinedButton(onClick = {
                    kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch {
                        try { client.request("tasks.cancel", JSONObject().put("task_id", task.optString("task_id"))); onNotice("Cancel request sent.") }
                        catch (error: Exception) { onNotice(error.message ?: "Could not cancel this task.") }
                    }
                }) { Text("Cancel") }
            }
        }
    }
}
