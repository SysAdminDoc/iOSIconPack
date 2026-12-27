package com.sysadmindoc.iosicons

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.drawable.VectorDrawable
import androidx.core.content.ContextCompat
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Every era copy of a monochrome layer or glyph is a values/ alias for one
 * shared vector. Launchers find a drawable by name with getIdentifier and then
 * inflate it, so each old name has to resolve and inflate to a vector.
 */
@RunWith(AndroidJUnit4::class)
class VectorAliasTest {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext

    @Test
    fun everyMonoAndGlyphNameInflatesToAVector() {
        val names = R.drawable::class.java.fields.map { it.name }
            .filter { it.endsWith("_mono") || it.startsWith("glyph_") }
        // 652 icons with a monochrome layer and a glyph each, plus the shared files.
        assertTrue("only ${names.size} mono/glyph drawables", names.size >= 1304)
        val failures = names.filter { name ->
            val id = context.resources.getIdentifier(name, "drawable", context.packageName)
            id == 0 || ContextCompat.getDrawable(context, id) !is VectorDrawable
        }
        assertEquals("names that don't inflate to a vector: $failures", emptyList<String>(), failures)
    }

    @Test
    fun anAliasDrawsTheSameShapeAsItsSharedFile() {
        fun render(name: String): Bitmap {
            val id = context.resources.getIdentifier(name, "drawable", context.packageName)
            val drawable = ContextCompat.getDrawable(context, id)!!
            return Bitmap.createBitmap(96, 96, Bitmap.Config.ARGB_8888).also {
                drawable.setBounds(0, 0, 96, 96)
                drawable.draw(Canvas(it))
            }
        }
        assertTrue(render("glyph_ios14_safari").sameAs(render("glyph_safari")))
        assertTrue(render("tp_zoom_mono").sameAs(render("mono_facetime")))
        assertFalse(render("glyph_safari").sameAs(render("glyph_phone")))
    }
}
