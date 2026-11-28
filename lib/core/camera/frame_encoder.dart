import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:camera/camera.dart';

import '../bank/bank_backend.dart';
import 'zlib_codec.dart';

class EncodedPreviewFrame {
  const EncodedPreviewFrame({
    required this.bytes,
    required this.contentType,
    required this.width,
    required this.height,
  });

  final Uint8List bytes;
  final String contentType;
  final int width;
  final int height;
}

/// Binary WebSocket message framing understood by `backend/app/api/v1/liveness_guidance.py`:
/// `"STEP:<LEFT|RIGHT|CENTER>\n"` followed directly by encoded PNG/BMP bytes.
Uint8List encodeGuidedBinaryFrame(
  ChallengeStep targetStep,
  Uint8List imageBytes,
) {
  final header = ascii.encode('STEP:${targetStep.name.toUpperCase()}\n');
  final out = Uint8List(header.length + imageBytes.length);
  out.setRange(0, header.length, header);
  out.setRange(header.length, out.length, imageBytes);
  return out;
}

/// Converts a live [CameraImage] (`YUV420`, `NV21`, or `BGRA8888`) into an
/// upright, downsampled RGB PNG (or BMP fallback on Web) ready for AI guidance.
EncodedPreviewFrame? encodeCameraImageFrame(
  CameraImage image, {
  required int rotationDegrees,
  int targetShortSide = 280,
}) {
  final srcW = image.width;
  final srcH = image.height;
  if (srcW <= 0 || srcH <= 0 || image.planes.isEmpty) return null;

  final rot = ((rotationDegrees % 360) + 360) % 360;
  final swapAxes = rot == 90 || rot == 270;
  final uprightW = swapAxes ? srcH : srcW;
  final uprightH = swapAxes ? srcW : srcH;

  final shortSide = math.min(uprightW, uprightH);
  final scale = (shortSide > targetShortSide && targetShortSide > 0)
      ? targetShortSide / shortSide
      : 1.0;
  final dstW = math.max(1, (uprightW * scale).round());
  final dstH = math.max(1, (uprightH * scale).round());

  Uint8List? rgb;
  final group = image.format.group;
  if (group == ImageFormatGroup.bgra8888 && image.planes.isNotEmpty) {
    final p = image.planes.first;
    rgb = _sampleBgra8888ToRgb(
      bytes: p.bytes,
      bytesPerRow: p.bytesPerRow,
      srcW: srcW,
      srcH: srcH,
      uprightW: uprightW,
      uprightH: uprightH,
      dstW: dstW,
      dstH: dstH,
      rotationDegrees: rot,
    );
  } else if (group == ImageFormatGroup.nv21 && image.planes.isNotEmpty) {
    final p = image.planes.first;
    rgb = _sampleNv21ToRgb(
      bytes: p.bytes,
      yStride: p.bytesPerRow,
      srcW: srcW,
      srcH: srcH,
      uprightW: uprightW,
      uprightH: uprightH,
      dstW: dstW,
      dstH: dstH,
      rotationDegrees: rot,
    );
  } else if (group == ImageFormatGroup.yuv420 && image.planes.length >= 3) {
    final y = image.planes[0];
    final u = image.planes[1];
    final v = image.planes[2];
    rgb = sampleYuv420ToRgb(
      yBytes: y.bytes,
      uBytes: u.bytes,
      vBytes: v.bytes,
      yRowStride: y.bytesPerRow,
      uRowStride: u.bytesPerRow,
      vRowStride: v.bytesPerRow,
      uPixelStride: u.bytesPerPixel ?? 1,
      vPixelStride: v.bytesPerPixel ?? 1,
      srcW: srcW,
      srcH: srcH,
      dstW: dstW,
      dstH: dstH,
      rotationDegrees: rot,
    );
  } else if (group == ImageFormatGroup.yuv420 && image.planes.length == 1) {
    final p = image.planes.first;
    rgb = _sampleNv21ToRgb(
      bytes: p.bytes,
      yStride: p.bytesPerRow,
      srcW: srcW,
      srcH: srcH,
      uprightW: uprightW,
      uprightH: uprightH,
      dstW: dstW,
      dstH: dstH,
      rotationDegrees: rot,
    );
  }
  if (rgb == null) return null;

  final png = encodeRgbAsPng(rgb, dstW, dstH);
  if (png != null) {
    return EncodedPreviewFrame(
      bytes: png,
      contentType: 'image/png',
      width: dstW,
      height: dstH,
    );
  }
  final bmp = encodeRgbAsBmp(rgb, dstW, dstH);
  return EncodedPreviewFrame(
    bytes: bmp,
    contentType: 'image/bmp',
    width: dstW,
    height: dstH,
  );
}

(int sx, int sy) _mapUprightToSource({
  required int ux,
  required int uy,
  required int srcW,
  required int srcH,
  required int rotationDegrees,
}) => switch (rotationDegrees) {
  90 => (uy.clamp(0, srcW - 1), (srcH - 1 - ux).clamp(0, srcH - 1)),
  180 => ((srcW - 1 - ux).clamp(0, srcW - 1), (srcH - 1 - uy).clamp(0, srcH - 1)),
  270 => ((srcW - 1 - uy).clamp(0, srcW - 1), ux.clamp(0, srcH - 1)),
  _ => (ux.clamp(0, srcW - 1), uy.clamp(0, srcH - 1)),
};

Uint8List? _sampleBgra8888ToRgb({
  required Uint8List bytes,
  required int bytesPerRow,
  required int srcW,
  required int srcH,
  required int uprightW,
  required int uprightH,
  required int dstW,
  required int dstH,
  required int rotationDegrees,
}) {
  if (bytes.length < srcH * srcW * 4) return null;
  final out = Uint8List(dstW * dstH * 3);
  var outIdx = 0;
  for (var dy = 0; dy < dstH; dy++) {
    final uy = ((dy * uprightH) ~/ dstH).clamp(0, uprightH - 1);
    for (var dx = 0; dx < dstW; dx++) {
      final ux = ((dx * uprightW) ~/ dstW).clamp(0, uprightW - 1);
      final (sx, sy) = _mapUprightToSource(
        ux: ux,
        uy: uy,
        srcW: srcW,
        srcH: srcH,
        rotationDegrees: rotationDegrees,
      );
      final offset = sy * bytesPerRow + sx * 4;
      if (offset + 2 < bytes.length) {
        out[outIdx++] = bytes[offset + 2]; // R
        out[outIdx++] = bytes[offset + 1]; // G
        out[outIdx++] = bytes[offset]; // B
      } else {
        outIdx += 3;
      }
    }
  }
  return out;
}

Uint8List? _sampleNv21ToRgb({
  required Uint8List bytes,
  required int yStride,
  required int srcW,
  required int srcH,
  required int uprightW,
  required int uprightH,
  required int dstW,
  required int dstH,
  required int rotationDegrees,
}) {
  final vuBase = yStride * srcH;
  if (bytes.length < srcW * srcH) return null;
  final hasChroma = bytes.length >= vuBase + srcW;
  final out = Uint8List(dstW * dstH * 3);
  var outIdx = 0;
  for (var dy = 0; dy < dstH; dy++) {
    final uy = ((dy * uprightH) ~/ dstH).clamp(0, uprightH - 1);
    for (var dx = 0; dx < dstW; dx++) {
      final ux = ((dx * uprightW) ~/ dstW).clamp(0, uprightW - 1);
      final (sx, sy) = _mapUprightToSource(
        ux: ux,
        uy: uy,
        srcW: srcW,
        srcH: srcH,
        rotationDegrees: rotationDegrees,
      );
      final yIdx = sy * yStride + sx;
      final yVal = yIdx < bytes.length ? bytes[yIdx] : 0;
      if (!hasChroma) {
        out[outIdx++] = yVal;
        out[outIdx++] = yVal;
        out[outIdx++] = yVal;
        continue;
      }
      final vuIdx = vuBase + (sy >> 1) * yStride + (sx & ~1);
      final vVal = (vuIdx < bytes.length ? bytes[vuIdx] : 128) - 128;
      final uVal = (vuIdx + 1 < bytes.length ? bytes[vuIdx + 1] : 128) - 128;
      out[outIdx++] = (yVal + ((359 * vVal) >> 8)).clamp(0, 255);
      out[outIdx++] = (yVal - ((88 * uVal + 183 * vVal) >> 8)).clamp(0, 255);
      out[outIdx++] = (yVal + ((454 * uVal) >> 8)).clamp(0, 255);
    }
  }
  return out;
}

/// Public pure-Dart sampler/rotator used both at runtime and in unit tests.
Uint8List? sampleYuv420ToRgb({
  required Uint8List yBytes,
  required Uint8List uBytes,
  required Uint8List vBytes,
  required int yRowStride,
  required int uRowStride,
  required int vRowStride,
  required int uPixelStride,
  required int vPixelStride,
  required int srcW,
  required int srcH,
  required int dstW,
  required int dstH,
  required int rotationDegrees,
}) {
  if (srcW <= 0 || srcH <= 0 || dstW <= 0 || dstH <= 0) return null;
  final rot = ((rotationDegrees % 360) + 360) % 360;
  final swapAxes = rot == 90 || rot == 270;
  final uprightW = swapAxes ? srcH : srcW;
  final uprightH = swapAxes ? srcW : srcH;

  final out = Uint8List(dstW * dstH * 3);
  var outIdx = 0;
  for (var dy = 0; dy < dstH; dy++) {
    final uy = ((dy * uprightH) ~/ dstH).clamp(0, uprightH - 1);
    for (var dx = 0; dx < dstW; dx++) {
      final ux = ((dx * uprightW) ~/ dstW).clamp(0, uprightW - 1);
      final (sx, sy) = _mapUprightToSource(
        ux: ux,
        uy: uy,
        srcW: srcW,
        srcH: srcH,
        rotationDegrees: rot,
      );
      final yIdx = sy * yRowStride + sx;
      final uvx = sx >> 1;
      final uvy = sy >> 1;
      final uIdx = uvy * uRowStride + uvx * uPixelStride;
      final vIdx = uvy * vRowStride + uvx * vPixelStride;
      final yVal = yIdx < yBytes.length ? yBytes[yIdx] : 0;
      final uVal = (uIdx < uBytes.length ? uBytes[uIdx] : 128) - 128;
      final vVal = (vIdx < vBytes.length ? vBytes[vIdx] : 128) - 128;
      out[outIdx++] = (yVal + ((359 * vVal) >> 8)).clamp(0, 255);
      out[outIdx++] = (yVal - ((88 * uVal + 183 * vVal) >> 8)).clamp(0, 255);
      out[outIdx++] = (yVal + ((454 * uVal) >> 8)).clamp(0, 255);
    }
  }
  return out;
}

/// Encodes packed RGB bytes (`width * height * 3`) into a standard `image/png`.
/// Returns `null` when platform `zlib` is unavailable (e.g. Web).
Uint8List? encodeRgbAsPng(Uint8List rgb, int width, int height) {
  if (width <= 0 || height <= 0 || rgb.length < width * height * 3) return null;
  final rowBytes = width * 3;
  final raw = Uint8List(height * (1 + rowBytes));
  var src = 0;
  var dst = 0;
  for (var y = 0; y < height; y++) {
    raw[dst++] = 0; // PNG filter type 0 (None)
    raw.setRange(dst, dst + rowBytes, rgb, src);
    src += rowBytes;
    dst += rowBytes;
  }
  final compressed = zlibEncodeFast(raw);
  if (compressed == null) return null;

  final ihdr = ByteData(13)
    ..setUint32(0, width)
    ..setUint32(4, height)
    ..setUint8(8, 8) // bit depth
    ..setUint8(9, 2) // color type: Truecolor RGB
    ..setUint8(10, 0)
    ..setUint8(11, 0)
    ..setUint8(12, 0);

  final builder = BytesBuilder(copy: false)
    ..add(const [137, 80, 78, 71, 13, 10, 26, 10]);
  _writePngChunk(builder, 'IHDR', ihdr.buffer.asUint8List());
  _writePngChunk(
    builder,
    'IDAT',
    compressed is Uint8List ? compressed : Uint8List.fromList(compressed),
  );
  _writePngChunk(builder, 'IEND', Uint8List(0));
  return builder.takeBytes();
}

/// Encodes packed RGB bytes (`width * height * 3`) into a canonical 24-bit BGR BMP.
Uint8List encodeRgbAsBmp(Uint8List rgb, int width, int height) {
  final rowRaw = width * 3;
  final rowPadded = ((rowRaw + 3) ~/ 4) * 4;
  final pixelSize = rowPadded * height;
  const headerSize = 54;
  final out = Uint8List(headerSize + pixelSize);
  ByteData.sublistView(out, 0, headerSize)
    ..setUint8(0, 0x42) // B
    ..setUint8(1, 0x4D) // M
    ..setUint32(2, headerSize + pixelSize, Endian.little)
    ..setUint32(10, headerSize, Endian.little)
    ..setUint32(14, 40, Endian.little) // BITMAPINFOHEADER
    ..setInt32(18, width, Endian.little)
    ..setInt32(22, height, Endian.little) // bottom-up
    ..setUint16(26, 1, Endian.little)
    ..setUint16(28, 24, Endian.little)
    ..setUint32(34, pixelSize, Endian.little);

  var dst = headerSize;
  for (var y = height - 1; y >= 0; y--) {
    var src = y * rowRaw;
    for (var x = 0; x < width; x++) {
      out[dst++] = rgb[src + 2]; // B
      out[dst++] = rgb[src + 1]; // G
      out[dst++] = rgb[src]; // R
      src += 3;
    }
    dst += rowPadded - rowRaw;
  }
  return out;
}

final Uint32List _crc32Table = _buildCrc32Table();

Uint32List _buildCrc32Table() {
  final table = Uint32List(256);
  for (var n = 0; n < 256; n++) {
    var c = n;
    for (var k = 0; k < 8; k++) {
      c = (c & 1) != 0 ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    table[n] = c;
  }
  return table;
}

void _writePngChunk(BytesBuilder builder, String type, Uint8List data) {
  final typeBytes = ascii.encode(type);
  final lenHeader = ByteData(4)..setUint32(0, data.length);
  var crc = 0xffffffff;
  for (final b in typeBytes) {
    crc = _crc32Table[(crc ^ b) & 0xff] ^ (crc >>> 8);
  }
  for (final b in data) {
    crc = _crc32Table[(crc ^ b) & 0xff] ^ (crc >>> 8);
  }
  crc ^= 0xffffffff;
  final crcTrailer = ByteData(4)..setUint32(0, crc);
  builder
    ..add(lenHeader.buffer.asUint8List())
    ..add(typeBytes)
    ..add(data)
    ..add(crcTrailer.buffer.asUint8List());
}
