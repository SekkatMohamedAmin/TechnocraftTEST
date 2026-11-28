abstract final class AppConfig {
  static const apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.80.32.133:8000',
  );

  /// Opt-in strict HTTPS enforcement for public production builds
  /// (`--dart-define=REQUIRE_HTTPS=true`). Off by default so local, LAN, and
  /// remote test/demo HTTP servers work in release builds.
  static const requireHttps = bool.fromEnvironment(
    'REQUIRE_HTTPS',
    defaultValue: false,
  );

  static const requestTimeout = Duration(seconds: 15);

  /// Media uploads (ID photos, challenge videos) and server-side AI evaluation
  /// take longer than ordinary JSON calls, especially on a LAN dev server.
  static const uploadTimeout = Duration(seconds: 90);
}
