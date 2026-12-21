import 'dart:io' show Platform;

import 'package:cronet_http/cronet_http.dart';
import 'package:http/http.dart' as http;

CronetEngine? _engine;

/// On Android use Chromium's network stack (Cronet): cs.money sits behind Cloudflare, which
/// rejects Dart's own TLS fingerprint (HTTP 403 challenge) but accepts Chrome's.
http.Client createHttpClient() {
  if (Platform.isAndroid) {
    try {
      _engine ??= CronetEngine.build(cacheMode: CacheMode.disabled, enableBrotli: true, enableHttp2: true);
      return CronetClient.fromCronetEngine(_engine!);
    } catch (_) {
      // fall through to the default client
    }
  }
  return http.Client();
}
