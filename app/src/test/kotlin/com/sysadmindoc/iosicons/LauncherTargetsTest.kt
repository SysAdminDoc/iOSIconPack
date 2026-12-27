package com.sysadmindoc.iosicons

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Every Apply card's intent and fallback, as the activity builds them. */
class LauncherTargetsTest {
    private val pack = "com.sysadmindoc.iosicons"

    private fun spec(slug: String, installed: Set<String> = emptySet()): IntentSpec =
        LauncherIntents.TARGETS.getValue(slug).apply(pack) { it in installed }

    private fun fallback(slug: String): FallbackSpec = LauncherIntents.TARGETS.getValue(slug).fallback

    @Test
    fun everyCardHasATarget() {
        assertEquals(
            setOf("nova", "action", "smart", "oneplus", "lawnchair", "niagara", "projectivy", "adw", "apex", "samsung"),
            LauncherIntents.TARGETS.keys,
        )
    }

    @Test
    fun nova() {
        assertEquals(
            IntentSpec(
                "com.teslacoilsw.launcher.APPLY_ICON_THEME",
                "com.teslacoilsw.launcher",
                mapOf(
                    "com.teslacoilsw.launcher.extra.ICON_THEME_TYPE" to "GO",
                    "com.teslacoilsw.launcher.extra.ICON_THEME_PACKAGE" to pack,
                ),
            ),
            spec("nova"),
        )
        assertEquals(FallbackSpec.Store("com.teslacoilsw.launcher"), fallback("nova"))
    }

    @Test
    fun actionLaunchesTheAppWithThePackExtra() {
        assertEquals(
            IntentSpec(null, "com.actionlauncher.playstore", mapOf("apply_icon_pack" to pack), launch = true),
            spec("action"),
        )
        // Not installed: no launcher activity, so the activity sends it to the fallback.
        assertNull(spec("action").resolve { null })
        assertEquals(FallbackSpec.Store("com.actionlauncher.playstore"), fallback("action"))
    }

    @Test
    fun smart() {
        assertEquals(IntentSpec("ginlemon.smartlauncher.setGSLTHEME", null, mapOf("package" to pack)), spec("smart"))
        assertEquals(FallbackSpec.Store("ginlemon.flowerfree"), fallback("smart"))
    }

    @Test
    fun oneplusOpensTheIconPackPicker() {
        assertEquals(
            IntentSpec(null, null, component = "net.oneplus.launcher/net.oneplus.launcher.IconPackSelectorActivity"),
            spec("oneplus"),
        )
        assertEquals(FallbackSpec.Store("net.oneplus.launcher"), fallback("oneplus"))
    }

    @Test
    fun lawnchairUsesTheInstalledBuildAndWarnsAboutTheCache() {
        assertEquals(LauncherIntents.lawnchair(pack) { it == "app.lawnchair.nightly" }, spec("lawnchair", setOf("app.lawnchair.nightly")))
        assertEquals(R.string.launcher_apply_lawnchair_notice, LauncherIntents.TARGETS.getValue("lawnchair").noticeResId)
    }

    @Test
    fun withoutLawnchairTheCardOpensItsReleasesPage() {
        // Nothing installed: the apply intent has no receiver, so the activity opens the fallback.
        assertEquals("app.lawnchair", spec("lawnchair").packageName)
        assertEquals(FallbackSpec.Web("https://github.com/LawnchairLauncher/lawnchair/releases"), fallback("lawnchair"))
    }

    @Test
    fun niagara() {
        assertEquals(IntentSpec("bitpit.launcher.APPLY_ICONS", "bitpit.launcher", mapOf("packageName" to pack)), spec("niagara"))
        assertEquals(FallbackSpec.Store("bitpit.launcher"), fallback("niagara"))
    }

    @Test
    fun projectivy() {
        assertEquals(
            IntentSpec(
                "com.spocky.projengmenu.APPLY_ICONPACK",
                "com.spocky.projengmenu",
                mapOf("com.spocky.projengmenu.extra.ICONPACK_PACKAGENAME" to pack),
            ),
            spec("projectivy"),
        )
        assertEquals(FallbackSpec.Store("com.spocky.projengmenu"), fallback("projectivy"))
    }

    @Test
    fun adw() {
        assertEquals(IntentSpec("org.adw.launcher.SET_THEME", null, mapOf("org.adw.launcher.theme.NAME" to pack)), spec("adw"))
        assertEquals(FallbackSpec.Store("org.adw.launcher"), fallback("adw"))
    }

    @Test
    fun apex() {
        assertEquals(
            IntentSpec("com.anddoes.launcher.SET_THEME", null, mapOf("com.anddoes.launcher.THEME_PACKAGE_NAME" to pack)),
            spec("apex"),
        )
        assertEquals(FallbackSpec.Store("com.anddoes.launcher"), fallback("apex"))
    }

    @Test
    fun samsungPrefersThemeParkThenGoodLockThenTheGuide() {
        val themePark = "com.samsung.android.themedesigner"
        val goodLock = "com.samsung.android.goodlock"
        assertEquals(IntentSpec(null, themePark, launch = true), spec("samsung", setOf(themePark, goodLock)))
        assertEquals(IntentSpec(null, goodLock, launch = true), spec("samsung", setOf(goodLock)))
        assertEquals(
            IntentSpec("android.intent.action.VIEW", null, data = LauncherIntents.SAMSUNG_THEME_PARK_URL),
            spec("samsung"),
        )
        assertEquals(FallbackSpec.Web(LauncherIntents.SAMSUNG_THEME_PARK_URL), fallback("samsung"))
        assertEquals(R.string.launcher_apply_samsung_notice, LauncherIntents.TARGETS.getValue("samsung").noticeResId)
    }
}
