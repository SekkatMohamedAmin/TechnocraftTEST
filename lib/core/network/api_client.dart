import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../config/app_config.dart';
import '../storage/token_store.dart';
import 'api_exception.dart';

class ApiClient {
  ApiClient({
    required TokenStore tokenStore,
    this.baseUrl = AppConfig.apiBaseUrl,
    http.Client? client,
    this.onUnauthorized,
  }) : _tokenStore = tokenStore,
       _client = client ?? http.Client();

  final String baseUrl;
  final TokenStore _tokenStore;
  final http.Client _client;
  final Future<void> Function()? onUnauthorized;

  Future<Map<String, dynamic>> get(String path) => _send('GET', path);

  Future<Map<String, dynamic>> post(
    String path, {
    Map<String, Object?> body = const {},
  }) => _send('POST', path, body: body);

  Future<Map<String, dynamic>> _send(
    String method,
    String path, {
    Map<String, Object?>? body,
  }) async {
    final origin = Uri.tryParse(baseUrl);
    if (origin == null ||
        !origin.hasAuthority ||
        origin.host.isEmpty ||
        !{'http', 'https'}.contains(origin.scheme) ||
        origin.userInfo.isNotEmpty) {
      throw const ApiException(
        statusCode: 0,
        code: 'CONFIGURATION',
        message: 'Adresse du service bancaire invalide.',
      );
    }
    final uri = origin.resolve(path);
    if (kReleaseMode && uri.scheme != 'https') {
      throw const ApiException(
        statusCode: 0,
        code: 'INSECURE_API_URL',
        message: 'La version de production exige une URL API HTTPS.',
      );
    }
    final (token, _) = await _tokenStore.readSession();
    final headers = <String, String>{'Accept': 'application/json'};
    if (body != null) headers['Content-Type'] = 'application/json';
    if (path != '/api/v1/auth/dev-login' && token != null && token.isNotEmpty) {
      headers['Authorization'] = 'Bearer $token';
    }

    try {
      final request = http.Request(method, uri)
        ..followRedirects = false
        ..headers.addAll(headers);
      if (body != null) request.body = jsonEncode(body);
      final streamed = await _client
          .send(request)
          .timeout(AppConfig.requestTimeout);
      final response = await http.Response.fromStream(
        streamed,
      ).timeout(AppConfig.requestTimeout);
      if (response.statusCode == 401) {
        final (activeToken, _) = await _tokenStore.readSession();
        if (token != null && activeToken == token) {
          await _tokenStore.clear();
          await onUnauthorized?.call();
        }
        throw _toException(401, {});
      }
      final decoded = response.body.isEmpty
          ? <String, dynamic>{}
          : _decodeBody(response.body);

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return decoded;
      }
      throw _toException(response.statusCode, decoded);
    } on ApiException {
      rethrow;
    } on TimeoutException {
      throw const ApiException(
        statusCode: 0,
        code: 'TIMEOUT',
        message: 'Le serveur met trop de temps à répondre. Réessayez.',
      );
    } on http.ClientException {
      throw const ApiException(
        statusCode: 0,
        code: 'NETWORK',
        message: 'Connexion au serveur impossible. Vérifiez votre réseau.',
      );
    } on FormatException {
      throw const ApiException(
        statusCode: 0,
        code: 'INVALID_RESPONSE',
        message: 'Réponse serveur illisible. Réessayez plus tard.',
      );
    }
  }

  Map<String, dynamic> _decodeBody(String body) {
    final value = jsonDecode(body);
    if (value is Map<String, dynamic>) return value;
    throw const FormatException('Expected JSON object.');
  }

  ApiException _toException(int status, Map<String, dynamic> body) {
    // FastAPI validation errors use `detail`; the project's BackendError handler
    // uses `error`. Support both without displaying raw backend internals.
    final payload = body['error'] ?? body['detail'];
    final code = payload is Map ? '${payload['code'] ?? 'REQUEST_FAILED'}' : '';
    final safeMessage = switch (status) {
      400 => 'Demande invalide. Vérifiez les informations et réessayez.',
      401 => 'Session expirée. Veuillez vous reconnecter.',
      403 => 'Cette opération n’est pas autorisée pour votre compte.',
      404 => 'Service ou dossier introuvable. Vérifiez la configuration.',
      410 => 'Cette session KYC a expiré. Créez une nouvelle session.',
      409 when code == 'INSUFFICIENT_BALANCE' =>
        'Le solde est insuffisant pour ce paiement.',
      409 when code == 'WALLET_INACTIVE' => 'Votre portefeuille est inactif.',
      409
          when code == 'VERIFICATION_EXPIRED_STALE' ||
              code == 'VERIFICATION_SESSION_EXPIRED' =>
        'La vérification d’identité a expiré. Ouvrez un nouveau dossier.',
      409 when code == 'BIOMETRIC_VERIFICATION_INSUFFICIENT' =>
        'Paiement bloqué : les preuves biométriques disponibles ne suffisent pas à autoriser ce paiement.',
      409 =>
        'Cette opération ne peut pas être effectuée dans l’état actuel du dossier.',
      422 =>
        'Les informations envoyées ne respectent pas les règles du service.',
      >= 500 =>
        'Le service bancaire rencontre un problème. Réessayez plus tard.',
      _ => 'La demande n’a pas abouti. Réessayez.',
    };
    return ApiException(
      statusCode: status,
      code: code.isEmpty ? 'HTTP_$status' : code,
      message: safeMessage,
    );
  }
}
