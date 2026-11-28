import 'dart:typed_data';

import '../../features/auth/dev_session.dart';
import '../config/app_config.dart';
import '../network/api_client.dart';
import '../storage/token_store.dart';
import 'bank_backend.dart';

/// [BankBackend] implementation for the FastAPI service (docs/API_CONTRACT.md).
class ApiBankBackend extends BankBackend {
  ApiBankBackend({ApiClient? client, TokenStore? tokenStore})
    : _store = tokenStore ?? TokenStore() {
    _api =
        client ??
        ApiClient(
          tokenStore: _store,
          onUnauthorized: () async => onSessionExpired?.call(),
        );
  }

  /// Only development identity known to the dev-login endpoint (§2.2).
  static const devUser = 'user_a';

  final TokenStore _store;
  late final ApiClient _api;

  @override
  bool get isLive => true;

  String _userLabel = devUser;

  @override
  String get userLabel => _userLabel;

  static String _id(String value) => Uri.encodeComponent(value);

  @override
  Future<void> signIn() async {
    final json = await _api.post(
      '/api/v1/auth/dev-login',
      body: const {'user_id': devUser},
    );
    final session = DevSession.fromJson(json, devUser);
    await _store.saveSession(token: session.token, userId: session.userId);
  }

  @override
  Future<void> startOnboardingSession() async {
    final json = await _api.post('/api/v1/auth/onboarding-session');
    final token = _string(json, 'access_token');
    final sub = '${json['onboarding_id'] ?? 'onboarding'}';
    await _store.saveSession(token: token, userId: sub);
  }

  @override
  Future<LivenessChallenge> createLoginChallenge(String identifier) async =>
      _challenge(
        await _api.post(
          '/api/v1/auth/login/challenge',
          body: {'identifier': identifier.trim()},
        ),
        idKey: 'login_verification_id',
      );

  @override
  Future<void> uploadLoginVideo(
    String loginVerificationId,
    RecordedVideo video,
  ) async {
    await _api.putBytes(
      '/api/v1/auth/login/${_id(loginVerificationId)}/video',
      bytes: video.bytes,
      contentType: video.contentType,
    );
  }

  @override
  Future<String> verifyLogin(String loginVerificationId) async {
    final json = await _api.post(
      '/api/v1/auth/login/verify',
      body: {'login_verification_id': loginVerificationId},
      timeout: AppConfig.uploadTimeout,
    );
    final userId = _string(json, 'user_id');
    final session = DevSession.fromJson(json, userId);
    _userLabel = session.userId;
    await _store.saveSession(token: session.token, userId: session.userId);
    return session.userId;
  }

  @override
  Future<UserProfile> verifyBiometricLogin(String loginVerificationId) async {
    await verifyLogin(loginVerificationId);
    return me();
  }

  @override
  Future<UserProfile> me() async {
    final json = await _api.get('/api/v1/auth/me');
    return UserProfile(
      userId: _string(json, 'user_id'),
      customerNumber: _string(json, 'customer_number'),
      status: _string(json, 'status'),
      email: json['email']?.toString(),
      fullName: json['full_name']?.toString(),
    );
  }

  @override
  Future<bool> hasSession() async {
    final (token, _) = await _store.readSession();
    return token != null && token.isNotEmpty;
  }

  @override
  Future<void> signOut() => _store.clear();

  @override
  Future<KycSession> createKycSession() async =>
      _session(await _api.post('/api/v1/kyc/sessions'));

  @override
  Future<KycSession> uploadDocumentImage(
    String sessionId, {
    required DocumentSide side,
    required DocumentType type,
    required Uint8List bytes,
    required String contentType,
  }) async => _session(
    await _api.putBytes(
      '/api/v1/kyc/sessions/${_id(sessionId)}/documents/${side.name}',
      bytes: bytes,
      contentType: contentType,
      query: {'document_type': type.wire},
    ),
  );

  @override
  Future<LivenessChallenge> issueLivenessChallenge(String sessionId) async =>
      _challenge(
        await _api.post(
          '/api/v1/kyc/sessions/${_id(sessionId)}/liveness/challenge',
        ),
        idKey: 'challenge_id',
      );

  @override
  Future<LiveGuidance> guideLivenessFrame(
    String sessionId, {
    required ChallengeStep targetStep,
    required Uint8List jpegBytes,
  }) async {
    final json = await _api.postBytes(
      '/api/v1/kyc/sessions/${_id(sessionId)}/liveness/guide',
      bytes: jpegBytes,
      contentType: 'image/jpeg',
      query: {'target_step': targetStep.name.toUpperCase()},
    );
    return LiveGuidance(
      faceDetected: json['face_detected'] == true,
      stepSatisfied: json['step_satisfied'] == true,
      hint: '${json['hint'] ?? ''}',
      message: '${json['message'] ?? ''}',
    );
  }

  @override
  Future<KycSession> uploadLivenessVideo(
    String sessionId, {
    required String challengeId,
    required RecordedVideo video,
  }) async => _session(
    await _api.putBytes(
      '/api/v1/kyc/sessions/${_id(sessionId)}/liveness/video',
      bytes: video.bytes,
      contentType: video.contentType,
      query: {'challenge_id': challengeId},
    ),
  );

  @override
  Future<KycSession> verifyBiometrics(String sessionId) async => _session(
    await _api.post(
      '/api/v1/kyc/sessions/${_id(sessionId)}/biometric/verify',
      timeout: AppConfig.uploadTimeout,
    ),
  );

  @override
  Future<DossierSubmission> submitDossier(
    String sessionId,
    Map<String, String> personalInformation,
  ) async {
    final json = await _api.post(
      '/api/v1/kyc/sessions/${_id(sessionId)}/submit',
      body: {'personal_information': personalInformation},
    );
    final token = json['access_token'];
    final userId = json['user_id'];
    if (token is String && token.isNotEmpty && userId is String && userId.isNotEmpty) {
      await _store.saveSession(token: token, userId: userId);
    }
    return DossierSubmission(
      dossierId: _string(json, 'dossier_id'),
      biometricEnrolled: json['biometric_enrolled'] == true,
      userId: userId?.toString(),
      customerNumber: json['customer_number']?.toString(),
    );
  }

  @override
  Future<WalletInfo> wallet() async {
    final json = await _api.get('/api/v1/wallet');
    return WalletInfo(
      balance: _decimal(json, 'balance'),
      currency: _string(json, 'currency'),
      status: _string(json, 'status'),
    );
  }

  @override
  Future<List<PaymentRecord>> payments() async {
    final json = await _api.get(
      '/api/v1/payments',
      query: const {'limit': '50'},
    );
    final items = json['items'];
    if (items is! List) throw invalidResponse;
    return [
      for (final item in items)
        if (item is Map<String, dynamic>)
          PaymentRecord(
            paymentId: _string(item, 'payment_id'),
            amount: _decimal(item, 'amount'),
            currency: _string(item, 'currency'),
            recipientReference: _string(item, 'recipient_reference'),
            status: _string(item, 'status'),
            failureReason: item['failure_reason']?.toString(),
            createdAt: _date(item['created_at']) ?? (throw invalidResponse),
            authorizedAt: _date(item['authorized_at']),
          )
        else
          throw invalidResponse,
    ];
  }

  @override
  Future<bool> isEnrolled() async {
    final json = await _api.get('/api/v1/biometric/enrollment');
    final enrolled = json['enrolled'];
    if (enrolled is! bool) throw invalidResponse;
    return enrolled;
  }

  @override
  Future<LivenessChallenge> createPaymentVerification(
    PaymentRequest request,
  ) async => _challenge(
    await _api.post('/api/v1/payments/verifications', body: request.toJson()),
    idKey: 'verification_id',
  );

  @override
  Future<PaymentStepUpResult> uploadPaymentVideo(
    String verificationId,
    RecordedVideo video,
  ) async {
    final json = await _api.putBytes(
      '/api/v1/payments/verifications/${_id(verificationId)}/video',
      bytes: video.bytes,
      contentType: video.contentType,
    );
    final status = switch (json['status']) {
      'APPROVED' => StepUpStatus.approved,
      'REJECTED' => StepUpStatus.rejected,
      'RETRY' => StepUpStatus.retry,
      _ => throw invalidResponse,
    };
    return PaymentStepUpResult(
      status: status,
      reason: '${json['reason'] ?? ''}',
    );
  }

  @override
  Future<PaymentAuthorization> authorizePayment(
    PaymentRequest request, {
    required String verificationId,
  }) async {
    final json = await _api.post(
      '/api/v1/payments/authorize',
      body: {...request.toJson(), 'verification_session_id': verificationId},
    );
    return PaymentAuthorization(
      paymentId: _string(json, 'payment_id'),
      status: _string(json, 'status'),
      reason: '${json['reason'] ?? ''}',
      amount: _decimal(json, 'amount'),
      currency: _string(json, 'currency'),
      recipientReference: _string(json, 'recipient_reference'),
      authorizedAt: _date(json['authorized_at']),
    );
  }

  static KycSession _session(Map<String, dynamic> json) {
    final actions = json['permitted_next_actions'];
    final result = json['verification_result'];
    final docMeta = json['document_metadata'];
    return KycSession(
      id: _string(json, 'session_id'),
      state: _string(json, 'state'),
      permittedNextActions: actions is List
          ? [for (final a in actions) '$a']
          : const [],
      reason: result is Map ? result['reason']?.toString() : null,
      documentMetadata: docMeta is Map<String, dynamic> ? docMeta : null,
    );
  }

  static LivenessChallenge _challenge(
    Map<String, dynamic> json, {
    required String idKey,
  }) {
    final steps = json['steps'];
    if (steps is! List || steps.isEmpty) throw invalidResponse;
    return LivenessChallenge(
      id: _string(json, idKey),
      steps: [for (final s in steps) ChallengeStep.parse(s)],
      expiresAt: _date(json['expires_at']) ?? (throw invalidResponse),
      maxVideoBytes: _int(json['max_video_bytes']),
      attempt: _int(json['attempt']),
      maxAttempts: _int(json['max_attempts']),
    );
  }

  static String _string(Map<String, dynamic> json, String key) {
    final value = json[key];
    if (value is String && value.isNotEmpty) return value;
    throw invalidResponse;
  }

  /// Decimals may be serialized as strings (contract) or numbers.
  static String _decimal(Map<String, dynamic> json, String key) {
    final value = json[key];
    if (value is String && value.isNotEmpty) return value;
    if (value is num) return value.toStringAsFixed(2);
    throw invalidResponse;
  }

  static int? _int(Object? value) => value is num ? value.toInt() : null;

  static DateTime? _date(Object? value) =>
      value is String ? DateTime.tryParse(value) : null;
}
