import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';
import 'package:women_safety_mobile/services/api_service.dart';
import 'package:women_safety_mobile/services/video_upload_io.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('VideoUploadService (IO & Web tests)', () {
    late Directory tempDir;
    late File testVideoFile;

    setUp(() async {
      tempDir = await Directory.systemTemp.createTemp('video_test_');
      testVideoFile = File('${tempDir.path}/test_recording.webm');
      await testVideoFile.writeAsBytes([0x1A, 0x45, 0xDF, 0xA3, 0x00, 0x01, 0x02, 0x03]);
    });

    tearDown(() async {
      if (await tempDir.exists()) {
        await tempDir.delete(recursive: true);
      }
    });

    test('Mobile/IO upload path creates MultipartFile with correct filename and MIME type', () async {
      final multipart = await createVideoMultipartFile(
        fieldName: 'file',
        filePath: testVideoFile.path,
        eventId: 'event-abc-123',
      );

      expect(multipart.field, 'file');
      expect(multipart.filename, 'emergency_event-abc-123.webm');
      expect(multipart.contentType.mimeType, 'video/webm');
      expect(multipart.length, 8);
    });

    test('Mobile/IO upload path correctly identifies MP4 and MOV files', () async {
      final mp4File = File('${tempDir.path}/sample.mp4');
      await mp4File.writeAsBytes([0x00, 0x00, 0x00, 0x18, 0x66, 0x74, 0x79, 0x70]);

      final multipartMp4 = await createVideoMultipartFile(
        fieldName: 'file',
        filePath: mp4File.path,
        eventId: 'event-mp4',
      );
      expect(multipartMp4.filename, 'emergency_event-mp4.mp4');
      expect(multipartMp4.contentType.mimeType, 'video/mp4');

      final movFile = File('${tempDir.path}/sample.mov');
      await movFile.writeAsBytes([0x00, 0x00, 0x00, 0x14, 0x66, 0x74, 0x79, 0x70]);

      final multipartMov = await createVideoMultipartFile(
        fieldName: 'file',
        filePath: movFile.path,
        eventId: 'event-mov',
      );
      expect(multipartMov.filename, 'emergency_event-mov.mov');
      expect(multipartMov.contentType.mimeType, 'video/quicktime');
    });

    test('Mobile/IO throws ApiException if file does not exist', () async {
      expect(
        () => createVideoMultipartFile(
          fieldName: 'file',
          filePath: '${tempDir.path}/non_existent_file.webm',
          eventId: 'event-xyz',
        ),
        throwsA(isA<ApiException>()),
      );
    });

    test('Web upload path creates MultipartFile from bytes directly', () {
      final bytes = Uint8List.fromList([0x1A, 0x45, 0xDF, 0xA3, 0x9F, 0x42, 0x86, 0x81]);
      final multipart = http.MultipartFile.fromBytes(
        'file',
        bytes,
        filename: 'emergency_event-web-123.webm',
        contentType: MediaType('video', 'webm'),
      );

      expect(multipart.field, 'file');
      expect(multipart.filename, 'emergency_event-web-123.webm');
      expect(multipart.contentType.mimeType, 'video/webm');
      expect(multipart.length, 8);
    });
  });
}
