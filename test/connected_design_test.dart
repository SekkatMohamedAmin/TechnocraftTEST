import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:bea_mobile/core/bank/bank_backend.dart';
import 'package:bea_mobile/core/bank/demo_bank_backend.dart';
import 'package:bea_mobile/core/network/api_exception.dart';
import 'package:bea_mobile/main.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

final _jpeg = Uint8List.fromList([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]);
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
    this.factors = const [TransactionFactors.face],
    this.riskFlags = const ['NEW_RECIPIENT'],
    this.walletItems = const [],
    this.createError,
    List<ApiException> confirmErrors = const [],
  }) : confirmErrors = [...confirmErrors];

  final List<String> verifyStates;
  final StepUpStatus stepUp;
  bool enrolled;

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
  Future<void> startOnboardingSession() async => signedIn = true;

  @override
  Future<LivenessChallenge> createLoginChallenge(String identifier) async =>
      LivenessChallenge(
        id: 'lver_1',
        steps: const [ChallengeStep.left],
        expiresAt: DateTime.now().add(const Duration(minutes: 2)),
      );

  @override
  Future<void> uploadLoginVideo(String id, RecordedVideo video) async {}

  @override
  Future<UserProfile> verifyBiometricLogin(String id) => me();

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
    uploads.add(_Upload(side, type, bytes, contentType));
    final done = side == DocumentSide.back || type == DocumentType.passport;
    return KycSession(
      id: sessionId,
      state: done ? 'DOCUMENTS_SUBMITTED' : 'CREATED',
      permittedNextActions: done
          ? const ['issue_liveness_challenge']
          : const ['upload_document_image'],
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
    await tester.pumpWidget(
      BeaApp(
        backend: bank,
        capture: CaptureDevices(
          photo: (_, _) async => _jpeg,
          challenge: (_, challenge, _) async {
            recorded.add(challenge);
            return _video;
          },
        ),
      ),
    );
  }

  Future<void> tapText(WidgetTester tester, String text) async {
    await tester.ensureVisible(find.text(text));
    await tester.tap(find.text(text));
    await tester.pumpAndSettle();
  }

  Future<void> reachChallenge(WidgetTester tester) async {
    await tester.tap(find.textContaining('Commencer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Passer'));
    await tester.pumpAndSettle();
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
    await tapText(tester, 'Capturer le recto');
    await tapText(tester, 'Capturer le verso');
    await tapText(tester, 'Continuer');
    expect(find.text('Défi de vivacité'), findsOneWidget);
    expect(find.textContaining('modèle de démonstration, non validé'), findsWidgets);
  }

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
      expect(upload.bytes, _jpeg);
      expect(upload.type, DocumentType.nationalId);
      expect(upload.contentType, 'image/jpeg');
    }
    expect(bank.signInCalls, 1, reason: 'dev session opened for KYC calls');

    await tapText(tester, 'Démarrer le défi');
    expect(recorded.single.steps, [ChallengeStep.left, ChallengeStep.right]);
    expect(bank.videos.single, same(_video));
    expect(bank.submitted?['first_name'], 'Ahmed');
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
    expect(find.text('Faisons connaissance'), findsOneWidget);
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
