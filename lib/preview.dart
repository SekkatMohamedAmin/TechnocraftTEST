part of 'main.dart';

enum DemoCase { biometric, qr, payment, camera, offline }

class DemoPreview extends StatefulWidget {
  const DemoPreview({
    super.key,
    required this.child,
    required this.navigator,
    this.showControls = true,
  });
  final Widget child;
  final GlobalKey<NavigatorState> navigator;

  /// The route list and demo-scenario switches (hidden in connected mode).
  final bool showControls;
  @override
  State<DemoPreview> createState() => _DemoPreviewState();
}

class _DemoCases extends InheritedWidget {
  const _DemoCases({required this.active, required super.child});
  final Set<DemoCase> active;
  static bool enabled(BuildContext context, DemoCase flag) =>
      context.dependOnInheritedWidgetOfExactType<_DemoCases>()?.active.contains(
        flag,
      ) ??
      false;
  @override
  bool updateShouldNotify(_DemoCases old) => active != old.active;
}

class _DemoPreviewState extends State<DemoPreview> {
  static const routes = [
    ('Accueil & découverte', 'Bienvenue, présentation'),
    ('Pièce d’identité', 'Capture recto / verso, pré-remplissage'),
    ('Informations & résidence', 'Données pré-remplies, code SMS'),
    ('Biométrie & vivacité', 'Selfie, contrôle de présence'),
    ('Connexion sécurisée', 'Code secret, Face ID'),
    ('Tableau de bord', 'Comptes, opérations'),
    ('Paiement par QR', 'Scan, revue, empreinte'),
    ('Historique & reçus', 'Recherche, détails'),
  ];
  final flags = <DemoCase>{};
  int selected = 0;
  void jump(int index) {
    setState(() => selected = index);
    final nav = widget.navigator.currentState!;
    final root = switch (index) {
      5 || 6 => const Banking(),
      7 => const Banking(initialTab: 3),
      _ => const Intro(),
    };
    nav.pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => root),
      (_) => false,
    );
    final target = switch (index) {
      1 => const AccountOpening(),
      2 => const AccountOpening(initialStep: 1),
      3 => const BiometricVerification(),
      4 => const SignIn(),
      6 => const QrPayment(),
      _ => null,
    };
    if (target != null) nav.push(MaterialPageRoute(builder: (_) => target));
  }

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    if (media.size.width < 640) return widget.child;
    final phoneHeight = (media.size.height - 48).clamp(1.0, 844.0);
    final phone = Container(
      width: 390,
      height: phoneHeight,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(54),
        boxShadow: const [
          BoxShadow(
            color: Color(0x66062850),
            blurRadius: 60,
            offset: Offset(0, 28),
          ),
          BoxShadow(color: Color(0xff3b4a5c), spreadRadius: 12.5),
          BoxShadow(color: Color(0xff0f1c2b), spreadRadius: 11),
        ],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(54),
        child: Stack(
          fit: StackFit.expand,
          children: [
            MediaQuery(
              data: media.copyWith(
                size: Size(390, phoneHeight),
                padding: const EdgeInsets.only(top: 50, bottom: 12),
                viewPadding: const EdgeInsets.only(top: 50, bottom: 12),
              ),
              child: _DemoCases(active: Set.of(flags), child: widget.child),
            ),
            const Positioned(
              top: 17,
              left: 36,
              child: IgnorePointer(
                child: Text(
                  '9:41',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: ink,
                  ),
                ),
              ),
            ),
            Positioned(
              top: 11,
              left: 141,
              child: IgnorePointer(
                child: Container(
                  width: 108,
                  height: 31,
                  decoration: BoxDecoration(
                    color: Colors.black,
                    borderRadius: BorderRadius.circular(16),
                  ),
                ),
              ),
            ),
            const Positioned(
              top: 18,
              right: 28,
              child: IgnorePointer(
                child: Row(
                  children: [
                    Icon(Icons.signal_cellular_alt, size: 16),
                    SizedBox(width: 5),
                    Icon(Icons.wifi, size: 16),
                    SizedBox(width: 5),
                    RotatedBox(
                      quarterTurns: 1,
                      child: Icon(Icons.battery_full, size: 17),
                    ),
                  ],
                ),
              ),
            ),
            Positioned(
              bottom: 8,
              left: 128,
              child: IgnorePointer(
                child: Container(
                  width: 134,
                  height: 5,
                  decoration: BoxDecoration(
                    color: ink.withValues(alpha: .8),
                    borderRadius: BorderRadius.circular(3),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
    return Material(
      color: const Color(0xffe9eff6),
      child: LayoutBuilder(
        builder: (context, box) => Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            if (box.maxWidth >= 1024 && widget.showControls) ...[
              SizedBox(
                width: 330,
                child: SingleChildScrollView(
                  padding: const EdgeInsets.symmetric(vertical: 24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const BeaLogo(size: 84),
                      const SizedBox(height: 32),
                      heading('Votre banque, plus proche de vous', size: 30),
                      const SizedBox(height: 12),
                      caption(
                        'BEA Mobile réunit ouverture de compte digitale, vérification biométrique et banque au quotidien.',
                      ),
                      const SizedBox(height: 26),
                      eyebrow('PARCOURS'),
                      const SizedBox(height: 8),
                      for (final (index, entry) in routes.indexed)
                        Material(
                          color: selected == index
                              ? Colors.white
                              : Colors.transparent,
                          borderRadius: BorderRadius.circular(16),
                          clipBehavior: Clip.antiAlias,
                          child: ListTile(
                            contentPadding: const EdgeInsets.symmetric(
                              horizontal: 12,
                            ),
                            minTileHeight: 57,
                            horizontalTitleGap: 14,
                            dense: true,
                            onTap: () => jump(index),
                            leading: CircleAvatar(
                              radius: 16,
                              backgroundColor: selected == index
                                  ? navy
                                  : Colors.white,
                              child: Text(
                                (index + 1).toString().padLeft(2, '0'),
                                style: TextStyle(
                                  fontSize: 12,
                                  color: selected == index
                                      ? Colors.white
                                      : muted,
                                ),
                              ),
                            ),
                            title: Text(
                              entry.$1,
                              style: const TextStyle(
                                fontWeight: FontWeight.w700,
                                fontSize: 14,
                              ),
                            ),
                            subtitle: Text(
                              entry.$2,
                              style: const TextStyle(
                                color: muted,
                                fontSize: 12,
                              ),
                            ),
                          ),
                        ),
                      const SizedBox(height: 18),
                      panel(
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            eyebrow('SCÉNARIOS DE DÉMONSTRATION'),
                            const SizedBox(height: 6),
                            caption(
                              'Simulent les réponses du service bancaire pour tester les états d’échec.',
                            ),
                            for (final (flag, name) in const [
                              (DemoCase.biometric, 'Rejet biométrique'),
                              (DemoCase.qr, 'Code QR invalide'),
                              (DemoCase.payment, 'Paiement refusé'),
                              (DemoCase.camera, 'Caméra refusée'),
                              (DemoCase.offline, 'Hors connexion'),
                            ])
                              SwitchListTile(
                                dense: true,
                                contentPadding: EdgeInsets.zero,
                                title: Text(
                                  name,
                                  style: const TextStyle(fontSize: 13),
                                ),
                                value: flags.contains(flag),
                                onChanged: (value) => setState(() {
                                  if (value) {
                                    flags.add(flag);
                                  } else {
                                    flags.remove(flag);
                                  }
                                }),
                              ),
                            SizedBox(
                              width: double.infinity,
                              child: OutlinedButton(
                                onPressed: () => jump(4),
                                child: const Text('Expirer la session'),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(width: 80),
            ],
            Flexible(
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  vertical: 24,
                  horizontal: 0,
                ),
                child: FittedBox(fit: BoxFit.scaleDown, child: phone),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
