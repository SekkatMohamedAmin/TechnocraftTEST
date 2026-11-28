// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/physics.dart';
import 'package:flutter/services.dart';
import 'package:camera/camera.dart';
import 'package:document_scan/document_scan.dart';
import 'package:google_mlkit_face_detection/google_mlkit_face_detection.dart';
import 'package:flutter/foundation.dart'
    show
        kIsWeb,
        defaultTargetPlatform,
        LicenseRegistry,
        LicenseEntryWithLineBreaks;
import 'package:flutter_svg/flutter_svg.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:animations/animations.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:simple_animations/simple_animations.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:image_picker/image_picker.dart' show ImagePicker, ImageSource;
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:file_saver/file_saver.dart';
import 'package:share_plus/share_plus.dart';
import 'package:pdf/widgets.dart' as pdf;
import 'package:pdf/pdf.dart' show PdfColor;
import 'dart:async';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'dart:math' as math;
import 'dart:ui' show ImageFilter;
import 'dart:ui' as ui show Image;

import 'app/bea_logo.dart';
import 'app/private_visibility.dart';
import 'core/camera/release_capture.dart';
import 'core/camera/card_scan.dart';
import 'core/storage/device_unlock_store.dart';
import 'app/motion.dart';
import 'core/bank/api_bank_backend.dart';
import 'core/bank/bank_backend.dart';
import 'core/bank/bank_qr.dart';
import 'core/bank/challenge_directions.dart';
import 'core/bank/demo_bank_backend.dart';
import 'core/config/app_config.dart';
import 'core/network/api_exception.dart';
import 'features/liveness/challenge_recorder.dart';

part 'onboarding.dart';
part 'banking.dart';
part 'platinum_card.dart';
part 'cards.dart';
part 'verification.dart';
part 'payments.dart';
part 'preview.dart';
part 'capture.dart';
part 'connected.dart';
part 'transactions.dart';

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
  // Same designed screens in both modes: the supplied BEA API is the default;
  // pass an empty API_BASE_URL to use the local design preview.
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
    this.home,
  });

  /// Defaults to [DemoBankBackend] (design preview).
  final BankBackend? backend;
  final CaptureDevices capture;

  /// First screen; defaults to [BeaStartup]. Tests use it to open a screen
  /// directly inside the app's scopes.
  final Widget? home;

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
        MaterialPageRoute(builder: (_) => const AccountLogin()),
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
          borderSide: const BorderSide(color: Color(0x1a063b70)),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: Color(0x1a063b70)),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: teal, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: Color(0xffc64444)),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: Color(0xffc64444), width: 1.5),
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
    home: widget.home ?? const BeaStartup(),
  );
}

PageRoute<T> _bankRoute<T>(BuildContext context, Widget page) {
  final reduced = MediaQuery.disableAnimationsOf(context);
  return PageRouteBuilder<T>(
    pageBuilder: (_, _, _) => page,
    transitionDuration: reduced
        ? Duration.zero
        : const Duration(milliseconds: 350),
    reverseTransitionDuration: reduced
        ? Duration.zero
        : const Duration(milliseconds: 280),
    transitionsBuilder: (_, animation, secondaryAnimation, child) =>
        SharedAxisTransition(
          animation: animation,
          secondaryAnimation: secondaryAnimation,
          transitionType: SharedAxisTransitionType.horizontal,
          child: child,
        ),
  );
}

Future<T?> open<T>(BuildContext context, Widget page) =>
    Navigator.of(context).push<T>(_bankRoute<T>(context, page));

void enterBank(BuildContext context) => Navigator.of(
  context,
).pushAndRemoveUntil(_bankRoute<void>(context, const Banking()), (_) => false);

AnimationStyle sheetMotion(BuildContext context) =>
    MediaQuery.disableAnimationsOf(context)
    ? AnimationStyle.noAnimation
    : const AnimationStyle(
        curve: Curves.easeOutBack,
        reverseCurve: Curves.easeInCubic,
        duration: Duration(milliseconds: 350),
        reverseDuration: Duration(milliseconds: 250),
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

const _bankingGlyphs = <String, List<List<dynamic>>>{
  'accounts': HugeIcons.strokeRoundedBank,
  'bell': HugeIcons.strokeRoundedBell,
  'bolt': HugeIcons.strokeRoundedFlash,
  'camera': HugeIcons.strokeRoundedCamera01,
  'cart': HugeIcons.strokeRoundedShoppingCart01,
  'chevron': HugeIcons.strokeRoundedChevronRight,
  'expand': HugeIcons.strokeRoundedArrowExpand,
  'eye': HugeIcons.strokeRoundedEye,
  'fingerprint': HugeIcons.strokeRoundedFingerPrint,
  'gallery': HugeIcons.strokeRoundedGalleryThumbnails,
  'hidden': HugeIcons.strokeRoundedEyeOff,
  'history': HugeIcons.strokeRoundedTransactionHistory,
  'home': HugeIcons.strokeRoundedHome01,
  'instant': HugeIcons.strokeRoundedFlash,
  'outgoing': HugeIcons.strokeRoundedArrowUpRight01,
  'payments': HugeIcons.strokeRoundedCreditCard,
  'portrait': HugeIcons.strokeRoundedUserCircle,
  'qr': HugeIcons.strokeRoundedQrCodeScan,
  'receipt': HugeIcons.strokeRoundedReceipt,
  'salary': HugeIcons.strokeRoundedArrowDownLeft01,
  'scan': HugeIcons.strokeRoundedScan,
  'security': HugeIcons.strokeRoundedShieldCheck,
  'shield': HugeIcons.strokeRoundedShield01,
  'transfer': HugeIcons.strokeRoundedArrowLeftRight,
  'user': HugeIcons.strokeRoundedUser,
  'wallet': HugeIcons.strokeRoundedWallet01,
};

Widget assetIcon(String asset, {double size = 20, Color color = navy}) {
  final glyph = _bankingGlyphs[asset];
  if (glyph != null) {
    return HugeIcon(icon: glyph, size: size, color: color, strokeWidth: 1.9);
  }
  return SvgPicture.asset(
    'assets/icons/$asset.svg',
    width: size,
    height: size,
    colorFilter: ColorFilter.mode(color, BlendMode.srcIn),
  );
}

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
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(behavior: SnackBarBehavior.floating, content: Text(text)),
      snackBarAnimationStyle: MediaQuery.disableAnimationsOf(context)
          ? AnimationStyle.noAnimation
          : const AnimationStyle(
              duration: Duration(milliseconds: 300),
              reverseDuration: Duration(milliseconds: 240),
            ),
    );

Future<bool> bankPrompt(
  BuildContext context, {
  required String title,
  required String body,
  required String action,
  IconData icon = Icons.info_outline_rounded,
  bool cancel = true,
  bool caution = false,
}) async {
  final accent = caution ? const Color(0xff9b3c28) : navy;
  return await showDialog<bool>(
        context: context,
        builder: (dialog) => AlertDialog(
          scrollable: true,
          backgroundColor: Colors.white,
          surfaceTintColor: Colors.transparent,
          insetPadding: const EdgeInsets.symmetric(
            horizontal: 24,
            vertical: 20,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24),
          ),
          titlePadding: const EdgeInsets.fromLTRB(24, 24, 24, 0),
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              CircleAvatar(
                backgroundColor: accent.withValues(alpha: .09),
                foregroundColor: accent,
                child: Icon(icon),
              ),
              const SizedBox(height: 18),
              heading(title, size: 22),
            ],
          ),
          contentPadding: const EdgeInsets.fromLTRB(24, 12, 24, 20),
          content: caption(body),
          actionsPadding: const EdgeInsets.fromLTRB(24, 0, 24, 16),
          actions: [
            Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                FilledButton(
                  style: FilledButton.styleFrom(
                    backgroundColor: accent,
                    minimumSize: const Size(0, 48),
                  ),
                  onPressed: () => Navigator.pop(dialog, true),
                  child: Text(action),
                ),
                if (cancel)
                  TextButton(
                    onPressed: () => Navigator.pop(dialog, false),
                    child: const Text('Annuler'),
                  ),
              ],
            ),
          ],
        ),
      ) ??
      false;
}

Future<void> info(BuildContext context, String title, String body) async {
  await bankPrompt(
    context,
    title: title,
    body: body,
    action: 'Fermer',
    cancel: false,
  );
}

class _PrivateBalanceLine extends StatefulWidget {
  const _PrivateBalanceLine(this.label);
  final String label;

  @override
  State<_PrivateBalanceLine> createState() => _PrivateBalanceLineState();
}

class _PrivateBalanceLineState extends State<_PrivateBalanceLine>
    with PrivateVisibility<_PrivateBalanceLine> {
  String amount(BuildContext context) {
    if (!privateValuesVisible) return '••••••••';
    final connected = _Live.of(context);
    if (connected == null) {
      return '${formatWholeAmount(_DemoWalletScope.of(context).available.toString())},00 DZD';
    }
    final wallet = connected.wallet;
    return wallet == null
        ? '—'
        : '${formatDecimalAmount(wallet.balance)} ${wallet.currency}';
  }

  @override
  Widget build(BuildContext context) => Row(
    mainAxisAlignment: MainAxisAlignment.center,
    children: [
      Flexible(
        child: Text(
          '${widget.label}  ${amount(context)}',
          style: const TextStyle(color: muted, fontSize: 13),
        ),
      ),
      IconButton(
        onPressed: togglePrivateValues,
        tooltip: privateValuesVisible
            ? 'Masquer le solde'
            : 'Afficher le solde',
        icon: Icon(
          privateValuesVisible
              ? Icons.visibility_off_outlined
              : Icons.visibility_outlined,
          size: 18,
        ),
      ),
    ],
  );
}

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
                                tooltip: 'Utiliser Face ID ou empreinte',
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
