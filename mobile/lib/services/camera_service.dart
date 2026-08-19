import 'package:camera/camera.dart';
import 'package:permission_handler/permission_handler.dart';

class CameraService {
  static Future<bool> checkCameraPermission() async {
    final status = await Permission.camera.status;
    if (status.isGranted) return true;
    final result = await Permission.camera.request();
    return result.isGranted;
  }

  static Future<bool> checkMicrophonePermission() async {
    final status = await Permission.microphone.status;
    if (status.isGranted) return true;
    final result = await Permission.microphone.request();
    return result.isGranted;
  }

  static Future<CameraController?> initializeEmergencyCamera({
    bool preferredFrontCamera = true,
  }) async {
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        return null;
      }

      CameraDescription selectedCamera = cameras.first;
      if (preferredFrontCamera) {
        final front = cameras.firstWhere(
          (c) => c.lensDirection == CameraLensDirection.front,
          orElse: () => cameras.first,
        );
        selectedCamera = front;
      }

      final hasMic = await checkMicrophonePermission();

      final controller = CameraController(
        selectedCamera,
        ResolutionPreset.medium,
        enableAudio: hasMic,
        imageFormatGroup: ImageFormatGroup.jpeg,
      );

      await controller.initialize();
      return controller;
    } catch (_) {
      return null;
    }
  }
}
