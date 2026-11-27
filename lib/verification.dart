part of 'main.dart';

/// Corner guides used by the simulated camera previews.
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
  });
  final int captures;
  final bool passport;
  final ValueChanged<bool> onSelect;
  @override
  Widget build(BuildContext context) {
    final back = captures > 0 && !passport;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        heading(
          'Scannez le ${back ? "verso" : "recto"} de votre pièce',
          size: 22,
        ),
        const SizedBox(height: 8),
        caption(
          'Placez le document dans le cadre. La capture est analysée automatiquement.',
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
          padding: const EdgeInsets.fromLTRB(18, 14, 18, 22),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(24),
            gradient: const LinearGradient(
              colors: [navy, Color(0xff091f39)],
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
            ),
          ),
          child: Column(
            children: [
              Text(
                back ? 'VERSO' : 'RECTO',
                style: const TextStyle(
                  color: Colors.white70,
                  fontSize: 11,
                  letterSpacing: 1.3,
                  fontWeight: FontWeight.w700,
                ),
              ),
              CustomPaint(
                foregroundPainter: const ScanFrame(teal, arm: 28),
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: AspectRatio(
                    aspectRatio: 1.586,
                    child: Container(
                      padding: const EdgeInsets.all(15),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(15),
                        gradient: const LinearGradient(
                          colors: [Color(0xffedf2ea), Color(0xffdce8ea)],
                        ),
                      ),
                      child: Stack(
                        children: [
                          Positioned(
                            right: -16,
                            bottom: -10,
                            child: Image.asset(
                              'assets/emblem.png',
                              height: 108,
                              opacity: const AlwaysStoppedAnimation(.07),
                            ),
                          ),
                          Column(
                            children: [
                              const FittedBox(
                                child: Text(
                                  'RÉPUBLIQUE ALGÉRIENNE DÉMOCRATIQUE ET POPULAIRE',
                                  style: TextStyle(
                                    fontSize: 6,
                                    letterSpacing: .6,
                                  ),
                                ),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                passport
                                    ? 'PASSEPORT'
                                    : 'CARTE NATIONALE D’IDENTITÉ',
                                style: const TextStyle(
                                  fontSize: 9,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: .7,
                                ),
                              ),
                              const SizedBox(height: 9),
                              Expanded(
                                child: Row(
                                  children: [
                                    if (!back)
                                      ClipRRect(
                                        borderRadius: BorderRadius.circular(5),
                                        child: Image.asset(
                                          'assets/face.jpg',
                                          width: 62,
                                          fit: BoxFit.cover,
                                        ),
                                      ),
                                    const SizedBox(width: 12),
                                    Expanded(
                                      child: FittedBox(
                                        fit: BoxFit.scaleDown,
                                        alignment: Alignment.centerLeft,
                                        child: Text(
                                          back
                                              ? 'ADRESSE\nALGER\n\nNATIONALITÉ\nALGÉRIENNE'
                                              : 'NOM\nBENALI\nPRÉNOM\nAHMED\nDATE DE NAISSANCE\n12.03.1992\nN° DE LA CARTE\n109283746',
                                          style: const TextStyle(
                                            fontSize: 8,
                                            height: 1.2,
                                            fontWeight: FontWeight.w600,
                                          ),
                                        ),
                                      ),
                                    ),
                                    Align(
                                      alignment: Alignment.topRight,
                                      child: Container(
                                        width: 26,
                                        height: 21,
                                        decoration: BoxDecoration(
                                          color: const Color(0xffd8ba67),
                                          borderRadius: BorderRadius.circular(
                                            4,
                                          ),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            for (final (idx, label) in [
              (0, 'Recto'),
              if (!passport) (1, 'Verso'),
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
                                captures > idx ? 'Validé' : 'En attente',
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

class BiometricVerification extends StatefulWidget {
  const BiometricVerification({super.key});
  @override
  State<BiometricVerification> createState() => _BiometricVerificationState();
}

class _BiometricVerificationState extends State<BiometricVerification> {
  int phase = 0;
  late Timer timer;
  Timer? finish;
  String? failure;
  static const titles = [
    'Préparation de la caméra',
    'Placez votre visage dans le cadre',
    'Gardez la tête droite',
    'Analyse sécurisée en cours…',
    'Merci, c’est bien vous',
  ];
  static const details = [
    'Connexion chiffrée à la caméra frontale',
    'Détection du visage',
    'Contrôle de présence',
    'Comparaison biométrique…',
    'Identité confirmée',
  ];
  @override
  void initState() {
    super.initState();
    start();
  }

  void start() {
    timer = Timer.periodic(const Duration(milliseconds: 1400), (t) {
      if (phase == 0 && _DemoCases.enabled(context, DemoCase.camera)) {
        t.cancel();
        setState(() => failure = 'Accès à la caméra refusé');
        return;
      }
      if (phase == 3 && _DemoCases.enabled(context, DemoCase.biometric)) {
        t.cancel();
        setState(() => failure = 'Votre identité n’a pas pu être vérifiée');
        return;
      }
      setState(() => phase++);
      if (phase == 4) {
        t.cancel();
        finish = Timer(const Duration(milliseconds: 1200), () {
          if (mounted && ModalRoute.of(context)?.isCurrent == true) {
            Navigator.pushReplacement(
              context,
              MaterialPageRoute(builder: (_) => const AccountReady()),
            );
          }
        });
      }
    });
  }

  @override
  void dispose() {
    timer.cancel();
    finish?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xff0b2340),
    appBar: AppBar(
      centerTitle: true,
      backgroundColor: navy,
      foregroundColor: Colors.white,
      title: const Text(
        'Vérification biométrique',
        style: TextStyle(fontSize: 16, color: Colors.white),
      ),
      actions: [
        IconButton(
          tooltip: 'Aide',
          onPressed: () => info(
            context,
            'Vérification biométrique',
            'Le parcours utilise un portrait de démonstration.',
          ),
          icon: const Icon(Icons.help_outline),
        ),
      ],
    ),
    body: DecoratedBox(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [navy, Color(0xff0b2340)],
        ),
      ),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 0, 24, 20),
          child: Column(
            children: [
              const LinearProgressIndicator(
                value: .75,
                color: teal,
                backgroundColor: Colors.white24,
              ),
              const SizedBox(height: 22),
              Text(
                failure ?? titles[phase],
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w700,
                  fontSize: 18,
                ),
              ),
              Expanded(
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(
                      maxWidth: 315,
                      maxHeight: 370,
                    ),
                    child: AspectRatio(
                      aspectRatio: .85,
                      child: CustomPaint(
                        foregroundPainter: const ScanFrame(
                          Colors.white,
                          arm: 48,
                        ),
                        child: Padding(
                          padding: const EdgeInsets.all(15),
                          child: ClipOval(
                            child: phase == 0
                                ? const ColoredBox(
                                    color: Color(0xff0b2340),
                                    child: Center(
                                      child: CircularProgressIndicator(
                                        color: teal,
                                      ),
                                    ),
                                  )
                                : Image.asset(
                                    'assets/face.jpg',
                                    fit: BoxFit.cover,
                                  ),
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: .08),
                  borderRadius: BorderRadius.circular(22),
                ),
                child: Column(
                  children: [
                    Text(
                      details[phase],
                      style: const TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        for (final (i, label) in const [
                          (0, 'Détection'),
                          (1, 'Qualité'),
                          (2, 'Vérification'),
                          (3, 'Résultat'),
                        ])
                          Expanded(
                            child: Column(
                              children: [
                                Icon(
                                  i < phase
                                      ? Icons.check_circle
                                      : Icons.radio_button_unchecked,
                                  color: i < phase ? teal : Colors.white38,
                                  size: 23,
                                ),
                                const SizedBox(height: 5),
                                Text(
                                  label,
                                  style: const TextStyle(
                                    color: Colors.white70,
                                    fontSize: 10,
                                  ),
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              if (failure != null) ...[
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: () {
                    setState(() {
                      failure = null;
                      phase = 0;
                    });
                    start();
                  },
                  child: const Text('Réessayer'),
                ),
              ],
            ],
          ),
        ),
      ),
    ),
  );
}

Future<void> showBiometricSignIn(BuildContext context, bool failed) =>
    showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _FacePrompt(failed: failed),
    );

class _FacePrompt extends StatefulWidget {
  const _FacePrompt({required this.failed});
  final bool failed;
  @override
  State<_FacePrompt> createState() => _FacePromptState();
}

class _FacePromptState extends State<_FacePrompt> {
  late final Timer timer;
  @override
  void initState() {
    super.initState();
    timer = Timer(const Duration(milliseconds: 850), () {
      if (mounted) Navigator.pop(context);
    });
  }

  @override
  void dispose() {
    timer.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: false,
    child: Dialog(
      child: Padding(
        padding: const EdgeInsets.all(26),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            roundIcon(Icons.face_retouching_natural),
            const SizedBox(height: 12),
            heading('Face ID', size: 20),
            const SizedBox(height: 6),
            caption(
              widget.failed
                  ? 'Reconnaissance refusée'
                  : 'Reconnaissance en cours…',
            ),
          ],
        ),
      ),
    ),
  );
}

class AccountReady extends StatelessWidget {
  const AccountReady({super.key});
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
                  const SizedBox(height: 30),
                  Center(
                    child: Container(
                      padding: const EdgeInsets.all(20),
                      decoration: const BoxDecoration(
                        color: Color(0xffe5f5fa),
                        shape: BoxShape.circle,
                      ),
                      child: const CircleAvatar(
                        radius: 42,
                        backgroundColor: teal,
                        child: Icon(
                          Icons.check_rounded,
                          color: Colors.white,
                          size: 44,
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 22),
                  Center(child: heading('Votre compte est prêt', size: 28)),
                  const SizedBox(height: 12),
                  const Text(
                    'Bienvenue chez BEA, Ahmed. Votre identité a été vérifiée et votre compte courant est ouvert.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: muted, fontSize: 14, height: 1.625),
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
                        heading('Ahmed Benali', size: 18),
                        const SizedBox(height: 8),
                        caption('RIB 002 00012 0001234567 89'),
                        caption('Agence Alger — Didouche Mourad'),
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
                          'Numéro de mobile',
                          'Pièce d’identité',
                          'Biométrie & vivacité',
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
