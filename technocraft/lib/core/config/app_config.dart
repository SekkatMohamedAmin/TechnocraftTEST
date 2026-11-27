abstract final class AppConfig {
  static const apiBaseUrl = String.fromEnvironment('API_BASE_URL');
  static const requestTimeout = Duration(seconds: 15);
}
