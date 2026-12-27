package com.example.model

enum class FocusPhase {
  WORK,
  SHORT_BREAK,
  LONG_BREAK,
}

data class FocusPreset(
  val id: String,
  val label: String,
  val workMinutes: Int,
  val shortBreakMinutes: Int,
  val longBreakMinutes: Int,
  val cyclesBeforeLongBreak: Int = 4,
)

val DefaultFocusPresets =
  listOf(
    FocusPreset(
      id = "deep",
      label = "Deep 25/5",
      workMinutes = 25,
      shortBreakMinutes = 5,
      longBreakMinutes = 15,
    ),
    FocusPreset(
      id = "sprint",
      label = "Sprint 50/10",
      workMinutes = 50,
      shortBreakMinutes = 10,
      longBreakMinutes = 20,
    ),
    FocusPreset(
      id = "flow",
      label = "Flow 15/3",
      workMinutes = 15,
      shortBreakMinutes = 3,
      longBreakMinutes = 10,
    ),
    FocusPreset(
      id = "custom",
      label = "Custom",
      workMinutes = 25,
      shortBreakMinutes = 5,
      longBreakMinutes = 15,
    ),
  )

data class FocusUiState(
  val selectedPresetId: String = "deep",
  val customWorkMinutes: Int = 25,
  val customBreakMinutes: Int = 5,
  val phase: FocusPhase = FocusPhase.WORK,
  val currentCycle: Int = 1,
  val totalCycles: Int = 4,
  val totalDurationMs: Long = 25 * 60_000L,
  val remainingMs: Long = 25 * 60_000L,
  val isRunning: Boolean = false,
  val completedWorkSessions: Int = 0,
  val totalFocusedMinutes: Int = 0,
) {
  val progress: Float
    get() =
      if (totalDurationMs <= 0L) 0f
      else (1f - (remainingMs.toFloat() / totalDurationMs.toFloat())).coerceIn(0f, 1f)
}

enum class IntervalPhase {
  IDLE,
  PREP,
  WORK,
  REST,
  COMPLETE,
}

data class IntervalPreset(
  val id: String,
  val label: String,
  val workSeconds: Int,
  val restSeconds: Int,
  val rounds: Int,
)

val DefaultIntervalPresets =
  listOf(
    IntervalPreset(id = "tabata", label = "Tabata 20/10", workSeconds = 20, restSeconds = 10, rounds = 8),
    IntervalPreset(id = "emom", label = "EMOM 45/15", workSeconds = 45, restSeconds = 15, rounds = 10),
    IntervalPreset(id = "sprint", label = "Sprint 30/30", workSeconds = 30, restSeconds = 30, rounds = 6),
    IntervalPreset(id = "mobility", label = "Mobility 40/15", workSeconds = 40, restSeconds = 15, rounds = 5),
  )

data class IntervalUiState(
  val selectedPresetId: String = "tabata",
  val workSeconds: Int = 20,
  val restSeconds: Int = 10,
  val totalRounds: Int = 8,
  val currentRound: Int = 1,
  val phase: IntervalPhase = IntervalPhase.IDLE,
  val phaseTotalMs: Long = 20_000L,
  val remainingMs: Long = 20_000L,
  val isRunning: Boolean = false,
) {
  val phaseProgress: Float
    get() =
      if (phase == IntervalPhase.IDLE || phaseTotalMs <= 0L) 0f
      else (1f - (remainingMs.toFloat() / phaseTotalMs.toFloat())).coerceIn(0f, 1f)

  val totalSessionSeconds: Int
    get() = (workSeconds * totalRounds) + (restSeconds * (totalRounds - 1).coerceAtLeast(0))
}

enum class BreathPhase {
  IDLE,
  INHALE,
  HOLD_IN,
  EXHALE,
  HOLD_OUT,
}

data class BreathPattern(
  val id: String,
  val name: String,
  val subtitle: String,
  val inhaleSec: Int,
  val holdInSec: Int,
  val exhaleSec: Int,
  val holdOutSec: Int,
) {
  val rhythmTag: String
    get() = listOf(inhaleSec, holdInSec, exhaleSec, holdOutSec).filter { it > 0 }.joinToString("·")
}

val DefaultBreathPatterns =
  listOf(
    BreathPattern(
      id = "box",
      name = "Box Breathing",
      subtitle = "Equal 4-part grounding cadence",
      inhaleSec = 4,
      holdInSec = 4,
      exhaleSec = 4,
      holdOutSec = 4,
    ),
    BreathPattern(
      id = "calm478",
      name = "4-7-8 Calm",
      subtitle = "Extended exhale for deep rest",
      inhaleSec = 4,
      holdInSec = 7,
      exhaleSec = 8,
      holdOutSec = 0,
    ),
    BreathPattern(
      id = "coherent",
      name = "Coherent 5-5",
      subtitle = "Balanced heart-rate resonance",
      inhaleSec = 5,
      holdInSec = 0,
      exhaleSec = 5,
      holdOutSec = 0,
    ),
    BreathPattern(
      id = "energize",
      name = "Energize 4-2",
      subtitle = "Crisp uplifting breath ratio",
      inhaleSec = 4,
      holdInSec = 0,
      exhaleSec = 2,
      holdOutSec = 0,
    ),
  )

data class BreathUiState(
  val selectedPattern: BreathPattern = DefaultBreathPatterns.first(),
  val phase: BreathPhase = BreathPhase.IDLE,
  val phaseDurationMs: Long = 4_000L,
  val phaseRemainingMs: Long = 4_000L,
  val isRunning: Boolean = false,
  val completedCycles: Int = 0,
) {
  val orbScale: Float
    get() {
      val fraction =
        if (phaseDurationMs <= 0L) 0f
        else (1f - (phaseRemainingMs.toFloat() / phaseDurationMs.toFloat())).coerceIn(0f, 1f)
      return when (phase) {
        BreathPhase.IDLE -> 0.48f
        BreathPhase.INHALE -> 0.42f + (0.58f * fraction)
        BreathPhase.HOLD_IN -> 1.0f
        BreathPhase.EXHALE -> 1.0f - (0.58f * fraction)
        BreathPhase.HOLD_OUT -> 0.42f
      }
    }
}
