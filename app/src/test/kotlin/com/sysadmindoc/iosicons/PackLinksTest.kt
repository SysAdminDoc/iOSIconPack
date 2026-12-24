package com.sysadmindoc.iosicons

import dev.jahir.frames.extensions.resources.isLink
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

class PackLinksTest {

    /** The links the dashboard's home cards ship with. */
    private fun homeCardLinks(): List<String> {
        val xml = File("src/main/res/values/home_setup.xml")
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(xml)
        val arrays = doc.getElementsByTagName("string-array")
        for (i in 0 until arrays.length) {
            val array = arrays.item(i) as org.w3c.dom.Element
            if (array.getAttribute("name") != "home_list_links") continue
            val items = array.getElementsByTagName("item")
            return (0 until items.length).map { items.item(it).textContent.trim() }
        }
        error("home_list_links missing from ${xml.path}")
    }

    @Test
    fun everyPackCardLinkSurvivesFramesOpenLink() {
        val packLinks = homeCardLinks().filter { it.startsWith("${PackLinks.SCHEME}://") }
        assertTrue("expected the apply and preview cards", packLinks.size >= 11)
        for (link in packLinks) {
            // Frames only passes links through untouched when isLink() accepts them,
            // and builds "http://" + link for everything else.
            assertFalse("$link would reach openLink unchanged", link.isLink())
            assertEquals(link, PackLinks.unwrap("http://$link"))
        }
    }

    @Test
    fun webLinksAreLeftAlone() {
        for (link in homeCardLinks().filter { it.isLink() }) {
            assertNull(link, PackLinks.unwrap(link))
        }
        assertNull(PackLinks.unwrap("http://example.com/iosiconpack://apply/nova"))
        assertNull(PackLinks.unwrap("iosiconpack://apply/nova"))
        assertNull(PackLinks.unwrap(null))
    }
}
