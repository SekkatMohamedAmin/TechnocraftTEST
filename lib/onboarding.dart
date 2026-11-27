part of 'main.dart';

class Intro extends StatefulWidget {
  const Intro({super.key, this.onLogin, this.onStart});
  final VoidCallback? onLogin;
  final VoidCallback? onStart;
  @override
  State<Intro> createState() => _IntroState();
}

class _IntroState extends State<Intro> {
  int step = 0;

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
                    IconArrival(
                      child: Image.asset('assets/bea-lockup.png', height: 36),
                    ),
                    const SizedBox(height: 40),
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
                          IntrinsicHeight(
                            child: Row(
                              children: [
                                for (final (i, asset, label) in const [
                                  (0, 'security', 'Sécurité\nrenforcée'),
                                  (1, 'instant', 'Accès\ninstantané'),
                                  (2, 'payments', 'Paiements\nsimplifiés'),
                                ]) ...[
                                  if (i > 0)
                                    const VerticalDivider(
                                      width: 1,
                                      thickness: 1,
                                      color: Color(0x26ffffff),
                                    ),
                                  Expanded(
                                    child: Column(
                                      children: [
                                        SvgPicture.asset(
                                          'assets/icons/$asset.svg',
                                          width: 28,
                                          height: 28,
                                          colorFilter: const ColorFilter.mode(
                                            Color(0xff58d5ef),
                                            BlendMode.srcIn,
                                          ),
                                        ),
                                        const SizedBox(height: 10),
                                        Text(
                                          label,
                                          textAlign: TextAlign.center,
                                          style: const TextStyle(
                                            color: Colors.white,
                                            fontWeight: FontWeight.w600,
                                            fontSize: 12.5,
                                            height: 1.25,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ],
                            ),
                          ),
                          const SizedBox(height: 28),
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
                                foregroundColor: const Color(0xff8fe3f5),
                                side: const BorderSide(
                                  color: Color(0x8cffffff),
                                ),
                                textStyle: const TextStyle(
                                  fontFamily: 'Plus Jakarta Sans',
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                              onPressed:
                                  widget.onLogin ??
                                  () => open(context, const SignIn()),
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
                              : 'Ouvrez votre compte en quelques minutes',
                          size: 28,
                        ),
                        const SizedBox(height: 12),
                        ConstrainedBox(
                          constraints: const BoxConstraints(minHeight: 66),
                          child: Text(
                            step == 1
                                ? 'Gérez vos comptes, effectuez vos paiements et vos virements en toute sécurité, où que vous soyez.'
                                : 'Une vérification d’identité biométrique, chiffrée et conforme, sans vous déplacer en agence.',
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
                child: Text(
                  'BEA',
                  style: TextStyle(color: navy, fontWeight: FontWeight.w800),
                ),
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

  Widget identityIllustration() => Stack(
    alignment: Alignment.center,
    children: [
      Transform.translate(
        offset: const Offset(0, 6),
        child: Container(
          width: 230,
          height: 280,
          decoration: BoxDecoration(
            shape: BoxShape.rectangle,
            borderRadius: BorderRadius.circular(160),
            border: Border.all(color: teal, width: 2),
          ),
        ),
      ),
      ClipOval(
        child: Image.asset(
          'assets/face.jpg',
          width: 210,
          height: 270,
          fit: BoxFit.cover,
        ),
      ),
      Positioned(
        left: 4,
        top: 65,
        child: pill(Icons.check, 'Pièce d’identité'),
      ),
      Positioned(
        right: 0,
        top: 145,
        child: pill(Icons.check, 'Selfie & vivacité'),
      ),
      Positioned(
        left: 18,
        bottom: 54,
        child: pill(Icons.check, 'Données chiffrées'),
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

class SignIn extends StatefulWidget {
  const SignIn({super.key});
  @override
  State<SignIn> createState() => _SignInState();
}

class _SignInState extends State<SignIn> {
  String pin = '';
  bool visible = false;
  @override
  Widget build(BuildContext context) => _Live.of(context) != null
      // The backend only offers a development login: no PIN, no Face ID.
      ? const _ConnectedSignIn()
      : pinPad(context);

  Widget pinPad(BuildContext context) => Scaffold(
    appBar: AppBar(
      actions: [
        Padding(
          padding: const EdgeInsets.only(right: 24),
          child: Image.asset('assets/bea-mark.png', height: 24),
        ),
      ],
    ),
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
                    heading('Bon retour, Ahmed'),
                    const SizedBox(height: 9),
                    caption('Démo · Saisissez six chiffres fictifs'),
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
                                      child: index < pin.length && visible
                                          ? Text(
                                              pin[index],
                                              textAlign: TextAlign.center,
                                            )
                                          : Icon(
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
                        IconButton(
                          onPressed: () => setState(() => visible = !visible),
                          tooltip: visible
                              ? 'Masquer le code'
                              : 'Afficher le code',
                          icon: Icon(
                            visible
                                ? Icons.visibility_off_outlined
                                : Icons.visibility_outlined,
                            size: 18,
                          ),
                        ),
                      ],
                    ),
                    TextButton(
                      onPressed: () => info(
                        context,
                        'Code secret oublié ?',
                        'Dans cette démonstration, utilisez six chiffres de votre choix.',
                      ),
                      child: const Text('Code secret oublié ?'),
                    ),
                  ],
                ),
                NumberPad(
                  onDigit: (digit) {
                    if (pin.length >= 6) return;
                    setState(() => pin += digit);
                    if (pin.length == 6) enterBank(context);
                  },
                  onDelete: () {
                    if (pin.isNotEmpty) {
                      setState(() => pin = pin.substring(0, pin.length - 1));
                    }
                  },
                  onBiometric: () async {
                    final failed = _DemoCases.enabled(
                      context,
                      DemoCase.biometric,
                    );
                    await showBiometricSignIn(context, failed);
                    if (context.mounted && !failed) enterBank(context);
                  },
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
  final form = GlobalKey<FormState>();
  final code = TextEditingController();
  final codeFocus = FocusNode();
  late int step = widget.initialStep;
  int captures = 0;
  bool passport = false;
  bool terms = false;
  bool savings = false;
  String wilaya = 'Alger';

  /// Connected mode: form values sent as `personal_information` on submit.
  final details = <String, String>{};
  KycSession? kyc;
  bool uploading = false;
  String? uploadError;

  @override
  void dispose() {
    codeFocus.dispose();
    code.dispose();
    super.dispose();
  }

  Widget field(
    String label, {
    String? prefix,
    TextInputType? keyboard,
    String? example,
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
          initialValue: example,
          decoration: InputDecoration(
            prefixText: prefix,
            fillColor: Colors.white,
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(14),
              borderSide: const BorderSide(color: Color(0xffe6ecf3)),
            ),
          ),
          keyboardType: keyboard,
          onSaved: (value) => details[label] = value?.trim() ?? '',
          validator: (value) =>
              (valid?.call(value?.trim() ?? '') ??
                  (value?.trim().isNotEmpty == true))
              ? null
              : 'Vérifiez ce champ.',
        ),
      ],
    ),
  );

  Map<String, String> get personalInformation => {
    'first_name': details['Prénom'] ?? '',
    'last_name': details['Nom'] ?? '',
    'mobile': details['Numéro de mobile'] ?? '',
    'email': details['Adresse e-mail'] ?? '',
    'wilaya': wilaya,
    'account_type': savings ? 'savings' : 'current',
  };

  /// Connected mode: sends one ID photo (API §8.1). Returns `true` on success.
  Future<bool> upload(_Live live, Uint8List photo) async {
    final type = imageContentType(photo);
    if (type == null) {
      setState(() => uploadError = 'Format photo non pris en charge (JPEG ou PNG).');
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
            message: 'Le dossier n’est plus modifiable. Recommencez par le recto.',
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
            captures = 0;
          }
        });
      }
      return false;
    } finally {
      if (mounted) setState(() => uploading = false);
    }
  }

  Future<void> advance() async {
    if (step == 0 && !form.currentState!.validate()) return;
    if (step == 0) form.currentState!.save();
    final live = _Live.read(context);
    if (step == 2 && captures < (passport ? 1 : 2)) {
      final title = passport
          ? 'Passeport'
          : captures == 0
          ? 'Recto du document'
          : 'Verso du document';
      final photo = live == null
          ? await open<Uint8List>(context, _PhotoCapture(title: title))
          : await live.takePhoto(context, title);
      if (!mounted || photo == null) return;
      if (live != null && !await upload(live, photo)) return;
      if (mounted) setState(() => captures++);
      return;
    }
    if (step == 2) {
      if (live == null) {
        open(context, const BiometricVerification());
        return;
      }
      final restart = await open<bool>(
        context,
        BiometricVerification(
          kycSessionId: kyc?.id,
          personalInformation: personalInformation,
        ),
      );
      // A rejected or expired dossier cannot continue: start a new one.
      if (mounted && restart == true) {
        setState(() {
          kyc = null;
          captures = 0;
        });
      }
      return;
    }

    setState(() => step++);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(
        step == 2 ? 'Vérification d’identité' : 'Ouverture de compte',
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
          } else {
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
                      'Informations',
                      'SMS',
                      'Pièce d’identité',
                      'Biométrie',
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
                    Offstage(
                      offstage: step != 0,
                      child: Form(
                        key: form,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            heading('Faisons connaissance'),
                            const SizedBox(height: 8),
                            caption(
                              'Ces informations doivent correspondre à votre pièce d’identité.',
                            ),
                            const SizedBox(height: 20),
                            Row(
                              children: [
                                Expanded(
                                  child: field('Prénom', example: 'Ahmed'),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: field('Nom', example: 'Benali'),
                                ),
                              ],
                            ),
                            field(
                              'Numéro de mobile',
                              prefix: '🇩🇿   +213   ',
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
                            field(
                              'Adresse e-mail',
                              example: 'ahmed.benali@mail.dz',
                              keyboard: TextInputType.emailAddress,
                              valid: (s) =>
                                  RegExp(r'^\S+@\S+\.\S+$').hasMatch(s),
                            ),
                            DropdownButtonFormField<String>(
                              initialValue: wilaya,
                              decoration: const InputDecoration(
                                labelText: 'Wilaya de résidence',
                              ),
                              items: [
                                for (final name in const [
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
                                ])
                                  DropdownMenuItem(
                                    value: name,
                                    child: Text(name),
                                  ),
                              ],
                              onChanged: (value) =>
                                  setState(() => wilaya = value ?? wilaya),
                            ),
                            const SizedBox(height: 18),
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
                                  (true, 'Compte épargne', 'Faites fructifier'),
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
                                            borderRadius: BorderRadius.circular(
                                              16,
                                            ),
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
                              controlAffinity: ListTileControlAffinity.leading,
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
                    ),
                    if (step == 1) ...[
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
                                        borderRadius: BorderRadius.circular(14),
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
                                              ? code.text[index]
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
                              onTap: () => setState(() {}),
                              autofillHints: const [AutofillHints.oneTimeCode],
                              style: const TextStyle(color: Colors.transparent),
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
                                hintStyle: TextStyle(color: Colors.transparent),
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
                    if (step == 2)
                      DocumentCapture(
                        captures: captures,
                        passport: passport,
                        onSelect: (v) => setState(() {
                          passport = v;
                          captures = 0;
                          // All sides of one dossier share a document type.
                          kyc = null;
                          uploadError = null;
                        }),
                      ),
                    if (step == 2 && _Live.of(context) != null) ...[
                      const SizedBox(height: 14),
                      caption(
                        uploading
                            ? 'Envoi du document au service bancaire…'
                            : 'Mode connecté · session ouverte par la connexion de démonstration (serveur de développement).',
                      ),
                      if (uploadError != null)
                        Semantics(
                          liveRegion: true,
                          child: Text(
                            uploadError!,
                            style: const TextStyle(color: Color(0xffc63737)),
                          ),
                        ),
                    ],
                  ],
                ),
              ),
            ),
            FilledButton(
              onPressed:
                  [terms, code.text == '123456', !uploading, true][step]
                  ? advance
                  : null,
              child: Text(
                [
                  'Recevoir le code',
                  'Vérifier le code',
                  captures >= (passport ? 1 : 2)
                      ? 'Continuer'
                      : captures == 0
                      ? 'Capturer le recto'
                      : 'Capturer le verso',
                  'Continuer',
                ][step],
              ),
            ),
          ],
        ),
      ),
    ),
  );
}
