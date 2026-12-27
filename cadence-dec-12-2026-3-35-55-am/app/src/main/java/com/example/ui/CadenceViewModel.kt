package com.example.ui

import android.os.SystemClock
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.audio.CadenceFeedback
import com.example.audio.CueType
import com.example.data.PreferencesRepository
import com.example.data.UserPreferences
import com.example.model.BreathPattern
import com.example.model.BreathPhase
import com.example.model.BreathUiState
import com.example.model.DefaultBreathPatterns
import com.example.model.DefaultFocusPresets
import com.example.model.DefaultIntervalPresets
import com.example.model.FocusPhase
import com.example.model.FocusUiState
import com.example.model.IntervalPhase
import com.example.model.IntervalPreset
import com.example.model.IntervalUiState
import com.example.ui.theme.ThemePreference
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class CadenceViewModel(
  private val preferencesRepository: PreferencesRepository,
  private val feedback: CadenceFeedback,
) : ViewModel() {

  val preferences: StateFlow<UserPreferences> =
    preferencesRepository.preferences.stateIn(
      scope = viewModelScope,
      started = SharingStarted.Eagerly,
      initialValue = UserPreferences(),
    )

  private val _focusState = MutableStateFlow(FocusUiState())
  val focusState: StateFlow<FocusUiState> = _focusState.asStateFlow()

  private val _intervalState = MutableStateFlow(IntervalUiState())
  val intervalState: StateFlow<IntervalUiState> = _intervalState.asStateFlow()

  private val _breathState = MutableStateFlow(BreathUiState())
  val breathState: StateFlow<BreathUiState> = _breathState.asStateFlow()

  private var focusJob: Job? = null
  private var intervalJob: Job? = null
  private var breathJob: Job? = null

  init {
    viewModelScope.launch {
      val initialPrefs = preferencesRepository.preferences.first()
      val preset =
        DefaultFocusPresets.find { it.id == initialPrefs.selectedFocusPresetId }
          ?: DefaultFocusPresets.first()
      val workMin =
        if (preset.id == "custom") initialPrefs.customFocusMinutes else preset.workMinutes
      val durationMs = workMin * 60_000L
      _focusState.update {
        it.copy(
          selectedPresetId = preset.id,
          customWorkMinutes = initialPrefs.customFocusMinutes,
          customBreakMinutes = initialPrefs.customBreakMinutes,
          totalDurationMs = durationMs,
          remainingMs = durationMs,
        )
      }
    }
  }

  // --- Focus Controls ---

  fun selectFocusPreset(presetId: String) {
    focusJob?.cancel()
    val state = _focusState.value
    val preset = DefaultFocusPresets.find { it.id == presetId } ?: DefaultFocusPresets.first()
    val workMin = if (preset.id == "custom") state.customWorkMinutes else preset.workMinutes
    val durationMs = workMin * 60_000L
    _focusState.update {
      it.copy(
        selectedPresetId = preset.id,
        phase = FocusPhase.WORK,
        currentCycle = 1,
        totalCycles = preset.cyclesBeforeLongBreak,
        totalDurationMs = durationMs,
        remainingMs = durationMs,
        isRunning = false,
      )
    }
    viewModelScope.launch { preferencesRepository.setFocusPreset(presetId) }
  }

  fun applyCustomFocusDurations(workMinutes: Int, breakMinutes: Int) {
    focusJob?.cancel()
    val safeWork = workMinutes.coerceIn(5, 90)
    val safeBreak = breakMinutes.coerceIn(1, 30)
    val durationMs = safeWork * 60_000L
    _focusState.update {
      it.copy(
        selectedPresetId = "custom",
        customWorkMinutes = safeWork,
        customBreakMinutes = safeBreak,
        phase = FocusPhase.WORK,
        currentCycle = 1,
        totalDurationMs = durationMs,
        remainingMs = durationMs,
        isRunning = false,
      )
    }
    viewModelScope.launch {
      preferencesRepository.setCustomFocusDurations(safeWork, safeBreak)
    }
  }

  fun toggleFocusTimer() {
    if (_focusState.value.isRunning) {
      pauseFocusTimer()
    } else {
      startFocusTimer()
    }
  }

  private fun startFocusTimer() {
    focusJob?.cancel()
    _focusState.update { it.copy(isRunning = true) }
    focusJob =
      viewModelScope.launch {
        var endAt = SystemClock.elapsedRealtime() + _focusState.value.remainingMs
        while (isActive && _focusState.value.isRunning) {
          val left = (endAt - SystemClock.elapsedRealtime()).coerceAtLeast(0L)
          _focusState.update { it.copy(remainingMs = left) }
          if (left <= 0L) {
            onFocusPhaseCompleted()
            if (_focusState.value.isRunning) {
              endAt = SystemClock.elapsedRealtime() + _focusState.value.remainingMs
            } else {
              break
            }
          }
          delay(50L)
        }
      }
  }

  private fun pauseFocusTimer() {
    focusJob?.cancel()
    _focusState.update { it.copy(isRunning = false) }
  }

  fun resetFocusTimer() {
    focusJob?.cancel()
    val state = _focusState.value
    val durationMs = focusDurationForPhase(state.phase, state)
    _focusState.update {
      it.copy(isRunning = false, totalDurationMs = durationMs, remainingMs = durationMs)
    }
  }

  fun skipFocusPhase() {
    focusJob?.cancel()
    advanceFocusPhase(recordWorkCompletion = false, autoStart = false)
  }

  private fun onFocusPhaseCompleted() {
    val prefs = preferences.value
    feedback.playCue(CueType.PHASE_TRANSITION, prefs.hapticsEnabled, prefs.soundEnabled)
    advanceFocusPhase(
      recordWorkCompletion = _focusState.value.phase == FocusPhase.WORK,
      autoStart = prefs.autoAdvanceFocus,
    )
  }

  private fun advanceFocusPhase(recordWorkCompletion: Boolean, autoStart: Boolean) {
    val current = _focusState.value
    val completedSessions =
      if (recordWorkCompletion) current.completedWorkSessions + 1 else current.completedWorkSessions
    val completedMinutesAdded =
      if (recordWorkCompletion) (current.totalDurationMs / 60_000L).toInt() else 0

    val (nextPhase, nextCycle) =
      when (current.phase) {
        FocusPhase.WORK -> {
          if (current.currentCycle >= current.totalCycles) {
            FocusPhase.LONG_BREAK to current.currentCycle
          } else {
            FocusPhase.SHORT_BREAK to current.currentCycle
          }
        }
        FocusPhase.SHORT_BREAK -> FocusPhase.WORK to (current.currentCycle + 1)
        FocusPhase.LONG_BREAK -> FocusPhase.WORK to 1
      }

    val nextDurationMs = focusDurationForPhase(nextPhase, current)
    _focusState.update {
      it.copy(
        phase = nextPhase,
        currentCycle = nextCycle,
        totalDurationMs = nextDurationMs,
        remainingMs = nextDurationMs,
        isRunning = autoStart,
        completedWorkSessions = completedSessions,
        totalFocusedMinutes = it.totalFocusedMinutes + completedMinutesAdded,
      )
    }
  }

  private fun focusDurationForPhase(phase: FocusPhase, state: FocusUiState): Long {
    val preset =
      DefaultFocusPresets.find { it.id == state.selectedPresetId } ?: DefaultFocusPresets.first()
    val minutes =
      when (phase) {
        FocusPhase.WORK ->
          if (preset.id == "custom") state.customWorkMinutes else preset.workMinutes
        FocusPhase.SHORT_BREAK ->
          if (preset.id == "custom") state.customBreakMinutes else preset.shortBreakMinutes
        FocusPhase.LONG_BREAK ->
          if (preset.id == "custom") (state.customBreakMinutes * 2).coerceAtMost(30)
          else preset.longBreakMinutes
      }
    return minutes * 60_000L
  }

  // --- Interval Controls ---

  fun selectIntervalPreset(preset: IntervalPreset) {
    intervalJob?.cancel()
    val workMs = preset.workSeconds * 1_000L
    _intervalState.update {
      it.copy(
        selectedPresetId = preset.id,
        workSeconds = preset.workSeconds,
        restSeconds = preset.restSeconds,
        totalRounds = preset.rounds,
        currentRound = 1,
        phase = IntervalPhase.IDLE,
        phaseTotalMs = workMs,
        remainingMs = workMs,
        isRunning = false,
      )
    }
  }

  fun adjustIntervalWork(deltaSeconds: Int) {
    if (_intervalState.value.isRunning) return
    val nextWork = (_intervalState.value.workSeconds + deltaSeconds).coerceIn(5, 300)
    val workMs = nextWork * 1_000L
    _intervalState.update {
      it.copy(
        selectedPresetId = "custom",
        workSeconds = nextWork,
        phase = IntervalPhase.IDLE,
        phaseTotalMs = workMs,
        remainingMs = workMs,
      )
    }
  }

  fun adjustIntervalRest(deltaSeconds: Int) {
    if (_intervalState.value.isRunning) return
    val nextRest = (_intervalState.value.restSeconds + deltaSeconds).coerceIn(0, 180)
    _intervalState.update {
      it.copy(selectedPresetId = "custom", restSeconds = nextRest, phase = IntervalPhase.IDLE)
    }
  }

  fun adjustIntervalRounds(delta: Int) {
    if (_intervalState.value.isRunning) return
    val nextRounds = (_intervalState.value.totalRounds + delta).coerceIn(1, 30)
    _intervalState.update {
      it.copy(
        selectedPresetId = "custom",
        totalRounds = nextRounds,
        currentRound = 1,
        phase = IntervalPhase.IDLE,
      )
    }
  }

  fun toggleIntervalTimer() {
    if (_intervalState.value.isRunning) {
      intervalJob?.cancel()
      _intervalState.update { it.copy(isRunning = false) }
    } else {
      startIntervalTimer()
    }
  }

  private fun startIntervalTimer() {
    intervalJob?.cancel()
    val current = _intervalState.value
    if (current.phase == IntervalPhase.IDLE || current.phase == IntervalPhase.COMPLETE) {
      val prepMs = 3_000L
      _intervalState.update {
        it.copy(
          phase = IntervalPhase.PREP,
          currentRound = 1,
          phaseTotalMs = prepMs,
          remainingMs = prepMs,
          isRunning = true,
        )
      }
    } else {
      _intervalState.update { it.copy(isRunning = true) }
    }

    intervalJob =
      viewModelScope.launch {
        var endAt = SystemClock.elapsedRealtime() + _intervalState.value.remainingMs
        while (isActive && _intervalState.value.isRunning) {
          val left = (endAt - SystemClock.elapsedRealtime()).coerceAtLeast(0L)
          _intervalState.update { it.copy(remainingMs = left) }
          if (left <= 0L) {
            advanceIntervalPhase()
            if (_intervalState.value.isRunning) {
              endAt = SystemClock.elapsedRealtime() + _intervalState.value.remainingMs
            } else {
              break
            }
          }
          delay(50L)
        }
      }
  }

  fun resetIntervalTimer() {
    intervalJob?.cancel()
    val state = _intervalState.value
    val workMs = state.workSeconds * 1_000L
    _intervalState.update {
      it.copy(
        phase = IntervalPhase.IDLE,
        currentRound = 1,
        phaseTotalMs = workMs,
        remainingMs = workMs,
        isRunning = false,
      )
    }
  }

  fun skipIntervalPhase() {
    if (_intervalState.value.phase == IntervalPhase.IDLE) return
    intervalJob?.cancel()
    val wasRunning = _intervalState.value.isRunning
    advanceIntervalPhase(emitCue = false)
    if (wasRunning && _intervalState.value.isRunning) {
      startIntervalTimer()
    }
  }

  private fun advanceIntervalPhase(emitCue: Boolean = true) {
    val state = _intervalState.value
    val prefs = preferences.value
    when (state.phase) {
      IntervalPhase.IDLE,
      IntervalPhase.PREP -> {
        if (emitCue) {
          feedback.playCue(CueType.PHASE_TRANSITION, prefs.hapticsEnabled, prefs.soundEnabled)
        }
        val workMs = state.workSeconds * 1_000L
        _intervalState.update {
          it.copy(
            phase = IntervalPhase.WORK,
            phaseTotalMs = workMs,
            remainingMs = workMs,
          )
        }
      }
      IntervalPhase.WORK -> {
        if (state.currentRound >= state.totalRounds) {
          if (emitCue) {
            feedback.playCue(CueType.SESSION_COMPLETE, prefs.hapticsEnabled, prefs.soundEnabled)
          }
          _intervalState.update {
            it.copy(
              phase = IntervalPhase.COMPLETE,
              remainingMs = 0L,
              isRunning = false,
            )
          }
        } else if (state.restSeconds > 0) {
          if (emitCue) {
            feedback.playCue(CueType.PHASE_TRANSITION, prefs.hapticsEnabled, prefs.soundEnabled)
          }
          val restMs = state.restSeconds * 1_000L
          _intervalState.update {
            it.copy(
              phase = IntervalPhase.REST,
              phaseTotalMs = restMs,
              remainingMs = restMs,
            )
          }
        } else {
          if (emitCue) {
            feedback.playCue(CueType.PHASE_TRANSITION, prefs.hapticsEnabled, prefs.soundEnabled)
          }
          val workMs = state.workSeconds * 1_000L
          _intervalState.update {
            it.copy(
              phase = IntervalPhase.WORK,
              currentRound = state.currentRound + 1,
              phaseTotalMs = workMs,
              remainingMs = workMs,
            )
          }
        }
      }
      IntervalPhase.REST -> {
        if (emitCue) {
          feedback.playCue(CueType.PHASE_TRANSITION, prefs.hapticsEnabled, prefs.soundEnabled)
        }
        val workMs = state.workSeconds * 1_000L
        _intervalState.update {
          it.copy(
            phase = IntervalPhase.WORK,
            currentRound = state.currentRound + 1,
            phaseTotalMs = workMs,
            remainingMs = workMs,
          )
        }
      }
      IntervalPhase.COMPLETE -> {
        resetIntervalTimer()
      }
    }
  }

  // --- Breath Controls ---

  fun selectBreathPattern(pattern: BreathPattern) {
    breathJob?.cancel()
    val inhaleMs = pattern.inhaleSec * 1_000L
    _breathState.update {
      it.copy(
        selectedPattern = pattern,
        phase = BreathPhase.IDLE,
        phaseDurationMs = inhaleMs,
        phaseRemainingMs = inhaleMs,
        isRunning = false,
      )
    }
  }

  fun toggleBreathSession() {
    if (_breathState.value.isRunning) {
      breathJob?.cancel()
      _breathState.update { it.copy(isRunning = false) }
    } else {
      startBreathSession()
    }
  }

  private fun startBreathSession() {
    breathJob?.cancel()
    val current = _breathState.value
    if (current.phase == BreathPhase.IDLE) {
      val inhaleMs = current.selectedPattern.inhaleSec * 1_000L
      _breathState.update {
        it.copy(
          phase = BreathPhase.INHALE,
          phaseDurationMs = inhaleMs,
          phaseRemainingMs = inhaleMs,
          isRunning = true,
        )
      }
    } else {
      _breathState.update { it.copy(isRunning = true) }
    }

    breathJob =
      viewModelScope.launch {
        var endAt = SystemClock.elapsedRealtime() + _breathState.value.phaseRemainingMs
        while (isActive && _breathState.value.isRunning) {
          val left = (endAt - SystemClock.elapsedRealtime()).coerceAtLeast(0L)
          _breathState.update { it.copy(phaseRemainingMs = left) }
          if (left <= 0L) {
            advanceBreathPhase()
            endAt = SystemClock.elapsedRealtime() + _breathState.value.phaseRemainingMs
          }
          delay(35L)
        }
      }
  }

  fun resetBreathSession() {
    breathJob?.cancel()
    val inhaleMs = _breathState.value.selectedPattern.inhaleSec * 1_000L
    _breathState.update {
      it.copy(
        phase = BreathPhase.IDLE,
        phaseDurationMs = inhaleMs,
        phaseRemainingMs = inhaleMs,
        isRunning = false,
        completedCycles = 0,
      )
    }
  }

  private fun advanceBreathPhase() {
    val state = _breathState.value
    val pattern = state.selectedPattern
    val prefs = preferences.value
    feedback.playCue(CueType.SOFT_TICK, prefs.hapticsEnabled, false)

    val (nextPhase, nextSec, cycleDelta) =
      when (state.phase) {
        BreathPhase.IDLE -> Triple(BreathPhase.INHALE, pattern.inhaleSec, 0)
        BreathPhase.INHALE ->
          if (pattern.holdInSec > 0) Triple(BreathPhase.HOLD_IN, pattern.holdInSec, 0)
          else Triple(BreathPhase.EXHALE, pattern.exhaleSec, 0)
        BreathPhase.HOLD_IN -> Triple(BreathPhase.EXHALE, pattern.exhaleSec, 0)
        BreathPhase.EXHALE ->
          if (pattern.holdOutSec > 0) Triple(BreathPhase.HOLD_OUT, pattern.holdOutSec, 0)
          else Triple(BreathPhase.INHALE, pattern.inhaleSec, 1)
        BreathPhase.HOLD_OUT -> Triple(BreathPhase.INHALE, pattern.inhaleSec, 1)
      }

    val nextMs = nextSec * 1_000L
    _breathState.update {
      it.copy(
        phase = nextPhase,
        phaseDurationMs = nextMs,
        phaseRemainingMs = nextMs,
        completedCycles = it.completedCycles + cycleDelta,
      )
    }
  }

  // --- Preferences ---

  fun setThemePreference(theme: ThemePreference) {
    viewModelScope.launch { preferencesRepository.setThemePreference(theme) }
  }

  fun setHapticsEnabled(enabled: Boolean) {
    viewModelScope.launch { preferencesRepository.setHapticsEnabled(enabled) }
  }

  fun setSoundEnabled(enabled: Boolean) {
    viewModelScope.launch { preferencesRepository.setSoundEnabled(enabled) }
  }

  fun setAutoAdvanceFocus(enabled: Boolean) {
    viewModelScope.launch { preferencesRepository.setAutoAdvanceFocus(enabled) }
  }

  fun setKeepScreenAwake(enabled: Boolean) {
    viewModelScope.launch { preferencesRepository.setKeepScreenAwake(enabled) }
  }

  fun triggerTestCue() {
    val prefs = preferences.value
    feedback.playCue(CueType.PHASE_TRANSITION, prefs.hapticsEnabled, prefs.soundEnabled)
  }

  class Factory(
    private val preferencesRepository: PreferencesRepository,
    private val feedback: CadenceFeedback,
  ) : ViewModelProvider.Factory {
    @Suppress("UNCHECKED_CAST")
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
      return CadenceViewModel(preferencesRepository, feedback) as T
    }
  }
}
