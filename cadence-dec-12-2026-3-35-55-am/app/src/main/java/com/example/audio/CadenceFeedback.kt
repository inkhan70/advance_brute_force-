package com.example.audio

import android.content.Context
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager

enum class CueType {
  PHASE_TRANSITION,
  SESSION_COMPLETE,
  SOFT_TICK,
}

class CadenceFeedback(context: Context) {

  private val appContext = context.applicationContext

  private val vibrator: Vibrator? by lazy {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
      val manager = appContext.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
      manager?.defaultVibrator
    } else {
      @Suppress("DEPRECATION")
      appContext.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
    }
  }

  fun playCue(type: CueType, hapticsEnabled: Boolean, soundEnabled: Boolean) {
    if (hapticsEnabled) {
      vibrate(type)
    }
    if (soundEnabled) {
      playTone(type)
    }
  }

  private fun vibrate(type: CueType) {
    val vib = vibrator ?: return
    if (!vib.hasVibrator()) return
    runCatching {
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        val effect =
          when (type) {
            CueType.SOFT_TICK ->
              VibrationEffect.createOneShot(28L, VibrationEffect.DEFAULT_AMPLITUDE)
            CueType.PHASE_TRANSITION ->
              VibrationEffect.createWaveform(longArrayOf(0L, 70L, 60L, 90L), -1)
            CueType.SESSION_COMPLETE ->
              VibrationEffect.createWaveform(longArrayOf(0L, 90L, 70L, 90L, 70L, 140L), -1)
          }
        vib.vibrate(effect)
      } else {
        @Suppress("DEPRECATION")
        val duration =
          when (type) {
            CueType.SOFT_TICK -> 30L
            CueType.PHASE_TRANSITION -> 110L
            CueType.SESSION_COMPLETE -> 220L
          }
        @Suppress("DEPRECATION") vib.vibrate(duration)
      }
    }
  }

  private fun playTone(type: CueType) {
    runCatching {
      val generator = ToneGenerator(AudioManager.STREAM_MUSIC, 55)
      val (tone, durationMs) =
        when (type) {
          CueType.SOFT_TICK -> ToneGenerator.TONE_PROP_BEEP to 60
          CueType.PHASE_TRANSITION -> ToneGenerator.TONE_PROP_ACK to 160
          CueType.SESSION_COMPLETE -> ToneGenerator.TONE_PROP_BEEP2 to 280
        }
      generator.startTone(tone, durationMs)
      // Release asynchronously after tone finishes playing
      android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(
        { runCatching { generator.release() } },
        durationMs + 120L,
      )
    }
  }
}
