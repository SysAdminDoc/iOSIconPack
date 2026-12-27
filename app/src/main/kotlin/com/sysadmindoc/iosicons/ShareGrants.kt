package com.sysadmindoc.iosicons

import android.content.ClipData
import android.content.Intent
import android.net.Uri
import androidx.core.content.IntentCompat

/**
 * Blueprint emails an icon request as a chooser around ACTION_SEND, with the
 * request ZIP from the pack's FileProvider in EXTRA_STREAM. It grants that URI
 * only to the package resolveActivity() names (the resolver when several mail
 * apps are installed) and never sets FLAG_GRANT_READ_URI_PERMISSION, so the
 * mail app can read the ZIP only through the grant Android adds by itself for
 * ACTION_SEND. Android 18 stops adding it. [withReadGrant] makes it explicit.
 */
object ShareGrants {

    /** The authority the manifest gives the pack's FileProvider. */
    fun authority(packageName: String) = "$packageName.fileProvider"

    /**
     * Adds FLAG_GRANT_READ_URI_PERMISSION, with the URIs in ClipData where the
     * flag applies, to a SEND or chooser intent that shares a file from the
     * pack's FileProvider. Any other intent is returned unchanged.
     */
    fun withReadGrant(intent: Intent, packageName: String): Intent {
        when (intent.action) {
            Intent.ACTION_SEND, Intent.ACTION_SEND_MULTIPLE -> grantStreams(intent, packageName)
            Intent.ACTION_CHOOSER -> {
                val target = IntentCompat.getParcelableExtra(intent, Intent.EXTRA_INTENT, Intent::class.java)
                if (target != null && grantStreams(target, packageName)) {
                    intent.putExtra(Intent.EXTRA_INTENT, target)
                    // The share sheet previews the file too: createChooser() does the same
                    // for a target that already carries the flag.
                    intent.clipData = target.clipData
                    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
            }
        }
        return intent
    }

    private fun grantStreams(intent: Intent, packageName: String): Boolean {
        val streams = when (intent.action) {
            Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
            Intent.ACTION_SEND_MULTIPLE ->
                IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
            else -> emptyList()
        }.filter { it.scheme == "content" && it.authority == authority(packageName) }
        if (streams.isEmpty()) return false
        val clip = ClipData.newRawUri(null, streams.first())
        streams.drop(1).forEach { clip.addItem(ClipData.Item(it)) }
        intent.clipData = clip
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        return true
    }
}
