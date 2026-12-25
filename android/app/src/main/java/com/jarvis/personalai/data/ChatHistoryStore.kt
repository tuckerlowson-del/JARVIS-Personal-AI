package com.jarvis.personalai.data

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

data class ChatEntry(val role: String, val text: String, val createdAt: Long)

class ChatHistoryStore(context: Context) : SQLiteOpenHelper(context, "jarvis-chat.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, text TEXT NOT NULL, created_at INTEGER NOT NULL)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    @Synchronized
    fun append(role: String, text: String) {
        val db = writableDatabase
        db.execSQL("INSERT INTO messages(role,text,created_at) VALUES(?,?,?)", arrayOf(role, text.take(8000), System.currentTimeMillis()))
        db.execSQL("DELETE FROM messages WHERE id NOT IN (SELECT id FROM messages ORDER BY id DESC LIMIT 400)")
    }

    @Synchronized
    fun load(): List<ChatEntry> {
        val result = mutableListOf<ChatEntry>()
        readableDatabase.rawQuery("SELECT role,text,created_at FROM messages ORDER BY id DESC LIMIT 200", null).use { cursor ->
            while (cursor.moveToNext()) result += ChatEntry(cursor.getString(0), cursor.getString(1), cursor.getLong(2))
        }
        return result.asReversed()
    }

    @Synchronized
    fun clearHistory() {
        writableDatabase.delete("messages", null, null)
    }
}
