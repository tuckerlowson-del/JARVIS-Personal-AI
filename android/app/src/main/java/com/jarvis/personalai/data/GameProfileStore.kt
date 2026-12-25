package com.jarvis.personalai.data

import android.content.Context
import org.json.JSONObject

data class GameInputProfile(
    val up: String = "W",
    val down: String = "S",
    val left: String = "A",
    val right: String = "D",
    val action: String = "space",
    val streamProfile: String = "standard",
)

class GameProfileStore(context: Context) {
    private val preferences = context.getSharedPreferences("jarvis-game-profiles", Context.MODE_PRIVATE)

    fun activeGameId(): String = preferences.getString("active_game_id", "").orEmpty()
    fun activeGameName(): String = preferences.getString("active_game_name", "").orEmpty()

    fun selectGame(id: String, name: String) {
        preferences.edit().putString("active_game_id", id).putString("active_game_name", name).apply()
    }

    fun profile(gameId: String = activeGameId()): GameInputProfile {
        if (gameId.isBlank()) return GameInputProfile()
        val json = try { JSONObject(preferences.getString("profile:$gameId", "{}").orEmpty()) } catch (_: Exception) { JSONObject() }
        fun key(name: String, fallback: String): String = json.optString(name, fallback).takeIf { it in SAFE_KEYS } ?: fallback
        return GameInputProfile(
            up = key("up", "W"), down = key("down", "S"), left = key("left", "A"),
            right = key("right", "D"), action = key("action", "space"),
            streamProfile = json.optString("stream_profile", "standard").takeIf { it in setOf("standard", "high") } ?: "standard",
        )
    }

    fun saveProfile(gameId: String, profile: GameInputProfile) {
        require(gameId.isNotBlank() && profile.streamProfile in setOf("standard", "high") && listOf(profile.up, profile.down, profile.left, profile.right, profile.action).all { it in SAFE_KEYS })
        val json = JSONObject()
            .put("up", profile.up).put("down", profile.down).put("left", profile.left)
            .put("right", profile.right).put("action", profile.action).put("stream_profile", profile.streamProfile)
        preferences.edit().putString("profile:$gameId", json.toString()).apply()
    }

    companion object {
        val SAFE_KEYS = listOf("W", "A", "S", "D", "Up", "Down", "Left", "Right", "space", "Return", "Tab", "Escape", "Q", "E", "1", "2", "3", "4")
    }
}
