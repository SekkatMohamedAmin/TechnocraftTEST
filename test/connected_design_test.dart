import 'dart:typed_data';

import 'package:bea_mobile/core/bank/bank_backend.dart';
import 'package:bea_mobile/main.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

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
  });

  final List<String> verifyStates;
  final StepUpStatus stepUp;
  bool enrolled;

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
    return PaymentStepUpResult(status: stepUp, reason: 'IDENTITY_MISMATCH');
  }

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

  Future<void> signIn(WidgetTester tester) async {
    await tester.tap(find.text('J’ai déjà un compte'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.text('Connexion de démonstration (serveur de développement)'),
    );
    await tester.pumpAndSettle();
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
    expect(
      find.textContaining('modèle de démonstration, non validé'),
      findsWidgets,
    );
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

  Future<void> reviewTransfer(WidgetTester tester) async {
    await signIn(tester);
    await tester.tap(find.text('Transférer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Amine Bouzid'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.widgetWithText(TextButton, formatWholeAmount('5000')),
    );
    await tester.pumpAndSettle();
    await tapText(tester, 'Continuer');
    expect(find.text('Touchez pour valider le virement'), findsNothing);
    expect(find.text('Motif (facultatif)'), findsNothing);
  }

  const confirm = 'Confirmer par un défi vidéo (mouvements de tête)';

  testWidgets('an approved step-up authorizes exactly the verified payment', (
    tester,
  ) async {
    final bank = FakeBank();
    await start(tester, bank);
    await reviewTransfer(tester);
    await tapText(tester, confirm);
    final verified = bank.verificationRequests.single;
    expect(verified.toJson(), {
      'amount': '5000.00',
      'currency': 'DZD',
      'recipient_reference': 'VIR:Amine Bouzid:5678',
    });
    expect(recorded.single.id, 'pver_1');
    final (paid, verificationId) = bank.authorized.single;
    expect(paid.toJson(), verified.toJson());
    expect(verificationId, 'pver_1');
    expect(find.text('Virement réussi'), findsOneWidget);
    expect(find.text('pay_1'), findsOneWidget);

    await tester.tap(find.text('Retour à l’accueil'));
    await tester.pumpAndSettle();
    expect(find.text('Transfert à Amine Bouzid'), findsOneWidget);
  });

  for (final (status, message) in const [
    (StepUpStatus.rejected, 'Paiement refusé'),
    (StepUpStatus.retry, 'Vidéo inexploitable'),
  ]) {
    testWidgets(
      'a ${status.name} step-up shows an error and never authorizes',
      (tester) async {
        final bank = FakeBank(stepUp: status);
        await start(tester, bank);
        await reviewTransfer(tester);
        await tapText(tester, confirm);
        expect(find.text(message), findsOneWidget);
        expect(find.textContaining('Aucun montant'), findsOneWidget);
        expect(bank.authorized, isEmpty);
        expect(find.text('Virement réussi'), findsNothing);
      },
    );
  }

  testWidgets('an unenrolled user is sent to account opening, no challenge', (
    tester,
  ) async {
    final bank = FakeBank(enrolled: false);
    await start(tester, bank);
    await signIn(tester);
    expect(find.text('Biométrie non enrôlée'), findsOneWidget);
    await reviewTransferAfterSignIn(tester);
    await tapText(tester, confirm);
    expect(find.text('Biométrie non enrôlée'), findsOneWidget);
    expect(bank.verificationRequests, isEmpty);
    expect(bank.authorized, isEmpty);
    await tester.tap(find.text('Ouvrir un compte'));
    await tester.pumpAndSettle();
    expect(find.text('Faisons connaissance'), findsOneWidget);
  });
}

Future<void> reviewTransferAfterSignIn(WidgetTester tester) async {
  await tester.tap(find.text('Transférer'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Amine Bouzid'));
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(TextButton, formatWholeAmount('5000')));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Continuer'));
  await tester.tap(find.text('Continuer'));
  await tester.pumpAndSettle();
}
