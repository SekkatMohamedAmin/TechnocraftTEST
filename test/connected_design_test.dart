import 'dart:async';
import 'dart:convert';
import 'package:flutter/services.dart';

import 'package:bea_mobile/core/bank/bank_backend.dart';
import 'package:bea_mobile/core/bank/demo_bank_backend.dart';
import 'package:bea_mobile/core/network/api_exception.dart';
import 'package:bea_mobile/main.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

// Two synthetic one-pixel JPEG captures.
final _jpeg = base64Decode(
  '/9j/4AAQSkZJRgABAQAASABIAAD/4QBMRXhpZgAATU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAAA6ABAAMAAAABAAEAAKACAAQAAAABAAAAAaADAAQAAAABAAAAAQAAAAD/7QA4UGhvdG9zaG9wIDMuMAA4QklNBAQAAAAAAAA4QklNBCUAAAAAABDUHYzZjwCyBOmACZjs+EJ+/8AAEQgAAQABAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/bAEMAAgICAgICAwICAwUDAwMFBgUFBQUGCAYGBgYGCAoICAgICAgKCgoKCgoKCgwMDAwMDA4ODg4ODw8PDw8PDw8PD//bAEMBAgICBAQEBwQEBxALCQsQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEP/dAAQAAf/aAAwDAQACEQMRAD8A+P6KKK9A/hs//9k=',
);
final _back = base64Decode(
  '/9j/4AAQSkZJRgABAQAASABIAAD/4QBMRXhpZgAATU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAAA6ABAAMAAAABAAEAAKACAAQAAAABAAAAAaADAAQAAAABAAAAAQAAAAD/7QA4UGhvdG9zaG9wIDMuMAA4QklNBAQAAAAAAAA4QklNBCUAAAAAABDUHYzZjwCyBOmACZjs+EJ+/8AAEQgAAQABAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/bAEMAAgICAgICAwICAwUDAwMFBgUFBQUGCAYGBgYGCAoICAgICAgKCgoKCgoKCgwMDAwMDA4ODg4ODw8PDw8PDw8PD//bAEMBAgICBAQEBwQEBxALCQsQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEP/dAAQAAf/aAAwDAQACEQMRAD8A/OOiiivtD9EP/9k=',
);
final _video = RecordedVideo(
  bytes: Uint8List.fromList([0, 0, 0, 24, 0x66, 0x74, 0x79, 0x70]),
  contentType: 'video/mp4',
);

class _Upload {
  _Upload(this.side, this.type, this.bytes, this.contentType);
  final DocumentSide side;
  final DocumentType type;
  final Uint8List bytes;
  final String contentType;
}

/// Scripted [BankBackend]: the widgets under test only see this interface.
class FakeBank extends BankBackend {
  FakeBank({
    this.verifyStates = const ['BIOMETRIC_APPROVED'],
    this.stepUp = StepUpStatus.approved,
    this.enrolled = true,
    this.documentMetadata,
    this.factors = const [TransactionFactors.face],
    this.riskFlags = const ['NEW_RECIPIENT'],
    this.walletItems = const [],
    this.createError,
    List<ApiException> confirmErrors = const [],
  }) : confirmErrors = [...confirmErrors];

  final List<String> verifyStates;
  final StepUpStatus stepUp;
  bool enrolled;
  final Map<String, dynamic>? documentMetadata;

  /// Server answers for the transaction pipeline (API §12).
  final List<String> factors, riskFlags;
  final List<WalletTransaction> walletItems;
  final ApiException? createError;
  final List<ApiException> confirmErrors;
  final intentRequests = <Map<String, String?>>[];
  final faceIntents = <String>[];
  final confirms = <(String, String, String?)>[];
  final receiptRequests = <String>[];
  int otpRequests = 0;

  bool failNextUpload = false;
  int signInCalls = 0, challengeCalls = 0, verifyCalls = 0;
  bool signedIn = false;
  final uploads = <_Upload>[];
  final videos = <RecordedVideo>[];
  Map<String, String>? submitted;
  final verificationRequests = <PaymentRequest>[];
  final authorized = <(PaymentRequest, String)>[];

  @override
  bool get isLive => true;
  @override
  String get userLabel => 'user_a';

  @override
  Future<void> signIn() async {
    signInCalls++;
    signedIn = true;
  }

  @override
  Future<LivenessChallenge> createLoginChallenge(String identifier) async =>
      throw UnsupportedError('Login challenge is not used in this test.');

  @override
  Future<void> uploadLoginVideo(
    String loginVerificationId,
    RecordedVideo video,
  ) async => throw UnsupportedError('Login video is not used in this test.');

  @override
  Future<String> verifyLogin(String loginVerificationId) async =>
      throw UnsupportedError('Login verification is not used in this test.');

  @override
  Future<UserProfile> me() async => const UserProfile(
    userId: 'user_a',
    customerNumber: 'BEA-00000001',
    status: 'ACTIVE',
  );

  @override
  Future<LiveGuidance> guideLivenessFrame(
    String sessionId, {
    required ChallengeStep targetStep,
    required Uint8List jpegBytes,
  }) async => const LiveGuidance(
    faceDetected: true,
    stepSatisfied: true,
    hint: 'STEP_COMPLETE',
    message: 'OK',
  );

  @override
  Future<bool> hasSession() async => signedIn;
  @override
  Future<void> signOut() async => signedIn = false;

  @override
  Future<KycSession> createKycSession() async => const KycSession(
    id: 'kyc_1',
    state: 'CREATED',
    permittedNextActions: ['submit_documents', 'upload_document_image'],
  );

  @override
  Future<KycSession> uploadDocumentImage(
    String sessionId, {
    required DocumentSide side,
    required DocumentType type,
    required Uint8List bytes,
    required String contentType,
  }) async {
    if (failNextUpload) {
      failNextUpload = false;
      throw StateError('Simulated interrupted upload');
    }
    uploads.add(_Upload(side, type, bytes, contentType));
    final done = side == DocumentSide.back || type == DocumentType.passport;
    return KycSession(
      id: sessionId,
      state: done ? 'DOCUMENTS_SUBMITTED' : 'CREATED',
      permittedNextActions: done
          ? const ['issue_liveness_challenge']
          : const ['upload_document_image'],
      documentMetadata: done ? documentMetadata : null,
    );
  }

  @override
  Future<LivenessChallenge> issueLivenessChallenge(String sessionId) async {
    challengeCalls++;
    return LivenessChallenge(
      id: 'lch_$challengeCalls',
      steps: const [ChallengeStep.left, ChallengeStep.right],
      expiresAt: DateTime.now().add(const Duration(minutes: 2)),
    );
  }

  @override
  Future<KycSession> uploadLivenessVideo(
    String sessionId, {
    required String challengeId,
    required RecordedVideo video,
  }) async {
    videos.add(video);
    return KycSession(id: sessionId, state: 'BIOMETRIC_PENDING');
  }

  @override
  Future<KycSession> verifyBiometrics(String sessionId) async {
    final state = verifyStates[verifyCalls.clamp(0, verifyStates.length - 1)];
    verifyCalls++;
    return KycSession(
      id: sessionId,
      state: state,
      reason: state == 'BIOMETRIC_REJECTED' ? 'IDENTITY_MISMATCH' : null,
    );
  }

  @override
  Future<DossierSubmission> submitDossier(
    String sessionId,
    Map<String, String> personalInformation,
  ) async {
    submitted = personalInformation;
    enrolled = true;
    return const DossierSubmission(dossierId: 'dos_1', biometricEnrolled: true);
  }

  @override
  Future<WalletInfo> wallet() async =>
      const WalletInfo(balance: '10000.00', currency: 'DZD', status: 'ACTIVE');

  @override
  Future<List<PaymentRecord>> payments() async => [
    for (final (request, _) in authorized)
      PaymentRecord(
        paymentId: 'pay_1',
        amount: request.amount,
        currency: request.currency,
        recipientReference: request.recipientReference,
        status: 'AUTHORIZED',
        createdAt: DateTime.now(),
      ),
  ];

  @override
  Future<bool> isEnrolled() async => enrolled;

  @override
  Future<LivenessChallenge> createPaymentVerification(
    PaymentRequest request,
  ) async {
    verificationRequests.add(request);
    return LivenessChallenge(
      id: 'pver_1',
      steps: const [ChallengeStep.right, ChallengeStep.left],
      expiresAt: DateTime.now().add(const Duration(minutes: 2)),
    );
  }

  @override
  Future<PaymentStepUpResult> uploadPaymentVideo(
    String verificationId,
    RecordedVideo video,
  ) async {
    videos.add(video);
    final approved = stepUp == StepUpStatus.approved;
    return PaymentStepUpResult(
      status: stepUp,
      reason: approved ? 'APPROVED' : 'IDENTITY_MISMATCH',
      liveness: const CheckStatus('PASS', method: 'ACTIVE_CHALLENGE'),
      identityMatch: CheckStatus(approved ? 'PASS' : 'FAIL'),
      antiSpoofing: const CheckStatus('UNAVAILABLE'),
    );
  }

  @override
  Future<TransactionIntent> createTransactionIntent({
    required String type,
    String? qrPayload,
    String? recipientPhone,
    String? amount,
    String? note,
  }) async {
    intentRequests.add({
      'type': type,
      'qr_payload': qrPayload,
      'recipient_phone': recipientPhone,
      'amount': amount,
      'note': note,
    });
    if (createError case final error?) throw error;
    return TransactionIntent(
      id: 'txi_1',
      type: type,
      status: 'PENDING',
      amount: amount ?? '2500.00',
      currency: 'DZD',
      counterparty: type == TransactionTypes.qrPayment
          ? const Counterparty(
              kind: 'MERCHANT',
              displayName: 'Supermarché El Amir',
              reference: 'Alger Centre',
              verifiedByBank: true,
            )
          : const Counterparty(
              kind: 'USER',
              displayName: 'Bob K.',
              reference: '+213 7•• •• 22 33',
              verifiedByBank: true,
            ),
      note: note,
      requiredFactors: factors,
      riskFlags: riskFlags,
      expiresAt: DateTime.now().add(const Duration(minutes: 5)),
    );
  }

  @override
  Future<LivenessChallenge> startIntentFaceVerification(String intentId) async {
    faceIntents.add(intentId);
    return LivenessChallenge(
      id: 'pver_1',
      steps: const [ChallengeStep.right, ChallengeStep.left],
      expiresAt: DateTime.now().add(const Duration(minutes: 2)),
    );
  }

  @override
  Future<OtpChallenge> requestIntentOtp(String intentId) async {
    otpRequests++;
    return OtpChallenge(
      intentId: intentId,
      expiresAt: DateTime.now().add(const Duration(minutes: 5)),
      attemptsRemaining: 3,
      delivery: 'SIMULATED_DEV_CHANNEL',
      devCode: '123456',
    );
  }

  TransactionReceipt _receipt(String id, {required bool payer}) =>
      TransactionReceipt(
        transactionId: id,
        reference: payer ? 'BEA-7K2M9QXA' : 'BEA-CR3D1T00',
        type: 'TRANSFER',
        status: 'COMPLETED',
        direction: payer ? 'DEBIT' : 'CREDIT',
        amount: payer ? '60000.00' : '1500.00',
        currency: 'DZD',
        payerDisplay: payer ? 'Alice B.' : 'Bob K.',
        payeeDisplay: payer ? 'Bob K.' : 'Alice B.',
        note: payer ? null : 'Loyer',
        createdAt: DateTime.now(),
        balanceAfter: '40000.00',
        security: payer
            ? SecuritySummary(
                factors: ['SESSION', ...factors],
                verificationId: 'pver_1',
                verifiedAt: DateTime.now(),
                liveness: const CheckStatus('PASS', method: 'ACTIVE_CHALLENGE'),
                faceMatch: const CheckStatus('PASS'),
                antiSpoofing: const CheckStatus('UNAVAILABLE'),
                otpVerified: factors.contains(TransactionFactors.otp),
              )
            : null,
      );

  @override
  Future<TransactionReceipt> confirmIntent(
    String intentId, {
    required String verificationId,
    String? otp,
  }) async {
    confirms.add((intentId, verificationId, otp));
    if (confirmErrors.isNotEmpty) throw confirmErrors.removeAt(0);
    return _receipt('txn_1', payer: true);
  }

  @override
  Future<TransactionReceipt> receipt(String transactionId) async {
    receiptRequests.add(transactionId);
    return _receipt(transactionId, payer: transactionId == 'txn_1');
  }

  @override
  Future<List<WalletTransaction>> walletTransactions() async => walletItems;

  @override
  Future<ReceiveQr> receiveQr({String? amount}) async => ReceiveQr(
    payload: 'BEAQR1.e30.c2ln',
    displayName: 'Alice B.',
    currency: 'DZD',
    amount: amount,
    expiresAt: DateTime.now().add(const Duration(minutes: 15)),
  );

  @override
  Future<PaymentAuthorization> authorizePayment(
    PaymentRequest request, {
    required String verificationId,
  }) async {
    authorized.add((request, verificationId));
    return PaymentAuthorization(
      paymentId: 'pay_1',
      status: 'AUTHORIZED',
      reason: 'APPROVED',
      amount: request.amount,
      currency: request.currency,
      recipientReference: request.recipientReference,
      authorizedAt: DateTime.now(),
    );
  }
}

void main() {
  late List<LivenessChallenge> recorded;

  Future<void> start(WidgetTester tester, FakeBank bank) async {
    tester.view.physicalSize = const Size(400, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    recorded = [];
    const channel = MethodChannel('bea/card_text');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(
      channel,
      (call) async =>
          base64Encode(call.arguments as Uint8List) == base64Encode(_back)
          ? [
              'Adresse: 12 rue du Test',
              'Commune: Commune test',
              'Code postal: 16000',
            ]
          : ['Prénom: Lina', 'Date de naissance: 01.01.1990'],
    );
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    await tester.pumpWidget(
      BeaApp(
        backend: bank,
        capture: CaptureDevices(
          photo: (_, title) async => title.contains('Verso') ? _back : _jpeg,
          challenge: (_, challenge, _) async {
            recorded.add(challenge);
            return _video;
          },
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 3));
    await tester.pumpAndSettle();
  }

  Future<void> tapText(WidgetTester tester, String text) async {
    await tester.ensureVisible(find.text(text));
    await tester.tap(find.text(text));
    await tester.pumpAndSettle();
  }

  Future<void> reachDocument(WidgetTester tester) async {
    await tester.tap(find.textContaining('Commencer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Passer'));
    await tester.pumpAndSettle();
  }

  Future<void> reachChallenge(WidgetTester tester) async {
    await reachDocument(tester);
    await tapText(tester, 'Capturer le recto');
    expect(
      find.bySemanticsLabel('Recto de la carte d’identité capturé'),
      findsOneWidget,
    );
    await tapText(tester, 'Capturer le verso');
    expect(
      find.bySemanticsLabel('Verso de la carte d’identité capturé'),
      findsOneWidget,
    );
    await tapText(tester, 'Vérifier mes informations');
    expect(find.text('12 rue du Test'), findsOneWidget);
    expect(find.text('Lina'), findsOneWidget);
    await tester.enterText(
      find.byKey(const ValueKey('commune')),
      'Commune corrigée',
    );
    await tester.enterText(find.byKey(const ValueKey('last_name')), 'Test');
    await tester.enterText(find.byKey(const ValueKey('mobile')), '661234567');
    await tester.enterText(
      find.byKey(const ValueKey('email')),
      'test@example.org',
    );
    await tester.ensureVisible(find.byType(Checkbox));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(Checkbox));
    await tester.pump();
    await tapText(tester, 'Recevoir le code');
    await tester.enterText(
      find.byWidgetPredicate(
        (w) =>
            w is TextField && w.decoration?.hintText == 'Code de vérification',
      ),
      '123456',
    );
    await tester.pump();
    await tapText(tester, 'Vérifier le code');
    expect(find.text('Défi de vivacité'), findsOneWidget);
    expect(
      find.textContaining('modèle de démonstration, non validé'),
      findsWidgets,
    );
  }

  testWidgets(
    'failed upload keeps its preview and passport review starts clean',
    (tester) async {
      final bank = FakeBank()..failNextUpload = true;
      await start(tester, bank);
      await reachDocument(tester);
      await tapText(tester, 'Capturer le recto');
      expect(
        find.bySemanticsLabel('Recto de la carte d’identité capturé'),
        findsOneWidget,
      );
      await tapText(tester, 'Réessayer l’envoi');
      expect(bank.uploads.single.bytes, same(_jpeg));
      await tapText(tester, 'Capturer le verso');
      await tapText(tester, 'Vérifier mes informations');
      expect(find.text('12 rue du Test'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tapText(tester, 'Passeport');
      await tapText(tester, 'Capturer la page identité');
      await tapText(tester, 'Vérifier mes informations');
      expect(find.text('12 rue du Test'), findsNothing);
      expect(find.text('Lina'), findsOneWidget);
      expect(bank.uploads.last.type, DocumentType.passport);
      await tester.ensureVisible(find.byType(Checkbox));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(Checkbox));
      await tester.pump();
      await tapText(tester, 'Recevoir le code');
      expect(find.text('Ce champ est obligatoire.'), findsWidgets);
      expect(bank.challengeCalls, 0);
    },
  );

  testWidgets('sign-in is a labelled development login, not PIN or Face ID', (
    tester,
  ) async {
    final bank = FakeBank();
    await start(tester, bank);
    await tester.tap(find.text('J’ai déjà un compte'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('Se connecter avec Face ID'), findsNothing);
    expect(find.text('Connexion de démonstration'), findsOneWidget);
    expect(
      find.textContaining('ni un code secret ni une authentification'),
      findsOneWidget,
    );
    await tester.tap(
      find.text('Connexion de démonstration (serveur de développement)'),
    );
    await tester.pumpAndSettle();
    expect(bank.signInCalls, 1);
    expect(find.text('Bonjour'), findsOneWidget);
    expect(
      find.textContaining(formatWholeAmount('10000'), findRichText: true),
      findsNothing,
    );
    await tester.tap(find.byTooltip('Afficher le solde'));
    await tester.pumpAndSettle();
    expect(
      find.textContaining(formatWholeAmount('10000'), findRichText: true),
      findsOneWidget,
    );
    expect(find.text('Aucune opération pour le moment.'), findsOneWidget);
    // No sample November data in connected mode.
    expect(find.text('Salaire'), findsNothing);
  });

  testWidgets('document photos are uploaded with their bytes, then approval '
      'submits the dossier', (tester) async {
    final bank = FakeBank();
    await start(tester, bank);
    await reachChallenge(tester);
    expect(bank.uploads.map((u) => u.side), [
      DocumentSide.front,
      DocumentSide.back,
    ]);
    for (final upload in bank.uploads) {
      expect(upload.bytes, upload.side == DocumentSide.front ? _jpeg : _back);
      expect(upload.type, DocumentType.nationalId);
      expect(upload.contentType, 'image/jpeg');
    }
    expect(bank.signInCalls, 1, reason: 'dev session opened for KYC calls');

    await tapText(tester, 'Démarrer le défi');
    expect(recorded.single.steps, [ChallengeStep.left, ChallengeStep.right]);
    expect(bank.videos.single, same(_video));
    expect(bank.submitted?['first_name'], 'Lina');
    expect(bank.submitted?['address_line'], '12 rue du Test');
    expect(bank.submitted?['commune'], 'Commune corrigée');
    expect(bank.submitted?['birth_date'], '01.01.1990');
    expect(bank.submitted?['wilaya'], 'Alger');
    expect(find.textContaining('Dossier dos_1 soumis'), findsOneWidget);
  });

  testWidgets('a rejected verification shows the reason and never submits', (
    tester,
  ) async {
    final bank = FakeBank(verifyStates: const ['BIOMETRIC_REJECTED']);
    await start(tester, bank);
    await reachChallenge(tester);
    await tapText(tester, 'Démarrer le défi');
    expect(find.text('Vérification refusée'), findsOneWidget);
    expect(find.textContaining('ne correspond pas'), findsOneWidget);
    expect(bank.submitted, isNull);
  });

  testWidgets('DOCUMENTS_SUBMITTED asks for a new challenge', (tester) async {
    final bank = FakeBank(
      verifyStates: const ['DOCUMENTS_SUBMITTED', 'BIOMETRIC_APPROVED'],
    );
    await start(tester, bank);
    await reachChallenge(tester);
    await tapText(tester, 'Démarrer le défi');
    expect(find.text('Nouvel essai nécessaire'), findsOneWidget);
    expect(bank.submitted, isNull);
    await tapText(tester, 'Nouveau défi');
    expect(bank.challengeCalls, 2);
    expect(recorded.map((c) => c.id), ['lch_1', 'lch_2']);
    expect(find.textContaining('Dossier dos_1 soumis'), findsOneWidget);
  });

  testWidgets('MANUAL_REVIEW stops on the review screen', (tester) async {
    final bank = FakeBank(verifyStates: const ['MANUAL_REVIEW']);
    await start(tester, bank);
    await reachChallenge(tester);
    await tapText(tester, 'Démarrer le défi');
    expect(find.text('Dossier en cours d’examen'), findsOneWidget);
    expect(bank.submitted, isNull);
  });

  Future<void> startBanking(
    WidgetTester tester,
    BankBackend bank, {
    int tab = 0,
    Widget? home,
  }) async {
    tester.view.physicalSize = const Size(400, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    recorded = [];
    await tester.pumpWidget(
      BeaApp(
        backend: bank,
        home: home ?? Banking(initialTab: tab),
        capture: CaptureDevices(
          photo: (_, _) async => _jpeg,
          challenge: (_, challenge, _) async {
            recorded.add(challenge);
            return _video;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  /// Dashboard → Transférer → phone number → 5 000 DZD → server review.
  Future<void> reviewPhoneTransfer(WidgetTester tester) async {
    await tapText(tester, 'Transférer');
    expect(find.text('Amine Bouzid'), findsNothing, reason: 'demo recipients');
    await tapText(tester, 'Nouveau bénéficiaire');
    await tester.enterText(find.byType(TextField), '770 11 22 33');
    await tester.pump();
    await tapText(tester, 'Continuer');
    expect(find.text('+213 770 11 22 33'), findsOneWidget);
    await tester.tap(
      find.widgetWithText(TextButton, formatWholeAmount('5000')),
    );
    await tester.pumpAndSettle();
    await tapText(tester, 'Continuer');
  }

  const confirm = 'Confirmer par un défi vidéo (mouvements de tête)';

  /// Scrolls the review list until [text] is built and visible.
  Future<void> seen(WidgetTester tester, String text) async {
    await tester.scrollUntilVisible(find.text(text), 120);
    expect(find.text(text), findsOneWidget);
  }

  testWidgets('a phone transfer is reviewed from the server intent only', (
    tester,
  ) async {
    final bank = FakeBank();
    await startBanking(tester, bank);
    await reviewPhoneTransfer(tester);
    expect(bank.intentRequests.single, {
      'type': 'TRANSFER',
      'qr_payload': null,
      'recipient_phone': '+213770112233',
      'amount': '5000.00',
      'note': null,
    });
    // Name, masked phone and badge come from the server response.
    expect(find.text('Bob K.'), findsOneWidget);
    expect(find.text('+213 7•• •• 22 33'), findsOneWidget);
    expect(find.text('Vérifié par la banque'), findsOneWidget);
    expect(find.text('+213 770 11 22 33'), findsNothing);
    expect(find.text('${formatWholeAmount('5000')},00 DZD'), findsOneWidget);
    await seen(tester, 'Nouveau bénéficiaire');
    await seen(tester, 'Vérification faciale (défi de mouvements de tête)');
    expect(find.text('Code de confirmation à 6 chiffres'), findsNothing);
    expect(bank.faceIntents, isEmpty, reason: 'nothing runs before confirm');
  });

  testWidgets('a high-value transfer needs the face check, then the OTP, '
      'and the receipt lists what protected it', (tester) async {
    final bank = FakeBank(
      factors: const [TransactionFactors.face, TransactionFactors.otp],
      riskFlags: const ['HIGH_VALUE', 'NEW_RECIPIENT'],
      confirmErrors: const [
        ApiException(statusCode: 422, code: 'OTP_INVALID', message: 'x'),
      ],
    );
    await startBanking(tester, bank);
    await reviewPhoneTransfer(tester);
    await seen(tester, 'Montant élevé : code de confirmation requis');
    await seen(tester, 'Code de confirmation à 6 chiffres');

    await tapText(tester, confirm);
    expect(bank.faceIntents, ['txi_1']);
    expect(recorded.single.id, 'pver_1');
    expect(find.text('Vérification faciale acceptée'), findsOneWidget);
    expect(find.text('Défi de mouvements de tête'), findsOneWidget);

    // OTP dialog with the clearly labelled development code.
    expect(bank.otpRequests, 1);
    expect(find.text('Code de confirmation'), findsOneWidget);
    expect(
      find.text('Code de démonstration (aucun SMS envoyé) : 123456'),
      findsOneWidget,
    );
    expect(bank.confirms, isEmpty);
    await tester.enterText(find.byType(TextField), '000000');
    await tester.pump();
    await tapText(tester, 'Valider');
    expect(
      find.text('Code incorrect. Il vous reste 2 essai(s).'),
      findsOneWidget,
    );
    expect(find.text('Virement réussi'), findsNothing);

    await tester.enterText(find.byType(TextField), '123456');
    await tester.pump();
    await tapText(tester, 'Valider');
    expect(bank.confirms, [
      ('txi_1', 'pver_1', '000000'),
      ('txi_1', 'pver_1', '123456'),
    ]);
    expect(find.text('Virement réussi'), findsOneWidget);
    expect(find.text('BEA-7K2M9QXA'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('pver_1'), 200);
    expect(find.text('Sécurité de l’opération'), findsOneWidget);
    expect(find.text('Session'), findsOneWidget);
    expect(find.text('Vivacité · défi de mouvements de tête'), findsOneWidget);
    expect(find.text('Correspondance du visage'), findsOneWidget);
    expect(find.text('Anti-fraude'), findsOneWidget);
    expect(find.text('Code OTP'), findsOneWidget);
    expect(find.text('Indisponible'), findsOneWidget, reason: 'PAD status');
  });

  testWidgets('a refused face check shows each server check and debits '
      'nothing', (tester) async {
    final bank = FakeBank(stepUp: StepUpStatus.rejected);
    await startBanking(tester, bank);
    await reviewPhoneTransfer(tester);
    await tapText(tester, confirm);
    expect(find.text('Vérification faciale refusée'), findsOneWidget);
    expect(find.text('Vivacité'), findsOneWidget);
    expect(find.text('Réussi'), findsOneWidget);
    expect(find.text('Échec'), findsOneWidget);
    expect(find.text('Indisponible'), findsOneWidget);
    expect(find.textContaining('ne correspond pas'), findsOneWidget);
    expect(find.textContaining('Aucun montant n’a été débité'), findsOneWidget);
    expect(bank.otpRequests, 0);
    expect(bank.confirms, isEmpty);
    expect(find.text('Virement réussi'), findsNothing);
    expect(
      find.text('Nouveau défi vidéo (mouvements de tête)'),
      findsOneWidget,
    );
  });

  testWidgets('an unknown number is explained and never reviewed', (
    tester,
  ) async {
    final bank = FakeBank(
      createError: const ApiException(
        statusCode: 404,
        code: 'RECIPIENT_NOT_FOUND',
        message: 'Service ou dossier introuvable.',
      ),
    );
    await startBanking(tester, bank);
    await reviewPhoneTransfer(tester);
    expect(find.text('Aucun client BEA n’utilise ce numéro.'), findsOneWidget);
    expect(find.text('Bob K.'), findsNothing);
    expect(bank.faceIntents, isEmpty);
  });

  testWidgets('an unenrolled user is sent to account opening, no challenge', (
    tester,
  ) async {
    final bank = FakeBank(
      enrolled: false,
      createError: const ApiException(
        statusCode: 409,
        code: 'BIOMETRIC_NOT_ENROLLED',
        message: 'x',
      ),
    );
    await startBanking(tester, bank);
    await reviewPhoneTransfer(tester);
    expect(find.text('Biométrie non enrôlée'), findsOneWidget);
    expect(bank.faceIntents, isEmpty);
    expect(bank.confirms, isEmpty);
    await tester.tap(find.text('Ouvrir un compte'));
    await tester.pumpAndSettle();
    expect(find.text('Scannez le recto de votre pièce'), findsOneWidget);
  });

  testWidgets('document capture happens first and pre-fills info form from OCR and server MRZ', (
    tester,
  ) async {
    final bank = FakeBank(
      documentMetadata: const {
        'mrz_data': {
          'status': 'PARSED',
          'fields': {
            'surname': 'BENALI',
            'given_names': 'NADIA',
            'document_number': '123456789',
            'expiry_date': '330309',
          },
        },
      },
    );
    await start(tester, bank);
    await tester.tap(find.textContaining('Commencer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Passer'));
    await tester.pumpAndSettle();
    expect(find.text('Scannez le recto de votre pièce'), findsOneWidget);
    await tapText(tester, 'Capturer le recto');
    await tapText(tester, 'Capturer le verso');
    await tapText(tester, 'Vérifier mes informations');
    expect(find.text('Lina'), findsOneWidget); // on-device OCR takes precedence
    expect(find.text('BENALI'), findsOneWidget); // server MRZ fills missing surname
    expect(find.text('123456789'), findsOneWidget);
    expect(find.text('12 rue du Test'), findsOneWidget);
  });

  testWidgets('history maps server credits and debits and opens receipts', (
    tester,
  ) async {
    final now = DateTime.now();
    final bank = FakeBank(
      walletItems: [
        WalletTransaction(
          transactionId: 'txn_in',
          reference: 'BEA-CR3D1T00',
          type: 'TRANSFER',
          direction: 'CREDIT',
          amount: '1500.00',
          currency: 'DZD',
          counterpartyDisplay: 'Bob K.',
          note: 'Loyer',
          createdAt: now,
          balanceAfter: '11500.00',
        ),
        WalletTransaction(
          transactionId: 'txn_out',
          reference: 'BEA-QRP00001',
          type: 'QR_PAYMENT',
          direction: 'DEBIT',
          amount: '2500.00',
          currency: 'DZD',
          counterpartyDisplay: 'Supermarché El Amir',
          createdAt: now,
          balanceAfter: '10000.00',
        ),
      ],
    );
    await startBanking(tester, bank, tab: 3);
    expect(find.text('Virement de Bob K.'), findsOneWidget);
    expect(find.textContaining('Virement reçu ·'), findsOneWidget);
    expect(find.text('+ ${formatWholeAmount('1500')},00 DZD'), findsOneWidget);
    expect(find.text('Supermarché El Amir'), findsOneWidget);
    expect(find.textContaining('Paiement QR ·'), findsOneWidget);
    expect(find.text('− ${formatWholeAmount('2500')},00 DZD'), findsOneWidget);
    expect(find.text('Salaire'), findsNothing, reason: 'no sample data');

    await tester.tap(find.text('Virement de Bob K.'));
    await tester.pumpAndSettle();
    expect(bank.receiptRequests, ['txn_in']);
    expect(find.text('Émetteur'), findsOneWidget);
    expect(find.text('BEA-CR3D1T00'), findsWidgets);
    expect(find.text('Loyer'), findsOneWidget);
    // The balance after the line stays behind the device unlock.
    expect(find.text('Solde après opération'), findsOneWidget);
    expect(find.text('${formatWholeAmount('11500')},00 DZD'), findsNothing);
    expect(
      find.textContaining('visibles par l’émetteur uniquement'),
      findsOneWidget,
    );
  });

  String bankQr(Map<String, Object?> claims) =>
      'BEAQR1.${base64Url.encode(utf8.encode(jsonEncode(claims))).replaceAll('=', '')}.c2ln';

  Future<_BankQrScanner> openScanner(WidgetTester tester, FakeBank bank) async {
    // Static scan line, so the scanner page can settle.
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    final scanner = _BankQrScanner();
    final previous = MobileScannerPlatform.instance;
    MobileScannerPlatform.instance = scanner;
    addTearDown(() {
      MobileScannerPlatform.instance = previous;
      scanner.close();
    });
    await startBanking(tester, bank);
    await tester.tap(find.byTooltip('Payer par QR'));
    await tester.pumpAndSettle();
    return scanner;
  }

  testWidgets('connected scanner: unknown codes are refused, a personal '
      'bank QR without amount asks the amount first', (tester) async {
    final bank = FakeBank();
    final scanner = await openScanner(tester, bank);
    expect(find.text('Essayer le QR de démo'), findsNothing);

    scanner.emit('BEA-DEMO:EL-AMIR:2500');
    await tester.pumpAndSettle();
    expect(
      find.text('QR non reconnu. Scannez un QR BEA (marchand ou client).'),
      findsOneWidget,
    );
    expect(bank.intentRequests, isEmpty);

    final personal = bankQr({
      'v': 1,
      't': 'U',
      'id': 'usr_2',
      'a': null,
      'c': 'DZD',
      'n': 'n1',
      'e': null,
    });
    scanner.emit(personal);
    await tester.pumpAndSettle();
    expect(find.text('QR client BEA'), findsOneWidget);
    expect(bank.intentRequests, isEmpty, reason: 'amount comes first');
    await tester.tap(
      find.widgetWithText(TextButton, formatWholeAmount('5000')),
    );
    await tester.pumpAndSettle();
    await tapText(tester, 'Continuer');
    expect(bank.intentRequests.single, {
      'type': 'TRANSFER',
      'qr_payload': personal,
      'recipient_phone': null,
      'amount': '5000.00',
      'note': null,
    });
    expect(find.text('Bob K.'), findsOneWidget);
  });

  testWidgets('connected scanner: a merchant QR with a signed amount goes '
      'straight to the server review', (tester) async {
    final bank = FakeBank(riskFlags: const ['FIXED_AMOUNT_QR']);
    final scanner = await openScanner(tester, bank);
    final merchant = bankQr({
      'v': 1,
      't': 'M',
      'id': 'mch_1',
      'a': '2500.00',
      'c': 'DZD',
      'n': 'n2',
      'e': null,
    });
    scanner.emit(merchant);
    await tester.pumpAndSettle();
    expect(bank.intentRequests.single, {
      'type': 'QR_PAYMENT',
      'qr_payload': merchant,
      'recipient_phone': null,
      'amount': null,
      'note': null,
    });
    expect(find.text('Supermarché El Amir'), findsOneWidget);
    expect(find.text('Alger Centre'), findsOneWidget);
    expect(find.text('Vérifié par la banque'), findsOneWidget);
    await seen(tester, 'Montant fixé par le QR');
  });

  testWidgets('demo mode keeps the local recipients and RIP dialog', (
    tester,
  ) async {
    await startBanking(tester, DemoBankBackend());
    await tapText(tester, 'Transférer');
    expect(find.text('Amine Bouzid'), findsOneWidget);
    await tapText(tester, 'Nouveau bénéficiaire');
    expect(find.text('RIP de démonstration'), findsOneWidget);
  });
}

/// Camera platform that only "sees" the payloads a test emits.
class _BankQrScanner extends MobileScannerPlatform {
  final _codes = StreamController<BarcodeCapture?>.broadcast();

  void emit(String payload) =>
      _codes.add(BarcodeCapture(barcodes: [Barcode(rawValue: payload)]));

  void close() => _codes.close();

  @override
  Stream<BarcodeCapture?> get barcodesStream => _codes.stream;
  @override
  Stream<TorchState> get torchStateStream => const Stream.empty();
  @override
  Stream<double> get zoomScaleStateStream => const Stream.empty();
  @override
  Future<MobileScannerViewAttributes> start(StartOptions options) async =>
      const MobileScannerViewAttributes(
        cameraDirection: CameraFacing.back,
        currentTorchMode: TorchState.unavailable,
        size: Size(200, 200),
        numberOfCameras: 1,
      );
  @override
  Widget buildCameraView() => const SizedBox.expand();
  @override
  Future<void> stop() async {}
  @override
  Future<void> dispose() async {}
}
