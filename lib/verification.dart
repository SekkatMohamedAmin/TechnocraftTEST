part of 'main.dart';

/// Corner guides used around document previews.
class ScanFrame extends CustomPainter {
  const ScanFrame(this.color, {this.radius = 14, this.arm = 38});
  final Color color;
  final double radius, arm;
  @override
  void paint(Canvas canvas, Size size) {
    final pen = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3;
    for (final flipX in [false, true]) {
      for (final flipY in [false, true]) {
        canvas.save();
        canvas.translate(flipX ? size.width : 0, flipY ? size.height : 0);
        canvas.scale(flipX ? -1 : 1, flipY ? -1 : 1);
        canvas.drawPath(
          Path()
            ..moveTo(2, arm)
            ..lineTo(2, radius)
            ..quadraticBezierTo(2, 2, radius, 2)
            ..lineTo(arm, 2),
          pen,
        );
        canvas.restore();
      }
    }
  }

  @override
  bool shouldRepaint(ScanFrame old) =>
      old.color != color || old.radius != radius || old.arm != arm;
}

class DocumentCapture extends StatelessWidget {
  const DocumentCapture({
    super.key,
    required this.captures,
    required this.passport,
    required this.onSelect,
    this.pendingUpload = false,
    this.frontPhoto,
    this.backPhoto,
    this.passportPhoto,
  });
  final int captures;
  final bool passport;
  final bool pendingUpload;
  final ValueChanged<bool> onSelect;
  final Uint8List? frontPhoto;
  final Uint8List? backPhoto;
  final Uint8List? passportPhoto;
  @override
  Widget build(BuildContext context) {
    final complete = !pendingUpload && captures >= (passport ? 1 : 2);
    final capturedPhoto = passport
        ? passportPhoto
        : captures >= 2
        ? backPhoto
        : captures == 1
        ? frontPhoto
        : null;
    final sampleAsset = passport
        ? 'assets/passport_sample.png'
        : captures > 0
        ? 'assets/id_verso_sample.png'
        : 'assets/id_recto_sample.png';
    final currentSide = passport
        ? captures > 0
              ? 'PAGE IDENTITÉ CAPTURÉE'
              : 'PAGE IDENTITÉ'
        : captures >= 2
        ? 'VERSO CAPTURÉ'
        : captures == 1
        ? 'RECTO CAPTURÉ'
        : 'RECTO';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        heading(
          pendingUpload
              ? 'Photo capturée'
              : complete
              ? 'Document prêt à vérifier'
              : passport
              ? 'Scannez votre passeport'
              : captures == 0
              ? 'Scannez le recto de votre pièce'
              : 'Scannez le verso de votre pièce',
          size: 22,
        ),
        const SizedBox(height: 8),
        caption(
          passport
              ? 'Capturez la page avec votre photo et les lignes de lecture en bas.'
              : 'Capturez le recto puis le verso de votre carte, en direct dans l’app.',
        ),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(4),
          decoration: BoxDecoration(
            color: paper,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              for (final (v, label) in const [
                (false, 'Carte nationale'),
                (true, 'Passeport'),
              ])
                Expanded(
                  child: Material(
                    color: v == passport ? Colors.white : Colors.transparent,
                    borderRadius: BorderRadius.circular(12),
                    child: InkWell(
                      onTap: () => onSelect(v),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 11),
                        child: Text(
                          label,
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: v == passport ? navy : muted,
                            fontWeight: FontWeight.w600,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            color: navy,
            borderRadius: BorderRadius.circular(22),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(
                    Icons.document_scanner_outlined,
                    color: teal,
                    size: 20,
                  ),
                  const SizedBox(width: 9),
                  Expanded(
                    child: Text(
                      passport
                          ? 'PASSEPORT ALGÉRIEN'
                          : 'CARTE NATIONALE D’IDENTITÉ',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 11,
                        letterSpacing: .7,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  Text(
                    currentSide,
                    style: const TextStyle(
                      color: Colors.white70,
                      fontSize: 10,
                      letterSpacing: .8,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),
              CustomPaint(
                foregroundPainter: const ScanFrame(teal, arm: 26),
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: AspectRatio(
                    aspectRatio: 1.586,
                    child: Container(
                      decoration: BoxDecoration(
                        color: const Color(0xffeaf0eb),
                        borderRadius: BorderRadius.circular(13),
                        border: Border.all(color: Colors.white24),
                      ),
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(12),
                        child: capturedPhoto == null
                            ? Image.asset(
                                sampleAsset,
                                fit: BoxFit.contain,
                                filterQuality: FilterQuality.high,
                                semanticLabel: passport
                                    ? 'Exemple de page d’identité de passeport'
                                    : captures > 0
                                    ? 'Exemple du verso de la carte d’identité'
                                    : 'Exemple du recto de la carte d’identité',
                              )
                            : Image.memory(
                                capturedPhoto,
                                fit: BoxFit.contain,
                                filterQuality: FilterQuality.high,
                                semanticLabel: passport
                                    ? 'Page d’identité du passeport capturée'
                                    : captures >= 2
                                    ? 'Verso de la carte d’identité capturé'
                                    : 'Recto de la carte d’identité capturé',
                              ),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 14),
              Text(
                pendingUpload
                    ? 'Cette photo doit être transmise pour continuer.'
                    : passport
                    ? captures > 0
                          ? 'Page du passeport enregistrée.'
                          : 'Placez la page d’identité du passeport dans le cadre.'
                    : captures == 1
                    ? 'Recto enregistré. Capturez maintenant le verso.'
                    : 'Les deux côtés de la carte sont requis : recto et verso.',
                style: const TextStyle(
                  color: Colors.white70,
                  fontSize: 12,
                  height: 1.35,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            for (final (idx, label, photo) in [
              (
                0,
                passport ? 'Page identité' : 'Recto',
                passport ? passportPhoto : frontPhoto,
              ),
              if (!passport) (1, 'Verso', backPhoto),
            ])
              Expanded(
                child: Padding(
                  padding: EdgeInsets.only(
                    left: idx == 1 ? 6 : 0,
                    right: idx == 0 && !passport ? 6 : 0,
                  ),
                  child: panel(
                    Row(
                      children: [
                        if (photo != null)
                          ClipRRect(
                            borderRadius: BorderRadius.circular(6),
                            child: Image.memory(
                              photo,
                              width: 32,
                              height: 32,
                              fit: BoxFit.cover,
                              semanticLabel: '$label capturé',
                            ),
                          )
                        else
                          Icon(
                            captures > idx
                                ? Icons.check_circle_outline
                                : Icons.badge_outlined,
                            color: captures > idx ? green : muted,
                            size: 18,
                          ),
                        const SizedBox(width: 9),
                        Flexible(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(label),
                              Text(
                                captures > idx ? 'Capturé' : 'En attente',
                                style: const TextStyle(
                                  color: muted,
                                  fontSize: 11,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    padding: const EdgeInsets.all(12),
                  ),
                ),
              ),
          ],
        ),
        const SizedBox(height: 16),
        const Wrap(
          spacing: 13,
          children: [
            Text(
              '☼  Bon éclairage',
              style: TextStyle(fontSize: 11, color: muted),
            ),
            Text(
              '◌  Sans reflets',
              style: TextStyle(fontSize: 11, color: muted),
            ),
            Text(
              '⌗  Carte entière',
              style: TextStyle(fontSize: 11, color: muted),
            ),
          ],
        ),
      ],
    );
  }
}

class BiometricVerification extends StatelessWidget {
  const BiometricVerification({
    super.key,
    this.kycSessionId,
    this.personalInformation = const {},
  });

  /// Connected mode only: the KYC session holding the uploaded documents.
  final String? kycSessionId;
  final Map<String, String> personalInformation;

  @override
  Widget build(BuildContext context) => _Live.of(context) != null
      // Connected: server head-turn challenge instead of the local selfie.
      ? _ConnectedBiometric(
          sessionId: kycSessionId,
          personalInformation: personalInformation,
        )
      : selfie(context);

  Widget selfie(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      actions: const [beaHeaderLogo],
      centerTitle: true,
      title: const Text(
        'Vérification biométrique',
        style: TextStyle(fontSize: 16, color: ink),
      ),
    ),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          const LinearProgressIndicator(value: 1, color: teal),
          const SizedBox(height: 22),
          eyebrow('ÉTAPE 5 SUR 5'),
          const SizedBox(height: 10),
          heading('Prenez un selfie'),
          const SizedBox(height: 8),
          caption('Placez votre visage au centre et regardez la caméra avant.'),
          const SizedBox(height: 24),
          Container(
            height: 235,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: navy,
              borderRadius: BorderRadius.circular(26),
            ),
            child: IconArrival(
              child: CustomPaint(
                foregroundPainter: const ScanFrame(teal, arm: 25),
                child: Padding(
                  padding: const EdgeInsets.all(26),
                  child: assetIcon('portrait', size: 88, color: Colors.white),
                ),
              ),
            ),
          ),
          const SizedBox(height: 18),
          caption(
            'Démonstration sur cet appareil. La vérification d’identité par le service bancaire nécessite le parcours connecté.',
          ),
          const SizedBox(height: 24),
          FilledButton.icon(
            icon: assetIcon('camera', color: Colors.white),
            label: const Text('Ouvrir la caméra avant'),
            onPressed: () async {
              final accepted = await open<Uint8List>(
                context,
                const _PhotoCapture(title: 'Selfie', selfie: true),
              );
              if (!context.mounted || accepted == null) return;
              if (_DemoCases.enabled(context, DemoCase.biometric)) {
                await info(
                  context,
                  'Vérification de démonstration refusée',
                  'Réessayez le parcours.',
                );
                return;
              }
              Navigator.pushReplacement(
                context,
                MaterialPageRoute(builder: (_) => const AccountReady()),
              );
            },
          ),
        ],
      ),
    ),
  );
}

class AddressVerificationScreen extends StatefulWidget {
  const AddressVerificationScreen({
    super.key,
    this.kycSessionId,
    this.personalInformation = const {},
    this.readAnyFields = false,
  });

  final String? kycSessionId;
  final Map<String, String> personalInformation;
  final bool readAnyFields;

  @override
  State<AddressVerificationScreen> createState() =>
      _AddressVerificationScreenState();
}

class _AddressVerificationScreenState extends State<AddressVerificationScreen> {
  final _formKey = GlobalKey<FormState>();
  final _edited = <String, String>{};
  bool _working = false;

  Future<void> _confirmAddress() async {
    if (_working || !_formKey.currentState!.validate()) return;
    _formKey.currentState!.save();
    FocusManager.instance.primaryFocus?.unfocus();
    setState(() => _working = true);
    try {
      final restart = await open<bool>(
        context,
        BiometricVerification(
          kycSessionId: widget.kycSessionId,
          personalInformation: {
            ...widget.personalInformation,
            ..._edited,
            'country': 'DZ',
          }..removeWhere((_, value) => value.isEmpty),
        ),
      );
      if (mounted && restart == true) Navigator.pop(context, true);
    } finally {
      if (mounted) setState(() => _working = false);
    }
  }

  Widget _field(
    String key,
    String label, {
    bool required = false,
    TextInputType? keyboard,
    IconData? icon,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: TextFormField(
        key: ValueKey(key),
        initialValue: widget.personalInformation[key] ?? '',
        keyboardType: keyboard,
        textInputAction: TextInputAction.next,
        decoration: InputDecoration(
          labelText: label,
          prefixIcon: icon == null ? null : Icon(icon),
        ),
        onSaved: (value) => _edited[key] = value?.trim() ?? '',
        validator: (value) {
          if (required) return _required(value);
          if (key == 'postal_code' &&
              value!.trim().isNotEmpty &&
              !RegExp(r'^\d{5}$').hasMatch(value.trim())) {
            return 'Saisissez un code postal à 5 chiffres.';
          }
          return null;
        },
      ),
    );
  }

  String? _required(String? value) =>
      value?.trim().isNotEmpty == true ? null : 'Ce champ est obligatoire.';

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      actions: const [beaHeaderLogo],
      centerTitle: true,
      title: const Text(
        'Vérification de l’adresse',
        style: TextStyle(fontSize: 16, color: ink),
      ),
      leading: BackButton(
        onPressed: _working ? null : () => Navigator.pop(context),
      ),
    ),
    body: SafeArea(
      child: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 14, 24, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const LinearProgressIndicator(value: 0.8, color: teal),
              const SizedBox(height: 22),
              eyebrow('ÉTAPE 4 SUR 5'),
              const SizedBox(height: 10),
              heading('Confirmez votre adresse de résidence'),
              const SizedBox(height: 8),
              caption(
                widget.readAnyFields
                    ? 'Vérifiez les informations lues sur votre pièce et complétez les champs manquants.'
                    : 'La lecture automatique n’a identifié aucun champ. Vérifiez vos informations et complétez votre adresse.',
              ),
              const SizedBox(height: 22),
              _field(
                'address_line',
                'Numéro et rue',
                required: true,
                keyboard: TextInputType.streetAddress,
                icon: Icons.home_outlined,
              ),
              _field(
                'commune',
                'Commune',
                required: true,
                icon: Icons.location_city_outlined,
              ),
              _field(
                'wilaya',
                'Wilaya',
                required: true,
                icon: Icons.map_outlined,
              ),
              _field(
                'postal_code',
                'Code postal (facultatif)',
                keyboard: TextInputType.number,
              ),
              const SizedBox(height: 8),
              heading('Informations de la pièce', size: 19),
              const SizedBox(height: 14),
              _field('last_name', 'Nom', required: true),
              _field('first_name', 'Prénom', required: true),
              ExpansionTile(
                title: const Text('Autres informations de la pièce'),
                tilePadding: EdgeInsets.zero,
                maintainState: true,
                initiallyExpanded: cardIdentityLabels.keys
                    .skip(2)
                    .any(widget.personalInformation.containsKey),
                children: [
                  for (final entry in cardIdentityLabels.entries.skip(2))
                    _field(entry.key, entry.value),
                ],
              ),
              const SizedBox(height: 18),
              FilledButton.icon(
                onPressed: _working ? null : _confirmAddress,
                icon: _working
                    ? const SizedBox.square(
                        dimension: 18,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Icon(Icons.check),
                label: Text('Confirmer et continuer'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

class AccountReady extends StatelessWidget {
  const AccountReady({
    super.key,
    this.dossierId,
    this.enrolled = false,
    this.customerNumber,
  });

  /// Set in connected mode with the server's `dossier_id`.
  final String? dossierId;
  final bool enrolled;
  final String? customerNumber;
  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 16, 24, 24),
        child: Column(
          children: [
            Expanded(
              child: ListView(
                children: [
                  const Align(
                    alignment: Alignment.centerRight,
                    child: BeaLogo(size: 36, heroTag: beaBrandHeroTag),
                  ),
                  const Center(child: ApprovalSeal(size: 124, color: green)),
                  const SizedBox(height: 22),
                  Reveal(
                    delay: const Duration(milliseconds: 100),
                    child: Center(
                      child: heading('Votre compte est prêt', size: 28),
                    ),
                  ),
                  const SizedBox(height: 12),
                  Reveal(
                    delay: const Duration(milliseconds: 150),
                    child: Text(
                      dossierId == null
                          ? 'Bienvenue chez BEA. Votre parcours de démonstration est terminé. Découvrez votre compte de démonstration.'
                          : enrolled
                          ? 'Dossier $dossierId soumis.${customerNumber != null ? ' Numéro client : $customerNumber.' : ''} Votre visage est enrôlé : chaque paiement sera confirmé par un défi vidéo.'
                          : 'Dossier $dossierId soumis.${customerNumber != null ? ' Numéro client : $customerNumber.' : ''} Le serveur n’a pas confirmé l’enrôlement biométrique.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: muted,
                        fontSize: 14,
                        height: 1.625,
                      ),
                    ),
                  ),
                  const SizedBox(height: 24),
                  panel(
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            eyebrow('COMPTE COURANT'),
                            const _Verified('Actif'),
                          ],
                        ),
                        const SizedBox(height: 14),
                        if (dossierId != null)
                          caption(
                            'Portefeuille simulé · serveur de développement',
                          )
                        else ...[
                          heading('Ahmed Benali', size: 18),
                          const SizedBox(height: 8),
                          caption('RIP 002 00012 0001234567 89'),
                          caption('Agence Alger — Didouche Mourad'),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: paper,
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Column(
                      children: [
                        for (final step in [
                          'Informations personnelles',
                          dossierId == null
                              ? 'Numéro de mobile'
                              : 'Numéro de mobile (code simulé)',
                          'Pièce d’identité',
                          'Biométrie & vivacité',
                          'Adresse de résidence',
                        ])
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 9),
                            child: Row(
                              children: [
                                Expanded(child: Text(step)),
                                const Icon(
                                  Icons.check_circle,
                                  color: green,
                                  size: 23,
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            FilledButton(
              onPressed: () => enterBank(context),
              child: const Text('Accéder à mon espace  →'),
            ),
          ],
        ),
      ),
    ),
  );
}
