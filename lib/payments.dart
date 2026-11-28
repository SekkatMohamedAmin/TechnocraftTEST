part of 'main.dart';

const _merchantQr = 'BEA-DEMO:EL-AMIR:2500';

class QrPayment extends StatefulWidget {
  const QrPayment({super.key});
  @override
  State<QrPayment> createState() => _QrPaymentState();
}

class _QrPaymentState extends State<QrPayment> with WidgetsBindingObserver {
  final scanner = MobileScannerController(
    autoStart: false,
    formats: const [BarcodeFormat.qrCode],
    detectionSpeed: DetectionSpeed.noDuplicates,
  );
  Future<void> pending = Future.value();
  bool covered = false, exiting = false, foreground = true;
  String? notice;
  bool get wantsCamera => mounted && foreground && !covered && !exiting;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) syncCamera();
    });
  }

  Future<void> syncCamera() => pending = pending.then((_) async {
    try {
      if (mounted &&
          wantsCamera &&
          !_DemoCases.enabled(context, DemoCase.camera)) {
        if (!scanner.value.isRunning) await scanner.start();
      } else if (scanner.value.isRunning) {
        await scanner.stop();
      }
    } catch (_) {
      if (mounted && !exiting) {
        setState(() => notice = 'Caméra indisponible sur cet appareil.');
      }
    }
  });

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    // A native permission prompt can briefly make the app inactive during start.
    if (!foreground || !scanner.value.isStarting) syncCamera();
  }

  @override
  void dispose() {
    exiting = true;
    WidgetsBinding.instance.removeObserver(this);
    unawaited(pending.then((_) => scanner.dispose()));
    super.dispose();
  }

  Future<void> review(String? payload) async {
    if (exiting ||
        covered ||
        !foreground ||
        ModalRoute.of(context)?.isCurrent != true) {
      return;
    }
    final live = _Live.read(context);
    if (live != null) return reviewConnected(live, payload);
    if (payload != _merchantQr || _DemoCases.enabled(context, DemoCase.qr)) {
      setState(
        () =>
            notice = 'QR non reconnu. Utilisez un QR marchand de la démo BEA.',
      );
      return;
    }
    setState(() {
      exiting = true;
      notice = null;
    });
    await syncCamera();
    if (!mounted || ModalRoute.of(context)?.isCurrent != true) return;
    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => const DemoReview(
          title: 'Paiement par QR',
          recipient: 'Supermarché El Amir',
          amount: 2500,
          icon: Icons.storefront_outlined,
        ),
      ),
    );
  }

  /// Connected mode: only bank QR codes (`BEAQR1.`) are accepted. `t` and
  /// `a` are read for routing only; the server re-verifies the signature.
  Future<void> reviewConnected(_Live live, String? payload) async {
    final hint = payload == null ? null : readBankQrHint(payload);
    if (payload == null || hint == null) {
      setState(
        () =>
            notice = 'QR non reconnu. Scannez un QR BEA (marchand ou client).',
      );
      return;
    }
    setState(() {
      exiting = true;
      notice = 'Vérification du QR par la banque…';
    });
    await syncCamera();
    if (!mounted || ModalRoute.of(context)?.isCurrent != true) return;
    if (hint.amount == null) {
      Navigator.pushReplacement(
        context,
        _bankRoute<void>(
          context,
          TransferAmount.connected(
            qrPayload: payload,
            transactionType: hint.transactionType,
          ),
        ),
      );
      return;
    }
    final opened = await _payWithIntent(
      context,
      live,
      type: hint.transactionType,
      qrPayload: payload,
      replace: true,
    );
    if (!opened && mounted) {
      setState(() {
        exiting = false;
        notice = null;
      });
      await syncCamera();
    }
  }

  Future<void> secondary({required bool gallery}) async {
    if (covered || exiting) return;
    setState(() => covered = true);
    await syncCamera();
    if (!mounted) return;
    String? payload;
    bool picked = false;
    try {
      if (gallery) {
        final file = await ImagePicker().pickImage(
          source: ImageSource.gallery,
          requestFullMetadata: false,
        );
        if (file != null && mounted) {
          picked = true;
          final capture = await scanner.analyzeImage(
            file.path,
            formats: const [BarcodeFormat.qrCode],
          );
          payload = capture?.barcodes.firstOrNull?.rawValue;
        }
      } else if (_Live.read(context) case final live?) {
        await showModalBottomSheet<void>(
          context: context,
          showDragHandle: true,
          isScrollControlled: true,
          builder: (_) => _ReceiveQrSheet(live: live),
        );
      } else {
        await showModalBottomSheet<void>(
          context: context,
          showDragHandle: true,
          builder: (_) => SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const BeaLogo(size: 36),
                  heading('Mon code QR'),
                  const SizedBox(height: 16),
                  IconArrival(
                    child: QrImageView(
                      data: 'BEA-DEMO:ACCOUNT:1234',
                      size: 195,
                    ),
                  ),
                  caption('Compte Courant •••• 1234'),
                ],
              ),
            ),
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => notice =
              'Impossible de lire cette image. Essayez une autre photo.',
        );
      }
    } finally {
      if (mounted) {
        setState(() => covered = false);
        if (picked) await review(payload);
        if (!exiting) await syncCamera();
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xff0b2340),
    appBar: AppBar(
      backgroundColor: const Color(0xff0b2340),
      foregroundColor: Colors.white,
      centerTitle: true,
      title: const Text(
        'Paiement par QR',
        style: TextStyle(color: Colors.white, fontSize: 16),
      ),
      actions: [
        const BeaLogo(size: 36),
        ValueListenableBuilder(
          valueListenable: scanner,
          builder: (_, state, _) => IconButton(
            tooltip: state.torchState == TorchState.on
                ? 'Éteindre la lampe'
                : 'Allumer la lampe',
            onPressed:
                state.isRunning && state.torchState != TorchState.unavailable
                ? () async {
                    try {
                      await scanner.toggleTorch();
                    } catch (_) {
                      if (mounted) {
                        setState(() => notice = 'Lampe indisponible.');
                      }
                    }
                  }
                : null,
            icon: Icon(
              state.torchState == TorchState.on
                  ? Icons.flash_on
                  : Icons.flash_off,
            ),
            color: Colors.white,
          ),
        ),
      ],
    ),
    body: SafeArea(
      child: Column(
        children: [
          Expanded(
            child: ClipRect(
              child: Stack(
                fit: StackFit.expand,
                children: [
                  if (!_DemoCases.enabled(context, DemoCase.camera))
                    MobileScanner(
                      controller: scanner,
                      onDetect: (capture) {
                        if (!covered && scanner.value.isRunning) {
                          review(capture.barcodes.firstOrNull?.rawValue);
                        }
                      },
                      placeholderBuilder: (_) => const SizedBox.expand(),
                      errorBuilder: (_, _) => const SizedBox.expand(),
                    ),
                  ValueListenableBuilder(
                    valueListenable: scanner,
                    builder: (_, state, _) {
                      final denied =
                          state.error?.errorCode ==
                              MobileScannerErrorCode.permissionDenied ||
                          _DemoCases.enabled(context, DemoCase.camera);
                      final failed =
                          denied ||
                          state.error != null ||
                          (notice != null && !state.isRunning);
                      return Center(
                        child: Padding(
                          padding: const EdgeInsets.all(18),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Flexible(
                                child: AspectRatio(
                                  aspectRatio: 1,
                                  child: FittedBox(
                                    fit: BoxFit.scaleDown,
                                    child: SizedBox.square(
                                      dimension: 230,
                                      child: CustomPaint(
                                        foregroundPainter: const ScanFrame(
                                          teal,
                                          arm: 38,
                                          radius: 22,
                                        ),
                                        child: failed
                                            ? Center(
                                                child: assetIcon(
                                                  'camera',
                                                  size: 46,
                                                  color: Colors.white,
                                                ),
                                              )
                                            : state.isRunning && !covered
                                            ? const _ScanLight()
                                            : const Center(
                                                child:
                                                    CircularProgressIndicator(
                                                      color: teal,
                                                    ),
                                              ),
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                              const SizedBox(height: 16),
                              DecoratedBox(
                                decoration: BoxDecoration(
                                  color: const Color(0xce092642),
                                  borderRadius: BorderRadius.circular(16),
                                ),
                                child: Padding(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 14,
                                    vertical: 10,
                                  ),
                                  child: Text(
                                    denied
                                        ? 'Accès caméra refusé. Vous pouvez l’autoriser dans les réglages.'
                                        : notice ??
                                              (failed
                                                  ? 'Caméra indisponible.'
                                                  : state.isRunning
                                                  ? (_Live.of(context) != null
                                                        ? 'Placez un QR BEA (marchand ou client) dans le cadre'
                                                        : 'Placez le QR marchand dans le cadre')
                                                  : 'Ouverture de la caméra…'),
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontSize: 13,
                                    ),
                                  ),
                                ),
                              ),
                              if (failed)
                                TextButton(
                                  onPressed: () {
                                    setState(() => notice = null);
                                    syncCamera();
                                  },
                                  child: const Text(
                                    'Réessayer',
                                    style: TextStyle(color: Colors.white),
                                  ),
                                ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                ],
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 10, 20, 8),
            child: Column(
              children: [
                Row(
                  children: [
                    if (!kIsWeb)
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => secondary(gallery: true),
                          icon: assetIcon('gallery'),
                          label: const Text('Galerie'),
                        ),
                      ),
                    if (!kIsWeb) const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => secondary(gallery: false),
                        icon: assetIcon('qr'),
                        label: const Text('Mon code QR'),
                      ),
                    ),
                  ],
                ),
                // The local demo code is not signed by the bank.
                if (_Live.of(context) == null)
                  TextButton(
                    onPressed: () => review(_merchantQr),
                    child: const Text(
                      'Essayer le QR de démo',
                      style: TextStyle(color: Colors.white),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    ),
  );
}

class _ScanLight extends StatefulWidget {
  const _ScanLight();
  @override
  State<_ScanLight> createState() => _ScanLightState();
}

class _ScanLightState extends State<_ScanLight>
    with SingleTickerProviderStateMixin {
  late final motion = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1600),
  );
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      motion.stop();
      motion.value = .5;
    } else if (!motion.isAnimating) {
      motion.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    motion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: motion,
    builder: (_, line) => Align(
      alignment: Alignment(
        0,
        1.65 * (Curves.easeInOut.transform(motion.value) - .5),
      ),
      child: line,
    ),
    child: Container(
      height: 2,
      margin: const EdgeInsets.symmetric(horizontal: 8),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          colors: [
            Colors.transparent,
            teal,
            Colors.white,
            teal,
            Colors.transparent,
          ],
        ),
      ),
    ),
  );
}

Widget detailRow(String label, String value) => Padding(
  padding: const EdgeInsets.symmetric(vertical: 12),
  child: Row(
    children: [
      Expanded(
        child: Text(label, style: const TextStyle(color: muted, fontSize: 13)),
      ),
      Flexible(
        flex: 2,
        child: Text(
          value,
          textAlign: TextAlign.end,
          style: const TextStyle(
            color: ink,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
    ],
  ),
);

class DemoReview extends StatefulWidget {
  const DemoReview({
    super.key,
    required this.title,
    required this.recipient,
    required this.amount,
    required this.icon,
    this.last,
  });
  final String title, recipient;
  final int amount;
  final IconData icon;
  final String? last;
  @override
  State<DemoReview> createState() => _DemoReviewState();
}

class _DemoReviewState extends State<DemoReview> {
  bool reading = false;
  String memo = '';
  bool get merchant => widget.last == null;

  Future<void> confirm() async {
    if (reading) return;
    // Connected payments go through `_IntentReview` (server pipeline); this
    // local preview must never report a success there.
    if (_Live.read(context) != null) return;
    HapticFeedback.selectionClick();
    setState(() => reading = true);
    await Future<void>.delayed(const Duration(milliseconds: 850));
    if (!mounted || ModalRoute.of(context)?.isCurrent != true) return;
    String? error;
    if (_DemoCases.enabled(context, DemoCase.offline)) {
      error = 'Vous êtes hors connexion.';
    } else if (_DemoCases.enabled(context, DemoCase.biometric)) {
      error = 'La vérification biométrique a été refusée.';
    } else if (_DemoCases.enabled(context, DemoCase.payment)) {
      error = 'Le paiement a été refusé.';
    }
    final item = error == null
        ? _DemoWalletScope.of(context).debit(
            amount: widget.amount,
            recipient: widget.recipient,
            merchant: merchant,
            memo: memo.trim(),
          )
        : null;
    if (item == null) {
      setState(() => reading = false);
      await info(
        context,
        'Opération impossible',
        error ?? 'Solde insuffisant.',
      );
      return;
    }
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(
        builder: (_) => _DemoSuccess(item: item, merchant: merchant),
      ),
      (route) => route.isFirst,
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      actions: const [beaHeaderLogo],
      centerTitle: true,
      title: Text(
        widget.title,
        style: const TextStyle(fontSize: 16, color: ink),
      ),
    ),
    body: SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 16, 24, 12),
        child: Column(
          children: [
            Expanded(
              child: ListView(
                children: [
                  panel(
                    Column(
                      children: [
                        if (merchant) ...[
                          roundIcon(widget.icon),
                          const SizedBox(height: 12),
                          caption('Marchand'),
                          const SizedBox(height: 4),
                          heading(widget.recipient, size: 22),
                          caption('Alimentation & Divers · Alger Centre'),
                          const SizedBox(height: 10),
                          const _Verified('Code QR vérifié'),
                          const SizedBox(height: 18),
                        ],
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(18),
                          decoration: BoxDecoration(
                            color: const Color(0xffeef4fa),
                            borderRadius: BorderRadius.circular(16),
                          ),
                          child: Column(
                            children: [
                              caption(merchant ? 'Montant' : 'Vous envoyez'),
                              const SizedBox(height: 6),
                              FittedBox(
                                child: heading(
                                  '${formatWholeAmount(widget.amount.toString())},00 DZD',
                                  size: 32,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 12),
                        if (!merchant) ...[
                          detailRow('Bénéficiaire', widget.recipient),
                          detailRow('Vers', 'Compte •••• ${widget.last}'),
                        ],
                        detailRow(
                          merchant ? 'Compte débité' : 'Depuis',
                          'Compte Courant •••• 1234',
                        ),
                        const Divider(height: 1),
                        if (merchant) ...[
                          const _PrivateBalanceLine('Solde'),
                          const Divider(height: 1),
                        ],
                        detailRow('Frais', '0,00 DZD'),
                        const Divider(height: 1),
                        detailRow(
                          merchant ? 'Terminal' : 'Exécution',
                          merchant ? 'TPE 0042-118' : 'Immédiate',
                        ),
                      ],
                    ),
                  ),
                  if (!merchant) ...[
                    const SizedBox(height: 18),
                    const Text('Motif (facultatif)'),
                    const SizedBox(height: 8),
                    TextField(
                      onChanged: (value) => memo = value,
                      decoration: const InputDecoration(
                        hintText: 'Ex. : Remboursement',
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
            Material(
              color: const Color(0xffeaf4f9),
              borderRadius: BorderRadius.circular(22),
              child: InkWell(
                borderRadius: BorderRadius.circular(22),
                onTap: reading ? null : confirm,
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(
                    vertical: 22,
                    horizontal: 20,
                  ),
                  child: Column(
                    children: [
                      FingerprintSweep(
                        active: reading,
                        color: teal,
                        child: CircleAvatar(
                          radius: 31,
                          backgroundColor: Colors.white,
                          child: assetIcon(
                            'fingerprint',
                            color: reading ? navy : teal,
                            size: 35,
                          ),
                        ),
                      ),
                      const SizedBox(height: 13),
                      Text(
                        reading
                            ? 'Lecture de l’empreinte…'
                            : merchant
                            ? 'Touchez pour confirmer avec votre empreinte'
                            : 'Touchez pour valider le virement',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                          color: navy,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            if (merchant)
              TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Annuler le paiement'),
              ),
          ],
        ),
      ),
    ),
  );
}

class _DemoSuccess extends StatelessWidget {
  const _DemoSuccess({
    required this.item,
    required this.merchant,
    this.receipt,
  });
  final Operation item;
  final bool merchant;

  /// Connected mode: the server receipt returned by the confirmation.
  final TransactionReceipt? receipt;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: DecoratedBox(
      decoration: const BoxDecoration(
        gradient: RadialGradient(
          center: Alignment.topCenter,
          radius: .85,
          colors: [Color(0xffe4f3fb), Colors.white],
        ),
      ),
      child: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(24, 4, 24, 16),
                children: [
                  const Align(
                    alignment: Alignment.centerRight,
                    child: BeaLogo(size: 36),
                  ),
                  Column(
                    children: [
                      const ApprovalSeal(size: 96, color: green),
                      const SizedBox(height: 20),
                      heading(
                        merchant ? 'Paiement réussi' : 'Virement réussi',
                        size: 26,
                      ),
                      const SizedBox(height: 22),
                      Reveal(
                        delay: const Duration(milliseconds: 90),
                        child: FittedBox(
                          child: heading('${item.amount} DZD', size: 36),
                        ),
                      ),
                      const SizedBox(height: 5),
                      caption(item.party),
                      const SizedBox(height: 12),
                      const _Verified('Opération effectuée'),
                    ],
                  ),
                  const SizedBox(height: 24),
                  Reveal(
                    delay: const Duration(milliseconds: 160),
                    child: panel(
                      Column(
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: detailRow('Référence', item.reference),
                              ),
                              _CopyReference(item.reference),
                            ],
                          ),
                          const Divider(height: 1),
                          if (receipt case final r?) ...[
                            detailRow(
                              merchant ? 'Marchand' : 'Bénéficiaire',
                              r.payeeDisplay,
                            ),
                            const Divider(height: 1),
                            detailRow(
                              'Date et heure',
                              '${formatDate(item.date ?? r.createdAt.toLocal())} · ${item.time}',
                            ),
                            if (r.note != null) ...[
                              const Divider(height: 1),
                              detailRow('Motif', r.note!),
                            ],
                            if (r.balanceAfter != null) ...[
                              const Divider(height: 1),
                              _PrivateDetailRow(
                                'Solde après opération',
                                '${formatDecimalAmount(r.balanceAfter!)} ${r.currency}',
                              ),
                            ],
                          ] else
                            detailRow(
                              'Compte débité',
                              'Compte Courant •••• 1234',
                            ),
                        ],
                      ),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 18,
                        vertical: 6,
                      ),
                    ),
                  ),
                  if (receipt?.security case final security?) ...[
                    const SizedBox(height: 16),
                    Reveal(
                      delay: const Duration(milliseconds: 220),
                      child: _SecuritySection(security),
                    ),
                  ],
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 8, 24, 18),
              child: Column(
                children: [
                  FilledButton.icon(
                    onPressed: () => showReceipt(
                      context,
                      item,
                      receipt: receipt == null ? null : Future.value(receipt),
                    ),
                    icon: const Icon(Icons.receipt_long_outlined, size: 18),
                    label: const Text('Voir le reçu'),
                  ),
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: () =>
                        Navigator.popUntil(context, (route) => route.isFirst),
                    child: const Text('Retour à l’accueil'),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class _CopyReference extends StatelessWidget {
  const _CopyReference(this.reference);
  final String reference;
  @override
  Widget build(BuildContext context) => IconButton(
    tooltip: 'Copier la référence',
    icon: const Icon(Icons.copy_outlined, size: 16),
    onPressed: () async {
      await Clipboard.setData(ClipboardData(text: reference));
      if (context.mounted) message(context, 'Référence copiée');
    },
  );
}

class _Verified extends StatelessWidget {
  const _Verified(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
    decoration: BoxDecoration(
      color: const Color(0xffe8f6ef),
      borderRadius: BorderRadius.circular(30),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(Icons.verified_user_outlined, size: 13, color: green),
        const SizedBox(width: 5),
        Text(
          text,
          style: const TextStyle(
            color: green,
            fontSize: 11,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    ),
  );
}

/// [receipt] (connected mode) adds the server's "Sécurité de l’opération"
/// section, which only the payer receives.
Future<void> showReceipt(
  BuildContext context,
  Operation item, {
  Future<TransactionReceipt>? receipt,
}) {
  final reference = item.reference;
  final fields = [
    ('Type', item.type),
    (item.incoming ? 'Émetteur' : 'Bénéficiaire', item.party),
    ('Compte', 'Compte Courant •••• 1234'),
    (
      'Date et heure',
      item.date != null
          ? '${formatDate(item.date!)} · ${item.time}'
          : '${item.novemberDay} nov. 2025 · ${item.time}',
    ),
    ('Référence', reference),
    ('Frais', '0,00 DZD'),
    if (item.memo.isNotEmpty) ('Motif', item.memo),
  ];
  Future<Uint8List> document() async {
    final doc = pdf.Document(title: 'Reçu de démonstration BEA – $reference');
    final font = pdf.Font.ttf(
      await rootBundle.load('assets/fonts/PlusJakartaSans.ttf'),
    );
    final logo = await rootBundle.loadString(BeaLogo.asset);
    final navyInk = PdfColor.fromInt(0xff063b70);
    doc.addPage(
      pdf.MultiPage(
        theme: pdf.ThemeData.withFont(base: font, bold: font),
        build: (_) => [
          pdf.SvgImage(svg: logo, width: 44, height: 44),
          pdf.SizedBox(height: 28),
          pdf.Text(
            'Reçu de démonstration',
            style: pdf.TextStyle(fontSize: 22, color: navyInk),
          ),
          pdf.SizedBox(height: 12),
          pdf.Text(item.name),
          pdf.SizedBox(height: 4),
          pdf.Text(
            item.total,
            style: pdf.TextStyle(fontSize: 27, color: navyInk),
          ),
          pdf.SizedBox(height: 18),
          pdf.Divider(),
          for (final (label, value) in fields)
            pdf.Padding(
              padding: const pdf.EdgeInsets.symmetric(vertical: 8),
              child: pdf.Row(
                crossAxisAlignment: pdf.CrossAxisAlignment.start,
                children: [
                  pdf.Expanded(child: pdf.Text(label)),
                  pdf.Expanded(
                    flex: 2,
                    child: pdf.Text(value, textAlign: pdf.TextAlign.right),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
    return doc.save();
  }

  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    sheetAnimationStyle: MediaQuery.disableAnimationsOf(context)
        ? AnimationStyle.noAnimation
        : const AnimationStyle(
            duration: Duration(milliseconds: 320),
            reverseDuration: Duration(milliseconds: 220),
          ),
    backgroundColor: Colors.white,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(32)),
    ),
    builder: (sheet) => SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const BeaLogo(size: 44),
                IconButton(
                  tooltip: 'Fermer',
                  onPressed: () => Navigator.pop(sheet),
                  icon: const Icon(Icons.close, size: 18),
                ),
              ],
            ),
            const SizedBox(height: 18),
            roundIcon(item.icon, color: item.incoming ? green : navy),
            const SizedBox(height: 12),
            caption(item.name),
            const SizedBox(height: 7),
            BalanceReveal(
              value: item.reference,
              child: FittedBox(child: heading(item.total, size: 30)),
            ),
            const SizedBox(height: 12),
            const _Verified('Opération effectuée'),
            const SizedBox(height: 16),
            const Divider(),
            for (final (label, value) in fields)
              if (label == 'Référence')
                Row(
                  children: [
                    Expanded(child: detailRow(label, value)),
                    _CopyReference(value),
                  ],
                )
              else
                detailRow(label, value),
            if (item.balanceAfter case final balance?)
              _PrivateDetailRow(
                'Solde après opération',
                '${formatDecimalAmount(balance)} DZD',
              ),
            if (receipt != null)
              FutureBuilder<TransactionReceipt>(
                future: receipt,
                builder: (_, snapshot) => switch (snapshot) {
                  AsyncSnapshot(:final data?) when data.security != null =>
                    Padding(
                      padding: const EdgeInsets.only(top: 12),
                      child: _SecuritySection(data.security!),
                    ),
                  AsyncSnapshot(hasError: true) => Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: caption(
                      'Détails de sécurité indisponibles pour le moment.',
                    ),
                  ),
                  AsyncSnapshot(connectionState: ConnectionState.done) =>
                    item.incoming
                        ? Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: caption(
                              'Les contrôles de sécurité sont visibles par l’émetteur uniquement.',
                            ),
                          )
                        : const SizedBox.shrink(),
                  _ => const Padding(
                    padding: EdgeInsets.all(12),
                    child: LinearProgressIndicator(color: teal),
                  ),
                },
              ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () async {
                      try {
                        final android =
                            !kIsWeb &&
                            defaultTargetPlatform == TargetPlatform.android;
                        final save = android
                            ? FileSaver.instance.saveToDownloads
                            : FileSaver.instance.saveFile;
                        await save(
                          name: reference,
                          bytes: await document(),
                          fileExtension: 'pdf',
                          mimeType: MimeType.pdf,
                        );
                        if (sheet.mounted) {
                          message(
                            sheet,
                            android
                                ? 'Reçu enregistré dans Téléchargements'
                                : 'Reçu enregistré',
                          );
                        }
                      } catch (_) {
                        if (sheet.mounted) {
                          message(sheet, 'Enregistrement indisponible');
                        }
                      }
                    },
                    icon: const Icon(Icons.download_outlined, size: 16),
                    label: const Text('Télécharger'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton.icon(
                    onPressed: () async {
                      try {
                        final bytes = await document();
                        if (!sheet.mounted) return;
                        final box = sheet.findRenderObject() as RenderBox;
                        await SharePlus.instance.share(
                          ShareParams(
                            subject: 'Reçu de démonstration BEA · $reference',
                            files: [
                              XFile.fromData(
                                bytes,
                                mimeType: 'application/pdf',
                              ),
                            ],
                            fileNameOverrides: ['$reference.pdf'],
                            sharePositionOrigin:
                                box.localToGlobal(Offset.zero) & box.size,
                          ),
                        );
                      } catch (_) {
                        if (sheet.mounted) {
                          message(
                            sheet,
                            'Partage indisponible. Vous pouvez télécharger le reçu.',
                          );
                        }
                      }
                    },
                    icon: const Icon(Icons.share_outlined, size: 16),
                    label: const Text('Partager'),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    ),
  );
}
