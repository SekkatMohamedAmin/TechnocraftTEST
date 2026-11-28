import 'dart:typed_data';

import '../network/api_exception.dart';

/// The seam between the designed screens and the bank service.
///
/// [ApiBankBackend] talks to the FastAPI backend (docs/API_CONTRACT.md).
/// [DemoBankBackend] is an in-memory simulation used when no `API_BASE_URL`
/// is configured. Every biometric decision in connected mode is made by the
/// server; nothing here ever reports "verified" on its own.
abstract class BankBackend {
  LivenessGuidanceSession? loginGuidanceSession(String verificationId) => null;

  /// `true` when operations reach a real server. Screens use it to decide
  /// whether to run the connected flow or the local design preview.
  bool get isLive;

  /// Called when the server rejects the stored token (HTTP 401).
  void Function()? onSessionExpired;

  /// Development sign-in (`POST /api/v1/auth/dev-login`). Not a PIN or
  /// biometric authentication.
  Future<void> signIn();
  Future<void> startOnboardingSession() => signIn();

  /// Server-directed biometric login: identifier → challenge → video → token.
  Future<LivenessChallenge> createLoginChallenge(String identifier);
  Future<void> uploadLoginVideo(
    String loginVerificationId,
    RecordedVideo video,
  );
  Future<String> verifyLogin(String loginVerificationId);
  Future<UserProfile?> verifyBiometricLogin(String loginVerificationId) async {
    await verifyLogin(loginVerificationId);
    return me();
  }

  Future<UserProfile?> me() async => null;
  Future<bool> hasSession();
  Future<void> signOut();
  String get userLabel;

  Future<KycSession> createKycSession();
  Future<KycSession> uploadDocumentImage(
    String sessionId, {
    required DocumentSide side,
    required DocumentType type,
    required Uint8List bytes,
    required String contentType,
  });
  Future<LivenessChallenge> issueLivenessChallenge(String sessionId);
  Future<LiveGuidance?> guideLivenessFrame(
    String sessionId, {
    required ChallengeStep targetStep,
    required Uint8List jpegBytes,
  }) async => null;
  Future<LivenessGuidanceSession?> openKycGuidanceSession(
    String sessionId,
  ) async => null;
  Future<LivenessGuidanceSession?> openPaymentGuidanceSession(
    String verificationId,
  ) async => null;
  Future<KycSession> uploadLivenessVideo(
    String sessionId, {
    required String challengeId,
    required RecordedVideo video,
  });
  Future<KycSession> verifyBiometrics(String sessionId);
  Future<DossierSubmission> submitDossier(
    String sessionId,
    Map<String, String> personalInformation,
  );

  Future<WalletInfo> wallet();
  Future<List<PaymentRecord>> payments();
  Future<bool> isEnrolled();
  Future<LivenessChallenge> createPaymentVerification(PaymentRequest request);
  Future<PaymentStepUpResult> uploadPaymentVideo(
    String verificationId,
    RecordedVideo video,
  );
  Future<PaymentAuthorization> authorizePayment(
    PaymentRequest request, {
    required String verificationId,
  });
}

enum DocumentSide { front, back }

enum DocumentType {
  nationalId('national_id'),
  passport('passport');

  const DocumentType(this.wire);
  final String wire;
}

/// Head-pose steps in IMAGE coordinates of the uploaded video (API §2.6a).
enum ChallengeStep {
  left,
  right,
  center;

  static ChallengeStep parse(Object? value) => switch (value) {
    'LEFT' => left,
    'RIGHT' => right,
    'CENTER' => center,
    _ => throw invalidResponse,
  };
}

const invalidResponse = ApiException(
  statusCode: 0,
  code: 'INVALID_RESPONSE',
  message: 'Réponse serveur incomplète. Réessayez plus tard.',
);

class KycSession {
  const KycSession({
    required this.id,
    required this.state,
    this.permittedNextActions = const [],
    this.reason,
    this.documentMetadata,
  });
  final String id, state;
  final List<String> permittedNextActions;

  /// `verification_result.reason` once verification ran.
  final String? reason;
  final Map<String, dynamic>? documentMetadata;

  bool allows(String action) => permittedNextActions.contains(action);
}

class LivenessChallenge {
  const LivenessChallenge({
    required this.id,
    required this.steps,
    required this.expiresAt,
    this.maxVideoBytes,
    this.attempt,
    this.maxAttempts,
  });

  /// `challenge_id` (KYC) or `verification_id` (payment step-up).
  final String id;
  final List<ChallengeStep> steps;
  final DateTime expiresAt;
  final int? maxVideoBytes, attempt, maxAttempts;
}

class RecordedVideo {
  const RecordedVideo({required this.bytes, required this.contentType});
  final Uint8List bytes;
  final String contentType;
}

class LiveGuidance {
  const LiveGuidance({
    required this.faceDetected,
    required this.stepSatisfied,
    required this.hint,
    required this.message,
    this.qualityStatus = 'UNKNOWN',
    this.detectedPose,
    this.poseProgress = 0.0,
  });
  final bool faceDetected;
  final bool stepSatisfied;
  final String hint;
  final String message;
  final String qualityStatus;
  final String? detectedPose;
  final double poseProgress;
}

/// Real-time AI guidance streaming session (WebSocket primary + HTTP fallback).
abstract class LivenessGuidanceSession {
  Future<LiveGuidance?> evaluate(
    ChallengeStep targetStep,
    Uint8List frameBytes, {
    String contentType = 'image/png',
  });
  Future<void> close();
}

class DossierSubmission {
  const DossierSubmission({
    required this.dossierId,
    required this.biometricEnrolled,
    this.userId,
    this.customerNumber,
  });
  final String dossierId;
  final bool biometricEnrolled;
  final String? userId;
  final String? customerNumber;
}

class UserProfile {
  const UserProfile({
    required this.userId,
    required this.customerNumber,
    required this.status,
    this.email,
    this.fullName,
  });
  final String userId;
  final String customerNumber;
  final String status;
  final String? email;
  final String? fullName;
}

class WalletInfo {
  const WalletInfo({
    required this.balance,
    required this.currency,
    required this.status,
  });

  /// Decimal string as returned by the server, e.g. `"10000.00"`.
  final String balance;
  final String currency, status;
}

class PaymentRecord {
  const PaymentRecord({
    required this.paymentId,
    required this.amount,
    required this.currency,
    required this.recipientReference,
    required this.status,
    required this.createdAt,
    this.failureReason,
    this.authorizedAt,
  });
  final String paymentId, amount, currency, recipientReference, status;
  final String? failureReason;
  final DateTime createdAt;
  final DateTime? authorizedAt;
  bool get authorized => status == 'AUTHORIZED';
}

/// The exact payment that is verified and then authorized. The same instance
/// is sent to both calls so the server's mismatch check can only pass when the
/// user pays what they verified.
class PaymentRequest {
  const PaymentRequest({
    required this.amount,
    required this.recipientReference,
    this.currency = 'DZD',
  });

  /// Whole DZD amount from the keypad → `"1234.00"`.
  factory PaymentRequest.whole(int amount, String recipientReference) =>
      PaymentRequest(
        amount: '$amount.00',
        recipientReference: recipientReference,
      );

  final String amount, currency, recipientReference;

  Map<String, String> toJson() => {
    'amount': amount,
    'currency': currency,
    'recipient_reference': recipientReference,
  };
}

enum StepUpStatus { approved, rejected, retry }

class PaymentStepUpResult {
  const PaymentStepUpResult({required this.status, required this.reason});
  final StepUpStatus status;
  final String reason;
}

class PaymentAuthorization {
  const PaymentAuthorization({
    required this.paymentId,
    required this.status,
    required this.reason,
    required this.amount,
    required this.currency,
    required this.recipientReference,
    this.authorizedAt,
  });
  final String paymentId, status, reason, amount, currency, recipientReference;
  final DateTime? authorizedAt;
  bool get authorized => status == 'AUTHORIZED';
}
