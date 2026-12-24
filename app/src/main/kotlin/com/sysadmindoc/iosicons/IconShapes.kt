package com.sysadmindoc.iosicons

import java.util.Locale
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sign
import kotlin.math.sin

/** Icon masks launchers commonly apply, in the order the preview offers them. */
enum class IconShape { SQUIRCLE, CIRCLE, ROUNDED, SQUARE, TEARDROP }

/** Eras shown in the shape preview, in dashboard order, matched by drawable-name prefix. */
enum class PreviewEra(val prefix: String, val label: String) {
    IOS18("ios18_", "iOS 18"),
    IOS18_DARK("ios18dark_", "iOS 18 Dark"),
    IOS18_TINTED("ios18tint_", "iOS 18 Tinted"),
    IOS17("ios17_", "iOS 17"),
    IOS16("ios16_", "iOS 16"),
    IOS15("ios15_", "iOS 15"),
    IOS14("ios14_", "iOS 14"),
    IOS26("ios26_lg_", "iOS 26"),
    IOS26_CLEAR("ios26clear_", "iOS 26 Clear"),
    IOS26_TINTED("ios26tint_", "iOS 26 Tinted"),
    IOS27("ios27_", "iOS 27"),
}

object ShapeGeometry {
    const val SQUIRCLE_EXPONENT = 5.0
    const val ROUNDED_RADIUS = 0.22f
    const val TEARDROP_CORNER = 0.15f

    /**
     * Outline of a superellipse filling a [size] square, as x,y pairs.
     * Exponent 2 is a circle; higher values push toward a square.
     */
    fun squircle(size: Float, steps: Int = 96, exponent: Double = SQUIRCLE_EXPONENT): FloatArray {
        val half = size / 2f
        val power = 2.0 / exponent
        val points = FloatArray(steps * 2)
        for (i in 0 until steps) {
            val t = 2.0 * Math.PI * i / steps
            val c = cos(t)
            val s = sin(t)
            points[i * 2] = (half + half * sign(c) * abs(c).pow(power)).toFloat()
            points[i * 2 + 1] = (half + half * sign(s) * abs(s).pow(power)).toFloat()
        }
        return points
    }

    /**
     * Eight corner radii (x,y per corner, clockwise from top-left) for the
     * rounded-rectangle shapes, or null for the squircle, which is a path.
     */
    fun cornerRadii(shape: IconShape, size: Float): FloatArray? {
        val full = size / 2f
        val corners = when (shape) {
            IconShape.SQUIRCLE -> return null
            IconShape.SQUARE -> floatArrayOf(0f, 0f, 0f, 0f)
            IconShape.ROUNDED -> FloatArray(4) { size * ROUNDED_RADIUS }
            IconShape.CIRCLE -> FloatArray(4) { full }
            IconShape.TEARDROP -> floatArrayOf(full, full, size * TEARDROP_CORNER, full)
        }
        return FloatArray(8) { corners[it / 2] }
    }
}

object PreviewCatalog {
    /** Drawables of [era] in catalog order, without repeats. */
    fun iconsFor(era: PreviewEra, drawables: Collection<String>): List<String> =
        drawables.filter { it.startsWith(era.prefix) }.distinct()

    /** "ComponentInfo{pkg/cls}" from appfilter.xml -> "pkg/cls"; null for anything else. */
    fun component(entry: String?): String? =
        entry?.removeSurrounding("ComponentInfo{", "}")?.takeIf { it != entry && '/' in it }

    /**
     * The [era] version of an appfilter [drawable] when the pack ships one, else the drawable itself.
     * A live clock (`ios18_clock_dynamic`) previews as its static icon, since its hands only
     * move in launchers that read appfilter's `<dynamic-clock>`.
     */
    fun forEra(drawable: String, era: PreviewEra, catalog: Set<String>): String {
        val static = drawable.removeSuffix(DYNAMIC_SUFFIX)
        val prefix = (PreviewEra.entries.map { it.prefix } + "tp_").firstOrNull(static::startsWith)
            ?: return static
        val variant = era.prefix + static.removePrefix(prefix)
        return if (variant in catalog) variant else static
    }

    private const val DYNAMIC_SUFFIX = "_dynamic"

    /** "ios18_google_maps" -> "Google Maps". */
    fun label(drawable: String, era: PreviewEra): String =
        drawable.removePrefix(era.prefix)
            .split('_')
            .filter { it.isNotEmpty() }
            .joinToString(" ") { word -> word.replaceFirstChar { it.titlecase(Locale.US) } }
}
