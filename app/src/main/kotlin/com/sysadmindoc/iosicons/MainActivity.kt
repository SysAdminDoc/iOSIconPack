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

    override fun defaultTheme(): Int = R.style.MyApp_Default
    override fun amoledTheme(): Int = R.style.MyApp_Default_Amoled

    override fun defaultMaterialYouTheme(): Int = R.style.MyApp_Default_MaterialYou
    override fun amoledMaterialYouTheme(): Int = R.style.MyApp_Default_Amoled_MaterialYou

    // Home cards open links through Frames' openLink, which sends
    // iosiconpack:// links to a browser as http://iosiconpack://...
    override fun startActivity(intent: Intent, options: Bundle?) {
        val link = if (intent.action == Intent.ACTION_VIEW) PackLinks.unwrap(intent.dataString) else null
        if (link == null) {
            super.startActivity(intent, options)
            return
        }
        val packIntent = Intent(Intent.ACTION_VIEW, Uri.parse(link))
            .setPackage(packageName)
            .addFlags(intent.flags)
        super.startActivity(packIntent, options)
    }
}
