package io.github.yangmolang.cs2skinarb

import android.webkit.CookieManager
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // 原生 CookieManager.getCookie 會包含 HttpOnly cookie（webview_flutter 本身讀不到）。
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "cs2arb/cookies").setMethodCallHandler { call, result ->
            val cm = CookieManager.getInstance()
            when (call.method) {
                "getCookie" -> result.success(cm.getCookie(call.argument<String>("url")) ?: "")
                "clear" -> cm.removeAllCookies { cm.flush(); result.success(true) }
                else -> result.notImplemented()
            }
        }
    }
}
