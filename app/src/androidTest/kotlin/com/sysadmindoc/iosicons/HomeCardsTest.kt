package com.sysadmindoc.iosicons

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.graphics.Rect
import android.os.Build
import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.UiObject2
import androidx.test.uiautomator.Until
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Taps the home cards the way a user does. Frames' openLink turns an iosiconpack:// link into
 * http://iosiconpack://..., and only MainActivity.startActivity sends it back into the app.
 * `am start -d iosiconpack://...` skips that path, which is how a browser picker shipped in
 * v1.2.1 to v1.2.6.
 */
@RunWith(AndroidJUnit4::class)
class HomeCardsTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.targetContext
    private val device = UiDevice.getInstance(instrumentation)
    private val pkg = context.packageName

    @Before
    fun openDashboard() {
        // Frames asks for notifications on first launch, and the prompt would cover the cards.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            instrumentation.uiAutomation.grantRuntimePermission(pkg, Manifest.permission.POST_NOTIFICATIONS)
        }
        val launch = context.packageManager.getLaunchIntentForPackage(pkg)!!
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
        context.startActivity(launch)
        // Not fab_btn: Blueprint shows the Apply FAB only when the default launcher takes icon packs.
        val navigation = device.wait(Until.findObject(By.res(pkg, "bottom_navigation")), TIMEOUT_MS)
        assertNotNull("the dashboard didn't open", navigation)
    }

    @After
    fun leave() {
        device.pressBack()
    }

    @Test
    fun previewIconShapesCardOpensThePreview() {
        tapCard("iosiconpack://preview/shapes")
        assertResumed(ShapePreviewActivity::class.java)
    }

    @Test
    fun compareWithYourAppsCardOpensThePreview() {
        tapCard("iosiconpack://preview/apps")
        assertResumed(ShapePreviewActivity::class.java)
    }

    @Test
    fun compareListsAppsWithoutAnIconAndOpensTheRequestTab() {
        tapCard("iosiconpack://preview/apps")
        assertResumed(ShapePreviewActivity::class.java)
        val uncovered = context.getString(R.string.compare_uncovered)
        val chip = device.wait(Until.findObject(By.textStartsWith("$uncovered (")), TIMEOUT_MS)
        assertNotNull("the No icon yet chip never got its count", chip)
        assumeTrue("every app on this device has an icon", chip!!.text != "$uncovered (0)")

        chip.click()
        val request = device.wait(Until.findObject(By.text(context.getString(R.string.compare_request))), TIMEOUT_MS)
        assertNotNull("no Request button under No icon yet", request)
        request!!.click()
        assertResumed(MainActivity::class.java)
        val dashboard = resumedActivity() as MainActivity
        var section = 0
        instrumentation.runOnMainSync { section = dashboard.currentItemId }
        assertEquals(dev.jahir.blueprint.R.id.request, section)
    }

    @Test
    fun lawnchairCardOpensLawnchairsApplyDialog() {
        // The card applies the pack in Lawnchair, which may be someone's real launcher.
        assumeTrue("taps the Lawnchair card only on an emulator", isEmulator())
        val lawnchair = LauncherIntents.LAWNCHAIR_PACKAGES.firstOrNull { launchable(it) }
        assumeTrue("Lawnchair 12 or later isn't installed", lawnchair != null)

        tapCard("iosiconpack://apply/lawnchair")
        val opened = device.wait(Until.hasObject(By.pkg(lawnchair!!).depth(0)), TIMEOUT_MS)
        assertTrue("the Lawnchair card opened ${device.currentPackageName}, not $lawnchair", opened)
    }

    /** Finds the card whose link is [link] in home_setup.xml, scrolls it into the clear, taps it. */
    private fun tapCard(link: String) {
        val links = context.resources.getStringArray(R.array.home_list_links)
        val titles = context.resources.getStringArray(R.array.home_list_titles)
        val index = links.indexOf(link)
        assertTrue("$link isn't a home card", index >= 0)
        val title = titles[index]

        val list = device.findObject(By.res(pkg, "recycler_view"))
        assertNotNull("the home list isn't on screen", list)
        var card = device.findObject(By.text(title))
        var scrolls = 0
        while ((card == null || covered(card)) && scrolls < MAX_SCROLLS) {
            // The list runs on under the bottom navigation, and UiObject2.scroll starts its swipe
            // there, where the navigation takes it. Swipe over the part of the list in the clear.
            val x = list!!.visibleBounds.centerX()
            val from = coveredFrom() - EDGE_PX
            device.swipe(x, from, x, (from + list.visibleBounds.top) / 2, SWIPE_STEPS)
            card = settled(title)
            scrolls++
        }
        assertNotNull("no home card titled \"$title\"", card)
        assertTrue(
            "\"$title\" stays under the Apply Icons button or the bottom navigation " +
                "(card ${card!!.visibleBounds}, clear above y=${coveredFrom()})",
            !covered(card),
        )
        // A tap that lands while the list still moves only stops it, so settled() waits first.
        card.click()
    }

    /** The card titled [title] once its position stops changing, or null if it isn't on screen. */
    private fun settled(title: String): UiObject2? {
        val deadline = SystemClock.uptimeMillis() + SETTLE_MS
        var last: Rect? = null
        while (SystemClock.uptimeMillis() < deadline) {
            device.waitForIdle()
            val card = device.findObject(By.text(title)) ?: return null
            val bounds = card.visibleBounds
            if (bounds == last) return card
            last = bounds
            SystemClock.sleep(150)
        }
        return device.findObject(By.text(title))
    }

    /** True while any part of [card] lies where the FAB or the bottom navigation would take a tap. */
    private fun covered(card: UiObject2): Boolean = card.visibleBounds.bottom > coveredFrom()

    /** The top of whatever floats over the bottom of the list: the FAB or the bottom navigation. */
    private fun coveredFrom(): Int =
        listOf("fab_btn", "bottom_navigation")
            .mapNotNull { device.findObject(By.res(pkg, it))?.visibleBounds?.top }
            .minOrNull() ?: device.displayHeight

    /** Waits for [expected] to be the resumed activity, and fails on a browser or app picker. */
    private fun assertResumed(expected: Class<out Activity>) {
        val deadline = SystemClock.uptimeMillis() + TIMEOUT_MS
        var resumed: Activity? = null
        while (SystemClock.uptimeMillis() < deadline) {
            resumed = resumedActivity()
            if (expected.isInstance(resumed)) break
            SystemClock.sleep(200)
        }
        assertEquals(
            "expected ${expected.simpleName}; the screen shows ${device.currentPackageName}",
            expected,
            resumed?.javaClass,
        )
        assertEquals(pkg, device.currentPackageName)
    }

    private fun resumedActivity(): Activity? {
        var activity: Activity? = null
        instrumentation.runOnMainSync {
            activity = ActivityLifecycleMonitorRegistry.getInstance()
                .getActivitiesInStage(Stage.RESUMED)
                .firstOrNull()
        }
        return activity
    }

    private fun launchable(packageName: String): Boolean =
        context.packageManager.getLaunchIntentForPackage(packageName) != null

    private fun isEmulator(): Boolean =
        Build.HARDWARE in setOf("ranchu", "goldfish") ||
            Build.FINGERPRINT.startsWith("generic") ||
            Build.PRODUCT.startsWith("sdk_")

    private companion object {
        const val TIMEOUT_MS = 10_000L
        const val MAX_SCROLLS = 6
        const val EDGE_PX = 40
        const val SWIPE_STEPS = 100
        const val SETTLE_MS = 3_000L
    }
}
