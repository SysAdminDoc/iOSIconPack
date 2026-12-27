package com.sysadmindoc.iosicons

import android.content.Intent
import android.net.Uri

/**
 * An apply intent as plain data, so the launcher routing can be unit-tested off-device.
 * [component] is "package/class". With [launch] set, the intent is [packageName]'s own
 * launcher activity, which only the device can find, so it's built with [resolve].
 */
internal data class IntentSpec(
    val action: String?,
    val packageName: String?,
    val extras: Map<String, String> = emptyMap(),
    val component: String? = null,
    val data: String? = null,
    val launch: Boolean = false,
) {
    fun toIntent(): Intent {
        check(!launch) { "a launch spec needs resolve()" }
        val intent = Intent(action)
        packageName?.let(intent::setPackage)
        component?.split('/', limit = 2)?.let { (pkg, cls) -> intent.setClassName(pkg, cls) }
        data?.let { intent.data = Uri.parse(it) }
        return intent.withExtras()
    }

    /** Null when a launch spec's package has no launcher activity, i.e. isn't installed. */
    fun resolve(launchIntentFor: (String) -> Intent?): Intent? =
        if (launch) packageName?.let(launchIntentFor)?.withExtras() else toIntent()

    private fun Intent.withExtras(): Intent = apply { this@IntentSpec.extras.forEach { (key, value) -> putExtra(key, value) } }
}

/** Where to send someone whose launcher isn't installed. */
internal sealed interface FallbackSpec {
    /** The app's store page: market:// first, then the web page. */
    data class Store(val packageName: String) : FallbackSpec

    data class Web(val url: String) : FallbackSpec
}

/** One launcher an Apply card opens, keyed by the card's deep-link slug in [LauncherIntents.TARGETS]. */
internal data class LauncherTarget(
    val label: String,
    val targetPackage: String,
    val fallback: FallbackSpec,
    val noticeResId: Int? = null,
    val apply: (packName: String, isInstalled: (String) -> Boolean) -> IntentSpec,
)

internal object LauncherIntents {
    /** Current Lawnchair builds: release, Play and nightly. All register app.lawnchair.APPLY_ICONS. */
    val LAWNCHAIR_PACKAGES = listOf("app.lawnchair", "app.lawnchair.play", "app.lawnchair.nightly")
    const val LAWNCHAIR_LEGACY = "ch.deletescape.lawnchair"
    const val LAWNCHAIR_LEGACY_ACTION = "ch.deletescape.lawnchair.APPLY_ICONS"

    /**
     * Where to get Lawnchair. Its Play listing is a different build (app.lawnchair.play),
     * so a store link for app.lawnchair, the GitHub build, leads nowhere useful.
     */
    const val LAWNCHAIR_RELEASES_URL = "https://github.com/LawnchairLauncher/lawnchair/releases"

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

    const val SAMSUNG_THEME_PARK_URL = "https://www.one4studio.com/blog/custom-packs-samsung-oneui"
    private const val THEME_PARK = "com.samsung.android.themedesigner"
    private const val GOOD_LOCK = "com.samsung.android.goodlock"

    val TARGETS: Map<String, LauncherTarget> = mapOf(
        "nova" to LauncherTarget("Nova Launcher", "com.teslacoilsw.launcher", FallbackSpec.Store("com.teslacoilsw.launcher")) { pack, _ ->
            IntentSpec(
                "com.teslacoilsw.launcher.APPLY_ICON_THEME",
                "com.teslacoilsw.launcher",
                mapOf(
                    "com.teslacoilsw.launcher.extra.ICON_THEME_TYPE" to "GO",
                    "com.teslacoilsw.launcher.extra.ICON_THEME_PACKAGE" to pack,
                ),
            )
        },
        "action" to LauncherTarget("Action Launcher", "com.actionlauncher.playstore", FallbackSpec.Store("com.actionlauncher.playstore")) { pack, _ ->
            IntentSpec(null, "com.actionlauncher.playstore", mapOf("apply_icon_pack" to pack), launch = true)
        },
        "smart" to LauncherTarget("Smart Launcher", "ginlemon.flowerfree", FallbackSpec.Store("ginlemon.flowerfree")) { pack, _ ->
            IntentSpec("ginlemon.smartlauncher.setGSLTHEME", null, mapOf("package" to pack))
        },
        "oneplus" to LauncherTarget("OnePlus Launcher", "net.oneplus.launcher", FallbackSpec.Store("net.oneplus.launcher")) { _, _ ->
            IntentSpec(null, null, component = "net.oneplus.launcher/net.oneplus.launcher.IconPackSelectorActivity")
        },
        // Lawnchair reads a pack's appfilter once per process and never drops it,
        // even when the pack is updated or picked again.
        "lawnchair" to LauncherTarget(
            "Lawnchair",
            "app.lawnchair",
            FallbackSpec.Web(LAWNCHAIR_RELEASES_URL),
            noticeResId = R.string.launcher_apply_lawnchair_notice,
        ) { pack, isInstalled -> lawnchair(pack, isInstalled) },
        "niagara" to LauncherTarget("Niagara Launcher", "bitpit.launcher", FallbackSpec.Store("bitpit.launcher")) { pack, _ ->
            IntentSpec("bitpit.launcher.APPLY_ICONS", "bitpit.launcher", mapOf("packageName" to pack))
        },
        "projectivy" to LauncherTarget("Projectivy Launcher", "com.spocky.projengmenu", FallbackSpec.Store("com.spocky.projengmenu")) { pack, _ ->
            IntentSpec(
                "com.spocky.projengmenu.APPLY_ICONPACK",
                "com.spocky.projengmenu",
                mapOf("com.spocky.projengmenu.extra.ICONPACK_PACKAGENAME" to pack),
            )
        },
        "adw" to LauncherTarget("ADW Launcher", "org.adw.launcher", FallbackSpec.Store("org.adw.launcher")) { pack, _ ->
            IntentSpec("org.adw.launcher.SET_THEME", null, mapOf("org.adw.launcher.theme.NAME" to pack))
        },
        "apex" to LauncherTarget("Apex Launcher", "com.anddoes.launcher", FallbackSpec.Store("com.anddoes.launcher")) { pack, _ ->
            IntentSpec("com.anddoes.launcher.SET_THEME", null, mapOf("com.anddoes.launcher.THEME_PACKAGE_NAME" to pack))
        },
        // Theme Park when it's installed, else Good Lock to get it, else a guide.
        "samsung" to LauncherTarget(
            "Samsung Theme Park",
            "$THEME_PARK or $GOOD_LOCK",
            FallbackSpec.Web(SAMSUNG_THEME_PARK_URL),
            noticeResId = R.string.launcher_apply_samsung_notice,
        ) { _, isInstalled ->
            listOf(THEME_PARK, GOOD_LOCK).firstOrNull(isInstalled)
                ?.let { IntentSpec(null, it, launch = true) }
                ?: IntentSpec(Intent.ACTION_VIEW, null, data = SAMSUNG_THEME_PARK_URL)
        },
    )
}
