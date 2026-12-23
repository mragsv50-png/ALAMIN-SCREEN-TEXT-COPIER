package com.alamin.screentextcopier

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.*
import android.os.Bundle
import android.view.MotionEvent
import android.view.View
import android.widget.*
import kotlin.math.max
import kotlin.math.min

class CropView(context: Context, private val bitmap: Bitmap) : View(context) {
    private val paint = Paint().apply {
        color = Color.RED
        style = Paint.Style.STROKE
        strokeWidth = 5f
    }
    private var startX = 0f
    private var startY = 0f
    private var endX = 0f
    private var endY = 0f
    var hasSelection = false
        private set

    private fun scale(): Float = min(width.toFloat() / bitmap.width, height.toFloat() / bitmap.height)
    private fun offsetX(): Float = (width - bitmap.width * scale()) / 2f
    private fun offsetY(): Float = (height - bitmap.height * scale()) / 2f

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val s = scale()
        val dest = RectF(offsetX(), offsetY(), offsetX() + bitmap.width * s, offsetY() + bitmap.height * s)
        canvas.drawBitmap(bitmap, null, dest, null)
        if (hasSelection) {
            canvas.drawRect(
                min(startX, endX), min(startY, endY),
                max(startX, endX), max(startY, endY), paint
            )
        }
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.action) {
            MotionEvent.ACTION_DOWN -> {
                startX = event.x; startY = event.y; endX = event.x; endY = event.y
                hasSelection = true
            }
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                endX = event.x; endY = event.y
            }
        }
        invalidate()
        return true
    }

    fun selectedBitmap(): Bitmap {
        if (!hasSelection || abs(endX - startX) < 20 || abs(endY - startY) < 20) return bitmap
        val s = scale()
        val left = ((min(startX, endX) - offsetX()) / s).toInt().coerceIn(0, bitmap.width - 1)
        val top = ((min(startY, endY) - offsetY()) / s).toInt().coerceIn(0, bitmap.height - 1)
        val right = ((max(startX, endX) - offsetX()) / s).toInt().coerceIn(left + 1, bitmap.width)
        val bottom = ((max(startY, endY) - offsetY()) / s).toInt().coerceIn(top + 1, bitmap.height)
        return Bitmap.createBitmap(bitmap, left, top, right - left, bottom - top)
    }

    private fun abs(v: Float) = if (v < 0) -v else v
}

class CropActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("path")
        val bitmap = path?.let { BitmapFactory.decodeFile(it) }
        if (bitmap == null) {
            Toast.makeText(this, "Screenshot পাওয়া যায়নি।", Toast.LENGTH_LONG).show()
            finish()
            return
        }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(TextView(this).apply {
            text = "লেখার জায়গাটা আঙুল দিয়ে টেনে select করুন, তারপর OCR চাপুন। Select না করলে পুরো screen যাবে।"
            textSize = 15f
            setPadding(24, 24, 24, 12)
        })
        val cropView = CropView(this, bitmap)
        root.addView(cropView, LinearLayout.LayoutParams(-1, 0, 1f))
        val buttons = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val ocrButton = Button(this).apply { text = "OCR — লেখা বের করুন" }
        val cancelButton = Button(this).apply { text = "Cancel" }
        buttons.addView(ocrButton, LinearLayout.LayoutParams(0, -2, 1f))
        buttons.addView(cancelButton, LinearLayout.LayoutParams(0, -2, 1f))
        root.addView(buttons)
        setContentView(root)

        cancelButton.setOnClickListener { finish() }
        ocrButton.setOnClickListener {
            ocrButton.isEnabled = false
            ocrButton.text = "OCR চলছে…"
            val selected = cropView.selectedBitmap()
            Thread {
                try {
                    val result = LipiClearApi.extract(this, selected)
                    runOnUiThread { showResult(result) }
                } catch (e: Exception) {
                    runOnUiThread {
                        ocrButton.isEnabled = true
                        ocrButton.text = "OCR — লেখা বের করুন"
                        AlertDialog.Builder(this)
                            .setTitle("OCR error")
                            .setMessage(e.message ?: "Unknown error")
                            .setPositiveButton("OK", null)
                            .show()
                    }
                }
            }.start()
        }
    }

    private fun showResult(result: String) {
        val text = if (result.isBlank()) "কোনো লেখা পাওয়া যায়নি।" else result
        val edit = EditText(this).apply {
            setText(text)
            setSelection(0)
        }
        AlertDialog.Builder(this)
            .setTitle("OCR Result")
            .setView(edit)
            .setPositiveButton("Copy") { _, _ ->
                val clipboard = getSystemService(ClipboardManager::class.java)
                clipboard.setPrimaryClip(ClipData.newPlainText("OCR", edit.text.toString()))
                Toast.makeText(this, "Copy হয়েছে — এখন paste করুন।", Toast.LENGTH_LONG).show()
                finish()
            }
            .setNegativeButton("Close") { _, _ -> finish() }
            .show()
    }
}
