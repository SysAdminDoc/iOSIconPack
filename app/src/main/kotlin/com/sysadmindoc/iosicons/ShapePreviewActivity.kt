package com.sysadmindoc.iosicons

import android.annotation.SuppressLint
import android.content.Context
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
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Bundle
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.GridView
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.enableEdgeToEdge
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import org.xmlpull.v1.XmlPullParser
import kotlin.math.min

/**
 * Shows the pack's icons under the masks launchers apply (squircle, circle,
 * rounded square, square, teardrop), one era at a time. Opened from the
 * dashboard home card through iosiconpack://preview.
 */
class ShapePreviewActivity : ComponentActivity() {

    private var shape = IconShape.SQUIRCLE
    private var era = PreviewEra.entries.first()
    private var catalog: List<String> = emptyList()
    private val drawableIds = HashMap<String, Int>()
    private val shapeChips = LinkedHashMap<IconShape, TextView>()
    private val eraChips = LinkedHashMap<PreviewEra, TextView>()
    private val adapter = IconAdapter()

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        window.setBackgroundDrawable(ColorDrawable(BACKGROUND))
        savedInstanceState?.getString(KEY_SHAPE)
            ?.let { saved -> IconShape.entries.firstOrNull { it.name == saved } }
            ?.let { shape = it }
        savedInstanceState?.getString(KEY_ERA)
            ?.let { saved -> PreviewEra.entries.firstOrNull { it.name == saved } }
            ?.let { era = it }
        catalog = readCatalog()
        setContentView(buildContent())
        render()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString(KEY_SHAPE, shape.name)
        outState.putString(KEY_ERA, era.name)
    }

    /** Drawable names from res/xml/drawable.xml, the same catalog the dashboard shows. */
    private fun readCatalog(): List<String> {
        val names = mutableListOf<String>()
        val parser = resources.getXml(R.xml.drawable)
        try {
            var event = parser.eventType
            while (event != XmlPullParser.END_DOCUMENT) {
                if (event == XmlPullParser.START_TAG && parser.name == "item") {
                    parser.getAttributeValue(null, "drawable")?.let(names::add)
                }
                event = parser.next()
            }
        } finally {
            parser.close()
        }
        return names
    }

    @SuppressLint("DiscouragedApi")
    private fun drawableId(name: String): Int =
        drawableIds.getOrPut(name) { resources.getIdentifier(name, "drawable", packageName) }

    private fun buildContent(): View {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(BACKGROUND)
        }
        root.addView(
            label(getString(R.string.shape_preview_title), 24f, PRIMARY_TEXT).apply {
                paint.isFakeBoldText = true
                setPadding(dp(20), dp(16), dp(20), dp(4))
            },
        )
        root.addView(
            label(getString(R.string.shape_preview_subtitle), 14f, SECONDARY_TEXT).apply {
                setPadding(dp(20), 0, dp(20), dp(12))
            },
        )
        root.addView(chipRow(IconShape.entries, shapeChips, ::shapeName) { shape = it; render() })
        root.addView(chipRow(PreviewEra.entries, eraChips, { it.label }) { era = it; render() })

        val grid = GridView(this).apply {
            numColumns = GridView.AUTO_FIT
            columnWidth = dp(84)
            stretchMode = GridView.STRETCH_COLUMN_WIDTH
            verticalSpacing = dp(16)
            clipToPadding = false
            selector = ColorDrawable(Color.TRANSPARENT)
            adapter = this@ShapePreviewActivity.adapter
        }
        root.addView(grid, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val bars = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout(),
            )
            view.setPadding(bars.left, bars.top, bars.right, 0)
            grid.setPadding(dp(12), dp(16), dp(12), dp(16) + bars.bottom)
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
            val chip = label(name(option), 14f, PRIMARY_TEXT).apply {
                gravity = Gravity.CENTER
                minHeight = dp(44)
                setPadding(dp(16), 0, dp(16), 0)
                isClickable = true
                isFocusable = true
                setOnClickListener { onPick(option) }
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
        shapeChips.forEach { (option, chip) -> styleChip(chip, option == shape) }
        eraChips.forEach { (option, chip) -> styleChip(chip, option == era) }
        adapter.show(PreviewCatalog.iconsFor(era, catalog))
    }

    private fun styleChip(chip: TextView, selected: Boolean) {
        chip.isSelected = selected
        val pill = GradientDrawable().apply {
            cornerRadius = dp(22).toFloat()
            setColor(if (selected) ACCENT else CHIP)
        }
        chip.background = RippleDrawable(ColorStateList.valueOf(RIPPLE), pill, null)
        chip.setTextColor(if (selected) Color.WHITE else PRIMARY_TEXT)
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

    private inner class IconAdapter : BaseAdapter() {
        private var icons: List<String> = emptyList()

        fun show(next: List<String>) {
            icons = next
            notifyDataSetChanged()
        }

        override fun getCount(): Int = icons.size

        override fun getItem(position: Int): String = icons[position]

        override fun getItemId(position: Int): Long = position.toLong()

        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val cell = convertView as? IconCell ?: IconCell(this@ShapePreviewActivity)
            val name = icons[position]
            cell.bind(drawableId(name), PreviewCatalog.label(name, era), shape)
            return cell
        }
    }

    private inner class IconCell(context: Context) : LinearLayout(context) {
        private val icon = MaskedIconView(context)
        private val caption = label("", 12f, SECONDARY_TEXT).apply {
            gravity = Gravity.CENTER
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
        }

        init {
            orientation = VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            addView(icon, LayoutParams(dp(60), dp(60)))
            addView(
                caption,
                LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                    topMargin = dp(6)
                },
            )
        }

        fun bind(resId: Int, name: String, shape: IconShape) {
            icon.show(resId, shape)
            icon.contentDescription = name
            caption.text = name
        }
    }

    private companion object {
        const val KEY_SHAPE = "shape"
        const val KEY_ERA = "era"
        const val BACKGROUND = 0xFF000000.toInt()
        const val CHIP = 0xFF1C1C1E.toInt()
        const val ACCENT = 0xFF0A84FF.toInt()
        const val RIPPLE = 0x33FFFFFF
        const val PRIMARY_TEXT = 0xFFEBEBF5.toInt()
        const val SECONDARY_TEXT = 0xFF98989F.toInt()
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
