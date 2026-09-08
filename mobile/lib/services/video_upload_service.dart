import 'package:http/http.dart' as http;
import 'video_upload_io.dart'
    if (dart.library.html) 'video_upload_web.dart'
    if (dart.library.js_interop) 'video_upload_web.dart';

class VideoUploadService {
  static Future<http.MultipartFile> createMultipartFile({
    required String fieldName,
    required String filePath,
    required String eventId,
  }) async {
    return createVideoMultipartFile(
      fieldName: fieldName,
      filePath: filePath,
      eventId: eventId,
    );
  }
}
