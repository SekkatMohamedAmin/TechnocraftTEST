// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter/foundation.dart'
    show
        kIsWeb,
        defaultTargetPlatform,
        LicenseRegistry,
        LicenseEntryWithLineBreaks;
import 'package:flutter_svg/flutter_svg.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:image_picker/image_picker.dart'
    show ImagePicker, ImageSource, CameraDevice;
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:file_saver/file_saver.dart';
import 'package:share_plus/share_plus.dart';
import 'package:pdf/widgets.dart' as pdf;
import 'package:pdf/pdf.dart' show PdfColor;
import 'dart:async';

import 'core/camera/release_capture.dart';
import 'app/motion.dart';
import 'core/bank/api_bank_backend.dart';
import 'core/bank/bank_backend.dart';
import 'core/bank/challenge_directions.dart';
import 'core/bank/demo_bank_backend.dart';
import 'core/config/app_config.dart';
import 'core/network/api_exception.dart';
import 'features/liveness/challenge_recorder.dart';

part 'onboarding.dart';
part 'banking.dart';
part 'verification.dart';
part 'payments.dart';
part 'preview.dart';
part 'capture.dart';
part 'connected.dart';

const navy = Color(0xff063b70);
const ink = Color(0xff122b3f);
const muted = Color(0xff6b7c8e);
const teal = Color(0xff00a9ce);
const paper = Color(0xfff7f9fc);
const green = Color(0xff12936b);

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  LicenseRegistry.addLicense(() async* {
    yield LicenseEntryWithLineBreaks(const [
      'Flaticon Uicons',
    ], await rootBundle.loadString('assets/icons/FLATICON-LICENSE.txt'));
  });
  // Same designed screens in both modes: with API_BASE_URL they run against
  // the FastAPI backend, otherwise as the local design preview.
  runApp(
    BeaApp(
      backend: AppConfig.apiBaseUrl.isEmpty
          ? DemoBankBackend()
          : ApiBankBackend(),
    ),
  );
}

class BeaApp extends StatefulWidget {
  const BeaApp({
    super.key,
    this.backend,
    this.capture = const CaptureDevices(),
  });

  /// Defaults to [DemoBankBackend] (design preview).
  final BankBackend? backend;
  final CaptureDevices capture;

  @override
  State<BeaApp> createState() => _BeaAppState();
}

class _BeaAppState extends State<BeaApp> {
  final wallet = _DemoWallet();
  late final BankBackend bank = widget.backend ?? DemoBankBackend();
  late final _Live? live = bank.isLive ? _Live(bank, widget.capture) : null;

  @override
  void initState() {
    super.initState();
    bank.onSessionExpired = () {
      live?.clear();
      live?.sessionExpired = true;
      navigator.currentState?.pushAndRemoveUntil(
        MaterialPageRoute(builder: (_) => const SignIn()),
        (_) => false,
      );
    };
  }

  @override
  void dispose() {
    bank.onSessionExpired = null;
    live?.dispose();
    wallet.dispose();
    super.dispose();
  }

  final navigator = GlobalKey<NavigatorState>();
  @override
  Widget build(BuildContext context) => MaterialApp(
    navigatorKey: navigator,
    builder: (context, child) {
      final app = _DemoWalletScope(
        wallet: wallet,
        child: DemoPreview(
          navigator: navigator,
          // Demo scenario switches are design-review tooling only.
          showControls: live == null,
          child: child!,
        ),
      );
      final connected = live;
      return connected == null ? app : _LiveScope(live: connected, child: app);
    },
    title: 'BEA Mobile',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      visualDensity: VisualDensity.standard,
      fontFamily: 'Plus Jakarta Sans',
      colorScheme: ColorScheme.fromSeed(
        seedColor: navy,
      ).copyWith(primary: navy, secondary: teal, surface: Colors.white),
      scaffoldBackgroundColor: Colors.white,
      textTheme: ThemeData.light().textTheme.apply(
        fontFamily: 'Plus Jakarta Sans',
        bodyColor: ink,
        displayColor: navy,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.white,
        foregroundColor: navy,
        elevation: 0,
        surfaceTintColor: Colors.transparent,
        titleTextStyle: TextStyle(
          fontFamily: 'Plus Jakarta Sans',
          color: navy,
          fontSize: 23,
          fontWeight: FontWeight.w800,
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: paper,
        contentPadding: const EdgeInsets.all(15),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide.none,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(0, 56),
          foregroundColor: navy,
          backgroundColor: Colors.white,
          side: const BorderSide(color: Color(0xffe6ecf3)),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
          textStyle: const TextStyle(
            fontFamily: 'Plus Jakarta Sans',
            fontSize: 15,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
      switchTheme: SwitchThemeData(
        trackColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected)
              ? const Color(0xff066fae)
              : const Color(0xffd5dee8),
        ),
        trackOutlineColor: const WidgetStatePropertyAll(Colors.transparent),
        thumbColor: const WidgetStatePropertyAll(Colors.white),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: navy,
          minimumSize: const Size.fromHeight(56),
          foregroundColor: Colors.white,
          disabledBackgroundColor: const Color(0xffc5d1de),
          disabledForegroundColor: Colors.white,
          textStyle: const TextStyle(
            fontFamily: 'Plus Jakarta Sans',
            fontSize: 15,
            fontWeight: FontWeight.w700,
            letterSpacing: -.15,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
        ),
      ),
    ),
    home: const Intro(),
  );
}

Future<T?> open<T>(BuildContext context, Widget page) =>
    Navigator.of(context).push<T>(MaterialPageRoute(builder: (_) => page));

void enterBank(BuildContext context) =>
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const Banking()),
      (_) => false,
    );

Widget heading(String title, {double size = 24}) => Text(
  title,
  style: TextStyle(
    color: navy,
    fontSize: size,
    height: 1.08,
    fontWeight: FontWeight.w800,
    letterSpacing: -size * .032,
  ),
);

Widget caption(String value) => Text(
  value,
  style: const TextStyle(
    color: muted,
    fontSize: 14,
    height: 1.625,
    letterSpacing: 0,
  ),
);
Widget eyebrow(String title) => Text(
  title,
  style: const TextStyle(
    color: muted,
    fontSize: 11,
    letterSpacing: 1.55,
    fontWeight: FontWeight.w700,
  ),
);

Widget panel(
  Widget child, {
  EdgeInsetsGeometry padding = const EdgeInsets.all(16),
}) => Container(
  padding: padding,
  decoration: BoxDecoration(
    color: Colors.white,
    borderRadius: BorderRadius.circular(23),
    border: Border.all(color: const Color(0xffeef1f4)),
    boxShadow: const [
      BoxShadow(color: Color(0x10183964), blurRadius: 22, offset: Offset(0, 6)),
    ],
  ),
  child: Material(type: MaterialType.transparency, child: child),
);

Widget assetIcon(String asset, {double size = 20, Color color = navy}) =>
    SvgPicture.asset(
      'assets/icons/$asset.svg',
      width: size,
      height: size,
      colorFilter: ColorFilter.mode(color, BlendMode.srcIn),
    );
Widget bankingIcon(IconData icon, {Color color = navy, double size = 20}) {
  final assets = {
    Icons.qr_code_scanner: 'qr',
    Icons.swap_horiz: 'transfer',
    Icons.account_balance_wallet_outlined: 'wallet',
    Icons.history: 'history',
    Icons.north_east: 'outgoing',
    Icons.south_west: 'salary',
    Icons.shopping_cart_outlined: 'cart',
    Icons.bolt_outlined: 'bolt',
    Icons.verified_user_outlined: 'shield',
    Icons.home_outlined: 'home',
    Icons.receipt_long_outlined: 'receipt',
    Icons.person_outline: 'user',
  };
  final asset = assets[icon];
  return asset == null
      ? Icon(icon, size: size, color: color)
      : assetIcon(asset, size: size, color: color);
}

Widget roundIcon(IconData icon, {Color color = navy}) => CircleAvatar(
  radius: 20,
  backgroundColor: color.withValues(alpha: .08),
  foregroundColor: color,
  child: bankingIcon(icon, size: 19, color: color),
);

Widget portrait(double radius) => CircleAvatar(
  radius: radius,
  backgroundImage: const AssetImage('assets/face.jpg'),
);

void message(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

Future<void> info(BuildContext context, String title, String body) =>
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: Text(body),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Fermer'),
          ),
        ],
      ),
    );

class NumberPad extends StatelessWidget {
  const NumberPad({
    super.key,
    required this.onDigit,
    required this.onDelete,
    this.onBiometric,
  });
  final ValueChanged<String> onDigit;
  final VoidCallback onDelete;
  final VoidCallback? onBiometric;

  @override
  Widget build(BuildContext context) => Column(
    children: [
      for (final row in const [
        ['1', '2', '3'],
        ['4', '5', '6'],
        ['7', '8', '9'],
        ['bio', '0', 'delete'],
      ])
        Row(
          children: [
            for (final key in row)
              Expanded(
                child: SizedBox(
                  height: 58,
                  child: PressFeedback(
                    child: switch (key) {
                      'bio' =>
                        onBiometric == null
                            ? const SizedBox.shrink()
                            : IconButton(
                                onPressed: onBiometric,
                                tooltip: 'Se connecter avec Face ID',
                                icon: const Icon(
                                  Icons.face_retouching_natural,
                                  color: navy,
                                ),
                              ),
                      'delete' => IconButton(
                        onPressed: onDelete,
                        tooltip: 'Effacer',
                        icon: const Icon(Icons.backspace_outlined, color: ink),
                      ),
                      _ => TextButton(
                        onPressed: () => onDigit(key),
                        child: Text(
                          key,
                          style: const TextStyle(
                            color: ink,
                            fontSize: 25,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    },
                  ),
                ),
              ),
          ],
        ),
    ],
  );
}

class PlatinumCard extends StatelessWidget {
  const PlatinumCard({super.key});

  @override
  Widget build(BuildContext context) => _CardTilt(
    child: AspectRatio(
      aspectRatio: 1.586,
      child: Container(
        padding: const EdgeInsets.all(22),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(23),
          gradient: const LinearGradient(
            colors: [Color(0xff0b4f90), navy, Color(0xff03244a)],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
          boxShadow: const [
            BoxShadow(
              color: Color(0x44183964),
              blurRadius: 22,
              offset: Offset(0, 12),
            ),
          ],
        ),
        child: Stack(
          children: [
            Positioned(
              right: -30,
              bottom: -30,
              child: Image.asset(
                'assets/emblem-white.png',
                width: 152,
                opacity: const AlwaysStoppedAnimation(.07),
              ),
            ),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    ColorFiltered(
                      colorFilter: const ColorFilter.mode(
                        Colors.white,
                        BlendMode.srcIn,
                      ),
                      child: Image.asset(
                        'assets/bea-mark.png',
                        width: 70,
                        height: 26,
                      ),
                    ),
                    const Text(
                      'P L A T I N U M',
                      style: TextStyle(color: Colors.white70, fontSize: 10),
                    ),
                  ],
                ),
                Row(
                  children: [
                    Container(
                      width: 39,
                      height: 28,
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(6),
                        gradient: const LinearGradient(
                          colors: [
                            Color(0xffc99840),
                            Color(0xfff4db9b),
                            Color(0xffd6af67),
                          ],
                        ),
                      ),
                      child: const Row(
                        mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                        children: [
                          VerticalDivider(color: Colors.black26, width: 1),
                          VerticalDivider(color: Colors.black26, width: 1),
                        ],
                      ),
                    ),
                    SizedBox(width: 10),
                    Icon(Icons.contactless_outlined, color: Colors.white70),
                  ],
                ),
                const Text(
                  '•••• •••• •••• 1234',
                  style: TextStyle(
                    color: Colors.white,
                    letterSpacing: 3,
                    fontSize: 17,
                  ),
                ),
                const Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Flexible(
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        child: Text(
                          'TITULAIRE\nAHMED BENALI',
                          style: TextStyle(color: Colors.white, fontSize: 11),
                        ),
                      ),
                    ),
                    Text(
                      'EXPIRE\n09/29',
                      style: TextStyle(color: Colors.white, fontSize: 11),
                    ),
                    Text(
                      'CIB',
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 21,
                        fontWeight: FontWeight.w900,
                        fontStyle: FontStyle.italic,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ],
        ),
      ),
    ),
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
