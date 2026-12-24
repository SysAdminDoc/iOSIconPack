package com.sysadmindoc.iosicons

import android.content.Intent

/** An apply intent as plain data, so the launcher routing can be unit-tested off-device. */
internal data class IntentSpec(
    val action: String,
    val packageName: String?,
    val extras: Map<String, String>,
) {
    fun toIntent(): Intent {
        val intent = Intent(action)
        packageName?.let(intent::setPackage)
        extras.forEach { (key, value) -> intent.putExtra(key, value) }
        return intent
    }
}

internal object LauncherIntents {
    /** Current Lawnchair builds: release, Play and nightly. All register app.lawnchair.APPLY_ICONS. */
    val LAWNCHAIR_PACKAGES = listOf("app.lawnchair", "app.lawnchair.play", "app.lawnchair.nightly")
    const val LAWNCHAIR_LEGACY = "ch.deletescape.lawnchair"
    const val LAWNCHAIR_LEGACY_ACTION = "ch.deletescape.lawnchair.APPLY_ICONS"

    /**
     * Lawnchair 12+ takes app.lawnchair.APPLY_ICONS. Only the old ch.deletescape.lawnchair
     * builds take the legacy action, so it's used when they're the only Lawnchair installed.
     */
    fun lawnchair(packName: String, isInstalled: (String) -> Boolean): IntentSpec {
        val extras = mapOf("packageName" to packName)
        val current = LAWNCHAIR_PACKAGES.firstOrNull(isInstalled)
        if (current == null && isInstalled(LAWNCHAIR_LEGACY)) {
            return IntentSpec(LAWNCHAIR_LEGACY_ACTION, LAWNCHAIR_LEGACY, extras)
        }
        return IntentSpec("app.lawnchair.APPLY_ICONS", current ?: LAWNCHAIR_PACKAGES.first(), extras)
    }

    /**
     * Blueprint's Apply button and Apply tab (2.5.1 and 2.6.0) send [LAWNCHAIR_LEGACY_ACTION] with no package.
     * Lawnchair 12+ doesn't answer it, so Blueprint shows "does not support applying icons
     * directly". Returns the intent [lawnchair] picks instead, or null for any other action.
     */
    fun fromBlueprint(action: String?, packName: String, isInstalled: (String) -> Boolean): IntentSpec? =
        if (action == LAWNCHAIR_LEGACY_ACTION) lawnchair(packName, isInstalled) else null
}
