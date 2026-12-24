package com.sysadmindoc.iosicons

/**
 * Blueprint opens home-card links through Frames' openLink, which treats any
 * link that isn't http(s) or mailto as a bare domain and prefixes "http://".
 * That hands the pack's own iosiconpack:// card links to a browser.
 * MainActivity uses [unwrap] to route them back into the app.
 */
object PackLinks {
    const val SCHEME = "iosiconpack"

    /** "http://iosiconpack://apply/nova" -> "iosiconpack://apply/nova"; null for any other link. */
    fun unwrap(link: String?): String? {
        if (link == null) return null
        for (wrapper in WRAPPERS) {
            if (link.startsWith(wrapper, ignoreCase = true)) {
                val inner = link.substring(wrapper.length)
                return inner.takeIf { it.startsWith("$SCHEME://", ignoreCase = true) }
            }
        }
        return null
    }

    private val WRAPPERS = listOf("http://", "https://")
}
