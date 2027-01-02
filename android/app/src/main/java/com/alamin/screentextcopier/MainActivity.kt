package com.alamin.screentextcopier

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.speech.RecognizerIntent
import android.content.ClipData
import android.content.ClipboardManager
import android.util.Base64
import android.view.View
import android.widget.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL

object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("settings", Context.MODE_PRIVATE)
    fun apiKey(c: Context) = sp(c).getString("apiKey", "") ?: ""
    fun cleanup(c: Context) = sp(c).getString("cleanupMode", "exact") ?: "exact"
    fun language(c: Context) = sp(c).getString("languageMode", "en") ?: "en"
    fun accuracy(c: Context) = sp(c).getString("accuracyMode", "fast") ?: "fast"
    fun popupOn(c: Context) = sp(c).getBoolean("popupOn", false)
    fun save(c: Context, key: String, cleanup: String, language: String, accuracy: String) {
        sp(c).edit().putString("apiKey", key.trim()).putString("cleanupMode", cleanup)
            .putString("languageMode", language).putString("accuracyMode", accuracy).apply()
    }
    fun setPopup(c: Context, on: Boolean) = sp(c).edit().putBoolean("popupOn", on).apply()
}

object LipiClearApi {
    private const val API_URL = "https://lipistudio.ai.studio/api/v1/extract"

    fun extract(context: Context, bitmap: Bitmap): String {
        return try { extractOnce(context, bitmap) } catch (e: Exception) { extractOnce(context, bitmap) }
    }
    private fun extractOnce(context: Context, bitmapIn: Bitmap): String {
        val scale = minOf(1f, 1600f / maxOf(bitmapIn.width, bitmapIn.height))
        val bitmap = if (scale < 1f) Bitmap.createScaledBitmap(bitmapIn, (bitmapIn.width*scale).toInt(), (bitmapIn.height*scale).toInt(), true) else bitmapIn
        val key = Prefs.apiKey(context)
        if (key.isBlank()) throw IllegalStateException("Settings-এ LipiClear API key বসান।")
        val baos = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.JPEG, 72, baos)
        val body = JSONObject().apply {
            put("accuracyMode", Prefs.accuracy(context))
            put("cleanupMode", Prefs.cleanup(context))
            put("languageMode", Prefs.language(context))
            put("images", JSONArray().put(JSONObject().apply {
                put("fileName", "screen.jpg")
                put("mimeType", "image/jpeg")
                put("data", Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP))
            }))
        }
        val conn = (URL(API_URL).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 15000
            readTimeout = 90000
            doOutput = true
            setRequestProperty("Authorization", "Bearer $key")
            setRequestProperty("Content-Type", "application/json")
        }
        conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        val text = stream?.bufferedReader()?.readText() ?: ""
        if (code !in 200..299) throw RuntimeException("API error $code: ${text.take(300)}")
        val json = JSONObject(text)
        if (json.has("error")) {
            val err = json.get("error")
            val msg = if (err is JSONObject) err.optString("message", err.toString()) else err.toString()
            throw RuntimeException(msg)
        }
        val results = json.optJSONArray("results") ?: JSONArray()
        val parts = mutableListOf<String>()
        for (i in 0 until results.length()) {
            val item = results.optJSONObject(i) ?: continue
            val t = item.optString("cleanedText").ifBlank { item.optString("text") }
            if (t.isNotBlank()) parts.add(t)
        }
        return parts.joinToString("\n\n").trim()
    }
}

class MainActivity : Activity() {
    private lateinit var keyEdit: EditText
    private lateinit var cleanupSpinner: Spinner
    private lateinit var languageSpinner: Spinner
    private lateinit var accuracySpinner: Spinner
    private lateinit var popupButton: Button
    private var voiceEditRef: EditText? = null

    private val cleanupValues = listOf("exact", "handwriting", "formatted", "table")
    private val cleanupLabels = listOf("Exact — হুবহু উদ্ধার", "Handwriting — হিজিবিজি পরিষ্কার", "Formatted — ফরম্যাটেড নোট", "Table — টেবিল/রসিদ")
    private val languageValues = listOf("en", "mixed", "bn")
    private val languageLabels = listOf("English", "বাংলা + English (Mixed)", "বাংলা")
    private val accuracyValues = listOf("fast", "deep")
    private val accuracyLabels = listOf("Fast — দ্রুত", "Deep — নিখুঁত বিশ্লেষণ")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pad = (20 * resources.displayMetrics.density).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            background = android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                if (getSharedPreferences("prefs", MODE_PRIVATE).getBoolean("dark", false)) intArrayOf(0xFF121212.toInt(), 0xFF1E1E1E.toInt()) else intArrayOf(0xFFE3F2FD.toInt(), 0xFFF3E5F5.toInt())
            )
        }
        root.addView(TextView(this).apply {
            text = "ALAMIN SCREEN TEXT COPIER"
            textSize = 24f
            setTextColor(0xFF1565C0.toInt())
            typeface = android.graphics.Typeface.DEFAULT_BOLD
        })
        root.addView(TextView(this).apply {
            text = "Popup bubble থেকে যেকোনো screen-এর লেখা copy করুন।"
            textSize = 15f
        })

        keyEdit = EditText(this).apply {
            hint = "LipiClear API Key (lk_live...)"
            setText(Prefs.apiKey(this@MainActivity))
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        root.addView(label("LipiClear API Key:"))
        root.addView(keyEdit)

        cleanupSpinner = spinner(cleanupLabels, cleanupValues.indexOf(Prefs.cleanup(this)))
        languageSpinner = spinner(languageLabels, languageValues.indexOf(Prefs.language(this)))
        accuracySpinner = spinner(accuracyLabels, accuracyValues.indexOf(Prefs.accuracy(this)))
        root.addView(label("Cleanup Mode:"))
        root.addView(cleanupSpinner)
        root.addView(label("Language:"))
        root.addView(languageSpinner)
        root.addView(label("Accuracy Mode:"))
        root.addView(accuracySpinner)

        root.addView(Button(this).apply {
            text = "Save Settings"
            setBackgroundColor(0xFF2E7D32.toInt())
            setTextColor(0xFFFFFFFF.toInt())
            setOnClickListener { saveSettings(); toast("Settings saved.") }
        })

        popupButton = Button(this).apply {
            setBackgroundColor(0xFF1565C0.toInt())
            setTextColor(0xFFFFFFFF.toInt())
            textSize = 18f
            setOnClickListener { togglePopup() }
        }
        root.addView(Button(this).apply {
            val dark = getSharedPreferences("prefs", MODE_PRIVATE).getBoolean("dark", false)
            text = if (dark) "☀️ Light" else "🌙 Dark"
            setBackgroundColor(0xFF6A1B9A.toInt()); setTextColor(0xFFFFFFFF.toInt()); textSize = 16f
            setOnClickListener {
                getSharedPreferences("prefs", MODE_PRIVATE).edit().putBoolean("dark", !dark).apply(); recreate()
            }
        })

        val voiceEdit = EditText(this).apply { hint = "🎤 Voice typing — বললে এখানে লেখা হবে"; minLines = 3 }
        root.addView(label("Voice Typing:"))
        root.addView(voiceEdit)
        root.addView(Button(this).apply {
            text = "🎤 Voice typing শুরু করুন"; setBackgroundColor(0xFF00897B.toInt()); setTextColor(0xFFFFFFFF.toInt()); textSize = 16f
            setOnClickListener {
                val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, "bn-BD")
                    putExtra(RecognizerIntent.EXTRA_PROMPT, "বলুন…")
                }
                try { startActivityForResult(i, 77) } catch (e: Exception) { toast("Voice typing পাওয়া যায়নি।") }
            }
        })
        root.addView(Button(this).apply {
            text = "📋 Voice text Copy"; setBackgroundColor(0xFF1565C0.toInt()); setTextColor(0xFFFFFFFF.toInt())
            setOnClickListener {
                val cm = getSystemService(ClipboardManager::class.java)
                cm.setPrimaryClip(ClipData.newPlainText("voice", voiceEdit.text.toString())); toast("Copy হয়েছে।")
            }
        })
        voiceEditRef = voiceEdit
        root.addView(popupButton)
        root.addView(TextView(this).apply {
            text = "Popup Show করলে screen-এর এক পাশে ছোট bubble ভেসে থাকবে। টেনে যেকোনো জায়গায় move করা যাবে। Bubble-এ click করলে screen capture করে লেখা বের হবে। Popup Off করলে bubble hide হয়ে যাবে।"
            textSize = 14f
        })
        setContentView(ScrollView(this).apply { addView(root) })
        updatePopupButton()
    }


    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 77 && resultCode == RESULT_OK) {
            val spoken = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: ""
            voiceEditRef?.let { it.append(if (it.text.isEmpty()) spoken else " " + spoken) }
        }
    }
    override fun onResume() {
        super.onResume()
        updatePopupButton()
    }

    private fun label(text: String) = TextView(this).apply {
        this.text = text
        textSize = 15f
        setPadding(0, 24, 0, 6)
    }

    private fun spinner(labels: List<String>, selected: Int): Spinner {
        val s = Spinner(this)
        s.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, labels)
        s.setSelection(if (selected >= 0) selected else 0)
        return s
    }

    private fun saveSettings() {
        Prefs.save(
            this,
            keyEdit.text.toString(),
            cleanupValues[cleanupSpinner.selectedItemPosition],
            languageValues[languageSpinner.selectedItemPosition],
            accuracyValues[accuracySpinner.selectedItemPosition]
        )
    }

    private fun updatePopupButton() {
        if (::popupButton.isInitialized) {
            popupButton.text = if (Prefs.popupOn(this)) "Popup Off (Hide Bubble)" else "Popup Show"
        }
    }

    private fun togglePopup() {
        saveSettings()
        if (Prefs.popupOn(this)) {
            Prefs.setPopup(this, false)
            stopService(Intent(this, BubbleService::class.java))
            toast("Popup off — bubble hide হয়ে গেছে।")
            updatePopupButton()
            return
        }
        if (Prefs.apiKey(this).isBlank()) {
            toast("আগে LipiClear API key বসিয়ে Save করুন।")
            return
        }
        if (!Settings.canDrawOverlays(this)) {
            toast("আগে 'Display over other apps' permission Allow করুন।")
            startActivity(
                Intent(
                    Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:$packageName")
                )
            )
            return
        }
        Prefs.setPopup(this, true)
        startForegroundService(Intent(this, BubbleService::class.java))
        toast("Popup show হয়েছে — bubble screen-এর পাশে ভাসবে।")
        updatePopupButton()
        moveTaskToBack(true)
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
}
