import 'dart:io';

final ZLibCodec _fastZlib = ZLibCodec(level: 1);

List<int>? zlibEncodeFast(List<int> bytes) => _fastZlib.encode(bytes);
