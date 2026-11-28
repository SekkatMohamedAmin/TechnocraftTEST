import 'dart:async';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:camera/camera.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/foundation.dart'
    show TargetPlatform, defaultTargetPlatform, kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../app/bea_logo.dart';
import '../../core/bank/bank_backend.dart';
import '../../core/bank/challenge_directions.dart';
import '../../core/camera/frame_encoder.dart';
import '../../core/camera/release_capture.dart';

const _navy = Color(0xff063b70);
const _teal = Color(0xff00a9ce);
const _emerald = Color(0xff22c55e);
const _amber = Color(0xfff59e0b);
const _coral = Color(0xfff87171);

/// Records ONE short, silent front-camera video while driving real-time AI
/// coaching instructions (quality, framing, direction, and pose progress) over
/// the live camera stream.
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
    this.guidanceSession,
  });

  final LivenessChallenge challenge;
  final String title;
  final GuideFrameCallback? onGuideFrame;
  final LivenessGuidanceSession? guidanceSession;

  /// Fallback durations when AI live streaming is unavailable on a platform.
  static const centreHold = Duration(milliseconds: 1500);
  static const stepHold = Duration(milliseconds: 1600);

  static const _minCenterHold = Duration(milliseconds: 950);
  static const _maxCenterHold = Duration(milliseconds: 2800);
  static const _minStepHold = Duration(milliseconds: 900);
  static const _maxStepHold = Duration(milliseconds: 3800);
  static const _minTotalRecording = Duration(milliseconds: 1900);
  static const _maxTotalRecording = Duration(milliseconds: 12500);
  static const _guidanceInterval = Duration(milliseconds: 220);

  static Future<RecordedVideo?> record(
    BuildContext context,
    LivenessChallenge challenge, {
    required String title,
    GuideFrameCallback? onGuideFrame,
    LivenessGuidanceSession? guidanceSession,
  }) => Navigator.of(context).push<RecordedVideo>(
    MaterialPageRoute(
      builder: (_) => ChallengeRecorder(
        challenge: challenge,
        title: title,
        onGuideFrame: onGuideFrame,
        guidanceSession: guidanceSession,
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

  /// Incremented on each target-pose change so stale in-flight AI responses
  /// from an earlier step never advance the new step.
  int _stepRun = 0;

  LiveGuidance? _guidance;
  bool _frameInFlight = false;
  DateTime? _lastFrameSentAt;
  int _stepGuidanceResponses = 0;
  int _consecutiveSatisfied = 0;
  Completer<void>? _guidanceSignal;

  List<ChallengeStep> get steps => widget.challenge.steps;

  bool get _hasGuidance =>
      widget.guidanceSession != null || widget.onGuideFrame != null;

  /// iOS `camera_avfoundation` sets `connection.isVideoMirrored = true` on
  /// front-camera video outputs, whereas Android `camera_android_camerax`
  /// records un-mirrored frames (`kFrontCameraFileIsMirrored = false`).
  bool get _effectiveFileMirrored =>
      kFrontCameraFileIsMirrored ||
      (!kIsWeb && defaultTargetPlatform == TargetPlatform.iOS);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    openCamera();
  }

  @override
  void dispose() {
    _notifyGuidanceSignal();
    WidgetsBinding.instance.removeObserver(this);
    run++;
    _stepRun++;
    final controller = camera;
    camera = null;
    if (controller != null) {
      unawaited(_disposeControllerCleanly(controller));
    }
    super.dispose();
  }

  Future<void> _disposeControllerCleanly(CameraController controller) async {
    try {
      if (controller.value.isStreamingImages) {
        await controller.stopImageStream();
      }
    } catch (_) {
      // Ignore already-stopped image streams on teardown.
    }
    try {
      if (controller.value.isRecordingVideo) {
        final discarded = await controller.stopVideoRecording();
        await releaseCameraFile(discarded.path);
      }
    } catch (_) {
      // Discarded on exit.
    } finally {
      await controller.dispose();
    }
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
    _stepRun++;
    _notifyGuidanceSignal();
    final controller = camera;
    setState(() {
      camera = null;
      phase = _Phase.opening;
      _guidance = null;
    });
    if (controller != null) {
      await _disposeControllerCleanly(controller);
    }
  }

  Future<void> openCamera() async {
    setState(() {
      phase = _Phase.opening;
      error = null;
      _guidance = null;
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
        imageFormatGroup: kIsWeb
            ? null
            : (defaultTargetPlatform == TargetPlatform.iOS
                  ? ImageFormatGroup.bgra8888
                  : ImageFormatGroup.yuv420),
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
      await _startReadyImageStream(controller);
    } on CameraException catch (e) {
      if (mounted) setState(() => error = describe(e));
    } catch (_) {
      if (mounted) {
        setState(() => error = 'Caméra indisponible sur cet appareil.');
      }
    }
  }

  Future<void> _startReadyImageStream(CameraController controller) async {
    if (!_hasGuidance || kIsWeb || !controller.supportsImageStreaming()) return;
    if (!controller.value.isInitialized ||
        controller.value.isStreamingImages ||
        controller.value.isRecordingVideo) {
      return;
    }
    try {
      await controller.startImageStream(
        (image) => _handleStreamFrame(image, controller),
      );
    } catch (_) {
      // Some platforms reject streaming before capture; fallback timers still work.
    }
  }

  void _notifyGuidanceSignal() {
    final completer = _guidanceSignal;
    if (completer != null && !completer.isCompleted) {
      _guidanceSignal = null;
      completer.complete();
    }
  }

  int _frameRotationDegrees(CameraController controller) {
    // iOS AVFoundation aligns captureVideoOutput to portrait device orientation.
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.iOS) return 0;
    const orientations = <DeviceOrientation, int>{
      DeviceOrientation.portraitUp: 0,
      DeviceOrientation.landscapeLeft: 90,
      DeviceOrientation.portraitDown: 180,
      DeviceOrientation.landscapeRight: 270,
    };
    final orientation = orientations[controller.value.deviceOrientation] ?? 0;
    final sensor = controller.description.sensorOrientation;
    return controller.description.lensDirection == CameraLensDirection.front
        ? (sensor + orientation) % 360
        : (sensor - orientation + 360) % 360;
  }

  void _handleStreamFrame(CameraImage image, CameraController controller) {
    if (!mounted || !_hasGuidance || _frameInFlight) return;
    if (phase != _Phase.ready &&
        phase != _Phase.countdown &&
        phase != _Phase.recording) {
      return;
    }
    final now = DateTime.now();
    if (_lastFrameSentAt != null &&
        now.difference(_lastFrameSentAt!) <
            ChallengeRecorder._guidanceInterval) {
      return;
    }
    _frameInFlight = true;
    _lastFrameSentAt = now;
    unawaited(_evaluateCameraFrame(image, controller));
  }

  Future<void> _evaluateCameraFrame(
    CameraImage image,
    CameraController controller,
  ) async {
    final evalStepRun = _stepRun;
    final evalPhase = phase;
    final target =
        (evalPhase == _Phase.recording && step >= 0 && step < steps.length)
        ? steps[step]
        : ChallengeStep.center;
    try {
      final encoded = encodeCameraImageFrame(
        image,
        rotationDegrees: _frameRotationDegrees(controller),
      );
      if (encoded == null) return;

      LiveGuidance? result;
      if (widget.guidanceSession != null) {
        result = await widget.guidanceSession!.evaluate(
          target,
          encoded.bytes,
          contentType: encoded.contentType,
        );
      } else if (widget.onGuideFrame != null) {
        result = await widget.onGuideFrame!(target, encoded.bytes);
      }
      if (!mounted || result == null) return;
      final guidance = result;
      // Ignore responses emitted for a previous step / cancelled run.
      if (evalPhase == _Phase.recording && evalStepRun != _stepRun) return;
      if (evalPhase != _Phase.recording && phase == _Phase.recording) return;

      setState(() {
        _guidance = guidance;
        if (phase == _Phase.recording) {
          _stepGuidanceResponses++;
          if (guidance.stepSatisfied) {
            _consecutiveSatisfied++;
            if (_consecutiveSatisfied == 1) {
              unawaited(HapticFeedback.selectionClick());
            }
          } else {
            _consecutiveSatisfied = 0;
          }
        }
      });
      _notifyGuidanceSignal();
    } catch (_) {
      // Guidance failures never crash capture; recording continues safely.
    } finally {
      _frameInFlight = false;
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

  Future<void> _beginRecording(CameraController controller) async {
    if (controller.value.isStreamingImages) {
      try {
        await controller.stopImageStream();
      } catch (_) {}
    }
    if (_hasGuidance && !kIsWeb && controller.supportsImageStreaming()) {
      try {
        await controller.startVideoRecording(
          onAvailable: (image) => _handleStreamFrame(image, controller),
        );
        return;
      } on CameraException {
        // Fallback: devices that do not support simultaneous VideoCapture +
        // ImageAnalysis record normally with deterministic fallback timing.
      }
    }
    await controller.startVideoRecording();
  }

  Future<bool> _waitForStep({
    required int token,
    required Duration minHold,
    required Duration fallbackHold,
    required Duration maxHold,
  }) async {
    final watch = Stopwatch()..start();
    final safeMax = maxHold < minHold ? minHold : maxHold;
    while (mounted && token == run) {
      final elapsed = watch.elapsed;
      if (elapsed >= safeMax) return true;
      if (_stepGuidanceResponses > 0) {
        if (elapsed >= minHold && _consecutiveSatisfied >= 2) {
          unawaited(HapticFeedback.mediumImpact());
          return true;
        }
      } else if (elapsed >= fallbackHold) {
        return true;
      }

      final nextMilestone = _stepGuidanceResponses > 0
          ? (elapsed < minHold ? minHold : safeMax)
          : (fallbackHold < safeMax ? fallbackHold : safeMax);
      final waitSlice = nextMilestone - elapsed;
      if (waitSlice <= Duration.zero) {
        await Future<void>.delayed(const Duration(milliseconds: 50));
        continue;
      }
      final boundedSlice = waitSlice > const Duration(milliseconds: 250)
          ? const Duration(milliseconds: 250)
          : waitSlice;
      final sig = Completer<void>();
      _guidanceSignal = sig;
      await Future.any([sig.future, Future<void>.delayed(boundedSlice)]);
    }
    return false;
  }

  Duration _budgetForPhase({
    required Stopwatch totalWatch,
    required int remainingPhases,
    required Duration minHold,
    required Duration ceilingHold,
  }) {
    final remainingBudget =
        ChallengeRecorder._maxTotalRecording - totalWatch.elapsed;
    final perPhaseMs = remainingPhases > 0
        ? (remainingBudget.inMilliseconds / remainingPhases).floor()
        : ceilingHold.inMilliseconds;
    final clampedMs = perPhaseMs.clamp(
      minHold.inMilliseconds,
      ceilingHold.inMilliseconds,
    );
    return Duration(milliseconds: clampedMs);
  }

  void _resetStepState() {
    _stepRun++;
    _stepGuidanceResponses = 0;
    _consecutiveSatisfied = 0;
    _guidance = null;
    _notifyGuidanceSignal();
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
      await _beginRecording(controller);
      if (!mounted || token != run) return;

      final totalWatch = Stopwatch()..start();
      final totalPhases = 1 + steps.length;

      setState(() {
        phase = _Phase.recording;
        step = -1;
        _resetStepState();
      });

      final centerMax = _budgetForPhase(
        totalWatch: totalWatch,
        remainingPhases: totalPhases,
        minHold: ChallengeRecorder._minCenterHold,
        ceilingHold: ChallengeRecorder._maxCenterHold,
      );
      if (!await _waitForStep(
        token: token,
        minHold: ChallengeRecorder._minCenterHold,
        fallbackHold: ChallengeRecorder.centreHold,
        maxHold: centerMax,
      )) {
        return;
      }

      for (var i = 0; i < steps.length; i++) {
        if (!mounted || token != run) return;
        setState(() {
          step = i;
          _resetStepState();
        });
        final remainingPhases = steps.length - i;
        final stepMax = _budgetForPhase(
          totalWatch: totalWatch,
          remainingPhases: remainingPhases,
          minHold: ChallengeRecorder._minStepHold,
          ceilingHold: ChallengeRecorder._maxStepHold,
        );
        if (!await _waitForStep(
          token: token,
          minHold: ChallengeRecorder._minStepHold,
          fallbackHold: ChallengeRecorder.stepHold,
          maxHold: stepMax,
        )) {
          return;
        }
      }

      final extraMin = ChallengeRecorder._minTotalRecording - totalWatch.elapsed;
      if (extraMin > Duration.zero) {
        if (!await hold(extraMin, token)) return;
      }

      final file = await controller.stopVideoRecording();
      if (!mounted) {
        await releaseCameraFile(file.path);
        return;
      }
      setState(() {
        phase = _Phase.finishing;
        _guidance = null;
      });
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
        await _startReadyImageStream(controller);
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
          ? 'Regardez droit vers la caméra'
          : instructionFor(
              userTurnFor(
                steps[step],
                fileIsMirrored: _effectiveFileMirrored,
              ),
            ),
    _Phase.finishing => 'Préparation de la vidéo…',
  };

  /// The preview is mirrored, so the arrow follows the user's own direction.
  IconData? get arrow {
    if (phase != _Phase.recording) return null;
    if (step < 0) return Icons.center_focus_strong_outlined;
    return switch (userTurnFor(
      steps[step],
      fileIsMirrored: _effectiveFileMirrored,
    )) {
      UserTurn.ownLeft => Icons.arrow_back_rounded,
      UserTurn.ownRight => Icons.arrow_forward_rounded,
      UserTurn.faceCamera => Icons.center_focus_strong_outlined,
    };
  }

  Color get _ovalColor {
    final g = _guidance;
    if (phase == _Phase.ready) {
      if (g == null) return Colors.white70;
      if (g.stepSatisfied) return _emerald;
      return g.faceDetected ? _amber : _coral;
    }
    if (phase == _Phase.recording) {
      if (g == null) return _teal;
      if (g.stepSatisfied) return _emerald;
      if (g.hint == 'WRONG_DIRECTION' ||
          g.hint == 'NO_FACE' ||
          g.hint == 'MULTIPLE_FACES' ||
          g.hint == 'TURN_LESS') {
        return _coral;
      }
      if (g.hint == 'MOVE_CLOSER' ||
          g.hint == 'MOVE_BACK' ||
          g.hint == 'IMPROVE_LIGHTING' ||
          g.hint == 'CENTER_FACE' ||
          g.hint == 'LEVEL_HEAD') {
        return _amber;
      }
      return _teal;
    }
    return Colors.white70;
  }

  Color get _guidanceTextColor {
    final g = _guidance;
    if (g == null) return Colors.white70;
    if (g.stepSatisfied) return const Color(0xff6ee7b7);
    if (g.hint == 'WRONG_DIRECTION' ||
        g.hint == 'NO_FACE' ||
        g.hint == 'MULTIPLE_FACES') {
      return const Color(0xfffca5a5);
    }
    return const Color(0xfffde68a);
  }

  IconData get _guidanceIcon {
    final g = _guidance;
    if (g == null) return Icons.auto_awesome;
    if (g.stepSatisfied) return Icons.check_circle_rounded;
    return switch (g.hint) {
      'NO_FACE' || 'CENTER_FACE' => Icons.face_retouching_natural,
      'MULTIPLE_FACES' => Icons.group_off_outlined,
      'MOVE_CLOSER' => Icons.zoom_in_rounded,
      'MOVE_BACK' => Icons.zoom_out_rounded,
      'IMPROVE_LIGHTING' => Icons.wb_sunny_outlined,
      'TURN_LESS' || 'WRONG_DIRECTION' => Icons.warning_amber_rounded,
      'LEVEL_HEAD' || 'HOLD_STEADY' => Icons.straighten_rounded,
      _ => Icons.directions_rounded,
    };
  }

  @override
  Widget build(BuildContext context) {
    final controller = camera;
    final busy =
        phase == _Phase.countdown ||
        phase == _Phase.recording ||
        phase == _Phase.finishing;
    final g = _guidance;
    final poseProgress = g == null
        ? null
        : g.stepSatisfied
        ? 1.0
        : g.poseProgress.clamp(0.0, 1.0);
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
                            _ovalColor,
                            active:
                                (phase == _Phase.ready ||
                                    phase == _Phase.recording) &&
                                g?.stepSatisfied == true,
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
                              color: const Color(0xe0092642),
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(
                                color: _ovalColor.withAlpha(110),
                                width: 1.2,
                              ),
                            ),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 14,
                                vertical: 12,
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Row(
                                    children: [
                                      if (arrow != null) ...[
                                        Icon(
                                          arrow,
                                          color: _ovalColor,
                                          size: 30,
                                        ),
                                        const SizedBox(width: 10),
                                      ],
                                      Expanded(
                                        child: Text(
                                          prompt,
                                          style: const TextStyle(
                                            color: Colors.white,
                                            fontSize: 16.5,
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                  if (g != null && g.message.isNotEmpty) ...[
                                    const SizedBox(height: 6),
                                    Row(
                                      children: [
                                        Icon(
                                          _guidanceIcon,
                                          size: 16,
                                          color: _guidanceTextColor,
                                        ),
                                        const SizedBox(width: 6),
                                        Expanded(
                                          child: Text(
                                            g.message,
                                            style: TextStyle(
                                              color: _guidanceTextColor,
                                              fontSize: 13,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ],
                                  if (phase == _Phase.recording &&
                                      poseProgress != null &&
                                      poseProgress > 0) ...[
                                    const SizedBox(height: 8),
                                    ClipRRect(
                                      borderRadius: BorderRadius.circular(4),
                                      child: LinearProgressIndicator(
                                        value: poseProgress,
                                        minHeight: 4,
                                        color: g!.stepSatisfied
                                            ? _emerald
                                            : _teal,
                                        backgroundColor: Colors.white12,
                                      ),
                                    ),
                                  ],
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
                              value: math.max(value, poseProgress ?? 0.0),
                              minHeight: 6,
                              color: g?.stepSatisfied == true ? _emerald : _teal,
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
                      avatar: phase == _Phase.recording && i < step
                          ? const Icon(
                              Icons.check_circle,
                              size: 16,
                              color: _emerald,
                            )
                          : null,
                      backgroundColor: phase == _Phase.recording && i == step
                          ? _teal
                          : phase == _Phase.recording && i < step
                          ? const Color(0xff14453d)
                          : Colors.white10,
                      side: BorderSide.none,
                      label: Text(
                        '${i + 1}. ${switch (userTurnFor(s, fileIsMirrored: _effectiveFileMirrored)) {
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
                'Contrôle de vivacité actif : suivez les instructions IA en temps réel. '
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
  const _OvalGuide(this.color, {this.active = false});
  final Color color;
  final bool active;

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
        ..strokeWidth = active ? 4.2 : 3,
    );
  }

  @override
  bool shouldRepaint(_OvalGuide old) =>
      old.color != color || old.active != active;
}
