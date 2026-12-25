package com.jarvis.personalai.network

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress

object WakeOnLan {
    fun magicPacket(mac: String): ByteArray {
        require(mac.matches(Regex("^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$"))) { "Enter a MAC address in AA:BB:CC:DD:EE:FF format." }
        val address = mac.split(":").map { it.toInt(16).toByte() }.toByteArray()
        return ByteArray(6) { 0xff.toByte() } + ByteArray(16 * address.size).let { copies ->
            for (index in 0 until 16) System.arraycopy(address, 0, copies, index * address.size, address.size)
            copies
        }
    }

    fun send(mac: String, broadcast: String): Int {
        val packet = magicPacket(mac)
        require(broadcast.matches(Regex("^[0-9]{1,3}(?:\\.[0-9]{1,3}){3}$"))) { "Enter a numeric private IPv4 broadcast address." }
        require(broadcast.split(".").all { it.toInt() in 0..255 }) { "The IPv4 broadcast address is invalid." }
        val target = InetAddress.getByName(broadcast)
        require(target is Inet4Address && (broadcast == "255.255.255.255" || target.isSiteLocalAddress)) {
            "Wake-on-LAN is limited to the local IPv4 network."
        }
        DatagramSocket().use { socket ->
            socket.broadcast = true
            socket.send(DatagramPacket(packet, packet.size, target, 9))
        }
        return packet.size
    }
}
