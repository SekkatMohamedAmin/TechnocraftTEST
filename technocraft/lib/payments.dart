part of 'main.dart';

class QrPayment extends StatefulWidget {
  const QrPayment({super.key});
  @override
  State<QrPayment> createState() => _QrPaymentState();
}

class _QrPaymentState extends State<QrPayment> {
  bool ready = false, torch = false;
  Timer? scan;
  @override
  void initState() {
    super.initState();
    start();
  }

  void start() {
    scan?.cancel();
    scan = Timer(const Duration(milliseconds: 1100), () {
      setState(() => ready = true);
      scan = Timer(const Duration(seconds: 3), review);
    });
  }

  void review() {
    scan?.cancel();
    if (_DemoCases.enabled(context, DemoCase.camera) ||
        _DemoCases.enabled(context, DemoCase.qr)) {
      info(
        context,
        'Scanner indisponible',
        _DemoCases.enabled(context, DemoCase.camera)
            ? 'Accès à la caméra refusé.'
            : 'Ce code QR est invalide.',
      );
      return;
    }
    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => const DemoReview(
          title: 'Paiement par QR',
          recipient: 'Supermarché El Amir',
          amount: '2 500,00 DZD',
          icon: Icons.storefront_outlined,
        ),
      ),
    );
  }

  Future<void> myCode() async {
    scan?.cancel();
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (_) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              heading('Mon code QR'),
              const SizedBox(height: 18),
              QrImageView(data: 'BEA-DEMO:ACCOUNT:1234', size: 195),
              const SizedBox(height: 12),
              caption('Compte Courant •••• 1234'),
            ],
          ),
        ),
      ),
    );
    if (mounted) start();
  }

  @override
  void dispose() {
    scan?.cancel();
    super.dispose();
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
        IconButton(
          onPressed: () => setState(() => torch = !torch),
          tooltip: torch ? 'Éteindre la lampe' : 'Allumer la lampe',
          icon: Icon(torch ? Icons.light_mode : Icons.light_mode_outlined),
        ),
      ],
    ),
    body: Stack(
      fit: StackFit.expand,
      children: [
        if (ready)
          Image.asset(
            'assets/store.jpg',
            fit: BoxFit.cover,
            color: Colors.black.withValues(alpha: torch ? .28 : .6),
            colorBlendMode: BlendMode.darken,
          ),
        SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(24, 12, 24, 24),
            child: Column(
              children: [
                Expanded(
                  child: Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        SizedBox.square(
                          dimension: 250,
                          child: CustomPaint(
                            foregroundPainter: const ScanFrame(
                              teal,
                              arm: 54,
                              radius: 30,
                            ),
                            child: Center(
                              child: ready
                                  ? Container(
                                      padding: const EdgeInsets.all(8),
                                      color: Colors.white,
                                      child: QrImageView(
                                        data: 'BEA-DEMO:EL-AMIR:2500',
                                        size: 115,
                                      ),
                                    )
                                  : const Column(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        CircularProgressIndicator(
                                          strokeWidth: 2,
                                          color: teal,
                                        ),
                                        SizedBox(height: 12),
                                        Text(
                                          'Activation de la caméra…',
                                          style: TextStyle(
                                            color: Colors.white70,
                                          ),
                                        ),
                                      ],
                                    ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 28),
                        Text(
                          ready
                              ? 'Placez le QR code dans le cadre'
                              : 'Préparation du scanner',
                          style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 6),
                        const Text(
                          'Compatible avec les QR codes CIB et BEA',
                          style: TextStyle(color: Colors.white70, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                ),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.white12,
                        ),
                        onPressed: review,
                        icon: const Icon(Icons.image_outlined),
                        label: const Text('Galerie'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: FilledButton.icon(
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.white,
                          foregroundColor: navy,
                        ),
                        onPressed: myCode,
                        icon: const Icon(Icons.qr_code),
                        label: const Text('Mon code QR'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ],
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

class DemoReview extends StatelessWidget {
  const DemoReview({
    super.key,
    required this.title,
    required this.recipient,
    required this.amount,
    required this.icon,
    this.last,
  });
  final String title, recipient, amount;
  final IconData icon;
  final String? last;
  bool get merchant => last == null;
  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      centerTitle: true,
      title: Text(title, style: const TextStyle(fontSize: 16, color: ink)),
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
                          roundIcon(icon),
                          const SizedBox(height: 12),
                          caption('Marchand'),
                          const SizedBox(height: 4),
                          heading(recipient, size: 22),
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
                              FittedBox(child: heading(amount, size: 32)),
                            ],
                          ),
                        ),
                        const SizedBox(height: 12),
                        if (!merchant) ...[
                          detailRow('Bénéficiaire', recipient),
                          detailRow('Vers', 'Compte •••• $last'),
                        ],
                        detailRow(
                          merchant ? 'Compte débité' : 'Depuis',
                          'Compte Courant •••• 1234',
                        ),
                        const Divider(height: 1),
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
                    const TextField(
                      decoration: InputDecoration(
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
                onTap: () async {
                  if (_DemoCases.enabled(context, DemoCase.biometric) ||
                      _DemoCases.enabled(context, DemoCase.payment) ||
                      _DemoCases.enabled(context, DemoCase.offline)) {
                    await info(
                      context,
                      'Opération impossible',
                      _DemoCases.enabled(context, DemoCase.offline)
                          ? 'Vous êtes hors connexion.'
                          : _DemoCases.enabled(context, DemoCase.biometric)
                          ? 'La vérification biométrique a été refusée.'
                          : 'Le paiement a été refusé.',
                    );
                    return;
                  }
                  await showModalBottomSheet<void>(
                    context: context,
                    showDragHandle: true,
                    builder: (sheet) => SafeArea(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            roundIcon(Icons.check, color: green),
                            const SizedBox(height: 12),
                            heading(
                              merchant
                                  ? 'Paiement effectué'
                                  : 'Virement effectué',
                            ),
                            const SizedBox(height: 6),
                            caption('Simulation · $recipient'),
                            const SizedBox(height: 12),
                            heading(amount),
                            const SizedBox(height: 20),
                            FilledButton(
                              onPressed: () => Navigator.pop(sheet),
                              child: const Text('Terminer'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                  if (context.mounted) {
                    Navigator.popUntil(context, (route) => route.isFirst);
                  }
                },
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(
                    vertical: 22,
                    horizontal: 20,
                  ),
                  child: Column(
                    children: [
                      const CircleAvatar(
                        radius: 31,
                        backgroundColor: Colors.white,
                        child: Icon(Icons.fingerprint, color: teal, size: 35),
                      ),
                      const SizedBox(height: 13),
                      Text(
                        merchant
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

Future<void> showReceipt(BuildContext context, Operation item) {
  const data = [
    ('Virement émis', 'Amine Bouzid', 27, 'VIR-2511-7730-0412'),
    ('Virement reçu', 'Sonatrach SPA', 27, 'SAL-2511-0094-1188'),
    ('Paiement marchand', 'Café Le Milk Bar', 26, 'QRP-2511-3301-5520'),
    ('Paiement de facture', 'Sonelgaz Distribution', 26, 'FAC-2511-6621-0071'),
    ('Retrait d’espèces', 'DAB BEA 0418', 24, 'DAB-2511-0418-7712'),
    ('Virement reçu', 'Yasmine Kaci', 24, 'VIR-2511-5106-2209'),
    ('Paiement de facture', 'Djezzy', 22, 'REC-2511-9930-1044'),
  ];
  final (type, party, day, reference) = data[transactions.indexOf(item)];
  final fields = [
    ('Type', type),
    (item.incoming ? 'Émetteur' : 'Bénéficiaire', party),
    ('Compte', 'Compte Courant •••• 1234'),
    ('Date et heure', '$day nov. 2025 · ${item.time}'),
    ('Référence', reference),
    ('Frais', '0,00 DZD'),
  ];
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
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
                Image.asset('assets/bea-mark.png', width: 68),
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
            FittedBox(child: heading(item.total, size: 30)),
            const SizedBox(height: 12),
            const _Verified('Opération effectuée'),
            const SizedBox(height: 16),
            const Divider(),
            for (final (label, value) in fields)
              if (label == 'Référence')
                InkWell(
                  onTap: () {
                    Clipboard.setData(ClipboardData(text: value));
                    message(sheet, 'Référence copiée');
                  },
                  child: detailRow(label, '$value  ⧉'),
                )
              else
                detailRow(label, value),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () async {
                      try {
                        final doc = pdf.Document();
                        doc.addPage(
                          pdf.Page(
                            build: (_) => pdf.Column(
                              crossAxisAlignment: pdf.CrossAxisAlignment.start,
                              children: [
                                pdf.Text('BEA Mobile - Reçu de démonstration'),
                                pdf.SizedBox(height: 18),
                                pdf.Text(item.name),
                                pdf.Text(item.total.replaceAll('−', '-')),
                                for (final (label, value) in fields)
                                  pdf.Padding(
                                    padding: const pdf.EdgeInsets.only(top: 9),
                                    child: pdf.Text(
                                      '$label : ${value.replaceAll('••••', '****')}',
                                    ),
                                  ),
                              ],
                            ),
                          ),
                        );
                        await FileSaver.instance.saveFile(
                          name: reference,
                          bytes: await doc.save(),
                          fileExtension: 'pdf',
                          mimeType: MimeType.pdf,
                        );
                        if (sheet.mounted) message(sheet, 'Reçu enregistré');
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
                      final box = sheet.findRenderObject() as RenderBox;
                      await SharePlus.instance.share(
                        ShareParams(
                          text:
                              'Reçu de démonstration BEA\n${item.name}\n${item.total}\n$reference',
                          sharePositionOrigin:
                              box.localToGlobal(Offset.zero) & box.size,
                        ),
                      );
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
