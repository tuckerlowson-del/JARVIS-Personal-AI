package com.jarvis.personalai.network

import com.jarvis.personalai.security.ConnectionSettings

/** URL and fingerprint rules shared by pairing, direct connections, and relay connections. */
object ConnectionUrls {
    fun normalizeHttpUrl(raw: String): String {
        val value = raw.trim().trimEnd('/')
        require(value.length <= 512) { "The desktop address is too long." }
        val uri = try { java.net.URI(value) } catch (_: Exception) { throw IllegalArgumentException("Enter a valid HTTPS desktop address.") }
        require(uri.scheme.equals("https", true) && !uri.host.isNullOrBlank()) { "Direct JARVIS pairing requires an https:// URL." }
        require(uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null && uri.path.isNullOrEmpty()) {
            "Enter only the desktop host address, without credentials, path, query, or fragment."
        }
        return uri.toASCIIString().trimEnd('/')
    }

    fun directSocketUrl(raw: String): String = normalizeHttpUrl(raw)
        .replaceFirst(Regex("^https://", RegexOption.IGNORE_CASE), "wss://") + "/v1/socket"

    fun relaySocketUrl(settings: ConnectionSettings): String {
        val base = settings.relayUrl.trim().trimEnd('/')
        require(base.length <= 512) { "The relay address is too long." }
        val uri = try { java.net.URI(base) } catch (_: Exception) { throw IllegalArgumentException("Enter a valid relay address.") }
        require((uri.scheme.equals("https", true) || uri.scheme.equals("wss", true)) && !uri.host.isNullOrBlank()) { "Relay URL must use https:// or wss://." }
        require(uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null && uri.path in listOf("", "/", "/v1/relay")) {
            "Enter a relay origin, with an optional /v1/relay path and no credentials or query."
        }
        require(settings.hostDeviceId.matches(Regex("^[A-Za-z0-9_-]{16,64}$"))) { "The paired desktop identifier is invalid." }
        val wsBase = "wss://${uri.rawAuthority}"
        val route = if (wsBase.endsWith("/v1/relay")) wsBase else "$wsBase/v1/relay"
        return "$route/${settings.hostDeviceId}/phone"
    }

    fun fingerprint(raw: String): String {
        val normalized = raw.filter { it.isDigit() || it.lowercaseChar() in 'a'..'f' }.lowercase()
        require(normalized.length == 64 && normalized.all { it.isDigit() || it in 'a'..'f' }) {
            "Enter the full 64-character SHA-256 certificate fingerprint from the Dell."
        }
        return normalized
    }
}
