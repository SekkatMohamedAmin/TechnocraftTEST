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

  @override
  String get userLabel => devUser;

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
  Future<UserProfile> verifyBiometricLogin(String loginVerificationId) async {
    final json = await _api.post(
      '/api/v1/auth/login/verify',
      body: {'login_verification_id': loginVerificationId},
      timeout: AppConfig.uploadTimeout,
    );
    final token = _string(json, 'access_token');
    final userId = _string(json, 'user_id');
    await _store.saveSession(token: token, userId: userId);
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
      liveness: _check(json['temporal_liveness']),
      identityMatch: _check(json['identity_match']),
      antiSpoofing: _check(json['passive_anti_spoofing']),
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

  static const _intents = '/api/v1/transactions/intents';

  @override
  Future<TransactionIntent> createTransactionIntent({
    required String type,
    String? qrPayload,
    String? recipientPhone,
    String? amount,
    String? note,
  }) async {
    final cleanNote = note?.trim();
    return _intent(
      await _api.post(
        _intents,
        body: {
          'type': type,
          'qr_payload': ?qrPayload,
          'recipient_phone': ?recipientPhone,
          'amount': ?amount,
          if (cleanNote != null && cleanNote.isNotEmpty) 'note': cleanNote,
        },
      ),
    );
  }

  @override
  Future<LivenessChallenge> startIntentFaceVerification(
    String intentId,
  ) async => _challenge(
    await _api.post('$_intents/${_id(intentId)}/face-verification'),
    idKey: 'verification_id',
  );

  @override
  Future<OtpChallenge> requestIntentOtp(String intentId) async {
    final json = await _api.post('$_intents/${_id(intentId)}/otp');
    return OtpChallenge(
      intentId: _string(json, 'intent_id'),
      expiresAt: _date(json['expires_at']) ?? (throw invalidResponse),
      attemptsRemaining: _int(json['attempts_remaining']) ?? 0,
      delivery: _string(json, 'delivery'),
      devCode: _optional(json['dev_code']),
    );
  }

  @override
  Future<TransactionReceipt> confirmIntent(
    String intentId, {
    required String verificationId,
    String? otp,
  }) async => _receipt(
    await _api.post(
      '$_intents/${_id(intentId)}/confirm',
      body: {'verification_id': verificationId, 'otp': ?otp},
    ),
  );

  @override
  Future<TransactionReceipt> receipt(String transactionId) async => _receipt(
    await _api.get('/api/v1/transactions/${_id(transactionId)}/receipt'),
  );

  @override
  Future<List<WalletTransaction>> walletTransactions() async {
    final json = await _api.get(
      '/api/v1/wallet/transactions',
      query: const {'limit': '50'},
    );
    final items = json['items'];
    if (items is! List) throw invalidResponse;
    return [
      for (final item in items)
        if (item is Map<String, dynamic>)
          WalletTransaction(
            transactionId: _string(item, 'transaction_id'),
            reference: _string(item, 'reference'),
            type: _string(item, 'type'),
            direction: _direction(item),
            amount: _decimal(item, 'amount'),
            currency: _string(item, 'currency'),
            counterpartyDisplay: _string(item, 'counterparty_display'),
            note: _optional(item['note']),
            createdAt: _date(item['created_at']) ?? (throw invalidResponse),
            balanceAfter: _decimal(item, 'balance_after'),
          )
        else
          throw invalidResponse,
    ];
  }

  @override
  Future<ReceiveQr> receiveQr({String? amount}) async {
    final json = await _api.get(
      '/api/v1/wallet/qr',
      query: amount == null ? null : {'amount': amount},
    );
    return ReceiveQr(
      payload: _string(json, 'qr_payload'),
      displayName: _string(json, 'display_name'),
      currency: _string(json, 'currency'),
      expiresAt: _date(json['expires_at']),
      phoneMasked: _optional(json['phone_masked']),
      amount: json['amount'] == null ? null : _decimal(json, 'amount'),
    );
  }

  static TransactionIntent _intent(Map<String, dynamic> json) {
    final party = json['counterparty'];
    if (party is! Map<String, dynamic>) throw invalidResponse;
    final required = _strings(json['required_factors']);
    if (required.isEmpty) throw invalidResponse;
    return TransactionIntent(
      id: _string(json, 'intent_id'),
      type: _string(json, 'type'),
      status: _string(json, 'status'),
      amount: _decimal(json, 'amount'),
      currency: _string(json, 'currency'),
      counterparty: Counterparty(
        kind: _string(party, 'kind'),
        displayName: _string(party, 'display_name'),
        reference: _optional(party['reference']),
        verifiedByBank: party['verified_by_bank'] == true,
      ),
      note: _optional(json['note']),
      requiredFactors: required,
      completedFactors: _strings(json['completed_factors'] ?? const []),
      riskFlags: _strings(json['risk_flags'] ?? const []),
      expiresAt: _date(json['expires_at']) ?? (throw invalidResponse),
      failureReason: _optional(json['failure_reason']),
      transactionId: _optional(json['transaction_id']),
    );
  }

  static TransactionReceipt _receipt(Map<String, dynamic> json) {
    final security = json['security'];
    return TransactionReceipt(
      transactionId: _string(json, 'transaction_id'),
      reference: _string(json, 'reference'),
      type: _string(json, 'type'),
      status: _string(json, 'status'),
      direction: _direction(json),
      amount: _decimal(json, 'amount'),
      currency: _string(json, 'currency'),
      payerDisplay: _string(json, 'payer_display'),
      payeeDisplay: _string(json, 'payee_display'),
      note: _optional(json['note']),
      createdAt: _date(json['created_at']) ?? (throw invalidResponse),
      balanceAfter: json['balance_after'] == null
          ? null
          : _decimal(json, 'balance_after'),
      security: security is Map<String, dynamic>
          ? SecuritySummary(
              factors: _strings(security['factors'] ?? const []),
              verificationId: _string(security, 'verification_id'),
              verifiedAt: _date(security['verified_at']),
              liveness: _check(security['liveness']) ?? _unknown,
              faceMatch: _check(security['face_match']) ?? _unknown,
              antiSpoofing: _check(security['anti_spoofing']) ?? _unknown,
              otpVerified: security['otp_verified'] == true,
            )
          : null,
    );
  }

  static const _unknown = CheckStatus('UNKNOWN');

  /// Keeps only `status` and `method`: scores are never parsed.
  static CheckStatus? _check(Object? value) {
    if (value is! Map) return null;
    final status = value['status'];
    if (status is! String || status.isEmpty) return null;
    return CheckStatus(status, method: _optional(value['method']));
  }

  static String _direction(Map<String, dynamic> json) =>
      switch (json['direction']) {
        'DEBIT' => 'DEBIT',
        'CREDIT' => 'CREDIT',
        _ => throw invalidResponse,
      };

  static List<String> _strings(Object? value) {
    if (value is! List) throw invalidResponse;
    return [for (final v in value) '$v'];
  }

  static String? _optional(Object? value) =>
      value is String && value.isNotEmpty ? value : null;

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
