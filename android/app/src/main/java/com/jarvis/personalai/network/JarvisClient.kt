package com.jarvis.personalai.network

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.launch
import okhttp3.Call
import okhttp3.Callback
import okhttp3.ConnectionSpec
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import okio.ByteString
import org.json.JSONObject
import java.io.IOException
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import com.jarvis.personalai.security.ConnectionSettings

enum class LinkState { DISCONNECTED, CONNECTING, WAITING_FOR_PC, CONNECTED, ERROR }

data class JarvisEvent(val topic: String, val payload: JSONObject)

class JarvisClient {
    private val reconnectScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var reconnectJob: Job? = null
    private var reconnectAttempt = 0
    private var shouldReconnect = false
    private val mutableLinkState = MutableStateFlow(LinkState.DISCONNECTED)
    val linkState: StateFlow<LinkState> = mutableLinkState

    private val mutableStatus = MutableStateFlow<JSONObject?>(null)
    val status: StateFlow<JSONObject?> = mutableStatus

    private val mutableCapabilities = MutableStateFlow<JSONObject?>(null)
    val capabilities: StateFlow<JSONObject?> = mutableCapabilities

    private val mutableFrame = MutableStateFlow<Bitmap?>(null)
    val frame: StateFlow<Bitmap?> = mutableFrame

    private val mutableStreamStats = MutableStateFlow<JSONObject?>(null)
    val streamStats: StateFlow<JSONObject?> = mutableStreamStats

    private val mutableAudioEnabled = MutableStateFlow(false)
    val audioEnabled: StateFlow<Boolean> = mutableAudioEnabled

    private val mutableEvents = MutableSharedFlow<JarvisEvent>(extraBufferCapacity = 64)
    val events: SharedFlow<JarvisEvent> = mutableEvents

    private val pending = ConcurrentHashMap<String, CompletableDeferred<JSONObject>>()
    private val requestCounter = java.util.concurrent.atomic.AtomicLong()
    private var socket: WebSocket? = null
    private var httpClient: OkHttpClient? = null
    private var current: ConnectionSettings? = null
    private var useRelay = false
    private var authSent = false
    private var audioTrack: AudioTrack? = null
    private val frameTimes = ArrayDeque<Long>()

    fun connect(settings: ConnectionSettings) {
        disconnect()
        if (settings.token.isBlank() || settings.hostDeviceId.isBlank()) {
            mutableLinkState.value = LinkState.ERROR
            mutableEvents.tryEmit(JarvisEvent("connection.error", JSONObject().put("message", "Pair this phone with JARVIS first.")))
            return
        }
        current = settings
        shouldReconnect = true
        reconnectAttempt = 0
        openSocket(settings)
    }

    private fun openSocket(settings: ConnectionSettings) {
        useRelay = settings.relayUrl.isNotBlank()
        mutableLinkState.value = LinkState.CONNECTING
        authSent = false
        val client = if (useRelay) {
            OkHttpClient.Builder()
                .connectTimeout(10, TimeUnit.SECONDS)
                .readTimeout(0, TimeUnit.MILLISECONDS)
                .pingInterval(20, TimeUnit.SECONDS)
                .build()
        } else {
            try {
                pinnedClient(settings.fingerprint)
            } catch (error: Exception) {
                mutableLinkState.value = LinkState.ERROR
                mutableEvents.tryEmit(JarvisEvent("connection.error", JSONObject().put("message", error.message ?: "Invalid certificate fingerprint")))
                return
            }
        }
        httpClient = client
        val url = try {
            if (useRelay) ConnectionUrls.relaySocketUrl(settings) else ConnectionUrls.directSocketUrl(settings.directUrl)
        } catch (error: Exception) {
            mutableLinkState.value = LinkState.ERROR
            mutableEvents.tryEmit(JarvisEvent("connection.error", JSONObject().put("message", error.message ?: "Invalid desktop URL")))
            return
        }
        val request = Request.Builder().url(url).build()
        socket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                if (!useRelay) sendAuth(webSocket, settings)
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                handleText(webSocket, text, settings)
            }

            override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                handleFrame(bytes.toByteArray())
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                retryConnection(webSocket, settings, t.message ?: "Connection failed")
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                retryConnection(webSocket, settings, reason.ifBlank { "Connection closed" })
            }
        })
    }

    private fun retryConnection(failedSocket: WebSocket, settings: ConnectionSettings, message: String) {
        if (socket !== failedSocket || !shouldReconnect || current != settings) {
            if (!shouldReconnect) mutableLinkState.value = LinkState.DISCONNECTED
            return
        }
        mutableLinkState.value = LinkState.ERROR
        pending.forEach { (_, waiter) -> waiter.completeExceptionally(IOException(message)) }
        pending.clear()
        mutableEvents.tryEmit(JarvisEvent("connection.error", JSONObject().put("message", message).put("reconnecting", true)))
        reconnectJob?.cancel()
        val waitMs = minOf(30_000L, 1_000L shl reconnectAttempt.coerceAtMost(5))
        reconnectAttempt += 1
        reconnectJob = reconnectScope.launch {
            delay(waitMs)
            if (shouldReconnect && current == settings) {
                socket = null
                httpClient?.connectionPool?.evictAll()
                httpClient?.dispatcher?.executorService?.shutdown()
                httpClient = null
                openSocket(settings)
            }
        }
    }

    fun disconnect() {
        shouldReconnect = false
        reconnectJob?.cancel()
        reconnectJob = null
        stopAudio()
        socket?.close(1000, "User disconnected")
        socket = null
        httpClient?.dispatcher?.executorService?.shutdown()
        httpClient = null
        current = null
        useRelay = false
        authSent = false
        mutableLinkState.value = LinkState.DISCONNECTED
        mutableFrame.value = null
        mutableStreamStats.value = null
        mutableCapabilities.value = null
        pending.forEach { (_, waiter) -> waiter.completeExceptionally(IOException("Disconnected")) }
        pending.clear()
    }

    suspend fun pairDirect(url: String, fingerprint: String, code: String, deviceName: String): ConnectionSettings = withContext(Dispatchers.IO) {
        val normalized = ConnectionUrls.normalizeHttpUrl(url)
        val client = pinnedClient(fingerprint)
        val body = JSONObject().put("code", code.trim()).put("device_name", deviceName).toString()
        val request = Request.Builder()
            .url(normalized.trimEnd('/') + "/v1/pair")
            .post(body.toRequestBody("application/json; charset=utf-8".toMediaType()))
            .build()
        client.newCall(request).execute().use { response ->
            val responseText = response.body?.string().orEmpty()
            val json = try { JSONObject(responseText) } catch (_: Exception) { JSONObject() }
            if (!response.isSuccessful) throw IOException(json.optString("error", "Pairing failed with HTTP ${response.code}"))
            val hostId = json.optString("host_device_id")
            val token = json.optString("token")
            if (hostId.isBlank() || token.isBlank()) throw IOException("Desktop returned an invalid pairing response")
            ConnectionSettings(
                directUrl = normalized,
                fingerprint = ConnectionUrls.fingerprint(fingerprint),
                relayUrl = json.optString("relay_url"),
                hostDeviceId = hostId,
                pairedDeviceId = json.optString("device_id"),
                token = token,
                deviceName = deviceName,
            )
        }
    }

    suspend fun request(method: String, params: JSONObject = JSONObject()): JSONObject {
        if (mutableLinkState.value != LinkState.CONNECTED) throw IOException("Connect to your JARVIS desktop first")
        val id = "android-${requestCounter.incrementAndGet()}-${System.nanoTime()}"
        val envelope = JSONObject()
            .put("protocol_version", 1)
            .put("type", "request")
            .put("id", id)
            .put("sent_at", System.currentTimeMillis() / 1000.0)
            .put("method", method)
            .put("params", params)
        val deferred = CompletableDeferred<JSONObject>()
        pending[id] = deferred
        if (socket?.send(envelope.toString()) != true) {
            pending.remove(id)
            throw IOException("The connection is no longer available")
        }
        return try {
            withTimeout(35_000) { deferred.await() }
        } finally {
            pending.remove(id)
        }
    }

    private fun sendAuth(webSocket: WebSocket, settings: ConnectionSettings) {
        if (authSent) return
        authSent = true
        val auth = JSONObject()
            .put("protocol_version", 1)
            .put("type", "auth")
            .put("id", "auth")
            .put("sent_at", System.currentTimeMillis() / 1000.0)
            .put("device_id", settings.pairedDeviceId)
            .put("token", settings.token)
            .put("device_name", settings.deviceName)
        if (!webSocket.send(auth.toString())) mutableLinkState.value = LinkState.ERROR
    }

    private fun handleText(webSocket: WebSocket, text: String, settings: ConnectionSettings) {
        val json = try { JSONObject(text) } catch (_: Exception) { return }
        when (json.optString("type")) {
            "relay.waiting" -> mutableLinkState.value = LinkState.WAITING_FOR_PC
            "relay.peer_ready" -> {
                mutableLinkState.value = LinkState.CONNECTING
                sendAuth(webSocket, settings)
            }
            "authenticated" -> {
                reconnectAttempt = 0
                mutableLinkState.value = LinkState.CONNECTED
            }
            "response" -> {
                val id = json.optString("id")
                val waiter = pending[id] ?: return
                if (json.optBoolean("ok")) {
                    val result = json.optJSONObject("result") ?: JSONObject()
                    if (result.has("cpu_percent")) mutableStatus.value = result
                    if (result.has("x11_capture") || result.has("session_type")) mutableCapabilities.value = result
                    waiter.complete(result)
                } else {
                    val error = json.optJSONObject("error") ?: JSONObject()
                    waiter.completeExceptionally(IOException(error.optString("message", "Request failed")))
                }
            }
            "event" -> {
                val topic = json.optString("topic")
                val payload = json.optJSONObject("payload") ?: JSONObject()
                when (topic) {
                    "stream.stats" -> mutableStreamStats.value = payload
                    "stream.error" -> mutableEvents.tryEmit(JarvisEvent(topic, payload))
                    "task.update" -> mutableEvents.tryEmit(JarvisEvent(topic, payload))
                    "approval.request" -> mutableEvents.tryEmit(JarvisEvent(topic, payload))
                    "protocol.error" -> mutableEvents.tryEmit(JarvisEvent(topic, payload))
                    else -> mutableEvents.tryEmit(JarvisEvent(topic, payload))
                }
            }
        }
    }

    private fun handleFrame(frame: ByteArray) {
        if (frame.size > 4 && frame[0] == 'J'.code.toByte() && frame[1] == 'V'.code.toByte() && frame[2] == 'A'.code.toByte() && frame[3] == '1'.code.toByte()) {
            audioTrack?.write(frame, 4, frame.size - 4, AudioTrack.WRITE_BLOCKING)
            return
        }
        if (frame.size < 14 || frame[0] != 'J'.code.toByte() || frame[1] != 'V'.code.toByte() || frame[2] != 'S'.code.toByte() || frame[3] != '1'.code.toByte()) return
        val bitmap = BitmapFactory.decodeByteArray(frame, 12, frame.size - 12) ?: return
        mutableFrame.value = bitmap
        synchronized(frameTimes) {
            val now = System.currentTimeMillis()
            frameTimes.addLast(now)
            while (frameTimes.isNotEmpty() && now - frameTimes.first() > 5000) frameTimes.removeFirst()
            mutableStreamStats.value = (mutableStreamStats.value ?: JSONObject())
                .put("actual_display_fps", if (frameTimes.size > 1) (frameTimes.size - 1) / ((now - frameTimes.first()).coerceAtLeast(1) / 1000.0) else 0.0)
        }
    }

    fun startAudio() {
        if (audioTrack != null) return
        val minimum = AudioTrack.getMinBufferSize(48_000, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT)
        require(minimum > 0) { "Android cannot create a 48 kHz stereo audio output." }
        val format = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setSampleRate(48_000)
            .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
            .build()
        val attributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
            .build()
        val track = AudioTrack.Builder()
            .setAudioAttributes(attributes)
            .setAudioFormat(format)
            .setBufferSizeInBytes(maxOf(minimum * 2, 16_384))
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()
        track.play()
        audioTrack = track
        mutableAudioEnabled.value = true
    }

    fun stopAudio() {
        val track = audioTrack ?: return
        audioTrack = null
        mutableAudioEnabled.value = false
        try { track.pause(); track.flush(); track.stop() } catch (_: IllegalStateException) { }
        track.release()
    }

    private fun pinnedClient(fingerprint: String): OkHttpClient {
        val expected = ConnectionUrls.fingerprint(fingerprint)
        val trustManager = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                throw CertificateException("Client certificates are not accepted")
            }

            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                val certificate = chain?.firstOrNull() ?: throw CertificateException("No desktop certificate")
                val actual = MessageDigest.getInstance("SHA-256").digest(certificate.encoded).joinToString("") { "%02x".format(it.toInt() and 0xff) }
                if (!MessageDigest.isEqual(actual.toByteArray(), expected.toByteArray())) throw CertificateException("Desktop TLS fingerprint did not match")
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        val context = SSLContext.getInstance("TLS")
        context.init(null, arrayOf(trustManager), SecureRandom())
        val verifier = HostnameVerifier { _, _ -> true }
        return OkHttpClient.Builder()
            .sslSocketFactory(context.socketFactory, trustManager)
            .hostnameVerifier(verifier)
            .connectionSpecs(listOf(ConnectionSpec.MODERN_TLS))
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(0, TimeUnit.MILLISECONDS)
            .build()
    }

}
