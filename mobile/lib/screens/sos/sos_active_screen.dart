import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:camera_platform_interface/camera_platform_interface.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../core/theme.dart';
import '../../providers/sos_provider.dart';

class SosActiveScreen extends StatefulWidget {
  final String eventId;
  final double initialLatitude;
  final double initialLongitude;

  const SosActiveScreen({
    super.key,
    required this.eventId,
    required this.initialLatitude,
    required this.initialLongitude,
  });

  @override
  State<SosActiveScreen> createState() => _SosActiveScreenState();
}

class _SosActiveScreenState extends State<SosActiveScreen>
    with SingleTickerProviderStateMixin {
  int? _cameraId;
  bool _isCameraInitialized = false;
  bool _isRecording = false;
  bool _audioEnabled = false;
  bool _micPermanentlyDenied = false;
  bool _isStopping = false;
  String? _recordedFilePath;

  Timer? _durationTimer;
  int _secondsElapsed = 0;

  late AnimationController _pulseController;
  late Animation<double> _pulseAnimation;

  @override
  void initState() {
    super.initState();

    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 1),
    )..repeat(reverse: true);

    _pulseAnimation =
        Tween<double>(begin: 0.95, end: 1.05).animate(_pulseController);

    _startDurationTimer();
    _initCameraAndStartRecording();
  }

  void _startDurationTimer() {
    _durationTimer =
        Timer.periodic(const Duration(seconds: 1), (timer) {
      if (mounted) {
        setState(() {
          _secondsElapsed++;
        });
      }
    });
  }

  String _formatDuration(int totalSeconds) {
    final minutes =
        (totalSeconds ~/ 60).toString().padLeft(2, '0');

    final seconds =
        (totalSeconds % 60).toString().padLeft(2, '0');

    return '$minutes:$seconds';
  }

  Future<void> _initCameraAndStartRecording() async {
    try {
      // Permission handling
      if (kIsWeb) {
        _audioEnabled = true;
        _micPermanentlyDenied = false;
      } else {
        final cameraStatus = await Permission.camera.request();

        if (!cameraStatus.isGranted) {
          return;
        }

        final micStatus =
            await Permission.microphone.request();

        if (micStatus.isGranted) {
          _audioEnabled = true;
          _micPermanentlyDenied = false;
        } else if (micStatus.isPermanentlyDenied) {
          _audioEnabled = false;
          _micPermanentlyDenied = true;
        } else {
          _audioEnabled = false;
          _micPermanentlyDenied = false;
        }
      }

      if (mounted) {
        setState(() {});
      }

      // Discover cameras
      final cameras =
          await CameraPlatform.instance.availableCameras();

      if (cameras.isEmpty) {
        return;
      }

      final cameraDesc = cameras.firstWhere(
        (c) => c.lensDirection == CameraLensDirection.front,
        orElse: () => cameras.first,
      );

      // Create camera
      final cameraId =
          await CameraPlatform.instance.createCamera(
        cameraDesc,
        ResolutionPreset.medium,
        enableAudio: _audioEnabled,
      );

      _cameraId = cameraId;

      await CameraPlatform.instance.initializeCamera(cameraId);

      if (mounted) {
        setState(() {
          _isCameraInitialized = true;
        });
      }

      // Automatically start recording
      if (!_isRecording) {
        await CameraPlatform.instance
            .startVideoRecording(cameraId);

        _isRecording = true;

        if (mounted) {
          setState(() {});
        }
      }
    } catch (e) {
      debugPrint('Camera initialization error: $e');
    }
  }

  Future<void> _stopRecordingAndUploadVideo({required bool cancelSosAfter}) async {
    if (_isStopping) return;

    setState(() {
      _isStopping = true;
    });

    final sosProvider =
        Provider.of<SosProvider>(context, listen: false);

    // Stop timer
    _durationTimer?.cancel();

    String? recordedFilePath = _recordedFilePath;

    // STEP 1: Stop video recording
    if (_cameraId != null && _isRecording) {
      try {
        final xFile =
            await CameraPlatform.instance.stopVideoRecording(
          _cameraId!,
        );

        _isRecording = false;
        recordedFilePath = xFile.path;
        _recordedFilePath = recordedFilePath;

        debugPrint(
          'Emergency video recorded: $recordedFilePath',
        );
      } catch (e) {
        debugPrint('Error stopping video recording: $e');
      }
    }

    // STEP 2: Dispose camera
    if (_cameraId != null) {
      try {
        await CameraPlatform.instance.dispose(_cameraId!);
      } catch (e) {
        debugPrint('Error disposing camera: $e');
      }

      _cameraId = null;
      _isCameraInitialized = false;
    }

    // STEP 3: Upload emergency video
    if (recordedFilePath != null &&
        recordedFilePath.isNotEmpty) {
      try {
        debugPrint('Uploading emergency video...');

        final uploaded = await sosProvider.uploadRecordedVideo(
          recordedFilePath,
        );

        if (uploaded) {
          debugPrint('Emergency video upload completed');
        } else {
          debugPrint('Emergency video upload failed');
        }
      } catch (e) {
        debugPrint('Emergency video upload failed: $e');
        debugPrintStack(stackTrace: StackTrace.current);
      }
    }

    if (cancelSosAfter && mounted) {
      final sosProvider =
          Provider.of<SosProvider>(context, listen: false);
      try {
        await sosProvider.cancelSos();
        debugPrint('SOS cancelled successfully');
      } catch (e) {
        debugPrint('Error cancelling SOS: $e');
      }
    }

    if (cancelSosAfter && mounted) {
      Navigator.of(context).pop();
    } else if (mounted) {
      setState(() {
        _isStopping = false;
      });
    }
  }

  Future<void> _stopRecordingAndCancelSos() async {
    await _stopRecordingAndUploadVideo(cancelSosAfter: true);
  }

  Future<void> _stopRecordingAndUploadOnly() async {
    await _stopRecordingAndUploadVideo(cancelSosAfter: false);
  }

  @override
  void dispose() {
    _durationTimer?.cancel();
    _pulseController.dispose();

    if (_cameraId != null) {
      CameraPlatform.instance
          .dispose(_cameraId!)
          .catchError((_) {});
    }

    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Consumer<SosProvider>(
      builder: (context, sosProvider, _) {
        final lat =
            sosProvider.currentPosition?.latitude ??
                widget.initialLatitude;

        final lng =
            sosProvider.currentPosition?.longitude ??
                widget.initialLongitude;

        String whatsappStatusText;
        Color whatsappStatusColor;

        switch (sosProvider.whatsappState) {
          case WhatsAppDeliveryState.sent:
            whatsappStatusText = 'SENT';
            whatsappStatusColor = AppTheme.successGreen;
            break;

          case WhatsAppDeliveryState.delivered:
            whatsappStatusText = 'DELIVERED';
            whatsappStatusColor = AppTheme.successGreen;
            break;

          case WhatsAppDeliveryState.prepared:
            whatsappStatusText = 'PREPARED (MANUAL SEND)';
            whatsappStatusColor = AppTheme.secondarySky;
            break;

          case WhatsAppDeliveryState.sending:
            whatsappStatusText = 'SENDING';
            whatsappStatusColor = AppTheme.warningAmber;
            break;

          case WhatsAppDeliveryState.configRequired:
            whatsappStatusText = 'CONFIG REQUIRED';
            whatsappStatusColor = AppTheme.warningAmber;
            break;

          case WhatsAppDeliveryState.failed:
            whatsappStatusText = 'FAILED';
            whatsappStatusColor = AppTheme.errorRed;
            break;

          case WhatsAppDeliveryState.idle:
            whatsappStatusText = 'IDLE';
            whatsappStatusColor = AppTheme.textSecondary;
            break;
        }

        String videoStatusText;
        Color videoStatusColor;

        switch (sosProvider.videoUploadState) {
          case VideoUploadState.recording:
            videoStatusText = 'RECORDING';
            videoStatusColor = AppTheme.errorRed;
            break;

          case VideoUploadState.uploading:
            videoStatusText = 'UPLOADING EMERGENCY VIDEO...';
            videoStatusColor = AppTheme.warningAmber;
            break;

          case VideoUploadState.uploaded:
            videoStatusText = 'VIDEO UPLOADED ✓';
            videoStatusColor = AppTheme.successGreen;
            break;

          case VideoUploadState.failed:
            videoStatusText = 'UPLOAD FAILED';
            videoStatusColor = AppTheme.errorRed;
            break;

          case VideoUploadState.queued:
            videoStatusText = 'QUEUED FOR RETRY';
            videoStatusColor = AppTheme.warningAmber;
            break;

          default:
            videoStatusText =
                _isRecording ? 'RECORDING' : 'IDLE';

            videoStatusColor = AppTheme.errorRed;
        }

          final videoIsUploading =
            sosProvider.videoUploadState == VideoUploadState.uploading;
          final videoIsRecording =
            sosProvider.videoUploadState == VideoUploadState.recording ||
              _isRecording;
          final canOpenWhatsApp =
            sosProvider.videoUploadState == VideoUploadState.uploaded &&
              sosProvider.whatsappState == WhatsAppDeliveryState.prepared &&
              sosProvider.whatsappUrl != null;

        return PopScope(
          canPop: false,
          child: Scaffold(
            backgroundColor: AppTheme.backgroundDark,
            body: SafeArea(
              child: Padding(
                padding: const EdgeInsets.all(20.0),
                child: Column(
                  children: [
                    // SOS Banner
                    ScaleTransition(
                      scale: _pulseAnimation,
                      child: Container(
                        width: double.infinity,
                        padding:
                            const EdgeInsets.symmetric(
                          vertical: 14,
                          horizontal: 20,
                        ),
                        decoration: BoxDecoration(
                          color: AppTheme.primaryCrimson,
                          borderRadius:
                              BorderRadius.circular(16),
                          boxShadow: const [
                            BoxShadow(
                              color: AppTheme.crimsonGlow,
                              blurRadius: 16,
                              spreadRadius: 2,
                            ),
                          ],
                        ),
                        child: Row(
                          mainAxisAlignment:
                              MainAxisAlignment.center,
                          children: const [
                            Icon(
                              Icons.warning_amber_rounded,
                              color: Colors.white,
                              size: 28,
                            ),
                            SizedBox(width: 10),
                            Text(
                              '🚨 SOS ACTIVE',
                              style: TextStyle(
                                color: Colors.white,
                                fontSize: 20,
                                fontWeight: FontWeight.bold,
                                letterSpacing: 1.2,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),

                    const SizedBox(height: 16),

                    // Camera Preview
                    Expanded(
                      flex: 4,
                      child: Container(
                        width: double.infinity,
                        decoration: BoxDecoration(
                          color: Colors.black,
                          borderRadius:
                              BorderRadius.circular(20),
                          border: Border.all(
                            color: AppTheme.primaryCrimson,
                            width: 2,
                          ),
                        ),
                        clipBehavior: Clip.antiAlias,
                        child: Stack(
                          fit: StackFit.expand,
                          children: [
                            if (_isCameraInitialized &&
                                _cameraId != null)
                              CameraPlatform.instance
                                  .buildPreview(
                                _cameraId!,
                              )
                            else
                              const Center(
                                child: Column(
                                  mainAxisAlignment:
                                      MainAxisAlignment.center,
                                  children: [
                                    CircularProgressIndicator(
                                      color:
                                          AppTheme.primaryCrimson,
                                    ),
                                    SizedBox(height: 12),
                                    Text(
                                      'Initializing Camera & Video Evidence...',
                                      style: TextStyle(
                                        color: Colors.white70,
                                      ),
                                    ),
                                  ],
                                ),
                              ),

                            // Recording indicator
                            Positioned(
                              top: 14,
                              left: 14,
                              child: Container(
                                padding:
                                    const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 6,
                                ),
                                decoration: BoxDecoration(
                                  color: Colors.black
                                      .withValues(alpha: 0.7),
                                  borderRadius:
                                      BorderRadius.circular(20),
                                  border: Border.all(
                                    color: AppTheme.errorRed,
                                  ),
                                ),
                                child: const Row(
                                  mainAxisSize:
                                      MainAxisSize.min,
                                  children: [
                                    Icon(
                                      Icons.fiber_manual_record,
                                      color:
                                          AppTheme.errorRed,
                                      size: 14,
                                    ),
                                    SizedBox(width: 8),
                                    Text(
                                      'RECORDING',
                                      style: TextStyle(
                                        color: Colors.white,
                                        fontWeight:
                                            FontWeight.bold,
                                        fontSize: 12,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),

                            // Timer
                            Positioned(
                              top: 14,
                              right: 14,
                              child: Container(
                                padding:
                                    const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 6,
                                ),
                                decoration: BoxDecoration(
                                  color: Colors.black
                                      .withValues(alpha: 0.7),
                                  borderRadius:
                                      BorderRadius.circular(20),
                                ),
                                child: Text(
                                  'Duration: ${_formatDuration(_secondsElapsed)}',
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontWeight:
                                        FontWeight.bold,
                                    fontSize: 13,
                                  ),
                                ),
                              ),
                            ),

                            // Audio status
                            Positioned(
                              bottom: 14,
                              left: 14,
                              child: Container(
                                padding:
                                    const EdgeInsets.symmetric(
                                  horizontal: 10,
                                  vertical: 5,
                                ),
                                decoration: BoxDecoration(
                                  color: Colors.black
                                      .withValues(alpha: 0.7),
                                  borderRadius:
                                      BorderRadius.circular(12),
                                ),
                                child: Row(
                                  mainAxisSize:
                                      MainAxisSize.min,
                                  children: [
                                    Icon(
                                      _audioEnabled
                                          ? Icons.mic
                                          : Icons.mic_off,
                                      color: _audioEnabled
                                          ? AppTheme.successGreen
                                          : Colors.white60,
                                      size: 14,
                                    ),
                                    const SizedBox(width: 6),
                                    Text(
                                      _audioEnabled
                                          ? 'Audio ON'
                                          : 'Audio OFF',
                                      style: TextStyle(
                                        color: _audioEnabled
                                            ? AppTheme.successGreen
                                            : Colors.white60,
                                        fontSize: 12,
                                        fontWeight:
                                            FontWeight.w600,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),

                    if (videoIsRecording || videoIsUploading ||
                        sosProvider.videoUploadState == VideoUploadState.failed)
                      SizedBox(
                        width: double.infinity,
                        child: ElevatedButton.icon(
                          onPressed: videoIsRecording && !videoIsUploading
                              ? _stopRecordingAndUploadOnly
                              : sosProvider.videoUploadState ==
                                      VideoUploadState.failed
                                  ? () async {
                                      final path = _recordedFilePath;
                                      if (path != null) {
                                        await sosProvider.uploadRecordedVideo(path);
                                      }
                                    }
                                  : null,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: videoIsUploading
                                ? AppTheme.warningAmber
                                : sosProvider.videoUploadState ==
                                        VideoUploadState.failed
                                    ? AppTheme.errorRed
                                    : AppTheme.primaryCrimson,
                            foregroundColor: Colors.white,
                            disabledBackgroundColor: AppTheme.warningAmber,
                            padding: const EdgeInsets.symmetric(vertical: 15),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14),
                            ),
                          ),
                          icon: videoIsUploading
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2.5,
                                    color: Colors.white,
                                  ),
                                )
                              : Icon(
                                  sosProvider.videoUploadState ==
                                          VideoUploadState.failed
                                      ? Icons.refresh
                                      : Icons.stop_circle,
                                  size: 22,
                                ),
                          label: Text(
                            videoIsUploading
                                ? 'UPLOADING EMERGENCY VIDEO...'
                                : sosProvider.videoUploadState ==
                                        VideoUploadState.failed
                                    ? 'RETRY VIDEO UPLOAD'
                                    : 'STOP RECORDING & UPLOAD VIDEO',
                            style: const TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: 13,
                              letterSpacing: 0.4,
                            ),
                          ),
                        ),
                      ),

                    if (_micPermanentlyDenied)
                      Padding(
                        padding:
                            const EdgeInsets.only(top: 8),
                        child: TextButton.icon(
                          onPressed: () =>
                              openAppSettings(),
                          icon: const Icon(
                            Icons.settings,
                            color: AppTheme.warningAmber,
                            size: 16,
                          ),
                          label: const Text(
                            'OPEN APP SETTINGS FOR MICROPHONE',
                            style: TextStyle(
                              color: AppTheme.warningAmber,
                              fontWeight:
                                  FontWeight.bold,
                              fontSize: 12,
                            ),
                          ),
                        ),
                      ),

                    const SizedBox(height: 14),

                    // Status dashboard
                    Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: AppTheme.surfaceDark,
                        borderRadius:
                            BorderRadius.circular(16),
                        border: Border.all(
                          color: AppTheme.cardBorder,
                        ),
                      ),
                      child: Column(
                        children: [
                          Row(
                            mainAxisAlignment:
                                MainAxisAlignment.spaceBetween,
                            children: [
                              const Text(
                                '📍 GPS:',
                                style: TextStyle(
                                  fontWeight:
                                      FontWeight.w600,
                                  fontSize: 14,
                                ),
                              ),
                              const Text(
                                'ACTIVE',
                                style: TextStyle(
                                  color:
                                      AppTheme.successGreen,
                                  fontWeight:
                                      FontWeight.bold,
                                ),
                              ),
                            ],
                          ),

                          const Divider(
                            height: 18,
                            color: AppTheme.cardBorder,
                          ),

                          Row(
                            mainAxisAlignment:
                                MainAxisAlignment.spaceBetween,
                            children: [
                              const Text(
                                'Coordinates:',
                                style: TextStyle(
                                  color:
                                      AppTheme.textSecondary,
                                  fontSize: 13,
                                ),
                              ),
                              Text(
                                '${lat.toStringAsFixed(4)}, ${lng.toStringAsFixed(4)}',
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 13,
                                ),
                              ),
                            ],
                          ),

                          const SizedBox(height: 8),

                          Row(
                            mainAxisAlignment:
                                MainAxisAlignment.spaceBetween,
                            children: [
                              const Text(
                                'WhatsApp Alert:',
                                style: TextStyle(
                                  color:
                                      AppTheme.textSecondary,
                                  fontSize: 13,
                                ),
                              ),
                              Text(
                                whatsappStatusText,
                                style: TextStyle(
                                  color:
                                      whatsappStatusColor,
                                  fontWeight:
                                      FontWeight.bold,
                                  fontSize: 13,
                                ),
                              ),
                            ],
                          ),

                          const SizedBox(height: 8),

                          const Row(
                            mainAxisAlignment:
                                MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                'Background Tracking:',
                                style: TextStyle(
                                  color:
                                      AppTheme.textSecondary,
                                  fontSize: 13,
                                ),
                              ),
                              Text(
                                'RUNNING',
                                style: TextStyle(
                                  color:
                                      AppTheme.secondarySky,
                                  fontWeight:
                                      FontWeight.bold,
                                  fontSize: 13,
                                ),
                              ),
                            ],
                          ),

                          const SizedBox(height: 8),

                          Row(
                            mainAxisAlignment:
                                MainAxisAlignment.spaceBetween,
                            children: [
                              const Text(
                                'Video Evidence:',
                                style: TextStyle(
                                  color:
                                      AppTheme.textSecondary,
                                  fontSize: 13,
                                ),
                              ),
                              Text(
                                videoStatusText,
                                style: TextStyle(
                                  color: videoStatusColor,
                                  fontWeight:
                                      FontWeight.bold,
                                  fontSize: 13,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),

                    // Manual WhatsApp button
                    ...[
                      const SizedBox(height: 12),

                      SizedBox(
                        width: double.infinity,
                        child: ElevatedButton.icon(
                          style: ElevatedButton.styleFrom(
                            backgroundColor: canOpenWhatsApp
                              ? AppTheme.successGreen
                              : AppTheme.surfaceDark,
                            foregroundColor:
                                Colors.white,
                            disabledForegroundColor: AppTheme.textSecondary,
                            padding:
                                const EdgeInsets.symmetric(
                              vertical: 14,
                            ),
                            shape: RoundedRectangleBorder(
                              borderRadius:
                                  BorderRadius.circular(14),
                            ),
                          ),
                          onPressed: canOpenWhatsApp ? () async {
                            final link = sosProvider.whatsappUrl;

                            if (link != null) {
                              final uri = Uri.parse(link);

                              if (await canLaunchUrl(uri)) {
                                await launchUrl(
                                  uri,
                                  mode: LaunchMode
                                      .externalApplication,
                                );
                              }
                            }
                          } : null,
                          icon: const Icon(
                            Icons.chat_rounded,
                            size: 20,
                          ),
                          label: Text(
                            canOpenWhatsApp
                                ? 'OPEN WHATSAPP TO SEND ALERT'
                                : videoIsUploading
                                    ? 'UPLOAD VIDEO TO ENABLE WHATSAPP ALERT'
                                    : videoIsRecording
                                        ? 'STOP AND UPLOAD VIDEO FIRST'
                                        : 'WHATSAPP ALERT NOT READY',
                            style: TextStyle(
                              fontWeight:
                                  FontWeight.bold,
                              fontSize: 13,
                              letterSpacing: 0.5,
                            ),
                          ),
                        ),
                      ),
                    ],

                    const SizedBox(height: 16),

                    // Stop SOS button
                    Semantics(
                      button: true,
                      label: _isStopping
                          ? 'Stopping emergency SOS and finalizing evidence'
                          : 'Press and hold to cancel and stop emergency SOS',
                      enabled: !_isStopping,
                      child: GestureDetector(
                        onLongPress: _isStopping
                            ? null
                            : _stopRecordingAndCancelSos,
                        child: Container(
                          width: double.infinity,
                          padding:
                              const EdgeInsets.symmetric(
                            vertical: 18,
                          ),
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              colors: _isStopping
                                  ? [
                                      const Color(
                                          0xFFEAB308),
                                      const Color(
                                          0xFFCA8A04),
                                    ]
                                  : [
                                      const Color(
                                          0xFF334155),
                                      const Color(
                                          0xFF1E293B),
                                    ],
                            ),
                            borderRadius:
                                BorderRadius.circular(16),
                            border: Border.all(
                              color: _isStopping
                                  ? Colors.yellowAccent
                                  : Colors.white24,
                              width: 1.5,
                            ),
                          ),
                          child: Center(
                            child: _isStopping
                                ? const Row(
                                    mainAxisAlignment:
                                        MainAxisAlignment
                                            .center,
                                    children: [
                                      SizedBox(
                                        width: 20,
                                        height: 20,
                                        child:
                                            CircularProgressIndicator(
                                          strokeWidth: 2.5,
                                          color:
                                              Colors.black,
                                        ),
                                      ),
                                      SizedBox(width: 12),
                                      Text(
                                        'STOPPING SOS & FINALIZING EVIDENCE...',
                                        style: TextStyle(
                                          color:
                                              Colors.black,
                                          fontSize: 13,
                                          fontWeight:
                                              FontWeight.bold,
                                        ),
                                      ),
                                    ],
                                  )
                                : const Text(
                                    'PRESS & HOLD TO CANCEL SOS',
                                    style: TextStyle(
                                      color: Colors.white,
                                      fontSize: 16,
                                      fontWeight:
                                          FontWeight.bold,
                                      letterSpacing: 1.1,
                                    ),
                                  ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}