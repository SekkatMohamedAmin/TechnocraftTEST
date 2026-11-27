import 'dart:io';

/// Only called for an image produced by the camera, never for a gallery selection.
Future<void> releaseCameraFile(String path) async {
  if (!Platform.isAndroid && !Platform.isIOS) return;
  try {
    await File(path).delete();
  } on FileSystemException {
    // The native picker can already have removed its temporary copy.
  }
}
