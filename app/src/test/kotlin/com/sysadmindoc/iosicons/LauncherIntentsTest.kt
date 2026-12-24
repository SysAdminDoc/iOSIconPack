package com.sysadmindoc.iosicons

import org.junit.Assert.assertEquals
import org.junit.Test

class LauncherIntentsTest {
    private val pack = "com.sysadmindoc.iosicons"

    @Test
    fun currentLawnchairGetsItsOwnApplyAction() {
        assertEquals(
            IntentSpec("app.lawnchair.APPLY_ICONS", "app.lawnchair", mapOf("packageName" to pack)),
            LauncherIntents.lawnchair(pack) { it == "app.lawnchair" },
        )
        // The Play build keeps the same action under its own package.
        assertEquals("app.lawnchair.play", LauncherIntents.lawnchair(pack) { it == "app.lawnchair.play" }.packageName)
        // Nothing installed: aim at the release build so the Play fallback names it.
        assertEquals(
            IntentSpec("app.lawnchair.APPLY_ICONS", "app.lawnchair", mapOf("packageName" to pack)),
            LauncherIntents.lawnchair(pack) { false },
        )
    }

    @Test
    fun legacyActionOnlyForTheOldPackage() {
        assertEquals(
            IntentSpec("ch.deletescape.lawnchair.APPLY_ICONS", "ch.deletescape.lawnchair", mapOf("packageName" to pack)),
            LauncherIntents.lawnchair(pack) { it == "ch.deletescape.lawnchair" },
        )
        val both = setOf("ch.deletescape.lawnchair", "app.lawnchair")
        assertEquals("app.lawnchair.APPLY_ICONS", LauncherIntents.lawnchair(pack) { it in both }.action)
    }
}
