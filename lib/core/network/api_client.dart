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
    this.requireHttps = AppConfig.requireHttps,
    http.Client? client,
    this.onUnauthorized,
  }) : _tokenStore = tokenStore,
       _client = client ?? http.Client();

  final String baseUrl;
  final bool requireHttps;
  final TokenStore _tokenStore;
  final http.Client _client;
  final Future<void> Function()? onUnauthorized;

  Future<String?> readAccessToken() async {
    final (token, _) = await _tokenStore.readSession();
    return token;
  }

  bool _isUnauthenticatedEndpoint(String path) =>
      path == '/api/v1/auth/dev-login' ||
      path == '/api/v1/auth/onboarding-session' ||
      path == '/api/v1/auth/login/challenge' ||
      path == '/api/v1/auth/login/verify' ||
      path.startsWith('/api/v1/auth/login/');

  Future<Map<String, dynamic>> get(String path, {Map<String, String>? query}) =>
      _send('GET', path, query: query);

  Future<Map<String, dynamic>> post(
    String path, {
    Map<String, Object?> body = const {},
    Duration? timeout,
  }) => _send('POST', path, body: body, timeout: timeout);

  /// Uploads raw bytes (not JSON, not multipart) with an explicit
  /// `Content-Type`, as required by the document and video upload endpoints.
  Future<Map<String, dynamic>> putBytes(
    String path, {
    required Uint8List bytes,
    required String contentType,
    Map<String, String>? query,
    Duration timeout = AppConfig.uploadTimeout,
  }) => _send(
    'PUT',
    path,
    bytes: bytes,
    contentType: contentType,
    query: query,
    timeout: timeout,
  );

  Future<Map<String, dynamic>> postBytes(
    String path, {
    required Uint8List bytes,
    required String contentType,
    Map<String, String>? query,
    Duration timeout = AppConfig.requestTimeout,
  }) => _send(
    'POST',
    path,
    bytes: bytes,
    contentType: contentType,
    query: query,
    timeout: timeout,
  );

  Uri _resolve(String path, Map<String, String>? query) {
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
    if (kReleaseMode && requireHttps && uri.scheme != 'https') {
      throw const ApiException(
        statusCode: 0,
        code: 'INSECURE_API_URL',
        message: 'La version de production exige une URL API HTTPS.',
      );
    }
    if (query == null || query.isEmpty) return uri;
    return uri.replace(queryParameters: {...uri.queryParameters, ...query});
  }

  /// Resolves a WebSocket endpoint (`ws://` for `http`, `wss://` for `https`)
  /// using the same origin and TLS policy checks as HTTP calls.
  Uri webSocketUri(String path, {Map<String, String>? query}) {
    final resolved = _resolve(path, query);
    return resolved.replace(scheme: resolved.scheme == 'https' ? 'wss' : 'ws');
  }

  Future<Map<String, dynamic>> _send(
    String method,
    String path, {
    Map<String, Object?>? body,
    Uint8List? bytes,
    String? contentType,
    Map<String, String>? query,
    Duration? timeout,
  }) async {
    assert(body == null || bytes == null, 'Send JSON or raw bytes, not both.');
    final uri = _resolve(path, query);
    final limit = timeout ?? AppConfig.requestTimeout;
    final (token, _) = await _tokenStore.readSession();
    final headers = <String, String>{'Accept': 'application/json'};
    if (body != null) headers['Content-Type'] = 'application/json';
    if (bytes != null) {
      if (contentType == null || contentType.isEmpty) {
        throw const ApiException(
          statusCode: 0,
          code: 'CONFIGURATION',
          message: 'Type de fichier inconnu.',
        );
      }
      headers['Content-Type'] = contentType;
    }
    if (!_isUnauthenticatedEndpoint(path) &&
        token != null &&
        token.isNotEmpty) {
      headers['Authorization'] = 'Bearer $token';
    }

    try {
      final request = http.Request(method, uri)
        ..followRedirects = false
        ..headers.addAll(headers);
      if (body != null) request.body = jsonEncode(body);
      // `bodyBytes` sets Content-Length and leaves Content-Type untouched.
      if (bytes != null) request.bodyBytes = bytes;
      final streamed = await _client.send(request).timeout(limit);
      final response = await http.Response.fromStream(streamed).timeout(limit);
      final isAuthEndpoint = _isUnauthenticatedEndpoint(path);
      final decoded = response.body.isEmpty
          ? <String, dynamic>{}
          : _decodeBody(response.body);
      if (response.statusCode == 401 && !isAuthEndpoint) {
        final (activeToken, _) = await _tokenStore.readSession();
        if (token != null && activeToken == token) {
          await _tokenStore.clear();
          await onUnauthorized?.call();
        }
      }

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return decoded;
      }
      throw _toException(response.statusCode, decoded, path: path);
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

  ApiException _toException(
    int status,
    Map<String, dynamic> body, {
    required String path,
  }) {
    // FastAPI validation errors use `detail`; the project's BackendError handler
    // uses `error`. Support both without displaying raw backend internals.
    final payload = body['error'] ?? body['detail'];
    final code = payload is Map ? '${payload['code'] ?? 'REQUEST_FAILED'}' : '';
    final safeMessage = switch (status) {
      400 => 'Demande invalide. Vérifiez les informations et réessayez.',
      401 when path.startsWith('/api/v1/auth/login/') =>
        'La connexion biométrique a été refusée. Recommencez la vérification.',
      401 => 'Session expirée. Veuillez vous reconnecter.',
      403 => 'Cette opération n’est pas autorisée pour votre compte.',
      404 => 'Service ou dossier introuvable. Vérifiez la configuration.',
      410 => 'Cette session KYC a expiré. Créez une nouvelle session.',
      413 => 'Fichier trop volumineux pour le service. Réessayez.',
      415 => 'Format de fichier non accepté par le service.',
      409 when code == 'INSUFFICIENT_BALANCE' =>
        'Le solde est insuffisant pour ce paiement.',
      409 when code == 'WALLET_INACTIVE' => 'Votre portefeuille est inactif.',
      409 when code == 'VERIFICATION_EXPIRED_STALE' =>
        'La vérification d’identité est trop ancienne. Recommencez la vérification.',
      409
          when code == 'VERIFICATION_SESSION_EXPIRED' ||
              code == 'VERIFICATION_EXPIRED' ||
              code == 'LIVENESS_CHALLENGE_EXPIRED' =>
        'La vérification a expiré. Recommencez.',
      409 when code == 'BIOMETRIC_VERIFICATION_INSUFFICIENT' =>
        'Paiement bloqué : les preuves biométriques disponibles ne suffisent pas à autoriser ce paiement.',
      409 when code == 'BIOMETRIC_NOT_ENROLLED' =>
        'Aucun visage n’est enrôlé pour ce compte. Ouvrez un compte pour enregistrer votre biométrie.',
      409 when code == 'VERIFICATION_PAYMENT_MISMATCH' =>
        'Le paiement ne correspond pas à la vérification effectuée. Recommencez.',
      409 when code == 'STEP_UP_REQUIRED' =>
        'Ce paiement exige une nouvelle vérification faciale. Recommencez la confirmation.',
      409 when code == 'VERIFICATION_NOT_APPROVED' =>
        'La vérification biométrique n’a pas été approuvée.',
      409
          when code == 'VERIFICATION_ALREADY_USED' ||
              code == 'VERIFICATION_SESSION_ALREADY_CONSUMED' ||
              code == 'LIVENESS_CHALLENGE_ALREADY_USED' =>
        'Cette vérification a déjà été utilisée. Recommencez.',
      409 when code == 'LIVENESS_ATTEMPTS_EXHAUSTED' =>
        'Nombre maximal de tentatives atteint : votre dossier passe en examen manuel.',
      409 when code == 'DOCUMENT_TYPE_MISMATCH' =>
        'Le recto et le verso doivent provenir du même type de document.',
      409 =>
        'Cette opération ne peut pas être effectuée dans l’état actuel du dossier.',
      422 when code == 'INVALID_IMAGE' =>
        'Image illisible ou de dimensions non conformes. Reprenez la photo.',
      422 when code == 'EMPTY_MEDIA' || code == 'MEDIA_SIGNATURE_MISMATCH' =>
        'Fichier vide ou invalide. Recommencez la capture.',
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
