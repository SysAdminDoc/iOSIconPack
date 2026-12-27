package com.sysadmindoc.iosicons

import android.annotation.SuppressLint
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Bundle
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.Button
import android.widget.FrameLayout
import android.widget.GridView
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.AccessibilityDelegateCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat
import org.xmlpull.v1.XmlPullParser
import kotlin.concurrent.thread
import kotlin.math.min

/**
 * Shows the pack's icons under the masks launchers apply (squircle, circle,
 * rounded square, square, teardrop), one era at a time. Opened from the
 * dashboard home card through iosiconpack://preview.
 *
 * iosiconpack://preview/apps shows the installed apps the pack covers instead,
 * each with its current icon beside the pack's. Its No icon yet chip lists the
 * apps the pack doesn't cover, with a button that opens the dashboard's Request tab.
 *
 * It's an AppCompat DayNight activity so it follows the light or dark theme
 * picked in the dashboard (Frames sets the app-wide night mode), or the system
 * theme when the dashboard hasn't set one.
 */
class ShapePreviewActivity : AppCompatActivity() {

    private var shape = IconShape.SQUIRCLE
    private var era = PreviewEra.entries.first()
    private var catalog: Set<String> = emptySet()
    private var compare = false
    private var showUncovered = false
    private var appsLoaded = false
    private var installedCount = 0
    private var installedApps: List<PreviewIcon> = emptyList()
    private var uncoveredApps: List<PreviewIcon> = emptyList()
    private lateinit var subtitle: TextView
    private lateinit var grid: GridView
    private lateinit var emptyText: TextView
    private lateinit var shapeRow: View
    private lateinit var eraRow: View
    private lateinit var requestButton: TextView
    private val drawableIds = HashMap<String, Int>()
    private val coverageChips = LinkedHashMap<Boolean, TextView>()
    private val shapeChips = LinkedHashMap<IconShape, TextView>()
    private val eraChips = LinkedHashMap<PreviewEra, TextView>()
    private val adapter = IconAdapter()

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        window.setBackgroundDrawable(ColorDrawable(color(R.color.preview_background)))
        savedInstanceState?.getString(KEY_SHAPE)
            ?.let { saved -> IconShape.entries.firstOrNull { it.name == saved } }
            ?.let { shape = it }
        savedInstanceState?.getString(KEY_ERA)
            ?.let { saved -> PreviewEra.entries.firstOrNull { it.name == saved } }
            ?.let { era = it }
        showUncovered = savedInstanceState?.getBoolean(KEY_UNCOVERED) ?: false
        catalog = readItems(R.xml.drawable) { getAttributeValue(null, "drawable") }.toSet()
        compare = intent?.data?.lastPathSegment == COMPARE_PATH
        if (compare) setTitle(R.string.compare_title)
        setContentView(buildContent())
        render()
        if (compare) thread(name = "installed-apps") { loadInstalledApps() }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString(KEY_SHAPE, shape.name)
        outState.putString(KEY_ERA, era.name)
        outState.putBoolean(KEY_UNCOVERED, showUncovered)
    }

    /** Reads each <item> of one of the pack's own XML files (drawable.xml, appfilter.xml). */
    private fun <T : Any> readItems(xml: Int, read: XmlPullParser.() -> T?): List<T> {
        val items = mutableListOf<T>()
        val parser = resources.getXml(xml)
        try {
            var event = parser.eventType
            while (event != XmlPullParser.END_DOCUMENT) {
                if (event == XmlPullParser.START_TAG && parser.name == "item") {
                    parser.read()?.let(items::add)
                }
                event = parser.next()
            }
        } finally {
            parser.close()
        }
        return items
    }

    /** Matches launcher apps to appfilter.xml by exact component, the way launchers do. */
    private fun loadInstalledApps() {
        val mapped = readItems(R.xml.appfilter) {
            PreviewCatalog.component(getAttributeValue(null, "component"))
                ?.let(ComponentName::unflattenFromString)
                ?.let { component -> getAttributeValue(null, "drawable")?.let { component to it } }
        }.toMap()
        val launcherIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        // The pack's own dashboard isn't an app anyone would request an icon for.
        val installed = packageManager.queryIntentActivities(launcherIntent, 0)
            .filter { it.activityInfo.packageName != packageName }
        val covered = mutableListOf<PreviewIcon>()
        val uncovered = mutableListOf<PreviewIcon>()
        for (app in installed) {
            val drawable = mapped[ComponentName(app.activityInfo.packageName, app.activityInfo.name)]
            val icon = PreviewIcon(drawable.orEmpty(), app.loadLabel(packageManager).toString(), app.loadIcon(packageManager))
            if (drawable != null) covered += icon else uncovered += icon
        }
        runOnUiThread {
            if (isDestroyed) return@runOnUiThread
            installedApps = covered.sortedBy { it.label.lowercase() }
            uncoveredApps = uncovered.sortedBy { it.label.lowercase() }
            installedCount = installed.size
            appsLoaded = true
            coverageChips[false]?.text = getString(R.string.compare_chip_count, getString(R.string.compare_covered), covered.size)
            coverageChips[true]?.text = getString(R.string.compare_chip_count, getString(R.string.compare_uncovered), uncovered.size)
            // Set only now, so the message doesn't flash while the apps are still loading.
            grid.emptyView = emptyText
            render()
        }
    }

    /** Opens the dashboard on its Request tab, where Blueprint lists every app without an icon. */
    private fun openRequest() {
        startActivity(Intent(this, MainActivity::class.java).putExtra(MainActivity.EXTRA_SECTION, MainActivity.SECTION_REQUEST))
    }

    private fun color(id: Int): Int = ContextCompat.getColor(this, id)

    @SuppressLint("DiscouragedApi")
    private fun drawableId(name: String): Int =
        drawableIds.getOrPut(name) { resources.getIdentifier(name, "drawable", packageName) }

    private fun buildContent(): View {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(color(R.color.preview_background))
        }
        root.addView(
            label(
                getString(if (compare) R.string.compare_title else R.string.shape_preview_title),
                24f,
                color(R.color.preview_primary_text),
            ).apply {
                paint.isFakeBoldText = true
                setPadding(dp(20), dp(16), dp(20), dp(4))
                ViewCompat.setAccessibilityHeading(this, true)
            },
        )
        subtitle = label(
            getString(if (compare) R.string.compare_loading else R.string.shape_preview_subtitle),
            14f,
            color(R.color.preview_secondary_text),
        ).apply {
            setPadding(dp(20), 0, dp(20), dp(12))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        root.addView(subtitle)
        if (compare) {
            root.addView(chipRow(listOf(false, true), coverageChips, ::coverageName) { showUncovered = it; render() })
        }
        requestButton = label(getString(R.string.compare_request), 14f, color(R.color.preview_on_accent)).apply {
            gravity = Gravity.CENTER
            minHeight = dp(44)
            setPadding(dp(20), 0, dp(20), 0)
            isClickable = true
            isFocusable = true
            visibility = View.GONE
            background = RippleDrawable(
                ColorStateList.valueOf(color(R.color.preview_ripple)),
                GradientDrawable().apply {
                    cornerRadius = dp(22).toFloat()
                    setColor(color(R.color.preview_accent))
                },
                null,
            )
            setOnClickListener { openRequest() }
            ViewCompat.setAccessibilityDelegate(this, ChipAccessibility)
        }
        root.addView(
            requestButton,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                marginStart = dp(16)
                topMargin = dp(4)
                bottomMargin = dp(4)
            },
        )
        shapeRow = chipRow(IconShape.entries, shapeChips, ::shapeName) { shape = it; render() }
        root.addView(shapeRow)
        eraRow = chipRow(PreviewEra.entries, eraChips, { it.label }) { era = it; render() }
        root.addView(eraRow)

        grid = GridView(this).apply {
            numColumns = GridView.AUTO_FIT
            columnWidth = dp(if (compare) 148 else 84)
            stretchMode = GridView.STRETCH_COLUMN_WIDTH
            verticalSpacing = dp(16)
            clipToPadding = false
            selector = ColorDrawable(Color.TRANSPARENT)
            adapter = this@ShapePreviewActivity.adapter
        }
        emptyText = label(getString(R.string.compare_empty), 16f, color(R.color.preview_secondary_text)).apply {
            gravity = Gravity.CENTER
            visibility = View.GONE
        }
        val body = FrameLayout(this).apply {
            addView(grid, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
            addView(
                emptyText,
                FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER),
            )
        }
        root.addView(body, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val bars = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout(),
            )
            view.setPadding(bars.left, bars.top, bars.right, 0)
            grid.setPadding(dp(12), dp(16), dp(12), dp(16) + bars.bottom)
            emptyText.setPadding(dp(32), 0, dp(32), bars.bottom)
            WindowInsetsCompat.CONSUMED
        }
        return root
    }

    private fun <T> chipRow(
        options: List<T>,
        chips: MutableMap<T, TextView>,
        name: (T) -> String,
        onPick: (T) -> Unit,
    ): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(16), dp(4), dp(8), dp(4))
        }
        options.forEach { option ->
            val chip = label(name(option), 14f, color(R.color.preview_primary_text)).apply {
                gravity = Gravity.CENTER
                minHeight = dp(44)
                setPadding(dp(16), 0, dp(16), 0)
                isClickable = true
                isFocusable = true
                setOnClickListener { onPick(option) }
                ViewCompat.setAccessibilityDelegate(this, ChipAccessibility)
            }
            chips[option] = chip
            row.addView(
                chip,
                LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                ).apply { marginEnd = dp(8) },
            )
        }
        return HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            addView(row)
        }
    }

    private fun render() {
        coverageChips.forEach { (option, chip) -> styleChip(chip, option == showUncovered) }
        shapeChips.forEach { (option, chip) -> styleChip(chip, option == shape) }
        eraChips.forEach { (option, chip) -> styleChip(chip, option == era) }
        // The apps without an icon show only their own icon, so the mask and era rows don't apply.
        val uncoveredView = compare && showUncovered
        shapeRow.visibility = if (uncoveredView) View.GONE else View.VISIBLE
        eraRow.visibility = if (uncoveredView) View.GONE else View.VISIBLE
        requestButton.visibility = if (uncoveredView && uncoveredApps.isNotEmpty()) View.VISIBLE else View.GONE
        emptyText.text = getString(if (uncoveredView) R.string.compare_all_covered else R.string.compare_empty)
        if (compare && appsLoaded) {
            subtitle.text = if (uncoveredView) {
                getString(R.string.compare_uncovered_subtitle, uncoveredApps.size, installedCount)
            } else {
                getString(R.string.compare_subtitle, installedApps.size, installedCount)
            }
        }
        adapter.show(
            when {
                uncoveredView -> uncoveredApps
                compare -> installedApps.map { it.copy(drawable = PreviewCatalog.forEra(it.drawable, era, catalog)) }
                else -> PreviewCatalog.iconsFor(era, catalog).map { PreviewIcon(it, PreviewCatalog.label(it, era)) }
            },
        )
    }

    private fun coverageName(uncovered: Boolean): String =
        getString(if (uncovered) R.string.compare_uncovered else R.string.compare_covered)

    private fun styleChip(chip: TextView, selected: Boolean) {
        chip.isSelected = selected
        ViewCompat.setStateDescription(chip, if (selected) getString(R.string.shape_preview_chip_selected) else null)
        val pill = GradientDrawable().apply {
            cornerRadius = dp(22).toFloat()
            setColor(color(if (selected) R.color.preview_accent else R.color.preview_chip))
        }
        chip.background = RippleDrawable(ColorStateList.valueOf(color(R.color.preview_ripple)), pill, null)
        chip.setTextColor(color(if (selected) R.color.preview_on_accent else R.color.preview_primary_text))
    }

    private fun shapeName(option: IconShape): String = getString(
        when (option) {
            IconShape.SQUIRCLE -> R.string.shape_preview_squircle
            IconShape.CIRCLE -> R.string.shape_preview_circle
            IconShape.ROUNDED -> R.string.shape_preview_rounded
            IconShape.SQUARE -> R.string.shape_preview_square
            IconShape.TEARDROP -> R.string.shape_preview_teardrop
        },
    )

    private fun label(text: String, sizeSp: Float, color: Int) = TextView(this).apply {
        this.text = text
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sizeSp)
        setTextColor(color)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density + 0.5f).toInt()

    /**
     * One grid cell. [original] is the app's own icon, set only when comparing; an
     * empty [drawable] marks an app the pack has no icon for.
     */
    private data class PreviewIcon(
        val drawable: String,
        val label: String,
        val original: Drawable? = null,
    )

    private inner class IconAdapter : BaseAdapter() {
        private var icons: List<PreviewIcon> = emptyList()

        fun show(next: List<PreviewIcon>) {
            icons = next
            notifyDataSetChanged()
        }

        override fun getCount(): Int = icons.size

        override fun getItem(position: Int): PreviewIcon = icons[position]

        override fun getItemId(position: Int): Long = position.toLong()

        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val cell = convertView as? IconCell ?: IconCell(this@ShapePreviewActivity)
            cell.bind(icons[position])
            return cell
        }
    }

    private inner class IconCell(context: Context) : LinearLayout(context) {
        private val icon = MaskedIconView(context)
        private val original = ImageView(context)
        private val caption = label("", 12f, color(R.color.preview_secondary_text)).apply {
            gravity = Gravity.CENTER
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
        }

        init {
            orientation = VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            val pair = LinearLayout(context)
            if (compare) {
                pair.addView(original, LayoutParams(dp(60), dp(60)).apply { marginEnd = dp(10) })
            }
            pair.addView(icon, LayoutParams(dp(60), dp(60)))
            addView(pair, LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT))
            addView(
                caption,
                LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                    topMargin = dp(6)
                },
            )
        }

        fun bind(item: PreviewIcon) {
            val uncovered = item.drawable.isEmpty()
            icon.visibility = if (uncovered) View.GONE else View.VISIBLE
            if (!uncovered) icon.show(drawableId(item.drawable), shape)
            icon.contentDescription =
                if (compare) getString(R.string.compare_pack_icon, item.label) else item.label
            original.setImageDrawable(item.original)
            original.contentDescription = getString(
                if (uncovered) R.string.compare_no_icon else R.string.compare_current_icon,
                item.label,
            )
            caption.text = item.label
        }
    }

    /** Lets TalkBack read each chip as a button; its state description says which one is picked. */
    private object ChipAccessibility : AccessibilityDelegateCompat() {
        override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfoCompat) {
            super.onInitializeAccessibilityNodeInfo(host, info)
            info.className = Button::class.java.name
            info.isSelected = host.isSelected
        }
    }

    private companion object {
        const val COMPARE_PATH = "apps"
        const val KEY_SHAPE = "shape"
        const val KEY_ERA = "era"
        const val KEY_UNCOVERED = "uncovered"
    }
}

/** Draws one icon drawable clipped to a launcher mask shape. */
class MaskedIconView(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val path = Path()
    private val bounds = RectF()
    private var resId = 0
    private var shape = IconShape.SQUIRCLE
    private var renderedSize = 0

    fun show(resId: Int, shape: IconShape) {
        if (resId != this.resId) {
            this.resId = resId
            renderedSize = 0
        }
        this.shape = shape
        rebuildPath()
        invalidate()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        renderedSize = 0
        rebuildPath()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val size = min(width, height)
        if (size <= 0 || resId == 0) return
        if (renderedSize != size && !renderArt(size)) return
        canvas.save()
        canvas.translate((width - size) / 2f, (height - size) / 2f)
        canvas.drawPath(path, paint)
        canvas.restore()
    }

    private fun renderArt(size: Int): Boolean {
        val drawable = context.getDrawable(resId) ?: return false
        val art = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        drawable.setBounds(0, 0, size, size)
        drawable.draw(Canvas(art))
        paint.shader = BitmapShader(art, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)
        renderedSize = size
        return true
    }

    private fun rebuildPath() {
        path.reset()
        val size = min(width, height).toFloat()
        if (size <= 0f) return
        val radii = ShapeGeometry.cornerRadii(shape, size)
        if (radii != null) {
            bounds.set(0f, 0f, size, size)
            path.addRoundRect(bounds, radii, Path.Direction.CW)
            return
        }
        val points = ShapeGeometry.squircle(size)
        path.moveTo(points[0], points[1])
        for (i in 2 until points.size step 2) {
            path.lineTo(points[i], points[i + 1])
        }
        path.close()
    }
}
