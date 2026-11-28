package com.example.bea_mobile

import android.graphics.BitmapFactory
import com.googlecode.tesseract.android.TessBaseAPI
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.util.concurrent.Executors

class MainActivity : FlutterFragmentActivity() {
    private val reader = Executors.newSingleThreadExecutor()

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "bea/card_text")
            .setMethodCallHandler { call, result ->
                if (call.method != "read") {
                    result.notImplemented()
                    return@setMethodCallHandler
                }
                val bytes = call.arguments as? ByteArray
                if (bytes == null) {
                    result.error("INVALID_IMAGE", null, null)
                    return@setMethodCallHandler
                }
                reader.execute {
                    try {
                        val lines = recognize(bytes)
                        runOnUiThread { result.success(lines) }
                    } catch (_: Exception) {
                        runOnUiThread { result.error("TEXT_UNAVAILABLE", null, null) }
                    }
                }
            }
    }

    private fun recognize(bytes: ByteArray): List<String> {
        // Only the bundled language models are copied to disk.
        val data = File(cacheDir, "ocr-v1/tessdata")
        data.mkdirs()
        for (language in listOf("fra", "ara")) {
            val name = "$language.traineddata"
            val destination = File(data, name)
            if (!destination.exists()) {
                val temporary = File.createTempFile(language, ".tmp", data)
                try {
                    assets.open("tessdata/$name").use { input ->
                        temporary.outputStream().use { output -> input.copyTo(output) }
                    }
                    check(temporary.renameTo(destination))
                } finally {
                    temporary.delete()
                }
            }
        }
        val bitmap = requireNotNull(BitmapFactory.decodeByteArray(bytes, 0, bytes.size))
        val tess = TessBaseAPI()
        try {
            check(tess.init(data.parentFile!!.absolutePath, "fra+ara"))
            tess.setPageSegMode(TessBaseAPI.PageSegMode.PSM_SPARSE_TEXT)
            tess.setImage(bitmap)
            return tess.getUTF8Text().orEmpty().lines()
        } finally {
            tess.recycle()
            bitmap.recycle()
        }
    }

    override fun onDestroy() {
        reader.shutdown()
        super.onDestroy()
    }
}
