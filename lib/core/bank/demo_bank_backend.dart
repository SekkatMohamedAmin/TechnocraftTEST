import 'dart:math';
import 'dart:typed_data';

import '../network/api_exception.dart';
import 'bank_backend.dart';
import 'bank_qr.dart';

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

  /// Same rules as the server defaults (API §12, `app/core/config.py`).
  static const maxAmountCents = 20000000, highValueCents = 5000000;
  static const demoMerchantQr = 'BEA-DEMO:EL-AMIR:2500';
  static const demoAccountQr = 'BEA-DEMO:ACCOUNT:1234';

  int _spentCents = 0;
  final _payments = <PaymentRecord>[];
  final _intents = <String, _DemoIntent>{};
  final _approved = <String>{}, _consumed = <String>{};
  final _verificationIntent = <String, String>{};
  final _receipts = <TransactionReceipt>[];
  final _random = Random();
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

  int get _balanceCents => sampleBalanceWhole * 100 - _spentCents;

  @override
  Future<WalletInfo> wallet() async => WalletInfo(
    balance: _money(_balanceCents),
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
  ) async {
    if (!failBiometrics) _approved.add(verificationId);
    // Nothing is analysed offline: every check is reported as simulated.
    return PaymentStepUpResult(
      status: failBiometrics ? StepUpStatus.rejected : StepUpStatus.approved,
      reason: 'SIMULATED',
      liveness: const CheckStatus('SIMULATED', method: 'ACTIVE_CHALLENGE'),
      identityMatch: const CheckStatus('SIMULATED'),
      antiSpoofing: const CheckStatus('SIMULATED'),
    );
  }

  @override
  Future<PaymentAuthorization> authorizePayment(
    PaymentRequest request, {
    required String verificationId,
  }) async {
    final cents = _cents(request.amount);
    final ok = cents <= _balanceCents;
    if (ok) _spentCents += cents;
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

  // ---- Transaction pipeline (API §12), simulated with the server's rules.

  static ApiException _fail(int status, String code, String message) =>
      ApiException(statusCode: status, code: code, message: message);

  static int _cents(String amount) {
    final match = RegExp(r'^(\d+)(?:\.(\d{1,2}))?$').firstMatch(amount.trim());
    if (match == null) {
      throw _fail(422, 'INVALID_AMOUNT', 'Montant invalide.');
    }
    return int.parse(match[1]!) * 100 +
        int.parse((match[2] ?? '0').padRight(2, '0'));
  }

  static String _money(int cents) =>
      '${cents ~/ 100}.${(cents % 100).toString().padLeft(2, '0')}';

  static String _maskPhone(String national) =>
      '+213 ${national[0]}•• •• ${national.substring(5, 7)} ${national.substring(7, 9)}';

  _DemoIntent _pending(String intentId) {
    final entry = _intents[intentId];
    if (entry == null) {
      throw _fail(404, 'INTENT_NOT_FOUND', 'Opération introuvable.');
    }
    if (entry.status != 'PENDING') {
      throw _fail(409, 'INTENT_NOT_PENDING', 'Opération déjà traitée.');
    }
    if (!entry.intent.expiresAt.isAfter(DateTime.now())) {
      entry.status = 'REJECTED';
      throw _fail(409, 'INTENT_EXPIRED', 'Opération expirée.');
    }
    return entry;
  }

  @override
  Future<TransactionIntent> createTransactionIntent({
    required String type,
    String? qrPayload,
    String? recipientPhone,
    String? amount,
    String? note,
  }) async {
    if ((type != TransactionTypes.qrPayment &&
            type != TransactionTypes.transfer) ||
        (qrPayload == null) == (recipientPhone == null) ||
        (type == TransactionTypes.qrPayment && qrPayload == null)) {
      throw _fail(422, 'INVALID_REQUEST', 'Demande invalide.');
    }
    late final Counterparty party;
    String? fixed;
    if (qrPayload == demoMerchantQr) {
      if (type != TransactionTypes.qrPayment) {
        throw _fail(422, 'QR_TYPE_MISMATCH', 'QR marchand : payez par QR.');
      }
      party = const Counterparty(
        kind: 'MERCHANT',
        displayName: 'Supermarché El Amir',
        reference: 'Alger Centre',
        verifiedByBank: false,
      );
      fixed = '2500.00';
    } else if (qrPayload != null) {
      final hint = readBankQrHint(qrPayload);
      if (hint == null) throw _fail(422, 'QR_INVALID', 'QR non reconnu.');
      if (hint.transactionType != type) {
        throw _fail(422, 'QR_TYPE_MISMATCH', 'Type de QR inattendu.');
      }
      party = Counterparty(
        kind: hint.merchant ? 'MERCHANT' : 'USER',
        displayName: hint.merchant ? 'Marchand de démonstration' : 'Client D.',
        verifiedByBank: false,
      );
      fixed = hint.amount;
    } else {
      var digits = recipientPhone!.replaceAll(RegExp(r'[\s.\-()]'), '');
      if (digits.startsWith('+213')) {
        digits = digits.substring(4);
      } else if (digits.startsWith('0')) {
        digits = digits.substring(1);
      }
      if (!RegExp(r'^[567]\d{8}$').hasMatch(digits)) {
        throw _fail(422, 'INVALID_PHONE_NUMBER', 'Numéro de mobile invalide.');
      }
      party = Counterparty(
        kind: 'USER',
        displayName: 'Client D.',
        reference: _maskPhone(digits),
        verifiedByBank: false,
      );
    }
    if (fixed != null && amount != null && _cents(fixed) != _cents(amount)) {
      throw _fail(422, 'AMOUNT_MISMATCH', 'Montant différent de celui du QR.');
    }
    final value = fixed ?? amount;
    if (value == null) throw _fail(422, 'AMOUNT_REQUIRED', 'Montant requis.');
    final cents = _cents(value);
    if (cents <= 0) throw _fail(422, 'INVALID_AMOUNT', 'Montant invalide.');
    if (cents > maxAmountCents) {
      throw _fail(422, 'AMOUNT_ABOVE_LIMIT', 'Plafond par opération dépassé.');
    }
    if (cents > _balanceCents) {
      throw _fail(409, 'INSUFFICIENT_BALANCE', 'Solde insuffisant.');
    }
    final flags = [
      if (cents >= highValueCents) 'HIGH_VALUE',
      if (!_receipts.any((r) => r.payeeDisplay == party.displayName))
        'NEW_RECIPIENT',
      if (fixed != null) 'FIXED_AMOUNT_QR',
    ];
    final cleanNote = note?.trim();
    final intent = TransactionIntent(
      id: _next('txi'),
      type: type,
      status: 'PENDING',
      amount: _money(cents),
      currency: 'DZD',
      counterparty: party,
      note: cleanNote == null || cleanNote.isEmpty ? null : cleanNote,
      requiredFactors: [
        TransactionFactors.face,
        if (flags.contains('HIGH_VALUE')) TransactionFactors.otp,
      ],
      riskFlags: flags,
      expiresAt: DateTime.now().add(const Duration(minutes: 5)),
    );
    _intents[intent.id] = _DemoIntent(intent);
    return intent;
  }

  @override
  Future<LivenessChallenge> startIntentFaceVerification(String intentId) async {
    _pending(intentId);
    final challenge = _challenge(_next('pver'));
    _verificationIntent[challenge.id] = intentId;
    return challenge;
  }

  @override
  Future<OtpChallenge> requestIntentOtp(String intentId) async {
    final entry = _pending(intentId);
    if (!entry.intent.needsOtp) {
      throw _fail(409, 'OTP_NOT_REQUIRED', 'Aucun code requis.');
    }
    if (entry.otpAttempts >= 3) {
      throw _fail(409, 'OTP_ATTEMPTS_EXCEEDED', 'Trop de codes erronés.');
    }
    entry.otp = _random.nextInt(1000000).toString().padLeft(6, '0');
    entry.otpExpiresAt = DateTime.now().add(const Duration(minutes: 5));
    return OtpChallenge(
      intentId: intentId,
      expiresAt: entry.otpExpiresAt!,
      attemptsRemaining: 3 - entry.otpAttempts,
      delivery: 'SIMULATED_DEV_CHANNEL',
      devCode: entry.otp,
    );
  }

  @override
  Future<TransactionReceipt> confirmIntent(
    String intentId, {
    required String verificationId,
    String? otp,
  }) async {
    final entry = _pending(intentId);
    final intent = entry.intent;
    if (intent.needsOtp && !entry.otpVerified) {
      final expected = entry.otp;
      if (expected == null || otp == null) {
        throw _fail(409, 'OTP_REQUIRED', 'Code requis.');
      }
      if (!entry.otpExpiresAt!.isAfter(DateTime.now())) {
        throw _fail(409, 'OTP_EXPIRED', 'Code expiré.');
      }
      if (otp != expected) {
        if (++entry.otpAttempts >= 3) {
          entry.status = 'REJECTED';
          throw _fail(409, 'OTP_ATTEMPTS_EXCEEDED', 'Trop de codes erronés.');
        }
        throw _fail(422, 'OTP_INVALID', 'Code incorrect.');
      }
      entry.otpVerified = true;
    }
    if (!_approved.contains(verificationId)) {
      throw _fail(409, 'VERIFICATION_NOT_APPROVED', 'Vérification refusée.');
    }
    if (_verificationIntent[verificationId] != intentId) {
      throw _fail(409, 'VERIFICATION_PAYMENT_MISMATCH', 'Autre opération.');
    }
    if (!_consumed.add(verificationId)) {
      throw _fail(
        409,
        'VERIFICATION_SESSION_ALREADY_CONSUMED',
        'Déjà utilisée.',
      );
    }
    final cents = _cents(intent.amount);
    if (cents > _balanceCents) {
      entry.status = 'REJECTED';
      throw _fail(409, 'INSUFFICIENT_BALANCE', 'Solde insuffisant.');
    }
    _spentCents += cents;
    entry.status = 'COMPLETED';
    final now = DateTime.now();
    final receipt = TransactionReceipt(
      transactionId: _next('txn'),
      reference: 'BEA-DEMO${_serial.toString().padLeft(4, '0')}',
      type: intent.type,
      status: 'COMPLETED',
      direction: 'DEBIT',
      amount: intent.amount,
      currency: intent.currency,
      payerDisplay: 'Client Démo B.',
      payeeDisplay: intent.counterparty.displayName,
      note: intent.note,
      createdAt: now,
      balanceAfter: _money(_balanceCents),
      security: SecuritySummary(
        factors: [TransactionFactors.session, ...intent.requiredFactors],
        verificationId: verificationId,
        verifiedAt: now,
        liveness: const CheckStatus('SIMULATED', method: 'ACTIVE_CHALLENGE'),
        faceMatch: const CheckStatus('SIMULATED'),
        antiSpoofing: const CheckStatus('SIMULATED'),
        otpVerified: entry.otpVerified,
      ),
    );
    _receipts.insert(0, receipt);
    return receipt;
  }

  @override
  Future<TransactionReceipt> receipt(String transactionId) async {
    for (final r in _receipts) {
      if (r.transactionId == transactionId) return r;
    }
    throw _fail(404, 'TRANSACTION_NOT_FOUND', 'Reçu introuvable.');
  }

  @override
  Future<List<WalletTransaction>> walletTransactions() async => [
    for (final r in _receipts)
      WalletTransaction(
        transactionId: r.transactionId,
        reference: r.reference,
        type: r.type,
        direction: r.direction,
        amount: r.amount,
        currency: r.currency,
        counterpartyDisplay: r.counterpartyDisplay,
        note: r.note,
        createdAt: r.createdAt,
        balanceAfter: r.balanceAfter ?? _money(_balanceCents),
      ),
  ];

  @override
  Future<ReceiveQr> receiveQr({String? amount}) async => ReceiveQr(
    payload: amount == null ? demoAccountQr : '$demoAccountQr:$amount',
    displayName: 'Client Démo B.',
    phoneMasked: '+213 6•• •• •• 45',
    currency: 'DZD',
    amount: amount == null ? null : _money(_cents(amount)),
    expiresAt: DateTime.now().add(const Duration(minutes: 15)),
  );
}

class _DemoIntent {
  _DemoIntent(this.intent);
  final TransactionIntent intent;
  String status = 'PENDING';
  String? otp;
  DateTime? otpExpiresAt;
  int otpAttempts = 0;
  bool otpVerified = false;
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
