// ignore_for_file: depend_on_referenced_packages
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:camera_platform_interface/camera_platform_interface.dart';
import 'package:provider/provider.dart';
import 'package:women_safety_mobile/providers/sos_provider.dart';
import 'package:women_safety_mobile/screens/sos/sos_active_screen.dart';

class MockCameraPlatform extends CameraPlatform {
  bool enableAudioUsed = false;
  int startRecordingCount = 0;
  int stopRecordingCount = 0;

  @override
  Future<List<CameraDescription>> availableCameras() async {
    return [
      const CameraDescription(
        name: '0',
        lensDirection: CameraLensDirection.front,
        sensorOrientation: 0,
      )
    ];
  }

  @override
  Future<int> createCamera(
    CameraDescription description,
    ResolutionPreset? resolutionPreset, {
    bool enableAudio = false,
  }) async {
    enableAudioUsed = enableAudio;
    return 1;
  }

  @override
  Future<void> initializeCamera(
    int cameraId, {
    ImageFormatGroup imageFormatGroup = ImageFormatGroup.unknown,
  }) async {}

  @override
  Future<void> startVideoRecording(
    int cameraId, {
    Duration? maxVideoDuration,
  }) async {
    startRecordingCount++;
  }

  @override
  Future<XFile> stopVideoRecording(int cameraId) async {
    stopRecordingCount++;
    return XFile('/path/to/video.mp4');
  }

  @override
  Future<void> dispose(int cameraId) async {}

  @override
  Widget buildPreview(int cameraId) {
    return const SizedBox();
  }

  @override
  Stream<CameraInitializedEvent> onCameraInitialized(int cameraId) {
    return Stream.value(const CameraInitializedEvent(
      1,
      640.0,
      480.0,
      ExposureMode.auto,
      true,
      FocusMode.auto,
      true,
    ));
  }

  @override
  Stream<CameraClosingEvent> onCameraClosing(int cameraId) {
    return const Stream.empty();
  }

  @override
  Stream<CameraErrorEvent> onCameraError(int cameraId) {
    return const Stream.empty();
  }

  @override
  Stream<DeviceOrientationChangedEvent> onDeviceOrientationChanged() {
    return const Stream.empty();
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late MockCameraPlatform mockCameraPlatform;
  int cameraPermissionValue = 1; // 1 = granted, 0 = denied, 4 = permanentlyDenied
  int micPermissionValue = 1;

  setUp(() {
    mockCameraPlatform = MockCameraPlatform();
    CameraPlatform.instance = mockCameraPlatform;

    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('flutter.baseflow.com/permissions/methods'),
      (MethodCall methodCall) async {
        if (methodCall.method == 'checkPermissionStatus') {
          final int permission = methodCall.arguments;
          if (permission == 1) { // Camera
            return cameraPermissionValue;
          } else { // Microphone and others
            return micPermissionValue;
          }
        }
        if (methodCall.method == 'requestPermissions') {
          final List<dynamic> permissions = methodCall.arguments;
          final Map<int, int> results = {};
          for (final dynamic p in permissions) {
            final int permission = p as int;
            if (permission == 1) {
              results[1] = cameraPermissionValue;
            } else {
              results[permission] = micPermissionValue;
            }
          }
          return results;
        }
        return null;
      },
    );
  });

  group('SosActiveScreen Security & Permissions Tests', () {
    testWidgets('1. Microphone permission granted -> audio recording enabled', (WidgetTester tester) async {
      cameraPermissionValue = 1;
      micPermissionValue = 1;

      await tester.pumpWidget(
        ChangeNotifierProvider<SosProvider>(
          create: (_) => SosProvider(),
          child: const MaterialApp(
            home: SosActiveScreen(
              eventId: 'event-123',
              initialLatitude: 12.34,
              initialLongitude: 56.78,
            ),
          ),
        ),
      );

      await tester.pump();
      await tester.pump(const Duration(seconds: 1));

      expect(mockCameraPlatform.enableAudioUsed, true);
      expect(find.textContaining('Audio ON'), findsOneWidget);
    });

    testWidgets('2. Microphone permission denied -> video continues without audio', (WidgetTester tester) async {
      cameraPermissionValue = 1;
      micPermissionValue = 0; // Denied

      await tester.pumpWidget(
        ChangeNotifierProvider<SosProvider>(
          create: (_) => SosProvider(),
          child: const MaterialApp(
            home: SosActiveScreen(
              eventId: 'event-123',
              initialLatitude: 12.34,
              initialLongitude: 56.78,
            ),
          ),
        ),
      );

      await tester.pump();
      await tester.pump(const Duration(seconds: 1));

      expect(mockCameraPlatform.enableAudioUsed, false);
      expect(find.textContaining('Audio OFF'), findsOneWidget);
    });

    testWidgets('3. Microphone permanently denied -> settings option is shown', (WidgetTester tester) async {
      cameraPermissionValue = 1;
      micPermissionValue = 4; // Permanently Denied

      await tester.pumpWidget(
        ChangeNotifierProvider<SosProvider>(
          create: (_) => SosProvider(),
          child: const MaterialApp(
            home: SosActiveScreen(
              eventId: 'event-123',
              initialLatitude: 12.34,
              initialLongitude: 56.78,
            ),
          ),
        ),
      );

      await tester.pump();
      await tester.pump(const Duration(seconds: 1));

      expect(find.textContaining('OPEN APP SETTINGS FOR MICROPHONE'), findsOneWidget);
    });

    testWidgets('4. Recording starts only once and 5. stops safely', (WidgetTester tester) async {
      cameraPermissionValue = 1;
      micPermissionValue = 1;

      await tester.pumpWidget(
        ChangeNotifierProvider<SosProvider>(
          create: (_) => SosProvider(),
          child: const MaterialApp(
            home: SosActiveScreen(
              eventId: 'event-123',
              initialLatitude: 12.34,
              initialLongitude: 56.78,
            ),
          ),
        ),
      );

      await tester.pump();
      await tester.pump(const Duration(seconds: 1));

      expect(mockCameraPlatform.startRecordingCount, 1);
      expect(find.text('STOP RECORDING & UPLOAD VIDEO'), findsOneWidget);
      expect(find.text('STOP AND UPLOAD VIDEO FIRST'), findsOneWidget);
      
      // Simulate stopping recording via Long Press Cancel button
      await tester.longPress(find.text('PRESS & HOLD TO CANCEL SOS'));
      await tester.pump();
      
      expect(mockCameraPlatform.stopRecordingCount, 1);
    });
  });
}

