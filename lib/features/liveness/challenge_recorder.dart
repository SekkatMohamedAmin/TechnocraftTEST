import 'dart:async';
import 'dart:typed_data';

import 'package:camera/camera.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import '../../app/bea_logo.dart';
import '../../core/bank/bank_backend.dart';
import '../../core/bank/challenge_directions.dart';
import '../../core/camera/release_capture.dart';

const _navy = Color(0xff063b70);
const _teal = Color(0xff00a9ce);

/// Records ONE short, silent front-camera video while prompting the server's
/// head-turn steps on top of the live preview.
///
/// `image_picker`'s video mode hands over to the system camera app, which
/// would hide these instructions; the `camera` plugin keeps the preview
/// inside the app so the prompts can be overlaid and timed.
typedef GuideFrameCallback =
    Future<LiveGuidance?> Function(
      ChallengeStep targetStep,
      Uint8List jpegBytes,
    );

class ChallengeRecorder extends StatefulWidget {
  const ChallengeRecorder({
    super.key,
    required this.challenge,
    required this.title,
    this.onGuideFrame,
  });

  final LivenessChallenge challenge;
  final String title;
  final GuideFrameCallback? onGuideFrame;

  /// Time spent facing the camera before the first step.
  static const centreHold = Duration(milliseconds: 1500);

  /// Time given for each step.
  static const stepHold = Duration(milliseconds: 1600);

  static Future<RecordedVideo?> record(
    BuildContext context,
    LivenessChallenge challenge, {
    required String title,
    GuideFrameCallback? onGuideFrame,
  }) => Navigator.of(context).push<RecordedVideo>(
    MaterialPageRoute(
      builder: (_) => ChallengeRecorder(
        challenge: challenge,
        title: title,
        onGuideFrame: onGuideFrame,
      ),
    ),
  );

  @override
  State<ChallengeRecorder> createState() => _ChallengeRecorderState();
}

enum _Phase { opening, ready, countdown, recording, finishing }

class _ChallengeRecorderState extends State<ChallengeRecorder>
    with WidgetsBindingObserver {
  CameraController? camera;
  _Phase phase = _Phase.opening;
  String? error;
  int countdown = 3;

  /// -1 while the user holds the initial centred pose.
  int step = -1;

  /// Incremented to cancel an ongoing countdown or recording.
  int run = 0;

  LiveGuidance? _guidance;
  Timer? _guideTimer;
  bool _guideBusy = false;

  List<ChallengeStep> get steps => widget.challenge.steps;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    openCamera();
    if (widget.onGuideFrame != null) {
      _guideTimer = Timer.periodic(
        const Duration(milliseconds: 700),
        (_) => unawaited(_pollGuidance()),
      );
    }
  }

  Future<void> _pollGuidance() async {
    final cb = widget.onGuideFrame;
    final controller = camera;
    if (cb == null ||
        _guideBusy ||
        controller == null ||
        !controller.value.isInitialized ||
        (phase != _Phase.ready && phase != _Phase.recording)) {
      return;
    }
    _guideBusy = true;
    try {
      final snap = await controller.takePicture();
      final bytes = await snap.readAsBytes();
      await releaseCameraFile(snap.path);
      final target = (phase == _Phase.recording && step >= 0 && step < steps.length)
          ? steps[step]
          : ChallengeStep.center;
      final res = await cb(target, bytes);
      if (mounted && res != null) {
        setState(() => _guidance = res);
      }
    } catch (_) {
      // Best-effort UX coaching; ignore platforms where takePicture during recording is unsupported.
    } finally {
      _guideBusy = false;
    }
  }

  @override
  void dispose() {
    _guideTimer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    run++;
    final controller = camera;
    camera = null;
    unawaited(controller?.dispose());
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused) {
      if (camera == null) return;
      final interrupted =
          phase == _Phase.countdown || phase == _Phase.recording;
      releaseCamera();
      if (interrupted) {
        setState(() => error = 'Enregistrement interrompu. Recommencez.');
      }
    } else if (state == AppLifecycleState.resumed && camera == null) {
      openCamera();
    }
  }

  Future<void> releaseCamera() async {
    run++;
    final controller = camera;
    setState(() {
      camera = null;
      phase = _Phase.opening;
    });
    try {
      if (controller != null && controller.value.isRecordingVideo) {
        final discarded = await controller.stopVideoRecording();
        await releaseCameraFile(discarded.path);
      }
    } on CameraException {
      // The recording is discarded either way.
    } finally {
      await controller?.dispose();
    }
  }

  Future<void> openCamera() async {
    setState(() {
      phase = _Phase.opening;
      error = null;
    });
    try {
      final cameras = await availableCameras();
      final front =
          cameras
              .where((c) => c.lensDirection == CameraLensDirection.front)
              .firstOrNull ??
          (kIsWeb ? cameras.firstOrNull : null);
      if (front == null) {
        throw CameraException('noFrontCamera', null);
      }
      final controller = CameraController(
        front,
        // Medium keeps the clip well under the 15 MB / ~1920 px server limits.
        ResolutionPreset.medium,
        enableAudio: false,
      );
      await controller.initialize();
      if (!mounted) {
        await controller.dispose();
        return;
      }
      setState(() {
        camera = controller;
        phase = _Phase.ready;
      });
    } on CameraException catch (e) {
      if (mounted) setState(() => error = describe(e));
    } catch (_) {
      if (mounted) {
        setState(() => error = 'Caméra indisponible sur cet appareil.');
      }
    }
  }

  static String describe(CameraException e) {
    final code = e.code.toLowerCase();
    if (code == 'nofrontcamera') {
      return 'Aucune caméra avant n’est disponible sur cet appareil.';
    }
    if (code.contains('denied') ||
        code.contains('restricted') ||
        code.contains('permission')) {
      return 'Accès caméra refusé. Autorisez la caméra dans les réglages de l’appareil.';
    }
    return 'Caméra indisponible. Réessayez.';
  }

  Future<bool> hold(Duration duration, int token) async {
    await Future<void>.delayed(duration);
    return mounted && token == run;
  }

  Future<void> start() async {
    final controller = camera;
    if (controller == null || phase != _Phase.ready) return;
    if (DateTime.now().isAfter(
      widget.challenge.expiresAt.subtract(const Duration(seconds: 15)),
    )) {
      setState(
        () => error = 'Le défi a expiré. Revenez en arrière et recommencez.',
      );
      return;
    }
    final token = ++run;
    setState(() {
      error = null;
      phase = _Phase.countdown;
    });
    for (var i = 3; i > 0; i--) {
      setState(() => countdown = i);
      if (!await hold(const Duration(seconds: 1), token)) return;
    }
    try {
      await controller.startVideoRecording();
      if (!mounted || token != run) return;
      setState(() {
        phase = _Phase.recording;
        step = -1;
      });
      if (!await hold(ChallengeRecorder.centreHold, token)) return;
      for (var i = 0; i < steps.length; i++) {
        setState(() => step = i);
        if (!await hold(ChallengeRecorder.stepHold, token)) return;
      }
      final file = await controller.stopVideoRecording();
      if (!mounted) {
        await releaseCameraFile(file.path);
        return;
      }
      setState(() => phase = _Phase.finishing);
      final bytes = await file.readAsBytes();
      await releaseCameraFile(file.path);
      final type = videoContentType(file.path, bytes);
      final limit = widget.challenge.maxVideoBytes;
      final problem = type == null
          ? 'Format vidéo non pris en charge par le service.'
          : bytes.isEmpty
          ? 'La vidéo est vide. Recommencez.'
          : limit != null && bytes.length > limit
          ? 'La vidéo est trop volumineuse. Recommencez.'
          : null;
      if (!mounted) return;
      if (problem != null) {
        setState(() {
          error = problem;
          phase = _Phase.ready;
        });
        return;
      }
      Navigator.pop(context, RecordedVideo(bytes: bytes, contentType: type!));
    } on CameraException catch (e) {
      if (!mounted) return;
      setState(() {
        error = describe(e);
        phase = _Phase.ready;
      });
    }
  }

  String get prompt => switch (phase) {
    _Phase.opening => 'Ouverture de la caméra avant…',
    _Phase.ready => 'Placez votre visage dans l’ovale, face à la caméra',
    _Phase.countdown => 'Regardez la caméra · début dans $countdown',
    _Phase.recording =>
      step < 0
          ? 'Regardez la caméra'
          : instructionFor(userTurnFor(steps[step])),
    _Phase.finishing => 'Préparation de la vidéo…',
  };

  /// The preview is mirrored, so the arrow follows the user's own direction.
  IconData? get arrow {
    if (phase != _Phase.recording || step < 0) return null;
    return switch (userTurnFor(steps[step])) {
      UserTurn.ownLeft => Icons.arrow_back_rounded,
      UserTurn.ownRight => Icons.arrow_forward_rounded,
      UserTurn.faceCamera => Icons.center_focus_strong_outlined,
    };
  }

  @override
  Widget build(BuildContext context) {
    final controller = camera;
    final busy =
        phase == _Phase.countdown ||
        phase == _Phase.recording ||
        phase == _Phase.finishing;
    return PopScope(
      canPop: !busy,
      child: Scaffold(
        backgroundColor: const Color(0xff0b2340),
        appBar: AppBar(
          actions: const [beaHeaderLogo],
          backgroundColor: const Color(0xff0b2340),
          foregroundColor: Colors.white,
          centerTitle: true,
          title: Text(
            widget.title,
            style: const TextStyle(color: Colors.white, fontSize: 16),
          ),
        ),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(26),
                child: AspectRatio(
                  aspectRatio: .78,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      const ColoredBox(color: Color(0xff102e49)),
                      if (controller != null && controller.value.isInitialized)
                        FittedBox(
                          fit: BoxFit.cover,
                          clipBehavior: Clip.hardEdge,
                          child: SizedBox(
                            width: 300,
                            height: 300 * controller.value.aspectRatio,
                            child: CameraPreview(controller),
                          ),
                        )
                      else if (error == null)
                        const Center(
                          child: CircularProgressIndicator(color: _teal),
                        ),
                      IgnorePointer(
                        child: CustomPaint(
                          painter: _OvalGuide(
                            phase == _Phase.recording ? _teal : Colors.white70,
                          ),
                        ),
                      ),
                      Positioned(
                        left: 12,
                        right: 12,
                        top: 12,
                        child: Semantics(
                          liveRegion: true,
                          child: DecoratedBox(
                            decoration: BoxDecoration(
                              color: const Color(0xd9092642),
                              borderRadius: BorderRadius.circular(16),
                            ),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 14,
                                vertical: 12,
                              ),
                              child: Row(
                                children: [
                                  if (arrow != null) ...[
                                    Icon(arrow, color: _teal, size: 30),
                                    const SizedBox(width: 10),
                                  ],
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Text(
                                          prompt,
                                          style: const TextStyle(
                                            color: Colors.white,
                                            fontSize: 17,
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                        if (_guidance != null &&
                                            _guidance!.message.isNotEmpty) ...[
                                          const SizedBox(height: 4),
                                          Text(
                                            _guidance!.stepSatisfied
                                                ? '✓ ${_guidance!.message}'
                                                : _guidance!.message,
                                            style: TextStyle(
                                              color: _guidance!.stepSatisfied
                                                  ? const Color(0xff6ee7b7)
                                                  : const Color(0xfffde68a),
                                              fontSize: 13,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ],
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                      if (phase == _Phase.countdown)
                        Center(
                          child: Text(
                            '$countdown',
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 84,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                        ),
                      if (phase == _Phase.recording)
                        Positioned(
                          left: 16,
                          right: 16,
                          bottom: 16,
                          child: TweenAnimationBuilder<double>(
                            key: ValueKey(step),
                            tween: Tween(begin: 0, end: 1),
                            duration: step < 0
                                ? ChallengeRecorder.centreHold
                                : ChallengeRecorder.stepHold,
                            builder: (_, value, _) => LinearProgressIndicator(
                              value: value,
                              minHeight: 6,
                              color: _teal,
                              backgroundColor: Colors.white24,
                              borderRadius: BorderRadius.circular(6),
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 14),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final (i, s) in steps.indexed)
                    Chip(
                      visualDensity: VisualDensity.compact,
                      backgroundColor: phase == _Phase.recording && i == step
                          ? _teal
                          : phase == _Phase.recording && i < step
                          ? Colors.white24
                          : Colors.white10,
                      side: BorderSide.none,
                      label: Text(
                        '${i + 1}. ${switch (userTurnFor(s)) {
                          UserTurn.ownLeft => 'Votre gauche',
                          UserTurn.ownRight => 'Votre droite',
                          UserTurn.faceCamera => 'Face caméra',
                        }}',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 12,
                        ),
                      ),
                    ),
                ],
              ),
              if (error != null)
                Padding(
                  padding: const EdgeInsets.only(top: 14),
                  child: Semantics(
                    liveRegion: true,
                    child: Text(
                      error!,
                      style: const TextStyle(color: Color(0xffffb4b4)),
                    ),
                  ),
                ),
              const SizedBox(height: 16),
              FilledButton(
                style: FilledButton.styleFrom(
                  backgroundColor: Colors.white,
                  foregroundColor: _navy,
                ),
                onPressed: camera == null
                    ? (error != null ? openCamera : null)
                    : phase == _Phase.ready
                    ? start
                    : null,
                child: Text(
                  camera == null && error != null
                      ? 'Réessayer'
                      : busy
                      ? 'Enregistrement en cours…'
                      : 'Démarrer l’enregistrement',
                ),
              ),
              const SizedBox(height: 14),
              const Text(
                'Contrôle de vivacité actif : suivez les mouvements de tête demandés. '
                'Détection anti-fraude passive : modèle de démonstration, non validé. '
                'Vidéo courte et sans son, envoyée au serveur puis supprimée après analyse.',
                style: TextStyle(
                  color: Colors.white70,
                  fontSize: 12,
                  height: 1.5,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _OvalGuide extends CustomPainter {
  const _OvalGuide(this.color);
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final oval = Rect.fromCenter(
      center: size.center(Offset(0, size.height * .04)),
      width: size.width * .62,
      height: size.height * .62,
    );
    canvas.drawOval(
      oval,
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3,
    );
  }

  @override
  bool shouldRepaint(_OvalGuide old) => old.color != color;
}
