package com.jarvis.personalai.ui

import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.graphics.Color

val JarvisBackground = Color(0xFF07111F)
val JarvisSurface = Color(0xFF111D2C)
val JarvisCard = Color(0xFF162437)
val JarvisAccent = Color(0xFF56C8F2)
val JarvisText = Color(0xFFE6F1FA)
val JarvisMuted = Color(0xFF9BAEC2)

fun darkJarvisColors() = darkColorScheme(
    primary = JarvisAccent,
    onPrimary = Color(0xFF062031),
    secondary = Color(0xFF79D9E5),
    background = JarvisBackground,
    surface = JarvisSurface,
    onBackground = JarvisText,
    onSurface = JarvisText,
    error = Color(0xFFFF7A85),
)
