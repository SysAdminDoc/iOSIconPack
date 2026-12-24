package com.sysadmindoc.iosicons

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.hypot

class IconShapesTest {

    @Test
    fun squircleStaysInsideTheTileAndTouchesEachEdge() {
        val size = 100f
        val points = ShapeGeometry.squircle(size, steps = 96)
        val xs = points.filterIndexed { i, _ -> i % 2 == 0 }
        val ys = points.filterIndexed { i, _ -> i % 2 == 1 }
        assertTrue(xs.all { it in -0.001f..size + 0.001f })
        assertTrue(ys.all { it in -0.001f..size + 0.001f })
        assertEquals(size, xs.max(), 0.01f)
        assertEquals(0f, xs.min(), 0.01f)
        assertEquals(size, ys.max(), 0.01f)
        assertEquals(0f, ys.min(), 0.01f)
    }

    @Test
    fun squircleCornersAreFullerThanACircle() {
        val size = 100f
        val half = size / 2f
        // Step 12 of 96 is the 45 degree diagonal.
        val points = ShapeGeometry.squircle(size, steps = 96)
        val reach = hypot(points[24] - half, points[25] - half)
        assertTrue("squircle corner reach $reach", reach > half * 1.15f)
        assertTrue("squircle corner reach $reach", reach < half * 1.4142f)
    }

    @Test
    fun roundedShapesUseTheExpectedCornerRadii() {
        assertNull(ShapeGeometry.cornerRadii(IconShape.SQUIRCLE, 100f))
        assertArrayEquals(FloatArray(8), ShapeGeometry.cornerRadii(IconShape.SQUARE, 100f), 0f)
        assertArrayEquals(FloatArray(8) { 50f }, ShapeGeometry.cornerRadii(IconShape.CIRCLE, 100f), 0f)
        assertArrayEquals(FloatArray(8) { 22f }, ShapeGeometry.cornerRadii(IconShape.ROUNDED, 100f), 0.001f)
        // Teardrop: every corner round except a small bottom-right one.
        assertArrayEquals(
            floatArrayOf(50f, 50f, 50f, 50f, 15f, 15f, 50f, 50f),
            ShapeGeometry.cornerRadii(IconShape.TEARDROP, 100f),
            0.001f,
        )
    }

    @Test
    fun catalogKeepsOneEraInOrderWithoutGlyphsOrRepeats() {
        val catalog = listOf(
            "ios18_safari", "ios18_settings", "ios17_safari", "ios26_lg_safari",
            "glyph_ios18_safari", "ios18_settings", "tp_spotify", "ios18_google_maps", "ios27_safari",
            "ios18dark_safari", "ios18tint_safari", "ios26clear_safari", "ios26tint_safari",
        )
        assertEquals(
            listOf("ios18_safari", "ios18_settings", "ios18_google_maps"),
            PreviewCatalog.iconsFor(PreviewEra.IOS18, catalog),
        )
        assertEquals(listOf("ios26_lg_safari"), PreviewCatalog.iconsFor(PreviewEra.IOS26, catalog))
        assertEquals(listOf("ios26clear_safari"), PreviewCatalog.iconsFor(PreviewEra.IOS26_CLEAR, catalog))
        assertEquals(listOf("ios26tint_safari"), PreviewCatalog.iconsFor(PreviewEra.IOS26_TINTED, catalog))
        assertEquals(listOf("ios27_safari"), PreviewCatalog.iconsFor(PreviewEra.IOS27, catalog))
        assertEquals(listOf("ios18dark_safari"), PreviewCatalog.iconsFor(PreviewEra.IOS18_DARK, catalog))
        assertEquals(listOf("ios18tint_safari"), PreviewCatalog.iconsFor(PreviewEra.IOS18_TINTED, catalog))
    }

    @Test
    fun comparedAppsUseTheChosenEraWhenThePackHasIt() {
        assertEquals("a.b/a.b.Main", PreviewCatalog.component("ComponentInfo{a.b/a.b.Main}"))
        assertNull(PreviewCatalog.component(":CALCULATOR"))
        assertNull(PreviewCatalog.component(null))

        val catalog = setOf("ios18_gmail", "ios26_lg_gmail", "ios26_lg_spotify", "tp_spotify", "tp_duolingo")
        fun lg(drawable: String) = PreviewCatalog.forEra(drawable, PreviewEra.IOS26, catalog)
        assertEquals("ios26_lg_gmail", lg("ios18_gmail"))
        assertEquals("ios26_lg_spotify", lg("tp_spotify"))
        assertEquals("tp_duolingo", lg("tp_duolingo"))
    }

    @Test
    fun theLiveClockPreviewsAsItsStaticIcon() {
        val catalog = setOf("ios18_clock", "ios26_lg_clock")
        assertEquals("ios26_lg_clock", PreviewCatalog.forEra("ios18_clock_dynamic", PreviewEra.IOS26, catalog))
        assertEquals("ios18_clock", PreviewCatalog.forEra("ios18_clock_dynamic", PreviewEra.IOS18, catalog))
    }

    @Test
    fun labelsReadLikeAppNames() {
        assertEquals("Google Maps", PreviewCatalog.label("ios18_google_maps", PreviewEra.IOS18))
        assertEquals("Settings", PreviewCatalog.label("ios26_lg_settings", PreviewEra.IOS26))
    }
}
