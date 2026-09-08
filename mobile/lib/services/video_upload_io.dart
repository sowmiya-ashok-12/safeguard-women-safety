import 'dart:io';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';
import 'api_service.dart';

Future<http.MultipartFile> createVideoMultipartFile({
  required String fieldName,
  required String filePath,
  required String eventId,
}) async {
  final file = File(filePath);
  if (!await file.exists()) {
    throw ApiException('Video evidence file does not exist locally: $filePath');
  }

  final lowerPath = filePath.toLowerCase();
  MediaType mediaType;
  String ext;
  if (lowerPath.endsWith('.webm')) {
    mediaType = MediaType('video', 'webm');
    ext = 'webm';
  } else if (lowerPath.endsWith('.mov')) {
    mediaType = MediaType('video', 'quicktime');
    ext = 'mov';
  } else {
    mediaType = MediaType('video', 'mp4');
    ext = 'mp4';
  }

  final filename = 'emergency_$eventId.$ext';

  return await http.MultipartFile.fromPath(
    fieldName,
    filePath,
    filename: filename,
    contentType: mediaType,
  );
}
