# Android setup

Open `android/` in Android Studio with JDK 17 and SDK Platform 36. Gradle uses its project wrapper. Run the app on an Android 8.0/API 26 or newer phone.

Start the desktop agent, run `jarvis-agent pair`, and enter the desktop HTTPS URL, its SHA-256 TLS fingerprint, and the single-use pairing code in Settings. The Android app stores the issued phone token encrypted with Android Keystore. Microphone permission is requested only when the user taps push-to-talk; Android's speech recognizer provides the transcript and Android TextToSpeech speaks the result.

Push-to-talk asks for microphone permission only after the user taps the microphone. Task updates can produce Android notifications after notification permission is granted. Per-game controls and stream presets are set in Games; remote input must be enabled before the on-screen keys or text input work. The Wake-on-LAN card sends a packet only from the phone's current LAN.

Keep the app open during remote control and screen viewing. The app retries a failed socket with bounded backoff while the process is alive, then stops the connection if Android destroys the process; continuous background streaming has not been enabled.
