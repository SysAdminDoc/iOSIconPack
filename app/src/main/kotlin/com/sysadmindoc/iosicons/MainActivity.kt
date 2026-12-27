package com.sysadmindoc.iosicons

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import com.github.javiersantos.piracychecker.PiracyChecker
import dev.jahir.blueprint.ui.activities.BottomNavigationBlueprintActivity

class MainActivity : BottomNavigationBlueprintActivity() {

    override val billingEnabled = false

    override fun amazonInstallsEnabled(): Boolean = false
    override fun checkLPF(): Boolean = false
    override fun checkStores(): Boolean = false
    override val isDebug: Boolean = BuildConfig.DEBUG

    override fun getLicKey(): String? = null

    override fun getLicenseChecker(): PiracyChecker? {
        destroyChecker()
        return null
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Compare's Request button opens the dashboard on its Request tab. initialItemId has to
        // stay Home: Blueprint's updateFabText puts the quick-apply FAB on whichever tab it names.
        if (savedInstanceState == null && intent?.getStringExtra(EXTRA_SECTION) == SECTION_REQUEST) {
            bottomNavigation?.selectedItemId = dev.jahir.blueprint.R.id.request
        }
    }

    override fun defaultTheme(): Int = R.style.MyApp_Default
    override fun amoledTheme(): Int = R.style.MyApp_Default_Amoled

    override fun defaultMaterialYouTheme(): Int = R.style.MyApp_Default_MaterialYou
    override fun amoledMaterialYouTheme(): Int = R.style.MyApp_Default_Amoled_MaterialYou

    override fun startActivity(intent: Intent, options: Bundle?) {
        // The icon request email reaches here too (BlueprintActivity.onRequestEmailIntent).
        super.startActivity(rewrite(ShareGrants.withReadGrant(intent, packageName)), options)
    }

    private fun rewrite(intent: Intent): Intent {
        // Blueprint's Apply button and Apply tab still send Lawnchair's pre-12 apply action.
        val lawnchair = LauncherIntents.fromBlueprint(
            intent.action,
            intent.getStringExtra("packageName") ?: packageName,
        ) { pkg -> packageManager.getLaunchIntentForPackage(pkg) != null }
        if (lawnchair != null) return lawnchair.toIntent().addFlags(intent.flags)

        // Home cards open links through Frames' openLink, which sends
        // iosiconpack:// links to a browser as http://iosiconpack://...
        if (intent.action != Intent.ACTION_VIEW) return intent
        val link = PackLinks.unwrap(intent.dataString) ?: return intent
        return Intent(Intent.ACTION_VIEW, Uri.parse(link))
            .setPackage(packageName)
            .addFlags(intent.flags)
    }

    companion object {
        const val EXTRA_SECTION = "com.sysadmindoc.iosicons.SECTION"
        const val SECTION_REQUEST = "request"
    }
}
