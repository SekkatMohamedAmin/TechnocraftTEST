part of 'main.dart';

class BeaStartup extends StatefulWidget {
  const BeaStartup({super.key});

  @override
  State<BeaStartup> createState() => _BeaStartupState();
}

class _BeaStartupState extends State<BeaStartup> {
  static const _loadingTime = Duration(milliseconds: 2300);
  Timer? _timer;
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    _timer = Timer(_loadingTime, () {
      if (mounted) setState(() => _ready = true);
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _timer?.cancel();
      _ready = true;
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return const Intro();
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 480),
      switchInCurve: Curves.easeOutCubic,
      switchOutCurve: Curves.easeInCubic,
      transitionBuilder: (child, animation) =>
          FadeTransition(opacity: animation, child: child),
      child: _ready
          ? const Intro(key: ValueKey('bea-intro'))
          : const _BeaLoadingScreen(key: ValueKey('bea-loading')),
    );
  }
}

class _BeaLoadingScreen extends StatelessWidget {
  const _BeaLoadingScreen({super.key});

  Widget _background(Alignment center, Widget child) => Stack(
    fit: StackFit.expand,
    children: [
      DecoratedBox(
        decoration: BoxDecoration(
          gradient: RadialGradient(
            center: center,
            radius: 1.15,
            colors: const [
              Color(0xffdff5fa),
              Color(0xffedf6fb),
              Color(0xfff7fafc),
              Colors.white,
            ],
            stops: const [0, .28, .68, 1],
          ),
        ),
      ),
      const DecoratedBox(
        decoration: BoxDecoration(
          gradient: RadialGradient(
            center: Alignment(.95, .85),
            radius: .8,
            colors: [Color(0x1c00a9ce), Color(0x0000a9ce)],
          ),
        ),
      ),
      child,
    ],
  );

  @override
  Widget build(BuildContext context) {
    final content = SafeArea(
      child: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TweenAnimationBuilder<double>(
              tween: Tween(begin: 0, end: 1),
              duration: const Duration(milliseconds: 1700),
              curve: Curves.easeInOutCubic,
              child: const BeaLogo(size: 124),
              builder: (context, progress, logo) => Opacity(
                opacity: progress,
                child: Transform.scale(
                  scale: .92 + .08 * Curves.easeOutCubic.transform(progress),
                  child: logo,
                ),
              ),
            ),
            const SizedBox(height: 18),
            const Text(
              'BANQUE EXTÉRIEURE D’ALGÉRIE',
              style: TextStyle(
                color: navy,
                fontSize: 11,
                letterSpacing: 1.3,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 46),
            const _SlowStartupIndicator(),
            const SizedBox(height: 14),
            const Text(
              'Préparation de votre espace sécurisé…',
              style: TextStyle(color: muted, fontSize: 13),
            ),
          ],
        ),
      ),
    );

    if (MediaQuery.disableAnimationsOf(context)) {
      return Scaffold(
        backgroundColor: const Color(0xfff7fafc),
        body: _background(const Alignment(0, -.45), content),
      );
    }

    return Scaffold(
      backgroundColor: const Color(0xfff7fafc),
      body: MirrorAnimationBuilder<Alignment>(
        tween: AlignmentTween(
          begin: const Alignment(0, -.45),
          end: const Alignment(.14, -.24),
        ),
        duration: const Duration(seconds: 7),
        curve: Curves.easeInOutSine,
        builder: (context, center, child) => _background(center, child!),
        child: content,
      ),
    );
  }
}

class _SlowStartupIndicator extends StatefulWidget {
  const _SlowStartupIndicator();

  @override
  State<_SlowStartupIndicator> createState() => _SlowStartupIndicatorState();
}

class _SlowStartupIndicatorState extends State<_SlowStartupIndicator>
    with SingleTickerProviderStateMixin {
  late final AnimationController _rotation = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2100),
  )..repeat();

  @override
  void dispose() {
    _rotation.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => RotationTransition(
    turns: _rotation,
    child: const SizedBox.square(
      dimension: 26,
      child: CircularProgressIndicator(
        value: .74,
        strokeWidth: 2.2,
        color: teal,
        backgroundColor: Color(0x1a063b70),
      ),
    ),
  );
}

class Intro extends StatefulWidget {
  const Intro({super.key, this.onLogin, this.onStart});
  final VoidCallback? onLogin;
  final VoidCallback? onStart;
  @override
  State<Intro> createState() => _IntroState();
}

class _IntroState extends State<Intro> {
  int step = 0;

  void _openLogin() {
    final onLogin = widget.onLogin;
    if (onLogin != null) {
      onLogin();
      return;
    }
    open(context, const AccountLogin());
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Reveal(
      change: step,
      from: step == 0 ? Offset.zero : const Offset(26, 0),
      child: step == 0 ? welcome() : discovery(),
    ),
  );

  Widget welcome() => LayoutBuilder(
    builder: (context, viewport) {
      final insets = MediaQuery.paddingOf(context);
      final scale = MediaQuery.textScalerOf(context).scale(1);
      final minHeight = 607.0 * scale.clamp(1.0, 2.0) + insets.vertical;
      return SingleChildScrollView(
        child: SizedBox(
          height: viewport.maxHeight.clamp(minHeight, double.infinity),
          child: Stack(
            fit: StackFit.expand,
            children: [
              const ColoredBox(color: navy),
              FractionallySizedBox(
                alignment: Alignment.topCenter,
                heightFactor: .78,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    TweenAnimationBuilder<double>(
                      tween: Tween(begin: 1.035, end: 1),
                      duration: MediaQuery.disableAnimationsOf(context)
                          ? Duration.zero
                          : const Duration(milliseconds: 680),
                      curve: Curves.easeOutCubic,
                      builder: (_, scale, photo) =>
                          Transform.scale(scale: scale, child: photo),
                      child: Image.asset(
                        'assets/hq.jpg',
                        fit: BoxFit.cover,
                        alignment: const Alignment(.24, -.2),
                      ),
                    ),
                    const DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                          colors: [
                            Color(0xf0ffffff),
                            Color(0xd1ffffff),
                            Color(0x2effffff),
                            Color(0x00ffffff),
                          ],
                          stops: [0, .34, .62, .8],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              Positioned(
                left: 28,
                right: 28,
                top: insets.top + 24,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const BeaLogo(size: 64, heroTag: beaBrandHeroTag),
                    const SizedBox(height: 12),
                    Reveal(
                      delay: const Duration(milliseconds: 55),
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 310),
                        child: heading(
                          'Votre banque, plus proche de vous',
                          size: 34,
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    const Reveal(
                      delay: Duration(milliseconds: 115),
                      child: _ConstrainedCopy(
                        'Accédez à vos services bancaires en toute sécurité grâce à une identité numérique fiable.',
                      ),
                    ),
                    const SizedBox(height: 24),
                    dots(),
                  ],
                ),
              ),
              Positioned(
                left: 0,
                right: 0,
                bottom: 0,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SizedBox(
                      width: viewport.maxWidth,
                      height: 84,
                      child: FittedBox(
                        fit: BoxFit.fill,
                        child: SvgPicture.asset(
                          'assets/icons/wave.svg',
                          width: 390,
                          height: 96,
                        ),
                      ),
                    ),
                    Container(
                      padding: EdgeInsets.fromLTRB(
                        24,
                        0,
                        24,
                        insets.bottom.clamp(28, double.infinity),
                      ),
                      decoration: const BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                          colors: [navy, Color(0xff04294f)],
                        ),
                      ),
                      child: Column(
                        children: [
                          FilledButton(
                            style: FilledButton.styleFrom(
                              backgroundColor: Colors.white,
                              visualDensity: VisualDensity.standard,
                              minimumSize: const Size.fromHeight(56),
                              foregroundColor: navy,
                              shape: const StadiumBorder(),
                            ),
                            onPressed: () => setState(() => step = 1),
                            child: Stack(
                              alignment: Alignment.center,
                              children: [
                                const SizedBox(
                                  width: double.infinity,
                                  child: Text(
                                    'Commencer',
                                    textAlign: TextAlign.center,
                                  ),
                                ),
                                Align(
                                  alignment: Alignment.centerRight,
                                  child: SvgPicture.asset(
                                    'assets/icons/chevron.svg',
                                    colorFilter: const ColorFilter.mode(
                                      navy,
                                      BlendMode.srcIn,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 12),
                          SizedBox(
                            height: 56,
                            width: double.infinity,
                            child: OutlinedButton(
                              style: OutlinedButton.styleFrom(
                                foregroundColor: Colors.white,
                                backgroundColor: Colors.transparent,
                                shape: const StadiumBorder(),
                                side: const BorderSide(
                                  color: Color(0x8cffffff),
                                ),
                                textStyle: const TextStyle(
                                  fontFamily: 'Plus Jakarta Sans',
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                              onPressed: _openLogin,
                              child: const Text('J’ai déjà un compte'),
                            ),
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
      );
    },
  );

  Widget dots() => Row(
    children: [
      for (var i = 0; i < 3; i++)
        AnimatedContainer(
          duration: motionDuration(context),
          curve: Curves.easeOutCubic,
          width: i == step ? 32 : 20,
          height: 4,
          margin: const EdgeInsets.only(right: 6),
          decoration: BoxDecoration(
            color: i == step
                ? (step == 0 ? navy : teal)
                : const Color(0xffcfdbe5),
            borderRadius: BorderRadius.circular(8),
          ),
        ),
    ],
  );

  Widget discovery() => DecoratedBox(
    decoration: const BoxDecoration(
      gradient: RadialGradient(
        center: Alignment.topCenter,
        radius: 1.05,
        colors: [Color(0xffeaf3fb), Colors.white],
        stops: [0, .72],
      ),
    ),
    child: SafeArea(
      child: LayoutBuilder(
        builder: (context, box) => SingleChildScrollView(
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: box.maxHeight),
            child: IntrinsicHeight(
              child: Column(
                children: [
                  SizedBox(
                    height: 56,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 20),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          BackButton(onPressed: () => setState(() => step--)),
                          const BeaLogo(size: 36, heroTag: beaBrandHeroTag),
                          TextButton(
                            onPressed:
                                widget.onStart ??
                                () => open(context, const AccountOpening()),
                            child: const Text(
                              'Passer',
                              style: TextStyle(
                                color: muted,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  Expanded(
                    child: Center(
                      child: SizedBox(
                        width: 330,
                        height: 320,
                        child: step == 1
                            ? cardIllustration()
                            : identityIllustration(),
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(28, 0, 28, 28),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          step == 1
                              ? 'EXPÉRIENCE BANCAIRE'
                              : 'IDENTITÉ NUMÉRIQUE',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 1.92,
                            color: teal,
                          ),
                        ),
                        const SizedBox(height: 8),
                        heading(
                          step == 1
                              ? 'Une expérience bancaire complète'
                              : 'Ouvrez votre compte en toute simplicité',
                          size: 28,
                        ),
                        const SizedBox(height: 12),
                        ConstrainedBox(
                          constraints: const BoxConstraints(minHeight: 66),
                          child: Text(
                            step == 1
                                ? 'Gérez vos comptes, effectuez vos paiements et vos virements en toute sécurité, où que vous soyez.'
                                : 'Photographiez votre pièce d’identité et suivez les étapes du selfie guidé. Tout se fait depuis l’application.',
                            style: const TextStyle(
                              fontSize: 15,
                              height: 1.625,
                              color: muted,
                            ),
                          ),
                        ),
                        const SizedBox(height: 24),
                        dots(),
                        const SizedBox(height: 24),
                        FilledButton(
                          onPressed: step == 1
                              ? () => setState(() => step++)
                              : widget.onStart ??
                                    () => open(context, const AccountOpening()),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text(step == 1 ? 'Suivant' : 'Ouvrir mon compte'),
                              const SizedBox(width: 8),
                              const Icon(Icons.arrow_forward, size: 18),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );

  Widget cardIllustration() {
    if (MediaQuery.disableAnimationsOf(context)) return cardFan(1);
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 580),
      curve: Curves.easeOutCubic,
      builder: (_, progress, _) => cardFan(progress),
    );
  }

  Widget cardFan(double progress) => Stack(
    alignment: Alignment.center,
    children: [
      Transform.translate(
        offset: Offset(0, -31 * progress),
        child: Transform.rotate(
          angle: .122 * progress,
          child: SizedBox(
            width: 252,
            height: 159,
            child: panel(
              const Align(
                alignment: Alignment.topLeft,
                child: BeaLogo(size: 32),
              ),
            ),
          ),
        ),
      ),
      Transform.rotate(
        angle: -.0873 * progress,
        child: const SizedBox(width: 300, child: PlatinumCard()),
      ),
      Positioned(
        left: 3,
        bottom: 25 - 10 * (1 - progress),
        child: pill(Icons.south, 'Salaire reçu', '+ 75 000,00 DZD'),
      ),
      Positioned(
        right: 2,
        bottom: 49 - 18 * (1 - progress),
        child: pill(Icons.qr_code, 'Paiement QR'),
      ),
    ],
  );

  Widget pill(IconData icon, String text, [String? detail]) => panel(
    Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        CircleAvatar(
          radius: 14,
          backgroundColor: const Color(0xffe6f5ef),
          child: Icon(icon, size: 15, color: green),
        ),
        const SizedBox(width: 8),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              text,
              style: TextStyle(
                fontSize: detail == null ? 12 : 11,
                fontWeight: FontWeight.w600,
                color: detail == null ? ink : muted,
              ),
            ),
            if (detail != null)
              Text(
                detail,
                style: const TextStyle(
                  color: green,
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                ),
              ),
          ],
        ),
      ],
    ),
    padding: const EdgeInsets.symmetric(vertical: 9, horizontal: 11),
  );

  Widget identityIllustration() => Column(
    mainAxisAlignment: MainAxisAlignment.center,
    children: [
      Container(
        width: 194,
        height: 226,
        padding: const EdgeInsets.all(5),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(120),
          border: Border.all(color: teal, width: 2),
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(110),
          child: Image.asset(
            'assets/face.jpg',
            width: 180,
            height: 212,
            fit: BoxFit.cover,
          ),
        ),
      ),
      const SizedBox(height: 14),
      Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final label in const [
            'Pièce d’identité',
            'Selfie & vivacité',
            'Données chiffrées',
          ])
            Expanded(
              child: Column(
                children: [
                  Container(
                    width: 26,
                    height: 26,
                    decoration: const BoxDecoration(
                      color: Color(0xffe6f5ef),
                      shape: BoxShape.circle,
                    ),
                    child: const Icon(Icons.check, size: 16, color: green),
                  ),
                  const SizedBox(height: 5),
                  Text(
                    label,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: ink,
                      fontSize: 10.5,
                      fontWeight: FontWeight.w600,
                      height: 1.2,
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    ],
  );
}

class _ConstrainedCopy extends StatelessWidget {
  const _ConstrainedCopy(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => ConstrainedBox(
    constraints: const BoxConstraints(maxWidth: 290),
    child: Text(
      text,
      style: const TextStyle(
        color: Color(0xbf122b3f),
        fontSize: 15,
        height: 1.625,
      ),
    ),
  );
}

class AccountLogin extends StatefulWidget {
  const AccountLogin({super.key});

  @override
  State<AccountLogin> createState() => _AccountLoginState();
}

class _AccountLoginState extends State<AccountLogin> {
  final _formKey = GlobalKey<FormState>();
  final _identifier = TextEditingController();
  bool _working = false;
  String? _error;

  @override
  void dispose() {
    _identifier.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_working || !_formKey.currentState!.validate()) return;
    FocusManager.instance.primaryFocus?.unfocus();
    final live = _Live.read(context);
    if (live == null) {
      setState(() => _error = 'La connexion biométrique nécessite le serveur.');
      return;
    }
    setState(() {
      _working = true;
      _error = null;
    });
    try {
      final challenge = await live.bank.createLoginChallenge(
        _identifier.text.trim(),
      );
      if (!mounted) return;
      final guidance = live.bank.loginGuidanceSession(challenge.id);
      final RecordedVideo? video;
      try {
        video = await live.recordChallenge(
          context,
          challenge,
          'Connexion sécurisée',
          guidanceSession: guidance,
        );
      } finally {
        await guidance?.close();
      }
      if (video == null || !mounted) return;
      await live.bank.uploadLoginVideo(challenge.id, video);
      await live.bank.verifyLogin(challenge.id);
      live.sessionExpired = false;
      unawaited(live.refresh());
      if (mounted) enterBank(context);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Connexion impossible. Réessayez.');
      }
    } finally {
      if (mounted) setState(() => _working = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(actions: const [beaHeaderLogo]),
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 20, 24, 28),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: AutofillGroup(
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const IconArrival(
                      child: Icon(
                        Icons.lock_person_outlined,
                        color: navy,
                        size: 42,
                      ),
                    ),
                    const SizedBox(height: 22),
                    heading('Connectez-vous', size: 28),
                    const SizedBox(height: 9),
                    caption(
                      'Saisissez votre identifiant client pour démarrer la vérification biométrique.',
                    ),
                    const SizedBox(height: 26),
                    TextFormField(
                      controller: _identifier,
                      enabled: !_working,
                      keyboardType: TextInputType.text,
                      textCapitalization: TextCapitalization.none,
                      textInputAction: TextInputAction.done,
                      autofillHints: const [AutofillHints.username],
                      onFieldSubmitted: (_) => _submit(),
                      decoration: const InputDecoration(
                        labelText: 'Identifiant client',
                        hintText: 'Identifiant client',
                        prefixIcon: Icon(Icons.person_outline),
                      ),
                      validator: (value) {
                        final identifier = value?.trim() ?? '';
                        if (identifier.isEmpty) {
                          return 'Saisissez votre identifiant.';
                        }
                        if (identifier.length < 2 || identifier.length > 255) {
                          return 'L’identifiant doit contenir entre 2 et 255 caractères.';
                        }
                        return null;
                      },
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 14),
                      Text(
                            _error!,
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: Color(0xffa73539)),
                          )
                          .animate(key: ValueKey(_error))
                          .shakeX(
                            duration: const Duration(milliseconds: 360),
                            hz: 3,
                            amount: 4,
                          ),
                    ],
                    const SizedBox(height: 22),
                    FilledButton.icon(
                      onPressed: _working ? null : _submit,
                      icon: _working
                          ? const SizedBox.square(
                              dimension: 18,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: Colors.white,
                              ),
                            )
                          : const Icon(Icons.arrow_forward),
                      label: Text(
                        _working
                            ? 'Vérification…'
                            : 'Continuer avec mon visage',
                      ),
                    ),
                    if (_Live.read(context) == null) ...[
                      const SizedBox(height: 16),
                      const Text(
                        'La connexion biométrique est disponible lorsque le serveur bancaire est connecté.',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          color: muted,
                          fontSize: 12,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

class SignIn extends StatefulWidget {
  const SignIn({super.key});
  @override
  State<SignIn> createState() => _SignInState();
}

class _SignInState extends State<SignIn> {
  final DeviceUnlockStore _deviceUnlock = DeviceUnlockStore();
  String pin = '';
  String? _pendingPin;
  String? _error;
  bool _loading = true;
  bool _working = false;
  bool _pinConfigured = false;
  bool _biometricsAvailable = false;
  bool _biometricsEnabled = false;
  bool _offerBiometrics = false;

  @override
  void initState() {
    super.initState();
    _loadDeviceUnlock();
  }

  Future<void> _loadDeviceUnlock() async {
    try {
      final configured = await _deviceUnlock.hasPin;
      final available = await _deviceUnlock.canUseBiometrics();
      final enabled =
          configured && available && await _deviceUnlock.biometricsEnabled;
      if (!mounted) return;
      setState(() {
        _pinConfigured = configured;
        _biometricsAvailable = available;
        _biometricsEnabled = enabled;
        _loading = false;
      });
      if (enabled) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) _authenticateBiometrics();
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = 'Le déverrouillage sécurisé est indisponible.';
        });
      }
    }
  }

  void _addDigit(String digit) {
    if (_working || pin.length >= 6) return;
    final next = pin + digit;
    setState(() {
      pin = next;
      _error = null;
    });
    if (next.length == 6) _submitPin(next);
  }

  Future<void> _submitPin(String entered) async {
    if (_working) return;
    setState(() {
      _working = true;
      _error = null;
    });
    var signIn = false;
    try {
      if (!_pinConfigured) {
        if (_pendingPin == null) {
          setState(() {
            _pendingPin = entered;
            pin = '';
            _error = null;
          });
          return;
        }
        if (_pendingPin != entered) {
          setState(() {
            _pendingPin = null;
            pin = '';
            _error = 'Les codes ne correspondent pas. Recommencez.';
          });
          return;
        }
        await _deviceUnlock.savePin(entered);
        setState(() {
          _pinConfigured = true;
          _pendingPin = null;
          pin = '';
          _offerBiometrics = _biometricsAvailable;
        });
        signIn = !_biometricsAvailable;
      } else {
        final result = await _deviceUnlock.verifyPin(entered);
        if (result == AppPinCheck.accepted) {
          signIn = true;
        } else {
          setState(() {
            pin = '';
            _error = result == AppPinCheck.locked
                ? 'Trop de tentatives. Attendez 30 secondes ou utilisez la biométrie.'
                : 'Code incorrect. Réessayez.';
          });
        }
      }
    } on ArgumentError {
      setState(() {
        _pendingPin = null;
        pin = '';
        _error = 'Choisissez un code moins prévisible.';
      });
    } catch (_) {
      setState(() {
        pin = '';
        _error = 'Impossible d’enregistrer ou de vérifier le code.';
      });
    } finally {
      if (mounted) setState(() => _working = false);
    }
    if (signIn && mounted) await _completeSignIn();
  }

  Future<void> _authenticateBiometrics() async {
    if (_working || !_pinConfigured || !_biometricsAvailable) return;
    setState(() {
      _working = true;
      _error = null;
    });
    var authenticated = false;
    try {
      authenticated = await _deviceUnlock.authenticateBiometrics();
      if (authenticated) {
        await _deviceUnlock.clearPinFailures();
        if (!_biometricsEnabled) await _deviceUnlock.enableBiometrics();
      }
    } catch (_) {
      authenticated = false;
    } finally {
      if (mounted) {
        setState(() {
          _working = false;
          if (authenticated) {
            _biometricsEnabled = true;
            _offerBiometrics = false;
          } else {
            _error = 'Biométrie non confirmée. Utilisez votre code PIN.';
          }
        });
      }
    }
    if (authenticated && mounted) await _completeSignIn();
  }

  Future<void> _continueWithPin() async {
    if (_working) return;
    setState(() => _offerBiometrics = false);
    await _completeSignIn();
  }

  Future<void> _completeSignIn() async {
    if (_working) return;
    setState(() {
      _working = true;
      _error = null;
    });
    try {
      final live = _Live.of(context);
      if (live != null) {
        if (!await live.bank.hasSession()) {
          if (mounted) await open<void>(context, const AccountLogin());
          return;
        }
        live.sessionExpired = false;
        unawaited(live.refresh());
      }
      if (mounted) enterBank(context);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Connexion impossible. Réessayez.');
      }
    } finally {
      if (mounted) setState(() => _working = false);
    }
  }

  @override
  Widget build(BuildContext context) => _loading
      ? const Scaffold(body: Center(child: CircularProgressIndicator()))
      : _offerBiometrics
      ? biometricSetup(context)
      : pinPad(context);

  Widget biometricSetup(BuildContext context) => Scaffold(
    appBar: AppBar(actions: const [beaHeaderLogo]),
    body: SafeArea(
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const IconArrival(
                child: Icon(Icons.fingerprint, size: 52, color: navy),
              ),
              const SizedBox(height: 18),
              heading('Déverrouillez plus vite', size: 24),
              const SizedBox(height: 10),
              caption(
                'Activez Face ID ou l’empreinte de ce téléphone. Votre code PIN restera disponible.',
              ),
              const SizedBox(height: 24),
              FilledButton.icon(
                onPressed: _working ? null : _authenticateBiometrics,
                icon: const Icon(Icons.fingerprint),
                label: const Text('Activer Face ID / empreinte'),
              ),
              TextButton(
                onPressed: _working ? null : _continueWithPin,
                child: const Text('Continuer avec le code PIN'),
              ),
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(_error!, textAlign: TextAlign.center)
                    .animate(key: ValueKey(_error))
                    .shakeX(
                      duration: const Duration(milliseconds: 360),
                      hz: 3,
                      amount: 4,
                    ),
              ],
            ],
          ),
        ),
      ),
    ),
  );

  Future<void> _signInWithServerBiometrics() async {
    if (_working) return;
    final live = _Live.read(context);
    if (live == null) return;
    final controller = TextEditingController();
    final identifier = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Connexion biométrique BEA'),
        content: TextField(
          controller: controller,
          decoration: const InputDecoration(
            labelText: 'Email ou numéro client (BEA-XXXXXXXX)',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () =>
                Navigator.pop(dialogContext, controller.text.trim()),
            child: const Text('Continuer'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (!mounted || identifier == null || identifier.isEmpty) return;

    setState(() {
      _working = true;
      _error = null;
    });
    try {
      final challenge = await live.bank.createLoginChallenge(identifier);
      if (!mounted) return;
      final guidance = live.bank.loginGuidanceSession(challenge.id);
      final RecordedVideo? video;
      try {
        video = await live.recordChallenge(
          context,
          challenge,
          'Connexion Face ID BEA',
          guidanceSession: guidance,
        );
      } finally {
        await guidance?.close();
      }
      if (!mounted || video == null) return;
      await live.bank.uploadLoginVideo(challenge.id, video);
      await live.bank.verifyBiometricLogin(challenge.id);
      live.sessionExpired = false;
      unawaited(live.refresh());
      if (mounted) enterBank(context);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Connexion biométrique impossible. Réessayez.');
      }
    } finally {
      if (mounted) setState(() => _working = false);
    }
  }

  Widget pinPad(BuildContext context) => Scaffold(
    appBar: AppBar(actions: const [beaHeaderLogo]),
    body: SafeArea(
      child: LayoutBuilder(
        builder: (context, constraints) => SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 12, 24, 16),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: constraints.maxHeight - 28),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Column(
                  children: [
                    Stack(
                      clipBehavior: Clip.none,
                      children: [
                        Container(
                          padding: const EdgeInsets.all(4),
                          decoration: const BoxDecoration(
                            shape: BoxShape.circle,
                            color: Colors.white,
                          ),
                          child: portrait(40),
                        ),
                        Positioned(
                          bottom: 1,
                          right: -1,
                          child: Container(
                            padding: const EdgeInsets.all(5),
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: green,
                              border: Border.all(color: Colors.white, width: 2),
                            ),
                            child: const Icon(
                              Icons.verified_user_outlined,
                              color: Colors.white,
                              size: 14,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 17),
                    heading(
                      !_pinConfigured
                          ? (_pendingPin == null
                                ? 'Créez votre code BEA'
                                : 'Confirmez votre code')
                          : 'Bon retour, Ahmed',
                    ),
                    const SizedBox(height: 9),
                    caption(
                      !_pinConfigured
                          ? (_pendingPin == null
                                ? 'Choisissez un code PIN à 6 chiffres pour ce téléphone.'
                                : 'Saisissez-le à nouveau pour confirmer.')
                          : 'Saisissez votre code PIN pour déverrouiller l’application.',
                    ),
                    if (_Live.of(context)?.sessionExpired == true)
                      const Padding(
                        padding: EdgeInsets.only(top: 8),
                        child: Text(
                          'Votre session a expiré. Déverrouillez-vous pour vous reconnecter.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Color(0xffa73539)),
                        ),
                      ),
                    const SizedBox(height: 22),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Semantics(
                          label: '${pin.length} chiffres saisis sur 6',
                          child: ExcludeSemantics(
                            child: Row(
                              children: [
                                for (var index = 0; index < 6; index++)
                                  SizedBox(
                                    width: 27,
                                    child: AnimatedScale(
                                      scale: index < pin.length ? 1.15 : 1,
                                      duration: motionDuration(context),
                                      curve: Curves.easeOutBack,
                                      child: Icon(
                                        index < pin.length
                                            ? Icons.circle
                                            : Icons.circle_outlined,
                                        size: 12,
                                        color: navy,
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                    if (_pinConfigured &&
                        _biometricsAvailable &&
                        !_biometricsEnabled)
                      TextButton.icon(
                        onPressed: _working ? null : _authenticateBiometrics,
                        icon: const Icon(Icons.fingerprint, size: 18),
                        label: const Text('Activer Face ID / empreinte'),
                      ),
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child:
                            Text(
                                  _error!,
                                  textAlign: TextAlign.center,
                                  style: const TextStyle(
                                    color: Color(0xffa73539),
                                  ),
                                )
                                .animate(key: ValueKey(_error))
                                .shakeX(
                                  duration: const Duration(milliseconds: 360),
                                  hz: 3,
                                  amount: 4,
                                ),
                      ),
                    if (_Live.of(context) != null) ...[
                      const Padding(
                        padding: EdgeInsets.only(top: 8),
                        child: Text(
                          'Connexion au serveur de démonstration après déverrouillage.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: muted, fontSize: 11),
                        ),
                      ),
                      TextButton.icon(
                        onPressed:
                            _working ? null : _signInWithServerBiometrics,
                        icon: const Icon(Icons.face_retouching_natural, size: 18),
                        label: const Text('Connexion biométrique serveur (Face ID)'),
                      ),
                    ],
                  ],
                ),
                NumberPad(
                  onDigit: _addDigit,
                  onDelete: () {
                    if (!_working && pin.isNotEmpty) {
                      setState(() => pin = pin.substring(0, pin.length - 1));
                    }
                  },
                  onBiometric: _biometricsEnabled && !_offerBiometrics
                      ? _authenticateBiometrics
                      : null,
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}

class AccountOpening extends StatefulWidget {
  const AccountOpening({super.key, this.initialStep = 0});
  final int initialStep;
  @override
  State<AccountOpening> createState() => _AccountOpeningState();
}

class _AccountOpeningState extends State<AccountOpening> {
  static const _defaultWilayas = [
    'Alger',
    'Oran',
    'Constantine',
    'Annaba',
    'Blida',
    'Sétif',
    'Tlemcen',
    'Béjaïa',
    'Tizi Ouzou',
    'Batna',
  ];

  static const _documentFieldKeys = [
    'address_line',
    'commune',
    'postal_code',
    'first_name',
    'last_name',
  ];

  final form = GlobalKey<FormState>();
  final code = TextEditingController();
  final codeFocus = FocusNode();
  final _controllers = <String, TextEditingController>{};

  late int step = widget.initialStep.clamp(0, 2);
  int captures = 0;
  bool passport = false;
  Uint8List? frontPhoto;
  Uint8List? backPhoto;
  Uint8List? passportPhoto;
  bool terms = false;
  bool savings = false;
  String wilaya = 'Alger';
  List<String> _wilayaOptions = List<String>.of(_defaultWilayas);

  KycSession? kyc;
  bool readingCard = false;
  bool _hasAutofill = false;
  bool uploading = false;
  String? uploadError;
  Uint8List? _lastCardPhoto;

  TextEditingController _ctrl(String key) =>
      _controllers.putIfAbsent(key, TextEditingController.new);

  @override
  void dispose() {
    codeFocus.dispose();
    code.dispose();
    for (final c in _controllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  String _formatMrzDate(Object? raw) {
    final s = '${raw ?? ''}'.trim();
    if (!RegExp(r'^\d{6}$').hasMatch(s)) return s;
    return '${s.substring(4, 6)}/${s.substring(2, 4)}/${s.substring(0, 2)}';
  }

  Map<String, String> _extractServerMrzFields(Map<String, dynamic>? metadata) {
    final mrz = metadata?['mrz_data'];
    if (mrz is! Map<String, dynamic>) return const {};
    final fields = mrz['fields'];
    if (fields is! Map<String, dynamic>) return const {};
    final out = <String, String>{};
    void put(String targetKey, Object? val) {
      final text = val?.toString().trim() ?? '';
      if (text.isNotEmpty) out[targetKey] = text;
    }

    put('last_name', fields['surname']);
    put('first_name', fields['given_names']);
    put('document_number', fields['document_number']);
    put('nationality', fields['nationality']);
    put('sex', fields['sex']);
    if (fields['date_of_birth'] != null) {
      put('birth_date', _formatMrzDate(fields['date_of_birth']));
    }
    if (fields['expiry_date'] != null) {
      put('expiry_date', _formatMrzDate(fields['expiry_date']));
    }
    return out;
  }

  void _applyExtractedFields(Map<String, String> extracted) {
    for (final entry in extracted.entries) {
      if (entry.key == 'wilaya') {
        final rawW = entry.value.trim();
        if (rawW.isNotEmpty) {
          final match = _wilayaOptions.firstWhere(
            (w) => w.toLowerCase() == rawW.toLowerCase(),
            orElse: () => rawW,
          );
          if (!_wilayaOptions.contains(match)) {
            _wilayaOptions = [..._wilayaOptions, match];
          }
          wilaya = match;
        }
        continue;
      }
      _ctrl(entry.key).text = entry.value;
    }
    _hasAutofill = extracted.isNotEmpty;
  }

  Widget _formField(
    String key,
    String label, {
    Widget? prefixIcon,
    TextInputType? keyboard,
    String? example,
    bool required = true,
    bool Function(String)? valid,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 13),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 8),
        TextFormField(
          key: ValueKey(key),
          controller: _ctrl(key),
          decoration: InputDecoration(
            hintText: example,
            prefixIcon: prefixIcon,
            prefixIconConstraints: const BoxConstraints(minHeight: 40),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(14),
              borderSide: const BorderSide(color: navy, width: 1.5),
            ),
            fillColor: Colors.white,
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(14),
              borderSide: const BorderSide(color: Color(0xffe6ecf3)),
            ),
          ),
          keyboardType: keyboard,
          validator: (value) {
            final text = value?.trim() ?? '';
            if (required && text.isEmpty) {
              return 'Ce champ est obligatoire.';
            }
            if (valid != null && !valid(text)) {
              return 'Vérifiez ce champ.';
            }
            return null;
          },
        ),
      ],
    ),
  );

  Map<String, String> get personalInformation {
    final map = <String, String>{
      'first_name': _ctrl('first_name').text.trim(),
      'last_name': _ctrl('last_name').text.trim(),
      'mobile': _ctrl('mobile').text.trim(),
      'email': _ctrl('email').text.trim(),
      'address_line': _ctrl('address_line').text.trim(),
      'commune': _ctrl('commune').text.trim(),
      'postal_code': _ctrl('postal_code').text.trim(),
      'wilaya': wilaya,
      'country': 'DZ',
      'account_type': savings ? 'savings' : 'current',
    };
    for (final key in cardIdentityLabels.keys) {
      final val = _ctrl(key).text.trim();
      if (val.isNotEmpty) map.putIfAbsent(key, () => val);
    }
    return map..removeWhere((_, v) => v.isEmpty);
  }

  Uint8List? get pendingSide => passport
      ? (captures == 0 ? passportPhoto : null)
      : switch (captures) {
          0 => frontPhoto,
          1 => backPhoto,
          _ => null,
        };

  void setCurrentPhoto(Uint8List? photo) {
    if (passport) {
      passportPhoto = photo;
    } else if (captures == 0) {
      frontPhoto = photo;
    } else {
      backPhoto = photo;
    }
  }

  void clearDocumentPhotos() {
    captures = 0;
    frontPhoto = null;
    backPhoto = null;
    passportPhoto = null;
    _lastCardPhoto = null;
    _hasAutofill = false;
    wilaya = 'Alger';
    _wilayaOptions = List<String>.of(_defaultWilayas);
    for (final key in [..._documentFieldKeys, ...cardIdentityLabels.keys]) {
      _controllers[key]?.clear();
    }
  }

  /// Connected mode: sends one ID photo (API §8.1). Returns `true` on success.
  Future<bool> upload(_Live live, Uint8List photo) async {
    final type = imageContentType(photo);
    if (type == null) {
      setState(
        () => uploadError = 'Format photo non pris en charge (JPEG ou PNG).',
      );
      return false;
    }
    setState(() {
      uploading = true;
      uploadError = null;
    });
    try {
      await live.ensureSession();
      var session = kyc;
      if (session == null || !session.allows('upload_document_image')) {
        if (captures > 0) {
          throw const ApiException(
            statusCode: 410,
            code: 'SESSION_EXPIRED',
            message:
                'Le dossier n’est plus modifiable. Recommencez par le recto.',
          );
        }
        session = await live.bank.createKycSession();
      }
      if (!session.allows('upload_document_image')) {
        throw const ApiException(
          statusCode: 409,
          code: 'INVALID_STATE_TRANSITION',
          message: 'Le dossier n’accepte pas de document pour le moment.',
        );
      }
      kyc = session;
      final updated = await live.bank.uploadDocumentImage(
        session.id,
        side: captures == 0 ? DocumentSide.front : DocumentSide.back,
        type: passport ? DocumentType.passport : DocumentType.nationalId,
        bytes: photo,
        contentType: type,
      );
      if (mounted) setState(() => kyc = updated);
      return true;
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          uploadError = e.message;
          // An expired session cannot take the remaining side: restart.
          if (e.statusCode == 410) {
            kyc = null;
            clearDocumentPhotos();
          }
        });
      }
      return false;
    } catch (_) {
      if (mounted) setState(() => uploadError = 'L’envoi a échoué. Réessayez.');
      return false;
    } finally {
      if (mounted) setState(() => uploading = false);
    }
  }

  Future<void> advance() async {
    if (uploading || readingCard) return;
    final live = _Live.read(context);

    // Step 0: ID & residence capture -> extract OCR + server MRZ for autofill
    if (step == 0) {
      if (captures < (passport ? 1 : 2)) {
        final title = passport
            ? 'Passeport'
            : captures == 0
            ? 'Recto du document'
            : 'Verso du document';
        var photo = pendingSide;
        photo ??= await (live == null
            ? open<Uint8List>(context, _PhotoCapture(title: title))
            : live.takePhoto(context, title));
        if (!mounted || photo == null) return;
        setState(() {
          _lastCardPhoto = photo;
          setCurrentPhoto(photo);
        });
        if (live != null && !await upload(live, photo)) return;
        if (mounted) setState(() => captures++);
        return;
      }

      setState(() => readingCard = true);
      Map<String, String> merged = {};
      try {
        final deviceFields = await readCardFields([
          if (passport && passportPhoto != null) passportPhoto!,
          if (!passport && frontPhoto != null) frontPhoto!,
          if (!passport && backPhoto != null) backPhoto!,
        ]);
        final mrzFields = _extractServerMrzFields(kyc?.documentMetadata);
        merged = {...mrzFields, ...deviceFields};
      } finally {
        if (mounted) setState(() => readingCard = false);
      }
      if (!mounted) return;
      setState(() {
        _applyExtractedFields(merged);
        step = 1;
      });
      return;
    }

    // Step 1: Pre-filled identity, residence address & contact details
    if (step == 1) {
      if (!form.currentState!.validate()) return;
      FocusManager.instance.primaryFocus?.unfocus();
      setState(() => step = 2);
      return;
    }

    // Step 2: SMS verification -> Biometric challenge
    if (step == 2) {
      final restart = await open<bool>(
        context,
        BiometricVerification(
          kycSessionId: kyc?.id,
          personalInformation: personalInformation,
        ),
      );
      if (mounted && restart == true) {
        setState(() {
          kyc = null;
          clearDocumentPhotos();
          step = 0;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final extraIdExpanded = cardIdentityLabels.keys
        .skip(2)
        .any((k) => _ctrl(k).text.trim().isNotEmpty);
    return Scaffold(
      appBar: AppBar(
        actions: const [beaHeaderLogo],
        title: Text(
          step == 0 ? 'Vérification d’identité' : 'Ouverture de compte',
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w700,
            color: ink,
          ),
        ),
        centerTitle: true,
        leading: BackButton(
          onPressed: () {
            if (step == 0) {
              Navigator.pop(context);
            } else if (!uploading && !readingCard) {
              setState(() => step--);
            }
          },
        ),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(23, 0, 23, 12),
          child: Column(
            children: [
              Row(
                children: [
                  for (int i = 0; i < 4; i++)
                    Expanded(
                      child: AnimatedContainer(
                        duration: motionDuration(context),
                        height: 4,
                        margin: const EdgeInsets.only(right: 4),
                        decoration: BoxDecoration(
                          color: i <= step ? teal : const Color(0xffe8edf2),
                          borderRadius: BorderRadius.circular(6),
                        ),
                      ),
                    ),
                ],
              ),
              const SizedBox(height: 9),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Flexible(child: caption('Étape ${step + 1} sur 4')),
                  const SizedBox(width: 12),
                  Flexible(
                    child: caption(
                      const [
                        'Pièce d’identité',
                        'Informations',
                        'SMS',
                      ][step],
                    ),
                  ),
                ],
              ),
              Expanded(
                child: Reveal(
                  change: (step, captures),
                  child: ListView(
                    padding: const EdgeInsets.symmetric(vertical: 24),
                    children: [
                      if (step == 0) ...[
                        DocumentCapture(
                          captures: captures + (pendingSide == null ? 0 : 1),
                          pendingUpload: pendingSide != null,
                          passport: passport,
                          frontPhoto: frontPhoto,
                          backPhoto: backPhoto,
                          passportPhoto: passportPhoto,
                          onSelect: (v) {
                            if (v == passport || uploading || readingCard) return;
                            setState(() {
                              passport = v;
                              clearDocumentPhotos();
                              // All sides of one dossier share a document type.
                              kyc = null;
                              uploadError = null;
                            });
                          },
                        ),
                        if (_Live.of(context) != null) ...[
                          const SizedBox(height: 14),
                          if (_lastCardPhoto != null)
                            _CardScanPreview(
                              bytes: _lastCardPhoto!,
                              scanning: uploading,
                              error: uploadError,
                              documentMetadata: kyc?.documentMetadata,
                            ),
                          const SizedBox(height: 10),
                          caption(
                            uploading
                                ? 'Analyse IA et extraction en cours sur le serveur…'
                                : 'Mode connecté · validation IA réelle activée.',
                          ),
                          if (uploadError != null)
                            Semantics(
                              liveRegion: true,
                              child: Text(
                                uploadError!,
                                style: const TextStyle(
                                  color: Color(0xffc63737),
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                          if (uploadError != null &&
                              pendingSide != null &&
                              !uploading)
                            TextButton(
                              onPressed: () => setState(() {
                                setCurrentPhoto(null);
                                uploadError = null;
                              }),
                              child: const Text('Reprendre la photo'),
                            ),
                        ],
                      ],
                      if (step == 1)
                        Form(
                          key: form,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              heading('Vos informations'),
                              const SizedBox(height: 8),
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: _hasAutofill
                                      ? const Color(0xffe6f5ef)
                                      : const Color(0xfff4f7fb),
                                  borderRadius: BorderRadius.circular(14),
                                  border: Border.all(
                                    color: _hasAutofill
                                        ? const Color(0xffb4e3cd)
                                        : const Color(0xffdbe4ee),
                                  ),
                                ),
                                child: Row(
                                  children: [
                                    Icon(
                                      _hasAutofill
                                          ? Icons.auto_awesome
                                          : Icons.edit_note_outlined,
                                      color: _hasAutofill ? green : navy,
                                      size: 20,
                                    ),
                                    const SizedBox(width: 10),
                                    Expanded(
                                      child: Text(
                                        _hasAutofill
                                            ? 'Pré-rempli automatiquement depuis votre pièce. Vérifiez et complétez les champs manquants.'
                                            : 'Vérifiez ou complétez vos informations exactes comme sur votre pièce.',
                                        style: TextStyle(
                                          color: _hasAutofill ? ink : muted,
                                          fontSize: 12.5,
                                          height: 1.4,
                                          fontWeight: _hasAutofill
                                              ? FontWeight.w600
                                              : FontWeight.w400,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(height: 18),
                              Row(
                                children: [
                                  Expanded(
                                    child: _formField(
                                      'first_name',
                                      'Prénom',
                                      example: 'Ahmed',
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: _formField(
                                      'last_name',
                                      'Nom',
                                      example: 'Benali',
                                    ),
                                  ),
                                ],
                              ),
                              _formField(
                                'address_line',
                                'Adresse de résidence',
                                example: '12 rue Didouche Mourad',
                                keyboard: TextInputType.streetAddress,
                                prefixIcon: const Icon(Icons.home_outlined),
                              ),
                              Row(
                                children: [
                                  Expanded(
                                    flex: 3,
                                    child: _formField(
                                      'commune',
                                      'Commune',
                                      example: 'Alger Centre',
                                      prefixIcon: const Icon(
                                        Icons.location_city_outlined,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    flex: 2,
                                    child: _formField(
                                      'postal_code',
                                      'Code postal',
                                      example: '16000',
                                      required: false,
                                      keyboard: TextInputType.number,
                                      valid: (s) =>
                                          s.isEmpty ||
                                          RegExp(r'^\d{5}$').hasMatch(s),
                                    ),
                                  ),
                                ],
                              ),
                              DropdownButtonFormField<String>(
                                initialValue: wilaya,
                                decoration: const InputDecoration(
                                  labelText: 'Wilaya de résidence',
                                ),
                                items: [
                                  for (final name in _wilayaOptions)
                                    DropdownMenuItem(
                                      value: name,
                                      child: Text(name),
                                    ),
                                ],
                                onChanged: (value) =>
                                    setState(() => wilaya = value ?? wilaya),
                              ),
                              const SizedBox(height: 10),
                              ExpansionTile(
                                title: const Text(
                                  'Autres informations de la pièce',
                                  style: TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                tilePadding: EdgeInsets.zero,
                                maintainState: true,
                                initiallyExpanded: extraIdExpanded,
                                children: [
                                  for (final entry
                                      in cardIdentityLabels.entries.skip(2))
                                    _formField(
                                      entry.key,
                                      entry.value,
                                      required: false,
                                    ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              _formField(
                                'mobile',
                                'Numéro de mobile',
                                prefixIcon: Padding(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 12,
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Semantics(
                                        label: 'Algérie',
                                        image: true,
                                        child: ClipRRect(
                                          borderRadius: BorderRadius.circular(
                                            3,
                                          ),
                                          child: SvgPicture.asset(
                                            'assets/icons/algeria.svg',
                                            width: 24,
                                            height: 16,
                                            excludeFromSemantics: true,
                                          ),
                                        ),
                                      ),
                                      const SizedBox(width: 7),
                                      const Text(
                                        '+213',
                                        style: TextStyle(
                                          color: ink,
                                          fontWeight: FontWeight.w600,
                                        ),
                                      ),
                                      const SizedBox(width: 10),
                                      const SizedBox(
                                        height: 20,
                                        child: VerticalDivider(
                                          width: 1,
                                          color: Color(0xffd3dfe9),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                example: '661 23 45 45',
                                keyboard: TextInputType.phone,
                                valid: (s) => RegExp(
                                  r'^[567][0-9]{8}$',
                                ).hasMatch(s.replaceAll(' ', '')),
                              ),
                              caption(
                                'Un code de vérification vous sera envoyé par SMS.',
                              ),
                              const SizedBox(height: 14),
                              _formField(
                                'email',
                                'Adresse e-mail',
                                example: 'ahmed.benali@mail.dz',
                                keyboard: TextInputType.emailAddress,
                                valid: (s) =>
                                    RegExp(r'^\S+@\S+\.\S+$').hasMatch(s),
                              ),
                              const SizedBox(height: 6),
                              const Text('Type de compte'),
                              const SizedBox(height: 8),
                              Row(
                                children: [
                                  for (final (value, label, sub) in const [
                                    (
                                      false,
                                      'Compte courant',
                                      'Opérations du quotidien',
                                    ),
                                    (
                                      true,
                                      'Compte épargne',
                                      'Faites fructifier',
                                    ),
                                  ])
                                    Expanded(
                                      child: Padding(
                                        padding: EdgeInsets.only(
                                          right: value ? 0 : 6,
                                          left: value ? 6 : 0,
                                        ),
                                        child: InkWell(
                                          onTap: () =>
                                              setState(() => savings = value),
                                          child: Container(
                                            padding: const EdgeInsets.all(12),
                                            decoration: BoxDecoration(
                                              color: value == savings
                                                  ? const Color(0xffeef4fa)
                                                  : Colors.white,
                                              borderRadius:
                                                  BorderRadius.circular(16),
                                              border: Border.all(
                                                color: value == savings
                                                    ? navy
                                                    : const Color(0xffe6ecf3),
                                              ),
                                            ),
                                            child: Column(
                                              crossAxisAlignment:
                                                  CrossAxisAlignment.start,
                                              children: [
                                                Text(
                                                  label,
                                                  style: const TextStyle(
                                                    fontWeight: FontWeight.w700,
                                                    fontSize: 14,
                                                  ),
                                                ),
                                                const SizedBox(height: 4),
                                                Text(
                                                  sub,
                                                  style: const TextStyle(
                                                    color: muted,
                                                    fontSize: 11,
                                                  ),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                              CheckboxListTile(
                                value: terms,
                                contentPadding: EdgeInsets.zero,
                                controlAffinity:
                                    ListTileControlAffinity.leading,
                                onChanged: (value) =>
                                    setState(() => terms = value ?? false),
                                title: const Text(
                                  'J’accepte les conditions générales et la politique de confidentialité de la BEA.',
                                  style: TextStyle(fontSize: 13),
                                ),
                              ),
                            ],
                          ),
                        ),
                      if (step == 2) ...[
                        heading('Vérifiez votre mobile'),
                        const SizedBox(height: 12),
                        caption(
                          _Live.of(context) == null
                              ? 'Démonstration · Utilisez le code 123456.'
                              : 'Code SMS simulé : aucun SMS n’est envoyé par le serveur. Utilisez le code 123456.',
                        ),
                        const SizedBox(height: 24),
                        Stack(
                          children: [
                            ExcludeSemantics(
                              child: Row(
                                children: [
                                  for (var index = 0; index < 6; index++)
                                    Expanded(
                                      child: AnimatedContainer(
                                        duration: motionDuration(context),
                                        alignment: Alignment.center,
                                        height: 56,
                                        margin: EdgeInsets.only(
                                          left: index == 0 ? 0 : 6,
                                        ),
                                        decoration: BoxDecoration(
                                          color: code.text.length > index
                                              ? const Color(0xffeef6fc)
                                              : Colors.white,
                                          borderRadius: BorderRadius.circular(
                                            14,
                                          ),
                                          border: Border.all(
                                            color:
                                                index == code.text.length &&
                                                    codeFocus.hasFocus
                                                ? teal
                                                : const Color(0xffdbe4ec),
                                          ),
                                        ),
                                        child: Reveal(
                                          change: index < code.text.length
                                              ? code.text[index]
                                              : null,
                                          from: const Offset(0, 5),
                                          child: Text(
                                            index < code.text.length
                                                ? '•'
                                                : '·',
                                            style: TextStyle(
                                              fontSize: 23,
                                              fontWeight: FontWeight.w700,
                                              color: index < code.text.length
                                                  ? navy
                                                  : const Color(0xffa5b4c1),
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                            Positioned.fill(
                              child: TextField(
                                controller: code,
                                focusNode: codeFocus,
                                obscureText: true,
                                onTap: () => setState(() {}),
                                autofillHints: const [
                                  AutofillHints.oneTimeCode,
                                ],
                                style: const TextStyle(
                                  color: Colors.transparent,
                                ),
                                showCursor: false,
                                keyboardType: TextInputType.number,
                                inputFormatters: [
                                  FilteringTextInputFormatter.digitsOnly,
                                  LengthLimitingTextInputFormatter(6),
                                ],
                                onChanged: (_) => setState(() {}),
                                decoration: const InputDecoration(
                                  filled: false,
                                  hintText: 'Code de vérification',
                                  hintStyle: TextStyle(
                                    color: Colors.transparent,
                                  ),
                                  enabledBorder: InputBorder.none,
                                  focusedBorder: InputBorder.none,
                                  border: InputBorder.none,
                                ),
                              ),
                            ),
                          ],
                        ),
                        if (code.text.length == 6 && code.text != '123456')
                          const Padding(
                            padding: EdgeInsets.only(top: 10),
                            child: Text(
                              'Code incorrect. Réessayez.',
                              style: TextStyle(color: Color(0xffc63737)),
                            ),
                          ),
                      ],
                    ],
                  ),
                ),
              ),
              FilledButton(
                onPressed:
                    [
                      !uploading && !readingCard,
                      terms,
                      code.text == '123456',
                    ][step]
                    ? advance
                    : null,
                child: Text(
                  [
                    readingCard
                        ? 'Lecture du document…'
                        : uploading
                        ? 'Envoi en cours…'
                        : pendingSide != null
                        ? 'Réessayer l’envoi'
                        : captures >= (passport ? 1 : 2)
                        ? 'Vérifier mes informations'
                        : captures == 0
                        ? (passport
                              ? 'Capturer la page identité'
                              : 'Capturer le recto')
                        : 'Capturer le verso',
                    'Recevoir le code',
                    'Vérifier le code',
                  ][step],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CardScanPreview extends StatefulWidget {
  const _CardScanPreview({
    required this.bytes,
    required this.scanning,
    required this.error,
    required this.documentMetadata,
  });

  final Uint8List bytes;
  final bool scanning;
  final String? error;
  final Map<String, dynamic>? documentMetadata;

  @override
  State<_CardScanPreview> createState() => _CardScanPreviewState();
}

class _CardScanPreviewState extends State<_CardScanPreview>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1400),
  )..repeat(reverse: true);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final validations =
        widget.documentMetadata?['card_validations'] as Map<String, dynamic>?;
    final frontVal = validations?['front'] as Map<String, dynamic>?;
    final rawBox = frontVal?['portrait_bbox'] as List<dynamic>?;
    final mrz = widget.documentMetadata?['mrz_data'] as Map<String, dynamic>?;
    final mrzFields = mrz?['fields'] as Map<String, dynamic>?;
    final confirmed = !widget.scanning && widget.error == null && validations != null;
    final borderColor = widget.error != null
        ? const Color(0xffc63737)
        : confirmed
        ? const Color(0xff16a34a)
        : teal;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          height: 190,
          width: double.infinity,
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: borderColor, width: 2),
            color: const Color(0xff0b2340),
          ),
          child: LayoutBuilder(
            builder: (context, constraints) => Stack(
              fit: StackFit.expand,
              children: [
                Image.memory(widget.bytes, fit: BoxFit.contain),
                if (widget.scanning)
                  AnimatedBuilder(
                    animation: _controller,
                    builder: (_, _) => CustomPaint(
                      painter: _ScanGridPainter(_controller.value),
                    ),
                  ),
                if (confirmed && rawBox != null && rawBox.length == 4)
                  Positioned(
                    left: (rawBox[0] as num).toDouble() * constraints.maxWidth,
                    top: (rawBox[1] as num).toDouble() * constraints.maxHeight,
                    width: (rawBox[2] as num).toDouble() * constraints.maxWidth,
                    height: (rawBox[3] as num).toDouble() * constraints.maxHeight,
                    child: Container(
                      decoration: BoxDecoration(
                        border: Border.all(
                          color: const Color(0xff22c55e),
                          width: 2,
                        ),
                        borderRadius: BorderRadius.circular(4),
                      ),
                    ),
                  ),
                Positioned(
                  left: 8,
                  bottom: 8,
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: const Color(0xcc092642),
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      widget.scanning
                          ? 'Scan IA & extraction…'
                          : widget.error != null
                          ? 'Carte refusée — reprenez la photo'
                          : 'Confirmé · Qualité ${frontVal?['quality'] ?? 'OK'}',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
        if (confirmed && mrz != null) ...[
          const SizedBox(height: 8),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: const Color(0xfff8fafc),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: const Color(0xffdbe3ee)),
            ),
            child: mrzFields != null
                ? Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'MRZ extraite (${mrzFields['format'] ?? 'ICAO'}) · '
                        '${mrzFields['checksum_valid'] == true ? 'Checksum valide ✓' : 'Checksum à vérifier'}',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: navy,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${mrzFields['surname'] ?? ''} ${mrzFields['given_names'] ?? ''} · '
                        'N° ${mrzFields['document_number'] ?? '-'} · '
                        'Né(e): ${mrzFields['date_of_birth'] ?? '-'} · '
                        'Exp: ${mrzFields['expiry_date'] ?? '-'}',
                        style: const TextStyle(fontSize: 12, color: ink),
                      ),
                    ],
                  )
                : Text(
                    'MRZ (${mrz['status'] ?? 'UNAVAILABLE'}) : ${mrz['detail'] ?? ''}',
                    style: const TextStyle(fontSize: 12, color: muted),
                  ),
          ),
        ],
      ],
    );
  }
}

class _ScanGridPainter extends CustomPainter {
  const _ScanGridPainter(this.progress);
  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final gridPaint = Paint()
      ..color = const Color(0x3300a9ce)
      ..strokeWidth = 1;
    const step = 18.0;
    for (double x = 0; x < size.width; x += step) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), gridPaint);
    }
    for (double y = 0; y < size.height; y += step) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), gridPaint);
    }
    final y = progress * size.height;
    final beamPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [Color(0x0000a9ce), Color(0xcc00e5ff), Color(0x0000a9ce)],
      ).createShader(Rect.fromLTWH(0, y - 14, size.width, 28));
    canvas.drawRect(Rect.fromLTWH(0, y - 14, size.width, 28), beamPaint);
  }

  @override
  bool shouldRepaint(_ScanGridPainter oldDelegate) =>
      oldDelegate.progress != progress;
}
