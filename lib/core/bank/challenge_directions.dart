import 'dart:typed_data';

import 'bank_backend.dart';

/// Whether the video FILE saved by the front camera is mirrored.
///
/// The server's challenge steps are in IMAGE coordinates of the uploaded,
/// assumed non-mirrored video (API_CONTRACT §2.6a): `LEFT` means the nose
/// moves toward the image's LEFT edge.
///
/// In a non-mirrored front-camera file the scene is recorded as the camera
/// sees it, like a person facing you: the user's own right side is on the
/// image's left. So `LEFT` = the user turns toward THEIR OWN RIGHT. The
/// on-screen preview is mirrored (like a mirror), so the face then also
/// moves toward the SCREEN's right, which is why the arrow shown to the user
/// points in the direction of their own turn.
///
/// If real-device testing shows that a platform saves a mirrored file, flip
/// this single constant: then `LEFT` = the user turns toward their own left.
/// NOT YET VERIFIED on a physical Android or iOS device.
const bool kFrontCameraFileIsMirrored = false;

/// The direction the user turns their head, from their own point of view.
enum UserTurn { ownLeft, ownRight, faceCamera }

/// The single place that maps a server step to a user instruction.
UserTurn userTurnFor(
  ChallengeStep step, {
  bool fileIsMirrored = kFrontCameraFileIsMirrored,
}) => switch (step) {
  ChallengeStep.center => UserTurn.faceCamera,
  ChallengeStep.left => fileIsMirrored ? UserTurn.ownLeft : UserTurn.ownRight,
  ChallengeStep.right => fileIsMirrored ? UserTurn.ownRight : UserTurn.ownLeft,
};

String instructionFor(UserTurn turn) => switch (turn) {
  UserTurn.ownLeft => 'Tournez la tête vers votre gauche',
  UserTurn.ownRight => 'Tournez la tête vers votre droite',
  UserTurn.faceCamera => 'Revenez face à la caméra',
};

/// Content-Type for a recorded video, from its extension, else its container
/// signature. Returns `null` when the format is not accepted by the server.
String? videoContentType(String path, Uint8List bytes) {
  final lower = path.toLowerCase();
  if (lower.endsWith('.mp4') || lower.endsWith('.m4v')) return 'video/mp4';
  if (lower.endsWith('.mov')) return 'video/quicktime';
  if (lower.endsWith('.webm')) return 'video/webm';
  if (bytes.length >= 12 &&
      bytes[4] == 0x66 && // f
      bytes[5] == 0x74 && // t
      bytes[6] == 0x79 && // y
      bytes[7] == 0x70) {
    final brand = String.fromCharCodes(bytes.sublist(8, 12));
    return brand == 'qt  ' ? 'video/quicktime' : 'video/mp4';
  }
  if (bytes.length >= 4 &&
      bytes[0] == 0x1a &&
      bytes[1] == 0x45 &&
      bytes[2] == 0xdf &&
      bytes[3] == 0xa3) {
    return 'video/webm';
  }
  return null;
}

/// Content-Type for a document photo from its signature (JPEG or PNG only).
String? imageContentType(Uint8List bytes) {
  if (bytes.length >= 3 &&
      bytes[0] == 0xff &&
      bytes[1] == 0xd8 &&
      bytes[2] == 0xff) {
    return 'image/jpeg';
  }
  if (bytes.length >= 8 &&
      bytes[0] == 0x89 &&
      bytes[1] == 0x50 &&
      bytes[2] == 0x4e &&
      bytes[3] == 0x47) {
    return 'image/png';
  }
  return null;
}
