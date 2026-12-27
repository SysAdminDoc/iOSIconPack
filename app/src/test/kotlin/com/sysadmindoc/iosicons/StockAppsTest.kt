package com.sysadmindoc.iosicons

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** Phone makers rename the launch activity of stock apps, so each one needs its own mapping. */
class StockAppsTest {

    private val mapped: Map<String, String> by lazy {
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder()
            .parse(File("src/main/res/xml/appfilter.xml"))
        val items = doc.getElementsByTagName("item")
        (0 until items.length).map { items.item(it) as org.w3c.dom.Element }
            .mapNotNull { item ->
                PreviewCatalog.component(item.getAttribute("component"))?.let { it to item.getAttribute("drawable") }
            }
            .toMap()
    }

    @Test
    fun settingsIsCoveredOnEveryMajorPhoneMaker() {
        for (activity in listOf(
            "com.android.settings.Settings", // Pixel, Samsung, Motorola
            "com.android.settings.MainSettings", // Xiaomi, Redmi, POCO
            "com.android.settings.HWSettings", // Huawei, Honor
            "com.android.settings.OppoSettings", // OPPO, realme
        )) {
            assertEquals(activity, "ios18_settings", mapped["com.android.settings/$activity"])
        }
    }

    @Test
    fun xiaomiStockAppsAreCovered() {
        val expected = mapOf(
            "com.android.contacts/com.android.contacts.activities.TwelveKeyDialer" to "ios18_phone",
            "com.android.deskclock/com.android.deskclock.DeskClockTabActivity" to "ios18_clock_dynamic",
            "com.android.calendar/com.android.calendar.AllInOneActivity" to "ios18_calendar",
            "com.miui.weather2/com.miui.weather2.ActivityWeatherMain" to "ios18_weather",
            "com.android.fileexplorer/com.android.fileexplorer.FileExplorerTabActivity" to "ios18_files",
        )
        assertEquals(expected, expected.mapValues { mapped[it.key] })
    }

    @Test
    fun androidCounterpartsOfAppleAppsGetTheirOwnIcon() {
        val expected = mapOf(
            "com.google.android.contacts/com.android.contacts.activities.PeopleActivity" to "ios18_contacts",
            "com.samsung.android.app.contacts/com.samsung.android.contacts.contactslist.PeopleActivity" to "ios18_contacts",
            "com.google.android.apps.tasks/com.google.android.apps.tasks.ui.TaskListsActivity" to "ios18_reminders",
            "com.google.android.apps.recorder/com.google.android.apps.recorder.ui.recordings.LauncherActivity" to "ios18_voice_memos",
            "com.sec.android.app.voicenote/com.sec.android.app.voicenote.main.VNMainActivity" to "ios18_voice_memos",
            "au.com.shiftyjelly.pocketcasts/au.com.shiftyjelly.pocketcasts.ui.MainActivity" to "ios18_podcasts",
            "com.google.android.apps.books/com.google.android.apps.books.app.BooksActivity" to "ios18_books",
            "com.google.android.apps.chromecast.app/com.google.android.apps.chromecast.app.DiscoveryActivity" to "ios18_home",
            "com.samsung.android.oneconnect/com.samsung.android.oneconnect.ui.SCMainActivity" to "ios18_home",
            "com.google.android.apps.adm/com.google.android.apps.adm.activities.MainActivity" to "ios18_find_my",
            "com.google.android.videos/com.google.android.videos.GoogleTvEntryPoint" to "ios18_tv",
            "com.google.android.apps.fitness/com.google.android.apps.fitness.FitMainActivity" to "ios18_fitness",
            "com.microsoft.translator/com.microsoft.translator.TranslateHomeActivity" to "ios18_translate",
        )
        assertEquals(expected, expected.mapValues { mapped[it.key] })
    }
}
