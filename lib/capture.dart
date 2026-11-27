part of 'main.dart';

/// Review a capture locally before moving to the next onboarding step.
/// Pops with the photo bytes once accepted, or `null`.
class _PhotoCapture extends StatefulWidget {
  const _PhotoCapture({required this.title, this.selfie = false});
  final String title;
  final bool selfie;
  @override
  State<_PhotoCapture> createState() => _PhotoCaptureState();
}

class _PhotoCaptureState extends State<_PhotoCapture> {
  bool working = false;
  Uint8List? photo;
  String? error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) take();
    });
  }

  Future<void> take() async {
    if (working) return;
    setState(() {
      working = true;
      error = null;
    });
    try {
      if (_DemoCases.enabled(context, DemoCase.camera)) {
        throw PlatformException(code: 'camera_access_denied');
      }
      final file = await ImagePicker().pickImage(
        source: ImageSource.camera,
        preferredCameraDevice: widget.selfie
            ? CameraDevice.front
            : CameraDevice.rear,
        maxWidth: 1400,
        maxHeight: 1600,
        imageQuality: 85,
        requestFullMetadata: false,
      );
      if (file == null) {
        if (mounted && photo == null) Navigator.pop(context);
        return;
      }
      try {
        final bytes = await file.readAsBytes();
        if (mounted) setState(() => photo = bytes);
      } finally {
        await releaseCameraFile(file.path);
      }
    } on PlatformException catch (e) {
      if (mounted) {
        setState(
          () => error =
              e.code.toLowerCase().contains('denied') ||
                  e.code.toLowerCase().contains('restricted')
              ? 'Accès caméra refusé. Autorisez la caméra dans les réglages de l’appareil.'
              : 'La caméra est indisponible. Réessayez.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => error = 'Impossible d’ouvrir la caméra sur cet appareil.',
        );
      }
    } finally {
      if (mounted) setState(() => working = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      centerTitle: true,
      title: Text(
        widget.title,
        style: const TextStyle(color: ink, fontSize: 16),
      ),
    ),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          heading(widget.selfie ? 'Votre selfie' : 'Votre document'),
          const SizedBox(height: 8),
          caption(
            _Live.of(context) == null
                ? 'Aperçu local de démonstration. La photo reste sur cet appareil.'
                : 'Vérifiez la lisibilité : la photo sera envoyée au service bancaire pour votre dossier.',
          ),
          const SizedBox(height: 24),
          ClipRRect(
            borderRadius: BorderRadius.circular(24),
            child: AspectRatio(
              aspectRatio: widget.selfie ? .86 : 1.5,
              child: ColoredBox(
                color: const Color(0xff102e49),
                child: photo == null
                    ? Center(
                        child: working
                            ? const CircularProgressIndicator(color: teal)
                            : assetIcon(
                                'camera',
                                size: 50,
                                color: Colors.white,
                              ),
                      )
                    : Reveal(
                        change: photo,
                        child: Image.memory(photo!, fit: BoxFit.contain),
                      ),
              ),
            ),
          ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Semantics(
                liveRegion: true,
                child: Text(
                  error!,
                  style: const TextStyle(color: Color(0xffa73539)),
                ),
              ),
            ),
          const SizedBox(height: 22),
          if (photo != null) ...[
            FilledButton(
              onPressed: working ? null : () => Navigator.pop(context, photo),
              child: const Text('Utiliser cette photo'),
            ),
            const SizedBox(height: 10),
          ],
          OutlinedButton.icon(
            onPressed: working ? null : take,
            icon: assetIcon('camera'),
            label: Text(
              photo == null ? 'Ouvrir la caméra' : 'Reprendre la photo',
            ),
          ),
        ],
      ),
    ),
  );
}
