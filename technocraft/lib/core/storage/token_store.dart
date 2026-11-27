import 'dart:convert';

import 'package:flutter/services.dart';
import '../network/api_exception.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../config/app_config.dart';

class TokenStore {
  TokenStore([FlutterSecureStorage? storage])
    : _storage = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _storage;
  static const _key = 'bea_session_${AppConfig.apiBaseUrl}';

  Future<T> _access<T>(Future<T> Function() operation) async {
    try {
      return await operation();
    } on PlatformException {
      throw const ApiException(
        statusCode: 0,
        code: 'STORAGE',
        message: 'Le stockage sécurisé est indisponible sur cet appareil.',
      );
    }
  }

  Future<(String?, String?)> readSession() async {
    final raw = await _access(() => _storage.read(key: _key));
    if (raw == null) return (null, null);
    dynamic value;
    try {
      value = jsonDecode(raw);
    } on FormatException {
      await clear();
      return (null, null);
    }
    if (value case {'token': final String token, 'user': final String user}) {
      return (token, user);
    }
    return (null, null);
  }

  Future<void> saveSession({required String token, required String userId}) =>
      _access(
        () => _storage.write(
          key: _key,
          value: jsonEncode({'token': token, 'user': userId}),
        ),
      );

  Future<void> clear() => _access(() => _storage.delete(key: _key));
}
