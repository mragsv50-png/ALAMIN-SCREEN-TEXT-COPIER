package com.alamin.screentextcopier

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.widget.Toast
import java.io.File
import java.io.FileOutputStream

/** Keeps ONE screen-capture session alive so permission is asked only once,
 *  until Popup Off. Every bubble tap reuses it. */
object CaptureHolder {
    private var projection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var reader: ImageReader? = null
    private var width = 0
    private var height = 0
    val ready: Boolean get() = projection != null && reader != null

    fun init(context: Context, resultCode: Int, data: Intent) {
        reset(context, stopService = false)
        val manager = context.getSystemService(MediaProjectionManager::class.java)
        projection = manager.getMediaProjection(resultCode, data)
        projection?.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() { projection = null; reader = null }
        }, Handler(Looper.getMainLooper()))
        val metrics = context.resources.displayMetrics
        width = metrics.widthPixels
        height = metrics.heightPixels
        reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2)
        virtualDisplay = projection?.createVirtualDisplay(
            "screen-capture", width, height, metrics.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            reader?.surface, null, null
        )
    }

    fun grab(context: Context, attempt: Int = 0) {
        try {
            val image = reader?.acquireLatestImage()
            if (image == null) {
                if (attempt < 10) {
                    Handler(Looper.getMainLooper()).postDelayed({ grab(context, attempt + 1) }, 300)
                } else {
                    Toast.makeText(context, "Screen ধরা যাচ্ছে না, আবার bubble-এ click করুন।", Toast.LENGTH_LONG).show()
                }
                return
            }
            val plane = image.planes[0]
            val rowPadding = plane.rowStride - plane.pixelStride * width
            val bitmap = Bitmap.createBitmap(
                width + rowPadding / plane.pixelStride, height, Bitmap.Config.ARGB_8888
            )
            bitmap.copyPixelsFromBuffer(plane.buffer)
            image.close()
            val cropped = Bitmap.createBitmap(bitmap, 0, 0, width, height)
            val file = File(context.cacheDir, "capture.jpg")
            FileOutputStream(file).use { cropped.compress(Bitmap.CompressFormat.JPEG, 92, it) }
            context.startActivity(Intent(context, CropActivity::class.java).apply {
                putExtra("path", file.absolutePath)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            })
        } catch (e: Exception) {
            Toast.makeText(context, "Capture error: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    fun reset(context: Context, stopService: Boolean = true) {
        runCatching { virtualDisplay?.release() }
        runCatching { reader?.close() }
        runCatching { projection?.stop() }
        virtualDisplay = null; reader = null; projection = null
        if (stopService) context.stopService(Intent(context, CaptureService::class.java))
    }
}

class CaptureService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null
    override fun onCreate() {
        super.onCreate()
        val channelId = "screen_capture"
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(channelId, "Screen Capture", NotificationManager.IMPORTANCE_LOW)
        )
        startForeground(
            2,
            Notification.Builder(this, channelId)
                .setContentTitle("ALAMIN SCREEN TEXT COPIER")
                .setContentText("Popup চালু আছে — permission আর চাইবে না।")
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .build()
        )
    }
}

class CaptureActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (CaptureHolder.ready) {
            CaptureHolder.grab(this)
            finish()
            return
        }
        val manager = getSystemService(MediaProjectionManager::class.java)
        startActivityForResult(manager.createScreenCaptureIntent(), 1001)
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != 1001 || resultCode != RESULT_OK || data == null) {
            Toast.makeText(this, "Screen capture permission দেওয়া হয়নি।", Toast.LENGTH_LONG).show()
            finish()
            return
        }
        startForegroundService(Intent(this, CaptureService::class.java))
        Handler(Looper.getMainLooper()).postDelayed({
            try {
                CaptureHolder.init(this, resultCode, data)
                Handler(Looper.getMainLooper()).postDelayed({
                    CaptureHolder.grab(this)
                    finish()
                }, 700)
            } catch (e: Exception) {
                Toast.makeText(this, "Capture error: ${e.message}", Toast.LENGTH_LONG).show()
                finish()
            }
        }, 600)
    }
}
