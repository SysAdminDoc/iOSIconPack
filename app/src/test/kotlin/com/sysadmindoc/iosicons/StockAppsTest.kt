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
}
