import 'dart:typed_data';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';
import 'api_service.dart';

Future<http.MultipartFile> createVideoMultipartFile({
  required String fieldName,
  required String filePath,
  required String eventId,
}) async {
  if (!filePath.startsWith('blob:')) {
    throw ApiException('Expected a browser Blob URL for web video upload');
  }

  final uri = Uri.parse(filePath);
  final response = await http.get(uri);

  if (response.statusCode != 200) {
    throw ApiException('Failed to read emergency video from blob URL ($filePath): HTTP ${response.statusCode}');
  }

  final Uint8List bytes = response.bodyBytes;
  if (bytes.isEmpty) {
    throw ApiException('Recorded emergency video blob is empty');
  }

  // Determine MIME type from response headers or default to webm for Chrome MediaRecorder
  final contentTypeHeader = response.headers['content-type']?.toLowerCase() ?? '';
  MediaType mediaType;
  String ext;

  if (contentTypeHeader.contains('video/mp4')) {
    mediaType = MediaType('video', 'mp4');
    ext = 'mp4';
  } else if (contentTypeHeader.contains('video/quicktime')) {
    mediaType = MediaType('video', 'quicktime');
    ext = 'mov';
  } else {
    mediaType = MediaType('video', 'webm');
    ext = 'webm';
  }

  final filename = 'emergency_$eventId.$ext';

  return http.MultipartFile.fromBytes(
    fieldName,
    bytes,
    filename: filename,
    contentType: mediaType,
  );
}
