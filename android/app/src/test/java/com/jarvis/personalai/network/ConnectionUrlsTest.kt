package com.jarvis.personalai.network

import com.jarvis.personalai.security.ConnectionSettings
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class ConnectionUrlsTest {
    @Test
    fun directConnectionUsesTlsAndTheAgentSocketPath() {
        assertEquals("wss://192.168.1.8:47825/v1/socket", ConnectionUrls.directSocketUrl("https://192.168.1.8:47825/"))
    }

    @Test
    fun directConnectionRejectsCleartextAndCredentialUrls() {
        assertThrows(IllegalArgumentException::class.java) { ConnectionUrls.directSocketUrl("http://192.168.1.8:47825") }
        assertThrows(IllegalArgumentException::class.java) { ConnectionUrls.normalizeHttpUrl("https://user:password@example.com") }
        assertThrows(IllegalArgumentException::class.java) { ConnectionUrls.normalizeHttpUrl("https://example.com/path") }
    }

    @Test
    fun relayUrlContainsHostIdAndPhoneRole() {
        val settings = ConnectionSettings(relayUrl = "https://jarvis.example.workers.dev", hostDeviceId = "Z1AAAAAAAAAAAAAAA")
        assertEquals("wss://jarvis.example.workers.dev/v1/relay/Z1AAAAAAAAAAAAAAA/phone", ConnectionUrls.relaySocketUrl(settings))
    }

    @Test
    fun fingerprintNormalizationAcceptsColonSeparatedHex() {
        assertEquals("ab".repeat(32), ConnectionUrls.fingerprint("AB:".repeat(31) + "AB"))
        assertThrows(IllegalArgumentException::class.java) { ConnectionUrls.fingerprint("abcd") }
    }
}
