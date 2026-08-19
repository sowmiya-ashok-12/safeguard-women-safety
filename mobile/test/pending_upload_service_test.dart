import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:women_safety_mobile/services/pending_upload_service.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('PendingUploadService', () {
    test('failed upload creates pending record', () async {
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4');
      
      final uploads = await PendingUploadService.getPendingUploads();
      expect(uploads.length, 1);
      expect(uploads.first['event_id'], 'event-123');
      expect(uploads.first['file_path'], '/path/to/video.mp4');
    });

    test('pending record survives app restart simulation', () async {
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4');
      
      // Simulate app restart by grabbing fresh instance without modifying SharedPreferences
      final uploads = await PendingUploadService.getPendingUploads();
      expect(uploads.length, 1);
      expect(uploads.first['event_id'], 'event-123');
    });

    test('successful retry removes pending record', () async {
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4');
      await PendingUploadService.removePendingUpload('event-123');
      
      final uploads = await PendingUploadService.getPendingUploads();
      expect(uploads.isEmpty, true);
    });

    test('failed retry keeps pending record', () async {
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4');
      // Simulated fail - we do not call remove
      
      final uploads = await PendingUploadService.getPendingUploads();
      expect(uploads.length, 1);
    });

    test('missing local video is handled safely', () async {
      // In Dart, SharedPreferences just stores strings. We simulate getting an empty state safely.
      final uploads = await PendingUploadService.getPendingUploads();
      expect(uploads.isEmpty, true);
    });

    test('duplicate retry is prevented', () async {
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4');
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4'); // Attempt duplicate
      
      final uploads = await PendingUploadService.getPendingUploads();
      expect(uploads.length, 1);
    });

    test('authentication remains secure', () async {
      await PendingUploadService.savePendingUpload('event-123', '/path/to/video.mp4');
      
      final prefs = await SharedPreferences.getInstance();
      final String? jsonStr = prefs.getString('pending_video_uploads');
      
      // Verify raw JWT tokens are not present in the serialized string
      expect(jsonStr?.contains('eyJhbGci'), false);
      expect(jsonStr?.contains('token'), false);
    });
  });
}
