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
                .setContentText("Screen capture চলছে…")
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .build()
        )
    }
}

class CaptureActivity : Activity() {
    private var projection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var reader: ImageReader? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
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
        // Android 14+: mediaProjection foreground service must be running
        // before getMediaProjection/createVirtualDisplay, so wait briefly.
        Handler(Looper.getMainLooper()).postDelayed({
            try {
                startCapture(resultCode, data)
            } catch (e: Exception) {
                Toast.makeText(this, "Capture error: ${e.message}", Toast.LENGTH_LONG).show()
                cleanup()
                finish()
            }
        }, 600)
    }

    private fun startCapture(resultCode: Int, data: Intent) {
        val manager = getSystemService(MediaProjectionManager::class.java)
        projection = manager.getMediaProjection(resultCode, data)
        projection?.registerCallback(object : MediaProjection.Callback() {}, Handler(Looper.getMainLooper()))
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        windowManager.defaultDisplay.getRealMetrics(metrics)
        val width = metrics.widthPixels
        val height = metrics.heightPixels
        val density = metrics.densityDpi
        reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2)
        virtualDisplay = projection?.createVirtualDisplay(
            "screen-capture", width, height, density,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            reader?.surface, null, null
        )
        Handler(Looper.getMainLooper()).postDelayed({ grabFrame(width, height) }, 700)
    }

    private fun grabFrame(width: Int, height: Int) {
        try {
            val image = reader?.acquireLatestImage()
            if (image == null) {
                Handler(Looper.getMainLooper()).postDelayed({ grabFrame(width, height) }, 400)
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
            val file = File(cacheDir, "capture.jpg")
            FileOutputStream(file).use { cropped.compress(Bitmap.CompressFormat.JPEG, 92, it) }
            cleanup()
            startActivity(Intent(this, CropActivity::class.java).apply {
                putExtra("path", file.absolutePath)
            })
            finish()
        } catch (e: Exception) {
            Toast.makeText(this, "Capture error: ${e.message}", Toast.LENGTH_LONG).show()
            cleanup()
            finish()
        }
    }

    private fun cleanup() {
        runCatching { virtualDisplay?.release() }
        runCatching { reader?.close() }
        runCatching { projection?.stop() }
        stopService(Intent(this, CaptureService::class.java))
    }
}
