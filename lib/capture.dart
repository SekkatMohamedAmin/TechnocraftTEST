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
  ui.Image? stillImage;
  DocumentCorners? selection;

  String? error;
  bool opening = false;
  bool working = false;
  int cameraRun = 0;
  int detectionGeneration = 0;
  bool processingFrame = false;
  DateTime? lastDetectionAt;
  DocumentDetector? documentDetector;
  FaceDetector? faceDetector;
  final CornerStabilizer cornerStabilizer = CornerStabilizer(smoothing: .42);
  DocumentCorners? documentCorners;
  _LiveFaceFrame? liveFace;
  String? detectionError;

  bool get supportsLiveDetection =>
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.iOS ||
          defaultTargetPlatform == TargetPlatform.android);

  bool get targetIsIOS => defaultTargetPlatform == TargetPlatform.iOS;
  bool get targetIsAndroid => defaultTargetPlatform == TargetPlatform.android;

  bool get _guideDetected =>
      widget.selfie ? liveFace != null : documentCorners != null;

  String get _liveDetectionLabel {
    if (!supportsLiveDetection) return 'APERÇU EN DIRECT · $captureLabel';
    if (detectionError != null) return 'DÉTECTION EN DIRECT INDISPONIBLE';
    if (widget.selfie) {
      return liveFace == null
          ? 'RECHERCHE DU VISAGE'
          : 'VISAGE DÉTECTÉ · RESTEZ CENTRÉ';
    }
    return documentCorners == null
        ? 'RECHERCHE DES BORDS'
        : 'DOCUMENT DÉTECTÉ · GARDEZ IMMOBILE';
  }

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
    stillImage?.dispose();
    cameraRun++;
    final active = camera;
    camera = null;
    unawaited(_releaseCamera(active));
    unawaited(faceDetector?.close());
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
      unawaited(_releaseCamera(active));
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
        imageFormatGroup: targetIsIOS
            ? ImageFormatGroup.bgra8888
            : ImageFormatGroup.yuv420,
      );
      await candidate.initialize();
      if (!mounted || run != cameraRun) {
        return;
      }
      setState(() {
        camera = candidate;
        opening = false;
      });
      final readyCamera = candidate;
      candidate = null;
      await _startDetectionStream(readyCamera);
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

  Future<void> _startDetectionStream(CameraController controller) async {
    if (!supportsLiveDetection) {
      if (mounted) setState(() => detectionError = 'unsupported');
      return;
    }
    if (!controller.value.isInitialized || controller.value.isStreamingImages) {
      return;
    }
    if (widget.selfie) {
      faceDetector ??= FaceDetector(
        options: FaceDetectorOptions(
          performanceMode: FaceDetectorMode.fast,
          minFaceSize: .12,
        ),
      );
    } else {
      documentDetector ??= DocumentDetector();
    }
    final generation = ++detectionGeneration;
    lastDetectionAt = null;
    cornerStabilizer.reset();
    if (mounted) {
      setState(() {
        documentCorners = null;
        liveFace = null;
        detectionError = null;
      });
    }
    try {
      await controller.startImageStream(
        (image) =>
            unawaited(_processCameraFrame(image, controller, generation)),
      );
    } catch (_) {
      if (mounted && generation == detectionGeneration) {
        setState(() => detectionError = 'stream');
      }
    }
  }

  Future<void> _stopDetectionStream(CameraController controller) async {
    detectionGeneration++;
    cornerStabilizer.reset();
    if (mounted) {
      setState(() {
        documentCorners = null;
        liveFace = null;
      });
    }
    try {
      if (controller.value.isStreamingImages) {
        await controller.stopImageStream();
      }
    } catch (_) {
      // The camera can already have been released by the operating system.
    }
  }

  Future<void> _releaseCamera(CameraController? controller) async {
    if (controller == null) return;
    detectionGeneration++;
    cornerStabilizer.reset();
    try {
      if (controller.value.isStreamingImages) {
        await controller.stopImageStream();
      }
    } catch (_) {
      // The camera can already have been released by the operating system.
    }
    await controller.dispose();
  }

  Future<void> _processCameraFrame(
    CameraImage image,
    CameraController controller,
    int generation,
  ) async {
    if (!mounted ||
        generation != detectionGeneration ||
        processingFrame ||
        photo != null) {
      return;
    }
    final now = DateTime.now();
    final minimumInterval = widget.selfie
        ? const Duration(milliseconds: 180)
        : const Duration(milliseconds: 160);
    if (lastDetectionAt != null &&
        now.difference(lastDetectionAt!) < minimumInterval) {
      return;
    }
    lastDetectionAt = now;
    processingFrame = true;
    try {
      if (widget.selfie) {
        final input = _faceInput(image, controller);
        if (input == null) {
          if (mounted && generation == detectionGeneration) {
            setState(() => detectionError = 'format');
          }
          return;
        }
        final faces = await faceDetector!.processImage(input);
        if (!mounted || generation != detectionGeneration) return;
        Face? largest;
        for (final face in faces) {
          if (largest == null ||
              face.boundingBox.width * face.boundingBox.height >
                  largest.boundingBox.width * largest.boundingBox.height) {
            largest = face;
          }
        }
        final next = largest == null
            ? null
            : _LiveFaceFrame(
                bounds: largest.boundingBox,
                imageSize: Size(
                  image.width.toDouble(),
                  image.height.toDouble(),
                ),
                rotation: input.metadata!.rotation,
              );
        setState(() {
          liveFace = _smoothFace(liveFace, next);
          detectionError = null;
        });
      } else {
        final input = _documentInput(image, controller);
        if (input == null) {
          if (mounted && generation == detectionGeneration) {
            setState(() => detectionError = 'format');
          }
          return;
        }
        final corners = await documentDetector!.detect(input);
        if (!mounted || generation != detectionGeneration) return;
        setState(() {
          documentCorners = cornerStabilizer.add(corners);
          detectionError = null;
        });
      }
    } catch (_) {
      if (mounted && generation == detectionGeneration) {
        setState(() => detectionError = 'detector');
      }
    } finally {
      processingFrame = false;
    }
  }

  _LiveFaceFrame? _smoothFace(_LiveFaceFrame? previous, _LiveFaceFrame? next) {
    if (next == null || previous == null) return next;
    return _LiveFaceFrame(
      bounds: Rect.lerp(previous.bounds, next.bounds, .48) ?? next.bounds,
      imageSize: next.imageSize,
      rotation: next.rotation,
    );
  }

  ScanInput? _documentInput(CameraImage image, CameraController controller) {
    final rotation = targetIsIOS ? 0 : _cameraRotation(controller);
    if (rotation == null || image.planes.isEmpty) return null;
    if (targetIsIOS && image.format.group == ImageFormatGroup.bgra8888) {
      final plane = image.planes.first;
      return ScanInput.bgraFrame(
        width: image.width,
        height: image.height,
        rotation: rotation,
        bytes: plane.bytes,
        bytesPerRow: plane.bytesPerRow,
      );
    }
    if (targetIsAndroid &&
        image.format.group == ImageFormatGroup.yuv420 &&
        image.planes.length >= 3) {
      final y = image.planes[0];
      final u = image.planes[1];
      final v = image.planes[2];
      return ScanInput.yuvFrame(
        width: image.width,
        height: image.height,
        rotation: rotation,
        yBytes: y.bytes,
        uBytes: u.bytes,
        vBytes: v.bytes,
        yRowStride: y.bytesPerRow,
        uvRowStride: u.bytesPerRow,
        uvPixelStride: u.bytesPerPixel ?? 1,
      );
    }
    return null;
  }

  InputImage? _faceInput(CameraImage image, CameraController controller) {
    final rotationDegrees = targetIsIOS
        ? controller.description.sensorOrientation
        : _cameraRotation(controller);
    if (rotationDegrees == null) return null;
    final rotation = InputImageRotationValue.fromRawValue(rotationDegrees);
    if (rotation == null || image.planes.isEmpty) return null;

    Uint8List bytes;
    InputImageFormat format;
    if (targetIsIOS && image.format.group == ImageFormatGroup.bgra8888) {
      bytes = image.planes.first.bytes;
      format = InputImageFormat.bgra8888;
    } else if (targetIsAndroid &&
        image.format.group == ImageFormatGroup.nv21 &&
        image.planes.length == 1) {
      bytes = image.planes.first.bytes;
      format = InputImageFormat.nv21;
    } else if (targetIsAndroid &&
        image.format.group == ImageFormatGroup.yuv420 &&
        image.planes.length >= 3) {
      bytes = _yuv420ToNv21(image);
      format = InputImageFormat.nv21;
    } else {
      return null;
    }

    return InputImage.fromBytes(
      bytes: bytes,
      metadata: InputImageMetadata(
        size: Size(image.width.toDouble(), image.height.toDouble()),
        rotation: rotation,
        format: format,
        bytesPerRow: image.planes.first.bytesPerRow,
      ),
    );
  }

  int? _cameraRotation(CameraController controller) {
    const orientations = <DeviceOrientation, int>{
      DeviceOrientation.portraitUp: 0,
      DeviceOrientation.landscapeLeft: 90,
      DeviceOrientation.portraitDown: 180,
      DeviceOrientation.landscapeRight: 270,
    };
    final orientation = orientations[controller.value.deviceOrientation];
    if (orientation == null) return null;
    final sensor = controller.description.sensorOrientation;
    return controller.description.lensDirection == CameraLensDirection.front
        ? (sensor + orientation) % 360
        : (sensor - orientation + 360) % 360;
  }

  Uint8List _yuv420ToNv21(CameraImage image) {
    final width = image.width;
    final height = image.height;
    final ySize = width * height;
    final nv21 = Uint8List(ySize + ySize ~/ 2);
    final yPlane = image.planes[0];
    var target = 0;
    for (var row = 0; row < height; row++) {
      final start = row * yPlane.bytesPerRow;
      nv21.setRange(target, target + width, yPlane.bytes, start);
      target += width;
    }

    final uPlane = image.planes[1];
    final vPlane = image.planes[2];
    final uPixelStride = uPlane.bytesPerPixel ?? 1;
    final vPixelStride = vPlane.bytesPerPixel ?? 1;
    var uvIndex = ySize;
    for (var row = 0; row < height ~/ 2; row++) {
      final uStart = row * uPlane.bytesPerRow;
      final vStart = row * vPlane.bytesPerRow;
      for (var column = 0; column < width ~/ 2; column++) {
        final uIndex = uStart + column * uPixelStride;
        final vIndex = vStart + column * vPixelStride;
        if (vIndex < vPlane.bytes.length && uvIndex < nv21.length) {
          nv21[uvIndex++] = vPlane.bytes[vIndex];
        }
        if (uIndex < uPlane.bytes.length && uvIndex < nv21.length) {
          nv21[uvIndex++] = uPlane.bytes[uIndex];
        }
      }
    }
    return nv21;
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
      await _stopDetectionStream(controller);
      final file = await controller.takePicture();
      try {
        final bytes = await file.readAsBytes();
        if (!mounted || camera != controller) return;
        if (widget.selfie) {
          setState(() => photo = bytes);
        } else {
          final detected = supportsLiveDetection
              ? await findCardCorners(file.path)
              : null;
          final image = await decodeImageFromList(bytes);
          if (!mounted || camera != controller) {
            image.dispose();
            return;
          }
          setState(() {
            photo = bytes;
            stillImage = image;
            selection =
                detected ?? defaultCardSelection(image.width, image.height);
          });
        }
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
      if (mounted && photo == null && camera == controller) {
        await _startDetectionStream(controller);
      }
      if (mounted) setState(() => working = false);
    }
  }

  Future<void> retakePhoto() async {
    final controller = camera;
    if (working) return;
    setState(() {
      stillImage?.dispose();
      stillImage = null;
      selection = null;
      photo = null;
      error = null;
    });
    if (controller == null) {
      await openCamera();
    } else {
      await _startDetectionStream(controller);
    }
  }

  Future<void> usePhoto() async {
    final bytes = photo;
    if (bytes == null || working) return;
    setState(() {
      working = true;
      error = null;
    });
    try {
      var result = bytes;
      if (!widget.selfie) {
        final image = stillImage!;
        final scan = await cropCardPhoto(
          bytes,
          image.width,
          image.height,
          selection!,
        );
        if (!mounted) return;
        if (scan == null) {
          setState(() => error = 'Recadrage impossible. Reprenez la photo.');
          return;
        }
        result = scan.bytes;
      }
      final active = camera;
      camera = null;
      await _releaseCamera(active);
      if (mounted) Navigator.pop(context, result);
    } catch (_) {
      if (mounted) {
        setState(() => error = 'Impossible de valider la photo. Réessayez.');
      }
    } finally {
      if (mounted) setState(() => working = false);
    }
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
                        : widget.selfie
                        ? 'Vérifiez la photo'
                        : 'Recadrez votre pièce',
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
                        : widget.selfie
                        ? 'Assurez-vous que votre visage est net.'
                        : 'Placez les quatre coins du cadre sur les bords du document.',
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
                              ? widget.selfie
                                    ? Image.memory(photo!, fit: BoxFit.contain)
                                    : Center(
                                        child: AspectRatio(
                                          aspectRatio:
                                              stillImage!.width /
                                              stillImage!.height,
                                          child: CardCropFrame(
                                            corners: selection!,
                                            onChanged: working
                                                ? null
                                                : (value) => setState(
                                                    () => selection = value,
                                                  ),
                                            child: RawImage(
                                              image: stillImage,
                                              fit: BoxFit.fill,
                                            ),
                                          ),
                                        ),
                                      )
                              : controller != null &&
                                    controller.value.isInitialized
                              ? _livePreview(controller, constraints.biggest)
                              : _cameraStatus(),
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
                                      decoration: BoxDecoration(
                                        color: detectionError != null
                                            ? const Color(0xffffbd66)
                                            : _guideDetected
                                            ? const Color(0xff46d3a2)
                                            : const Color(0xff50c8e8),
                                        shape: BoxShape.circle,
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      _liveDetectionLabel,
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
                            (photo != null || controller != null))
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
        child: CameraPreview(
          controller,
          child: CustomPaint(
            painter: _CameraGuidePainter(
              selfie: widget.selfie,
              corners: documentCorners,
              face: liveFace,
              lensDirection: controller.description.lensDirection,
              iosCoordinates: targetIsIOS,
            ),
          ),
        ),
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
                label: Text(
                  widget.selfie
                      ? 'Utiliser cette photo'
                      : working
                      ? 'Recadrage…'
                      : 'Utiliser le recadrage',
                ),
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
              onPressed: working ? null : retakePhoto,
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

class _LiveFaceFrame {
  const _LiveFaceFrame({
    required this.bounds,
    required this.imageSize,
    required this.rotation,
  });

  final Rect bounds;
  final Size imageSize;
  final InputImageRotation rotation;
}

class _CameraGuidePainter extends CustomPainter {
  const _CameraGuidePainter({
    required this.selfie,
    required this.corners,
    required this.face,
    required this.lensDirection,
    required this.iosCoordinates,
  });

  final bool selfie;
  final DocumentCorners? corners;
  final _LiveFaceFrame? face;
  final CameraLensDirection lensDirection;
  final bool iosCoordinates;

  Rect _defaultGuide(Size size) => selfie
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

  Path _documentPath(Size size) {
    final detected = corners;
    if (detected == null) {
      final guide = _defaultGuide(size);
      return Path()
        ..addRRect(RRect.fromRectAndRadius(guide, const Radius.circular(16)));
    }
    Offset point(ScanPoint point) =>
        Offset(point.x * size.width, point.y * size.height);
    return Path()
      ..moveTo(point(detected.topLeft).dx, point(detected.topLeft).dy)
      ..lineTo(point(detected.topRight).dx, point(detected.topRight).dy)
      ..lineTo(point(detected.bottomRight).dx, point(detected.bottomRight).dy)
      ..lineTo(point(detected.bottomLeft).dx, point(detected.bottomLeft).dy)
      ..close();
  }

  Rect _faceBounds(Size canvasSize) {
    final detected = face;
    if (detected == null) return _defaultGuide(canvasSize);
    final image = detected.imageSize;
    final rotation = detected.rotation;
    double x(double value) {
      switch (rotation) {
        case InputImageRotation.rotation90deg:
          return value *
              canvasSize.width /
              (iosCoordinates ? image.width : image.height);
        case InputImageRotation.rotation270deg:
          return canvasSize.width -
              value *
                  canvasSize.width /
                  (iosCoordinates ? image.width : image.height);
        case InputImageRotation.rotation0deg:
        case InputImageRotation.rotation180deg:
          return lensDirection == CameraLensDirection.back
              ? value * canvasSize.width / image.width
              : canvasSize.width - value * canvasSize.width / image.width;
      }
    }

    double y(double value) {
      switch (rotation) {
        case InputImageRotation.rotation90deg:
        case InputImageRotation.rotation270deg:
          return value *
              canvasSize.height /
              (iosCoordinates ? image.height : image.width);
        case InputImageRotation.rotation0deg:
        case InputImageRotation.rotation180deg:
          return value * canvasSize.height / image.height;
      }
    }

    final left = x(detected.bounds.left);
    final right = x(detected.bounds.right);
    final top = y(detected.bounds.top);
    final bottom = y(detected.bounds.bottom);
    final bounds = Rect.fromLTRB(
      math.min(left, right),
      math.min(top, bottom),
      math.max(left, right),
      math.max(top, bottom),
    );
    final padded = Rect.fromLTRB(
      bounds.left - bounds.width * .28,
      bounds.top - bounds.height * .25,
      bounds.right + bounds.width * .28,
      bounds.bottom + bounds.height * .28,
    );
    return Rect.fromLTRB(
      padded.left.clamp(0, canvasSize.width),
      padded.top.clamp(0, canvasSize.height),
      padded.right.clamp(0, canvasSize.width),
      padded.bottom.clamp(0, canvasSize.height),
    );
  }

  Path _guidePath(Size size) {
    if (!selfie) return _documentPath(size);
    return Path()..addOval(_faceBounds(size));
  }

  @override
  void paint(Canvas canvas, Size size) {
    final guide = selfie ? _faceBounds(size) : _defaultGuide(size);
    final guidePath = _guidePath(size);
    final mask = Path()
      ..fillType = PathFillType.evenOdd
      ..addRect(Offset.zero & size)
      ..addPath(guidePath, Offset.zero);
    final detected = selfie ? face != null : corners != null;
    final guideColor = detected
        ? const Color(0xff46d3a2)
        : const Color(0xff20c1df);
    canvas.drawPath(
      mask,
      Paint()
        ..color = const Color(0x99031829)
        ..style = PaintingStyle.fill,
    );
    canvas.drawPath(
      guidePath,
      Paint()
        ..color = guideColor
        ..style = PaintingStyle.stroke
        ..strokeWidth = detected ? 3.5 : 2.5,
    );

    if (corners != null && !selfie) {
      final marker = Paint()
        ..color = Colors.white
        ..style = PaintingStyle.fill;
      for (final point in [
        corners!.topLeft,
        corners!.topRight,
        corners!.bottomRight,
        corners!.bottomLeft,
      ]) {
        canvas.drawCircle(
          Offset(point.x * size.width, point.y * size.height),
          4,
          marker,
        );
      }
      return;
    }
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
      oldDelegate.selfie != selfie ||
      oldDelegate.corners != corners ||
      oldDelegate.face != face ||
      oldDelegate.lensDirection != lensDirection ||
      oldDelegate.iosCoordinates != iosCoordinates;
}

/// Laid out at the displayed photo's aspect ratio, excluding letterboxing.
class CardCropFrame extends StatelessWidget {
  const CardCropFrame({
    super.key,
    required this.corners,
    required this.child,
    this.onChanged,
  });
  final DocumentCorners corners;
  final Widget child;
  final ValueChanged<DocumentCorners>? onChanged;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, bounds) {
      final points = corners.toList();
      return Stack(
        fit: StackFit.expand,
        children: [
          child,
          IgnorePointer(
            child: CustomPaint(
              painter: _CameraGuidePainter(
                selfie: false,
                corners: corners,
                face: null,
                lensDirection: CameraLensDirection.back,
                iosCoordinates: false,
              ),
            ),
          ),
          for (final (index, point) in points.indexed)
            Positioned(
              left: point.x * bounds.maxWidth - 24,
              top: point.y * bounds.maxHeight - 24,
              width: 48,
              height: 48,
              child: GestureDetector(
                key: ValueKey('crop-corner-$index'),
                behavior: HitTestBehavior.opaque,
                onPanUpdate: onChanged == null
                    ? null
                    : (event) {
                        final box = context.findRenderObject() as RenderBox;
                        final position = box.globalToLocal(
                          event.globalPosition,
                        );
                        final updated = (
                          x: (position.dx / bounds.maxWidth).clamp(0.0, 1.0),
                          y: (position.dy / bounds.maxHeight).clamp(0.0, 1.0),
                        );
                        final next = switch (index) {
                          0 => corners.copyWith(topLeft: updated),
                          1 => corners.copyWith(topRight: updated),
                          2 => corners.copyWith(bottomRight: updated),
                          _ => corners.copyWith(bottomLeft: updated),
                        };
                        final vertices = next.toList();
                        // Each turn must stay clockwise, including at the moved corner.
                        for (var i = 0; i < 4; i++) {
                          final a = vertices[i];
                          final b = vertices[(i + 1) % 4];
                          final c = vertices[(i + 2) % 4];
                          final turn =
                              (b.x - a.x) * (c.y - b.y) -
                              (b.y - a.y) * (c.x - b.x);
                          if (turn <= 0) return;
                        }
                        if (next.area > 0.01) onChanged!(next);
                      },
                child: Center(
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: navy,
                      border: Border.all(color: Colors.white, width: 2),
                    ),
                    child: const SizedBox.square(dimension: 18),
                  ),
                ),
              ),
            ),
        ],
      );
    },
  );
}
