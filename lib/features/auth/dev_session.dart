import '../../core/network/api_exception.dart';

class DevSession {
  const DevSession(this.token, this.userId);
  final String token;
  final String userId;

  factory DevSession.fromJson(Map<String, dynamic> json, String expectedUser) {
    final token = json['access_token'];
    if (token is! String ||
        token.isEmpty ||
        json['user_id'] != expectedUser ||
        json['token_type'] != 'bearer') {
      throw const ApiException(
        statusCode: 0,
        code: 'INVALID_RESPONSE',
        message: 'La réponse de connexion est incomplète.',
      );
    }
    return DevSession(token, expectedUser);
  }
}
