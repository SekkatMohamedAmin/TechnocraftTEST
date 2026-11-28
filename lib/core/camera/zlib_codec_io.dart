import 'dart:io';

List<int>? zlibEncodeFast(List<int> bytes) => const ZLibCodec(level: 1).encode(bytes);
