package com.sysadmindoc.iosicons

import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import androidx.core.content.IntentCompat
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/**
 * Runs on a device because android.content.Intent is only a stub in JVM tests.
 * The intent comes from Blueprint's own EmailBuilder, the way an icon request is sent;
 * the class is Kotlin-internal, so it's reached through reflection.
 */
@RunWith(AndroidJUnit4::class)
class ShareGrantsTest {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext
    private val pkg = context.packageName

    @Test
    fun requestEmailGrantsReadOnTheZip() {
        val file = File(context.cacheDir, "IconRequest-test.zip").apply { writeBytes(byteArrayOf(0x50, 0x4b, 5, 6)) }
        val zip = FileProvider.getUriForFile(context, ShareGrants.authority(pkg), file)
        val builderClass = Class.forName("dev.jahir.blueprint.extensions.EmailBuilder")
        val builder = builderClass.getConstructor(String::class.java, String::class.java, String::class.java)
            .newInstance("someone@example.com", "Icon request", "Apps")
        builderClass.getMethod("addAttachment", Uri::class.java).invoke(builder, zip)
        val chooser = builderClass.getMethod("buildIntent", android.content.Context::class.java)
            .invoke(builder, context) as Intent?
        assertNotNull("Blueprint built no intent", chooser)
        val target = IntentCompat.getParcelableExtra(chooser!!, Intent.EXTRA_INTENT, Intent::class.java)!!
        assertEquals(0, target.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION)

        ShareGrants.withReadGrant(chooser, pkg)

        val granted = IntentCompat.getParcelableExtra(chooser, Intent.EXTRA_INTENT, Intent::class.java)!!
        assertTrue(granted.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0)
        assertEquals(zip, granted.clipData!!.getItemAt(0).uri)
        assertTrue(chooser.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0)
        assertEquals(zip, chooser.clipData!!.getItemAt(0).uri)
    }

    @Test
    fun otherAppsFilesAreLeftAlone() {
        val send = Intent(Intent.ACTION_SEND)
            .putExtra(Intent.EXTRA_STREAM, Uri.parse("content://com.example.files/doc.zip"))
            .setType("application/zip")

        ShareGrants.withReadGrant(send, pkg)

        assertEquals(0, send.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION)
        assertNull(send.clipData)
    }
}
