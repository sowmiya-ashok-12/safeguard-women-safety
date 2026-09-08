import 'package:flutter_test/flutter_test.dart';
import 'package:women_safety_mobile/providers/sos_provider.dart';
import 'package:women_safety_mobile/services/location_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('Stage 3: SOS Lifecycle and Background Recovery Tests', () {
    test('1. Initial state is inactive with idle states', () {
      final provider = SosProvider();
      expect(provider.isSosActive, false);
      expect(provider.activeEvent, isNull);
      expect(provider.videoUploadState, VideoUploadState.idle);
      expect(provider.whatsappState, WhatsAppDeliveryState.idle);
      expect(provider.locationHistory.isEmpty, true);
    });

    test('2. LocationService provides valid LocationSettings for standard and emergency modes', () {
      final normalSettings = LocationService.getLocationSettings(isEmergency: false);
      expect(normalSettings.accuracy.name, 'high');
      expect(normalSettings.distanceFilter, 5);

      final emergencySettings = LocationService.getLocationSettings(isEmergency: true);
      expect(emergencySettings.accuracy.name, 'high');
      expect(emergencySettings.distanceFilter, 5);
    });

    test('3. SosProvider cancelSos completely resets all resources and states', () async {
      final provider = SosProvider();
      final cancelResult = await provider.cancelSos();
      
      expect(cancelResult, true);
      expect(provider.isSosActive, false);
      expect(provider.activeEvent, isNull);
      expect(provider.videoUploadState, VideoUploadState.idle);
      expect(provider.whatsappState, WhatsAppDeliveryState.idle);
      expect(provider.locationHistory.isEmpty, true);
    });
  });
}
