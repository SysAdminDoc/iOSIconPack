package com.sysadmindoc.iosicons

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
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

    @Test
    fun blueprintsLegacyLawnchairApplyIsUpgraded() {
        assertEquals(
            IntentSpec("app.lawnchair.APPLY_ICONS", "app.lawnchair", mapOf("packageName" to pack)),
            LauncherIntents.fromBlueprint("ch.deletescape.lawnchair.APPLY_ICONS", pack) { it == "app.lawnchair" },
        )
        // The old Lawnchair still gets the action it answers.
        assertEquals(
            "ch.deletescape.lawnchair",
            LauncherIntents.fromBlueprint("ch.deletescape.lawnchair.APPLY_ICONS", pack) { it == "ch.deletescape.lawnchair" }
                ?.packageName,
        )
        // Every other launcher's intent passes through untouched.
        assertNull(LauncherIntents.fromBlueprint("com.teslacoilsw.launcher.APPLY_ICON_THEME", pack) { true })
        assertNull(LauncherIntents.fromBlueprint(null, pack) { true })
    }
}
