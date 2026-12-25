package com.jarvis.personalai.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

data class ConnectionSettings(
    val directUrl: String = "",
    val fingerprint: String = "",
    val relayUrl: String = "",
    val hostDeviceId: String = "",
    val pairedDeviceId: String = "",
    val token: String = "",
    val deviceName: String = "Android phone",
    val wolMac: String = "",
    val wolBroadcast: String = "255.255.255.255",
)

/** Encrypts the paired desktop token with a non-exportable Android Keystore key. */
class CredentialVault(context: Context) {
    private val preferences = context.getSharedPreferences("jarvis_secure", Context.MODE_PRIVATE)

    fun save(settings: ConnectionSettings) {
        val json = JSONObject()
            .put("direct_url", settings.directUrl)
            .put("fingerprint", settings.fingerprint)
            .put("relay_url", settings.relayUrl)
            .put("host_device_id", settings.hostDeviceId)
            .put("paired_device_id", settings.pairedDeviceId)
            .put("token", settings.token)
            .put("device_name", settings.deviceName)
            .put("wol_mac", settings.wolMac)
            .put("wol_broadcast", settings.wolBroadcast)
            .toString()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val encrypted = cipher.iv + cipher.doFinal(json.toByteArray(Charsets.UTF_8))
        check(preferences.edit().putString(DATA_KEY, Base64.encodeToString(encrypted, Base64.NO_WRAP)).commit())
    }

    fun load(): ConnectionSettings? {
        val encoded = preferences.getString(DATA_KEY, null) ?: return null
        return try {
            val encrypted = Base64.decode(encoded, Base64.NO_WRAP)
            require(encrypted.size > 12)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), javax.crypto.spec.GCMParameterSpec(128, encrypted.copyOfRange(0, 12)))
            val json = JSONObject(String(cipher.doFinal(encrypted.copyOfRange(12, encrypted.size)), Charsets.UTF_8))
            ConnectionSettings(
                directUrl = json.optString("direct_url"),
                fingerprint = json.optString("fingerprint"),
                relayUrl = json.optString("relay_url"),
                hostDeviceId = json.optString("host_device_id"),
                pairedDeviceId = json.optString("paired_device_id"),
                token = json.optString("token"),
                deviceName = json.optString("device_name", "Android phone"),
                wolMac = json.optString("wol_mac"),
                wolBroadcast = json.optString("wol_broadcast", "255.255.255.255"),
            )
        } catch (_: Exception) {
            null
        }
    }

    fun clear() {
        preferences.edit().remove(DATA_KEY).commit()
    }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = store.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) return existing
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build(),
        )
        return generator.generateKey()
    }

    private companion object {
        const val KEY_ALIAS = "jarvis-paired-device-token-v1"
        const val DATA_KEY = "paired_connection"
    }
}
