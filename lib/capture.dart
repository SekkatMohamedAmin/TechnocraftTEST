part of 'main.dart';

/// Shows a live in-app camera preview and lets the user review the image before
/// returning it to the identity flow.
class _PhotoCapture extends StatefulWidget {
  const _PhotoCapture({required this.title, this.selfie = false});
  final String title;
  final bool selfie;

  @override
  State<_PhotoCapture> createState() => _PhotoCaptureState();
}

class _PhotoCaptureState extends State<_PhotoCapture>
    with WidgetsBindingObserver {
  CameraController? camera;
  Uint8List? photo;
  String? error;
  bool opening = false;
  bool working = false;
  int cameraRun = 0;

  bool get passport => widget.title.toLowerCase().contains('passeport');
  String get captureLabel => widget.selfie
      ? 'SELFIE'
      : passport
      ? 'PAGE IDENTITÉ'
      : widget.title.toLowerCase().contains('verso')
      ? 'VERSO'
      : 'RECTO';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) unawaited(openCamera());
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    cameraRun++;
    final active = camera;
    camera = null;
    unawaited(active?.dispose());
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused) {
      cameraRun++;
      final active = camera;
      camera = null;
      if (mounted) setState(() => opening = false);
      unawaited(active?.dispose());
    } else if (state == AppLifecycleState.resumed &&
        camera == null &&
        photo == null) {
      unawaited(openCamera());
    }
  }

  Future<void> openCamera() async {
    if (opening || camera != null) return;
    final run = ++cameraRun;
    CameraController? candidate;
    setState(() {
      opening = true;
      error = null;
    });
    try {
      if (_DemoCases.enabled(context, DemoCase.camera)) {
        throw PlatformException(code: 'camera_access_denied');
      }
      final cameras = await availableCameras();
      final direction = widget.selfie
          ? CameraLensDirection.front
          : CameraLensDirection.back;
      final selected = cameras
          .where((item) => item.lensDirection == direction)
          .firstOrNull;
      if (selected == null) {
        throw CameraException('cameraUnavailable', null);
      }
      candidate = CameraController(
        selected,
        ResolutionPreset.high,
        enableAudio: false,
      );
      await candidate.initialize();
      if (!mounted || run != cameraRun) {
        return;
      }
      setState(() {
        camera = candidate;
        opening = false;
      });
      candidate = null;
    } on CameraException catch (exception) {
      if (!mounted || run != cameraRun) return;
      setState(() {
        error = _describeCameraError(exception.code);
      });
    } on PlatformException catch (exception) {
      if (!mounted || run != cameraRun) return;
      setState(() {
        error = _describeCameraError(exception.code);
      });
    } catch (_) {
      if (!mounted || run != cameraRun) return;
      setState(() {
        error = 'La caméra est indisponible. Réessayez.';
      });
    } finally {
      await candidate?.dispose();
      if (mounted && run == cameraRun && camera == null && opening) {
        setState(() => opening = false);
      }
    }
  }

  String _describeCameraError(String code) {
    final normalized = code.toLowerCase();
    if (normalized.contains('denied') ||
        normalized.contains('restricted') ||
        normalized.contains('permission')) {
      return 'Autorisez l’accès à la caméra dans les réglages de votre appareil.';
    }
    return 'La caméra est indisponible sur cet appareil. Réessayez.';
  }

  Future<void> takePhoto() async {
    final controller = camera;
    if (working || controller == null || !controller.value.isInitialized) {
      return;
    }
    setState(() {
      working = true;
      error = null;
    });
    try {
      final file = await controller.takePicture();
      try {
        final bytes = await file.readAsBytes();
        if (mounted) setState(() => photo = bytes);
      } finally {
        await releaseCameraFile(file.path);
      }
    } on CameraException catch (exception) {
      if (mounted) {
        setState(() => error = _describeCameraError(exception.code));
      }
    } catch (_) {
      if (mounted) {
        setState(() => error = 'La photo n’a pas pu être prise. Réessayez.');
      }
    } finally {
      if (mounted) setState(() => working = false);
    }
  }

  Future<void> usePhoto() async {
    final result = photo;
    if (result == null || working) return;
    setState(() => working = true);
    final active = camera;
    camera = null;
    await active?.dispose();
    if (mounted) Navigator.pop(context, result);
  }

  @override
  Widget build(BuildContext context) {
    final controller = camera;
    return Scaffold(
      backgroundColor: const Color(0xff071b2e),
      body: SafeArea(
        child: Column(
          children: [
            _captureHeader(),
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 10, 24, 14),
              child: Column(
                children: [
                  Text(
                    photo == null
                        ? widget.selfie
                              ? 'Placez votre visage dans le cadre'
                              : 'Cadrez votre document'
                        : 'Vérifiez la photo',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 21,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    photo == null
                        ? widget.selfie
                              ? 'Regardez l’objectif et gardez le visage bien éclairé.'
                              : passport
                              ? 'Ouvrez à la page avec votre photo et les lignes de lecture en bas.'
                              : 'Placez tout le ${captureLabel.toLowerCase()} de la carte dans le cadre.'
                        : 'Assurez-vous que le texte reste net et lisible.',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: Color(0xffc3d0dc),
                      fontSize: 13,
                      height: 1.4,
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 14),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(26),
                  child: LayoutBuilder(
                    builder: (context, constraints) => Stack(
                      fit: StackFit.expand,
                      children: [
                        ColoredBox(
                          color: const Color(0xff102b43),
                          child: photo != null
                              ? Image.memory(photo!, fit: BoxFit.contain)
                              : controller != null &&
                                    controller.value.isInitialized
                              ? _livePreview(controller, constraints.biggest)
                              : _cameraStatus(),
                        ),
                        if (photo == null &&
                            controller != null &&
                            controller.value.isInitialized)
                          CustomPaint(
                            painter: _CameraGuidePainter(selfie: widget.selfie),
                          ),
                        if (photo == null &&
                            controller != null &&
                            controller.value.isInitialized)
                          Positioned(
                            top: 16,
                            left: 0,
                            right: 0,
                            child: Center(
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 13,
                                  vertical: 8,
                                ),
                                decoration: BoxDecoration(
                                  color: const Color(0xdd061a2c),
                                  borderRadius: BorderRadius.circular(30),
                                  border: Border.all(color: Colors.white24),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Container(
                                      width: 7,
                                      height: 7,
                                      decoration: const BoxDecoration(
                                        color: Color(0xff46d3a2),
                                        shape: BoxShape.circle,
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      'APERÇU EN DIRECT · $captureLabel',
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 10,
                                        letterSpacing: .8,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        if (error != null &&
                            photo == null &&
                            controller != null)
                          Positioned(
                            left: 20,
                            right: 20,
                            bottom: 20,
                            child: Semantics(
                              liveRegion: true,
                              child: Text(
                                error!,
                                textAlign: TextAlign.center,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 13,
                                  height: 1.4,
                                ),
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            _captureControls(),
          ],
        ),
      ),
    );
  }

  Widget _captureHeader() => Padding(
    padding: const EdgeInsets.fromLTRB(12, 6, 20, 4),
    child: Row(
      children: [
        IconButton(
          onPressed: () => Navigator.maybePop(context),
          icon: const Icon(Icons.arrow_back_rounded, color: Colors.white),
          tooltip: 'Retour',
        ),
        Expanded(
          child: Column(
            children: [
              Text(
                widget.selfie
                    ? 'Vérification du visage'
                    : 'Vérification du document',
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 3),
              Text(
                widget.selfie ? 'ÉTAPE 2 SUR 2' : 'DOCUMENT ALGÉRIEN',
                style: const TextStyle(
                  color: Color(0xff89a3b8),
                  fontSize: 9,
                  letterSpacing: 1,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(width: 42),
      ],
    ),
  );

  Widget _cameraStatus() {
    if (opening || error == null) {
      return const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            SizedBox(
              width: 30,
              height: 30,
              child: CircularProgressIndicator(
                strokeWidth: 2.5,
                color: Color(0xff38c6df),
              ),
            ),
            SizedBox(height: 15),
            Text(
              'Ouverture de la caméra…',
              style: TextStyle(color: Colors.white70, fontSize: 13),
            ),
          ],
        ),
      );
    }
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(
            Icons.no_photography_outlined,
            color: Color(0xff8ca2b5),
            size: 42,
          ),
          const SizedBox(height: 12),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 30),
            child: Text(
              error ?? 'Caméra indisponible.',
              textAlign: TextAlign.center,
              style: const TextStyle(color: Colors.white70, height: 1.4),
            ),
          ),
          const SizedBox(height: 16),
          TextButton.icon(
            onPressed: opening ? null : openCamera,
            icon: const Icon(Icons.refresh_rounded),
            label: const Text('Réessayer'),
            style: TextButton.styleFrom(foregroundColor: Colors.white),
          ),
        ],
      ),
    );
  }

  Widget _livePreview(CameraController controller, Size bounds) {
    final preview = controller.value.previewSize;
    if (preview == null || bounds.isEmpty) return CameraPreview(controller);
    return FittedBox(
      fit: BoxFit.cover,
      clipBehavior: Clip.hardEdge,
      child: SizedBox(
        width: 320,
        height: 320 * controller.value.aspectRatio,
        child: CameraPreview(controller),
      ),
    );
  }

  Widget _captureControls() {
    final live = camera != null && camera!.value.isInitialized;
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 14, 24, 22),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (error != null && photo == null && !opening)
            const SizedBox(height: 2)
          else
            Text(
              photo == null
                  ? (widget.selfie
                        ? 'Retirez lunettes et couvre-chef si possible.'
                        : 'Bonne lumière · carte entière · sans reflet')
                  : 'La photo sera ajoutée à votre dossier de vérification.',
              textAlign: TextAlign.center,
              style: const TextStyle(color: Color(0xffb6c6d4), fontSize: 12),
            ),
          const SizedBox(height: 16),
          if (photo != null) ...[
            SizedBox(
              width: double.infinity,
              height: 54,
              child: FilledButton.icon(
                onPressed: working ? null : usePhoto,
                icon: const Icon(Icons.check_rounded),
                label: const Text('Utiliser cette photo'),
                style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xff0872ac),
                  foregroundColor: Colors.white,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(16),
                  ),
                ),
              ),
            ),
            const SizedBox(height: 8),
            TextButton.icon(
              onPressed: working ? null : () => setState(() => photo = null),
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Reprendre la photo'),
              style: TextButton.styleFrom(foregroundColor: Colors.white70),
            ),
          ] else
            SizedBox(
              height: 72,
              child: Center(
                child: GestureDetector(
                  onTap: live && !working ? takePhoto : null,
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 180),
                    width: 68,
                    height: 68,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: live && !working
                          ? Colors.white
                          : const Color(0xff6d8292),
                      border: Border.all(color: Colors.white70, width: 3),
                      boxShadow: const [
                        BoxShadow(
                          color: Color(0x33000000),
                          blurRadius: 14,
                          offset: Offset(0, 4),
                        ),
                      ],
                    ),
                    child: Center(
                      child: working
                          ? const SizedBox(
                              width: 25,
                              height: 25,
                              child: CircularProgressIndicator(
                                strokeWidth: 2.5,
                                color: Color(0xff0872ac),
                              ),
                            )
                          : Container(
                              width: 52,
                              height: 52,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                border: Border.all(
                                  color: const Color(0xffdce4ea),
                                  width: 2,
                                ),
                              ),
                            ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _CameraGuidePainter extends CustomPainter {
  const _CameraGuidePainter({required this.selfie});
  final bool selfie;

  @override
  void paint(Canvas canvas, Size size) {
    final guide = selfie
        ? Rect.fromCenter(
            center: size.center(Offset.zero),
            width: size.width * .64,
            height: size.height * .74,
          )
        : Rect.fromCenter(
            center: size.center(Offset.zero),
            width: math.min(size.width - 42, (size.height - 110) * 1.586),
            height:
                math.min(size.width - 42, (size.height - 110) * 1.586) / 1.586,
          );
    final mask = Path()
      ..fillType = PathFillType.evenOdd
      ..addRect(Offset.zero & size);
    final hole = selfie
        ? (Path()..addOval(guide))
        : (Path()..addRRect(
            RRect.fromRectAndRadius(guide, const Radius.circular(16)),
          ));
    mask.addPath(hole, Offset.zero);
    canvas.drawPath(
      mask,
      Paint()
        ..color = const Color(0x99031829)
        ..style = PaintingStyle.fill,
    );
    canvas.drawPath(
      hole,
      Paint()
        ..color = const Color(0xff20c1df)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5,
    );
    if (selfie) return;
    const arm = 23.0;
    const corner = 16.0;
    final cornerPaint = Paint()
      ..color = const Color(0xffc7fbff)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.5
      ..strokeCap = StrokeCap.round;
    for (final flipX in [false, true]) {
      for (final flipY in [false, true]) {
        canvas.save();
        canvas.translate(
          flipX ? guide.right : guide.left,
          flipY ? guide.bottom : guide.top,
        );
        canvas.scale(flipX ? -1 : 1, flipY ? -1 : 1);
        canvas.drawPath(
          Path()
            ..moveTo(0, arm)
            ..lineTo(0, corner)
            ..quadraticBezierTo(0, 0, corner, 0)
            ..lineTo(arm, 0),
          cornerPaint,
        );
        canvas.restore();
      }
    }
  }

  @override
  bool shouldRepaint(_CameraGuidePainter oldDelegate) =>
      oldDelegate.selfie != selfie;
}
