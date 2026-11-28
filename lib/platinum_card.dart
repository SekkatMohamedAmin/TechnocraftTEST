part of 'main.dart';

class PlatinumCard extends StatefulWidget {
  const PlatinumCard({super.key, this.showDetails = false});
  final bool showDetails;

  @override
  State<PlatinumCard> createState() => _PlatinumCardState();
}

class _PlatinumCardState extends State<PlatinumCard> {
  bool back = false;

  void flip() => setState(() => back = !back);

  @override
  Widget build(BuildContext context) {
    final reduced = MediaQuery.disableAnimationsOf(context);
    return _CardTilt(
      child: Semantics(
        button: true,
        label: back
            ? (widget.showDetails
                  ? 'Mastercard de démonstration, verso. CVC 000.'
                  : 'Mastercard Platinum, verso. Code de sécurité masqué.')
            : (widget.showDetails
                  ? 'Mastercard de démonstration, 0000 0000 0000 1234, expiration 09/29.'
                  : 'Mastercard Platinum, recto. Carte se terminant par 1234.'),
        hint: back ? 'Afficher le recto' : 'Afficher le verso',
        onTap: flip,
        excludeSemantics: true,
        child: AspectRatio(
          aspectRatio: 1.586,
          child: Stack(
            fit: StackFit.expand,
            children: [
              TweenAnimationBuilder<double>(
                tween: Tween(end: back ? 1.0 : 0.0),
                duration: reduced
                    ? Duration.zero
                    : const Duration(milliseconds: 440),
                curve: Curves.easeInOutCubic,
                builder: (_, turn, _) {
                  final showBack = turn >= .5;
                  return Transform(
                    alignment: Alignment.center,
                    transform: Matrix4.identity()
                      ..setEntry(3, 2, .0012)
                      ..rotateY((showBack ? turn - 1 : turn) * math.pi),
                    child: FittedBox(
                      fit: BoxFit.contain,
                      child: Container(
                        width: 340,
                        height: 340 / 1.586,
                        clipBehavior: Clip.antiAlias,
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(16),
                          gradient: const LinearGradient(
                            begin: Alignment.topLeft,
                            end: Alignment.bottomRight,
                            colors: [
                              Color(0xffb7bdc3),
                              Color(0xfff1f2f2),
                              Color(0xffbcc2c6),
                            ],
                            stops: [0, .52, 1],
                          ),
                        ),
                        child: showBack
                            ? _PlatinumBack(visible: widget.showDetails)
                            : _PlatinumFront(visible: widget.showDetails),
                      ),
                    ),
                  );
                },
              ),
              Material(
                color: Colors.transparent,
                child: InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: flip,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _PlatinumFront extends StatelessWidget {
  const _PlatinumFront({required this.visible});
  final bool visible;

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      Positioned(
        top: 45,
        left: 4,
        right: 4,
        child: SvgPicture.asset('assets/card-world.svg', height: 144),
      ),
      const Positioned(top: 16, left: 17, child: BeaLogo(size: 40)),
      const Positioned(
        top: 18,
        left: 77,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'بنك الجزائر الخارجي',
              style: TextStyle(color: navy, fontSize: 13, height: 1.25),
            ),
            Text(
              'Banque Extérieure d’Algérie',
              style: TextStyle(
                color: navy,
                fontSize: 9,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
      const Positioned(
        right: 18,
        top: 14,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Text(
              'platinum',
              style: TextStyle(
                color: ink,
                fontSize: 18,
                fontWeight: FontWeight.w700,
              ),
            ),
            Text('débit', style: TextStyle(color: ink, fontSize: 10)),
          ],
        ),
      ),
      Positioned(
        left: 24,
        top: 78,
        child: Row(
          children: [
            Container(
              width: 40,
              height: 30,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: const Color(0xff74818b)),
                gradient: const LinearGradient(
                  colors: [
                    Color(0xff9aa5ad),
                    Color(0xffe2e5e7),
                    Color(0xff9da7ae),
                  ],
                ),
              ),
              child: const Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  VerticalDivider(width: 1, color: Colors.black38),
                  SizedBox(
                    width: 10,
                    child: Divider(height: 1, color: Colors.black38),
                  ),
                  VerticalDivider(width: 1, color: Colors.black38),
                ],
              ),
            ),
            const SizedBox(width: 8),
            const Icon(
              Icons.contactless_outlined,
              color: Color(0xff65747e),
              size: 18,
            ),
          ],
        ),
      ),
      Positioned(
        top: 119,
        left: 22,
        child: Text(
          visible ? '0000   0000   0000   1234' : '••••   ••••   ••••   1234',
          style: TextStyle(
            color: ink,
            fontSize: 18,
            letterSpacing: 1.4,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      const Positioned(
        left: 22,
        bottom: 22,
        child: Text(
          'AHMED BENALI',
          style: TextStyle(
            color: ink,
            fontSize: 12,
            fontWeight: FontWeight.w700,
            letterSpacing: 1,
          ),
        ),
      ),
      Positioned(
        left: 177,
        bottom: 22,
        child: Text(
          visible ? '09/29' : '••/••',
          style: TextStyle(
            color: ink,
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      const Positioned(right: 17, bottom: 16, child: _MastercardMark()),
    ],
  );
}

class _MastercardMark extends StatelessWidget {
  const _MastercardMark();

  @override
  Widget build(BuildContext context) => Column(
    mainAxisSize: MainAxisSize.min,
    children: [
      SvgPicture.asset('assets/mastercard-mark.svg', width: 49, height: 30),
      const Text(
        'mastercard',
        style: TextStyle(
          color: ink,
          fontSize: 9,
          height: 1.3,
          fontWeight: FontWeight.w700,
        ),
      ),
    ],
  );
}

class _PlatinumBack extends StatelessWidget {
  const _PlatinumBack({required this.visible});
  final bool visible;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      const SizedBox(height: 21),
      const ColoredBox(color: Color(0xff24303b), child: SizedBox(height: 42)),
      Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'SIGNATURE',
                  style: TextStyle(color: ink, fontSize: 9, letterSpacing: 1.1),
                ),
                Text(
                  'CVC',
                  style: TextStyle(color: ink, fontSize: 9, letterSpacing: 1.1),
                ),
              ],
            ),
            const SizedBox(height: 5),
            Container(
              height: 32,
              color: const Color(0xfff7f8f7),
              padding: const EdgeInsets.symmetric(horizontal: 12),
              alignment: Alignment.centerRight,
              child: Text(
                visible ? '000' : '•••',
                style: TextStyle(color: ink, fontSize: 16, letterSpacing: 2),
              ),
            ),
            const SizedBox(height: 21),
            const Row(
              children: [
                BeaLogo(size: 36),
                SizedBox(width: 9),
                Expanded(
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      'Carte de démonstration',
                      style: TextStyle(color: ink, fontSize: 11),
                    ),
                  ),
                ),
                SizedBox(width: 8),
                _MastercardMark(),
              ],
            ),
          ],
        ),
      ),
    ],
  );
}

class _CardTilt extends StatefulWidget {
  const _CardTilt({required this.child});
  final Widget child;
  @override
  State<_CardTilt> createState() => _CardTiltState();
}

class _CardTiltState extends State<_CardTilt> {
  double tilt = 0;

  void release() => setState(() => tilt = 0);

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return widget.child;
    return GestureDetector(
      excludeFromSemantics: true,
      onHorizontalDragUpdate: (event) {
        final width = context.size?.width ?? 1;
        setState(
          () => tilt = (tilt + 3 * event.delta.dx / width).clamp(-1.0, 1.0),
        );
      },
      onHorizontalDragCancel: release,
      onHorizontalDragEnd: (_) => release(),
      child: TweenAnimationBuilder<double>(
        tween: Tween(end: tilt),
        duration: Duration(milliseconds: tilt == 0 ? 360 : 65),
        curve: tilt == 0 ? Curves.easeOutBack : Curves.easeOut,
        builder: (_, v, card) => Transform(
          alignment: Alignment.center,
          transform: Matrix4.identity()
            ..setEntry(3, 2, .0012)
            ..rotateY(v * .14),
          child: Stack(
            children: [
              card!,
              Positioned.fill(
                child: IgnorePointer(
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(23),
                      gradient: LinearGradient(
                        begin: Alignment(v - .65, -1),
                        end: Alignment(v + .65, 1),
                        colors: [
                          Colors.transparent,
                          Colors.white.withValues(
                            alpha: .12 * v.abs().clamp(0, 1),
                          ),
                          Colors.transparent,
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
        child: widget.child,
      ),
    );
  }
}
