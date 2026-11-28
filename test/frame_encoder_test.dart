import 'dart:convert';
import 'dart:typed_data';

import 'package:bea_mobile/core/bank/bank_backend.dart';
import 'package:bea_mobile/core/camera/frame_encoder.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('encodeGuidedBinaryFrame prepends STEP header before image payload', () {
    final framed = encodeGuidedBinaryFrame(
      ChallengeStep.left,
      Uint8List.fromList([1, 2, 3, 4]),
    );
    expect(ascii.decode(framed.sublist(0, 10)), 'STEP:LEFT\n');
    expect(framed.sublist(10), [1, 2, 3, 4]);
  });

  test('sampleYuv420ToRgb rotates upright correctly at 90 and 270 degrees', () {
    // Source 2x1: left pixel dark (Y=0), right pixel bright (Y=255), neutral UV (128).
    final y = Uint8List.fromList([0, 255]);
    final u = Uint8List.fromList([128]);
    final v = Uint8List.fromList([128]);

    // 90 deg CW rotates left pixel (0,0) -> top-right (1,0? for W=2,H=1 -> upright 1x2, top=left=(0,0) -> Y=0? Wait: map(0,0)=(0,0), map(0,1)=(0,-1 clamped 0))
    // Actually check 2x2 distinct quadrants: TL=0, TR=80, BL=160, BR=250.
    final y2 = Uint8List.fromList([0, 80, 160, 250]);
    final r90 = sampleYuv420ToRgb(
      yBytes: y2,
      uBytes: u,
      vBytes: v,
      yRowStride: 2,
      uRowStride: 1,
      vRowStride: 1,
      uPixelStride: 1,
      vPixelStride: 1,
      srcW: 2,
      srcH: 2,
      dstW: 2,
      dstH: 2,
      rotationDegrees: 90,
    )!;
    // 90 CW puts BL(160) at top-left, TL(0) at top-right.
    expect(r90[0], 160);
    expect(r90[3], 0);

    final r270 = sampleYuv420ToRgb(
      yBytes: y2,
      uBytes: u,
      vBytes: v,
      yRowStride: 2,
      uRowStride: 1,
      vRowStride: 1,
      uPixelStride: 1,
      vPixelStride: 1,
      srcW: 2,
      srcH: 2,
      dstW: 2,
      dstH: 2,
      rotationDegrees: 270,
    )!;
    // 270 CW puts TR(80) at top-left, BR(250) at top-right.
    expect(r270[0], 80);
    expect(r270[3], 250);
  });

  test('encodeRgbAsPng and encodeRgbAsBmp emit valid image signatures', () {
    final rgb = Uint8List.fromList([
      255, 0, 0, // red
      0, 255, 0, // green
      0, 0, 255, // blue
      255, 255, 255, // white
    ]);
    final png = encodeRgbAsPng(rgb, 2, 2);
    expect(png, isNotNull);
    expect(png!.take(8).toList(), [137, 80, 78, 71, 13, 10, 26, 10]);

    final bmp = encodeRgbAsBmp(rgb, 2, 2);
    expect(bmp.take(2).toList(), [0x42, 0x4D]);
  });
}
