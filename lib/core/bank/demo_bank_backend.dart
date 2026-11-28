import 'dart:typed_data';

import 'bank_backend.dart';

/// Offline simulation used when no `API_BASE_URL` is configured.
///
/// [isLive] is `false`, so the designed screens keep their own local design
/// preview (`_DemoWallet`, demo scenarios in `preview.dart`) exactly as
/// before. This class gives the same sample figures through the
/// [BankBackend] interface for code that needs a backend without a server.
/// Every result here is SIMULATED: nothing is verified.
class DemoBankBackend extends BankBackend {
  DemoBankBackend({this.failBiometrics = false});

  /// Mirrors the "Rejet biométrique" demo scenario.
  bool failBiometrics;

  static const sampleBalanceWhole = 1248750;
  int _spent = 0;
  final _payments = <PaymentRecord>[];
  bool _signedIn = false;
  int _serial = 0;

  @override
  bool get isLive => false;

  @override
  String get userLabel => 'démo locale';

  String _next(String prefix) =>
      '$prefix-demo-${(++_serial).toString().padLeft(4, '0')}';

  @override
  Future<void> signIn() async => _signedIn = true;

  @override
  Future<void> startOnboardingSession() async => _signedIn = true;

  @override
  Future<LivenessChallenge> createLoginChallenge(String identifier) async =>
      throw UnsupportedError('Biometric login requires the API backend.');

  @override
  Future<void> uploadLoginVideo(
    String loginVerificationId,
    RecordedVideo video,
  ) async =>
      throw UnsupportedError('Biometric login requires the API backend.');

  @override
  Future<String> verifyLogin(String loginVerificationId) async =>
      throw UnsupportedError('Biometric login requires the API backend.');

  @override
  Future<UserProfile> verifyBiometricLogin(String loginVerificationId) async =>
      throw UnsupportedError('Biometric login requires the API backend.');

  @override
  Future<UserProfile> me() async => const UserProfile(
    userId: 'usr_demo',
    customerNumber: 'BEA-00000001',
    status: 'ACTIVE',
    email: 'demo@bea.dz',
    fullName: 'Client Démo BEA',
  );

  @override
  Future<bool> hasSession() async => _signedIn;

  @override
  Future<void> signOut() async => _signedIn = false;

  @override
  Future<KycSession> createKycSession() async => KycSession(
    id: _next('kyc'),
    state: 'CREATED',
    permittedNextActions: const ['submit_documents', 'upload_document_image'],
  );

  @override
  Future<KycSession> uploadDocumentImage(
    String sessionId, {
    required DocumentSide side,
    required DocumentType type,
    required Uint8List bytes,
    required String contentType,
  }) async {
    final complete = type == DocumentType.passport || side == DocumentSide.back;
    return KycSession(
      id: sessionId,
      state: complete ? 'DOCUMENTS_SUBMITTED' : 'CREATED',
      permittedNextActions: complete
          ? const ['issue_liveness_challenge', 'upload_liveness_video']
          : const ['upload_document_image'],
    );
  }

  LivenessChallenge _challenge(String id) => LivenessChallenge(
    id: id,
    steps: const [
      ChallengeStep.left,
      ChallengeStep.right,
      ChallengeStep.center,
    ],
    expiresAt: DateTime.now().add(const Duration(minutes: 2)),
  );

  @override
  Future<LivenessChallenge> issueLivenessChallenge(String sessionId) async =>
      _challenge(_next('lch'));

  @override
  Future<LiveGuidance> guideLivenessFrame(
    String sessionId, {
    required ChallengeStep targetStep,
    required Uint8List jpegBytes,
  }) async => const LiveGuidance(
    faceDetected: true,
    stepSatisfied: true,
    hint: 'STEP_COMPLETE',
    message: 'Parfait ! Maintenez cette position…',
    qualityStatus: 'ACCEPTABLE',
    poseProgress: 1.0,
  );

  @override
  Future<LivenessGuidanceSession?> openKycGuidanceSession(
    String sessionId,
  ) async => _DemoGuidanceSession(
    (step, bytes) => guideLivenessFrame(
      sessionId,
      targetStep: step,
      jpegBytes: bytes,
    ),
  );

  @override
  Future<LivenessGuidanceSession?> openPaymentGuidanceSession(
    String verificationId,
  ) async => _DemoGuidanceSession(
    (step, bytes) => guideLivenessFrame(
      verificationId,
      targetStep: step,
      jpegBytes: bytes,
    ),
  );

  @override
  Future<KycSession> uploadLivenessVideo(
    String sessionId, {
    required String challengeId,
    required RecordedVideo video,
  }) async => KycSession(
    id: sessionId,
    state: 'BIOMETRIC_PENDING',
    permittedNextActions: const ['verify_biometrics'],
  );

  @override
  Future<KycSession> verifyBiometrics(String sessionId) async => KycSession(
    id: sessionId,
    state: failBiometrics ? 'BIOMETRIC_REJECTED' : 'BIOMETRIC_APPROVED',
    reason: failBiometrics ? 'SIMULATED_REJECTION' : 'SIMULATED_APPROVAL',
  );

  @override
  Future<DossierSubmission> submitDossier(
    String sessionId,
    Map<String, String> personalInformation,
  ) async =>
      DossierSubmission(dossierId: _next('dos'), biometricEnrolled: true);

  @override
  Future<WalletInfo> wallet() async => WalletInfo(
    balance: '${sampleBalanceWhole - _spent}.00',
    currency: 'DZD',
    status: 'ACTIVE',
  );

  @override
  Future<List<PaymentRecord>> payments() async => List.unmodifiable(_payments);

  @override
  Future<bool> isEnrolled() async => true;

  @override
  Future<LivenessChallenge> createPaymentVerification(
    PaymentRequest request,
  ) async => _challenge(_next('pver'));

  @override
  Future<PaymentStepUpResult> uploadPaymentVideo(
    String verificationId,
    RecordedVideo video,
  ) async => PaymentStepUpResult(
    status: failBiometrics ? StepUpStatus.rejected : StepUpStatus.approved,
    reason: 'SIMULATED',
  );

  @override
  Future<PaymentAuthorization> authorizePayment(
    PaymentRequest request, {
    required String verificationId,
  }) async {
    final whole = int.parse(request.amount.split('.').first);
    final ok = whole <= sampleBalanceWhole - _spent;
    if (ok) _spent += whole;
    final now = DateTime.now();
    final record = PaymentRecord(
      paymentId: _next('pay'),
      amount: request.amount,
      currency: request.currency,
      recipientReference: request.recipientReference,
      status: ok ? 'AUTHORIZED' : 'REJECTED',
      failureReason: ok ? null : 'INSUFFICIENT_BALANCE',
      createdAt: now,
      authorizedAt: ok ? now : null,
    );
    _payments.insert(0, record);
    return PaymentAuthorization(
      paymentId: record.paymentId,
      status: record.status,
      reason: ok ? 'SIMULATED' : 'INSUFFICIENT_BALANCE',
      amount: record.amount,
      currency: record.currency,
      recipientReference: record.recipientReference,
      authorizedAt: record.authorizedAt,
    );
  }
}

class _DemoGuidanceSession implements LivenessGuidanceSession {
  _DemoGuidanceSession(this._evaluate);

  final Future<LiveGuidance> Function(ChallengeStep step, Uint8List bytes)
  _evaluate;

  @override
  Future<LiveGuidance?> evaluate(
    ChallengeStep targetStep,
    Uint8List frameBytes, {
    String contentType = 'image/png',
  }) => _evaluate(targetStep, frameBytes);

  @override
  Future<void> close() async {}
}
