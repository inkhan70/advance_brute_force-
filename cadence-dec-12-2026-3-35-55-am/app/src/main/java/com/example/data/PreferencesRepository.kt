package com.example.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.example.ui.theme.ThemePreference
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.cadenceDataStore: DataStore<Preferences> by
  preferencesDataStore(name = "cadence_preferences")

data class UserPreferences(
  val themePreference: ThemePreference = ThemePreference.SYSTEM,
  val hapticsEnabled: Boolean = true,
  val soundEnabled: Boolean = true,
  val autoAdvanceFocus: Boolean = false,
  val keepScreenAwake: Boolean = true,
  val selectedFocusPresetId: String = "deep",
  val customFocusMinutes: Int = 25,
  val customBreakMinutes: Int = 5,
)

class PreferencesRepository(private val context: Context) {

  private object Keys {
    val THEME = stringPreferencesKey("theme_preference")
    val HAPTICS = booleanPreferencesKey("haptics_enabled")
    val SOUND = booleanPreferencesKey("sound_enabled")
    val AUTO_ADVANCE = booleanPreferencesKey("auto_advance_focus")
    val KEEP_AWAKE = booleanPreferencesKey("keep_screen_awake")
    val FOCUS_PRESET = stringPreferencesKey("selected_focus_preset")
    val CUSTOM_FOCUS_MIN = intPreferencesKey("custom_focus_minutes")
    val CUSTOM_BREAK_MIN = intPreferencesKey("custom_break_minutes")
  }

  val preferences: Flow<UserPreferences> =
    context.cadenceDataStore.data.map { prefs ->
      val themeName = prefs[Keys.THEME] ?: ThemePreference.SYSTEM.name
      val theme =
        runCatching { ThemePreference.valueOf(themeName) }.getOrDefault(ThemePreference.SYSTEM)
      UserPreferences(
        themePreference = theme,
        hapticsEnabled = prefs[Keys.HAPTICS] ?: true,
        soundEnabled = prefs[Keys.SOUND] ?: true,
        autoAdvanceFocus = prefs[Keys.AUTO_ADVANCE] ?: false,
        keepScreenAwake = prefs[Keys.KEEP_AWAKE] ?: true,
        selectedFocusPresetId = prefs[Keys.FOCUS_PRESET] ?: "deep",
        customFocusMinutes = (prefs[Keys.CUSTOM_FOCUS_MIN] ?: 25).coerceIn(5, 90),
        customBreakMinutes = (prefs[Keys.CUSTOM_BREAK_MIN] ?: 5).coerceIn(1, 30),
      )
    }

  suspend fun setThemePreference(theme: ThemePreference) {
    context.cadenceDataStore.edit { it[Keys.THEME] = theme.name }
  }

  suspend fun setHapticsEnabled(enabled: Boolean) {
    context.cadenceDataStore.edit { it[Keys.HAPTICS] = enabled }
  }

  suspend fun setSoundEnabled(enabled: Boolean) {
    context.cadenceDataStore.edit { it[Keys.SOUND] = enabled }
  }

  suspend fun setAutoAdvanceFocus(enabled: Boolean) {
    context.cadenceDataStore.edit { it[Keys.AUTO_ADVANCE] = enabled }
  }

  suspend fun setKeepScreenAwake(enabled: Boolean) {
    context.cadenceDataStore.edit { it[Keys.KEEP_AWAKE] = enabled }
  }

  suspend fun setFocusPreset(presetId: String) {
    context.cadenceDataStore.edit { it[Keys.FOCUS_PRESET] = presetId }
  }

  suspend fun setCustomFocusDurations(workMinutes: Int, breakMinutes: Int) {
    context.cadenceDataStore.edit {
      it[Keys.CUSTOM_FOCUS_MIN] = workMinutes.coerceIn(5, 90)
      it[Keys.CUSTOM_BREAK_MIN] = breakMinutes.coerceIn(1, 30)
      it[Keys.FOCUS_PRESET] = "custom"
    }
  }
}
