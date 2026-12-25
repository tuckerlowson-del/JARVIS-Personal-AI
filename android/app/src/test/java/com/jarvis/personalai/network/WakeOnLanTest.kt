package com.jarvis.personalai.network

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class WakeOnLanTest {
    @Test
    fun magicPacketHasSixSyncBytesAndSixteenMacCopies() {
        val packet = WakeOnLan.magicPacket("01:23:45:67:89:AB")
        assertEquals(102, packet.size)
        assertEquals(List(6) { 0xff.toByte() }, packet.take(6))
        val mac = listOf(1, 35, 69, 103, 137, 171).map(Int::toByte)
        assertEquals(mac, packet.drop(6).take(6))
        assertEquals(mac, packet.takeLast(6))
    }

    @Test
    fun rejectsMalformedMacAddresses() {
        assertThrows(IllegalArgumentException::class.java) { WakeOnLan.magicPacket("not-a-mac") }
    }
}
