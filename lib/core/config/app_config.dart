abstract final class AppConfig {
  static const apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.80.32.133:8000',
  );
  static const requestTimeout = Duration(seconds: 15);

  /// Media uploads (ID photos, challenge videos) and server-side AI evaluation
  /// take longer than ordinary JSON calls, especially on a LAN dev server.
  static const uploadTimeout = Duration(seconds: 90);
}
