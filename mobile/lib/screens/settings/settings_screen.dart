import 'package:flutter/material.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:flutter/foundation.dart';
import '../../core/constants.dart';
import '../../core/theme.dart';
import '../../services/api_service.dart';
import '../../services/sos_service.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final _urlController = TextEditingController();
  bool _isTesting = false;
  String? _testResult;
  bool _testSuccess = false;
  bool _isWhatsAppTesting = false;
  String? _whatsappTestResult;
  bool _whatsappTestSuccess = false;

  Map<Permission, PermissionStatus> _permissionStatuses = {};

  @override
  void initState() {
    super.initState();
    _loadCurrentUrl();
    _checkPermissions();
  }

  @override
  void dispose() {
    _urlController.dispose();
    super.dispose();
  }

  Future<void> _loadCurrentUrl() async {
    final currentUrl = await AppConstants.getBaseUrl();
    setState(() {
      _urlController.text = currentUrl;
    });
  }

  Future<void> _checkPermissions() async {
    // Do not request browser permissions while opening Settings.
    // On Flutter Web, camera/microphone/location permissions must be
    // requested from the user action that needs the feature.
    final permissions = [
      Permission.location,
      Permission.camera,
      Permission.microphone,
      Permission.notification,
      if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android)
        Permission.ignoreBatteryOptimizations,
    ];
    final statuses = <Permission, PermissionStatus>{};
    for (final permission in permissions) {
      statuses[permission] = await permission.status;
    }

    if (mounted) {
      setState(() {
        _permissionStatuses = statuses;
      });
    }
  }

  Future<void> _saveUrl() async {
    final url = _urlController.text.trim();
    if (url.isEmpty) return;

    await AppConstants.setBaseUrl(url);
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('API Server URL updated'),
          backgroundColor: AppTheme.successGreen,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<void> _testConnection() async {
    setState(() {
      _isTesting = true;
      _testResult = null;
    });

    try {
      await _saveUrl();
      final res = await ApiService.get('/', requiresAuth: false);
      setState(() {
        _isTesting = false;
        _testSuccess = true;
        _testResult = 'Connected successfully to SafeGuard API (${res is Map ? res['message'] : 'Online'})';
      });
    } catch (e) {
      setState(() {
        _isTesting = false;
        _testSuccess = false;
        _testResult = 'Connection Failed: ${e.toString()}';
      });
    }
  }

  Future<void> _testWhatsApp() async {
    setState(() {
      _isWhatsAppTesting = true;
      _whatsappTestResult = null;
    });

    try {
      final result = await SosService.testWhatsApp();
      final sent = result['sent_count'] ?? 0;
      final total = result['total_count'] ?? 0;
      final failed = (result['results'] is List)
          ? (result['results'] as List).where((item) => item is Map && item['success'] != true).length
          : 0;

      setState(() {
        _isWhatsAppTesting = false;
        _whatsappTestSuccess = result['success'] == true;
        _whatsappTestResult = failed == 0
            ? 'WhatsApp test sent successfully ($sent/$total).'
            : 'WhatsApp test: $sent sent, $failed failed. Open the backend logs/response for the Twilio error.';
      });
    } catch (e) {
      setState(() {
        _isWhatsAppTesting = false;
        _whatsappTestSuccess = false;
        _whatsappTestResult = 'WhatsApp test failed: $e';
      });
    }
  }

  void _applyPreset(String presetUrl) {
    _urlController.text = presetUrl;
    _saveUrl();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.backgroundDark,
      appBar: AppBar(
        title: const Text('App Settings & Diagnostics'),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new, color: Colors.white),
          onPressed: () => Navigator.of(context).pop(),
        ),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Backend Server Configuration Card
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: AppTheme.surfaceDark,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: AppTheme.cardBorder),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: const [
                      Icon(Icons.dns_rounded, color: AppTheme.secondarySky, size: 22),
                      SizedBox(width: 10),
                      Text(
                        'Backend Server URL',
                        style: TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.bold,
                          color: Colors.white,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Configure API endpoint for local emulator, real device LAN testing, or production server.',
                    style: TextStyle(color: AppTheme.textSecondary, fontSize: 13),
                  ),
                  const SizedBox(height: 18),
                  TextField(
                    controller: _urlController,
                    style: const TextStyle(color: Colors.white),
                    decoration: const InputDecoration(
                      labelText: 'API Base URL',
                      hintText: 'http://10.0.2.2:8000',
                      prefixIcon: Icon(Icons.link_rounded),
                    ),
                  ),
                  const SizedBox(height: 14),

                  // Quick Presets
                  const Text(
                    'Quick Presets:',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.textSecondary),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      ActionChip(
                        label: const Text('Android Emulator (10.0.2.2)'),
                        backgroundColor: AppTheme.backgroundDark,
                        labelStyle: const TextStyle(color: AppTheme.secondarySky, fontSize: 12),
                        onPressed: () => _applyPreset('http://10.0.2.2:8000'),
                      ),
                      ActionChip(
                        label: const Text('Localhost (127.0.0.1)'),
                        backgroundColor: AppTheme.backgroundDark,
                        labelStyle: const TextStyle(color: AppTheme.secondarySky, fontSize: 12),
                        onPressed: () => _applyPreset('http://127.0.0.1:8000'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),

                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: _saveUrl,
                          icon: const Icon(Icons.save_outlined, size: 18),
                          label: const Text('Save URL'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: ElevatedButton.icon(
                          onPressed: _isTesting ? null : _testConnection,
                          icon: _isTesting
                              ? const SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                )
                              : const Icon(Icons.network_check_rounded, size: 18),
                          label: const Text('Test Ping'),
                        ),
                      ),
                    ],
                  ),

                  if (_testResult != null) ...[
                    const SizedBox(height: 14),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: _testSuccess ? AppTheme.successGreen.withValues(alpha: 0.15) : AppTheme.errorRed.withValues(alpha: 0.15),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: _testSuccess ? AppTheme.successGreen : AppTheme.errorRed,
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            _testSuccess ? Icons.check_circle : Icons.error_outline,
                            color: _testSuccess ? AppTheme.successGreen : AppTheme.errorRed,
                            size: 20,
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              _testResult!,
                              style: TextStyle(
                                color: _testSuccess ? AppTheme.successGreen : AppTheme.errorRed,
                                fontSize: 13,
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ],
              ),
            ),

            const SizedBox(height: 20),

            // WhatsApp diagnostics
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: AppTheme.surfaceDark,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: AppTheme.cardBorder),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: const [
                      Icon(Icons.chat_rounded, color: AppTheme.successGreen, size: 22),
                      SizedBox(width: 10),
                      Text(
                        'WhatsApp Connection',
                        style: TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.bold,
                          color: Colors.white,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Send a real test message to your configured emergency contacts through the backend Twilio connection.',
                    style: TextStyle(color: AppTheme.textSecondary, fontSize: 13),
                  ),
                  const SizedBox(height: 14),
                  ElevatedButton.icon(
                    onPressed: _isWhatsAppTesting ? null : _testWhatsApp,
                    icon: _isWhatsAppTesting
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                          )
                        : const Icon(Icons.send_rounded, size: 18),
                    label: const Text('Test WhatsApp'),
                  ),
                  if (_whatsappTestResult != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      _whatsappTestResult!,
                      style: TextStyle(
                        color: _whatsappTestSuccess ? AppTheme.successGreen : AppTheme.errorRed,
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ],
              ),
            ),

            const SizedBox(height: 20),

            // Permissions Status Card
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: AppTheme.surfaceDark,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: AppTheme.cardBorder),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: const [
                      Icon(Icons.security_rounded, color: AppTheme.primaryCrimson, size: 22),
                      SizedBox(width: 10),
                      Text(
                        'Device Permissions',
                        style: TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.bold,
                          color: Colors.white,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  if (kIsWeb)
                    const Padding(
                      padding: EdgeInsets.only(bottom: 12),
                      child: Text(
                        'Browser permissions are requested only when SOS/location/camera features are used. '
                        'If Chrome shows a permission prompt, choose Allow.',
                        style: TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                      ),
                    ),
                  _buildPermissionRow('GPS / Location', Permission.location, Icons.location_on),
                  const Divider(color: AppTheme.cardBorder, height: 16),
                  _buildPermissionRow('Camera', Permission.camera, Icons.camera_alt),
                  const Divider(color: AppTheme.cardBorder, height: 16),
                  _buildPermissionRow('Microphone', Permission.microphone, Icons.mic),
                  const Divider(color: AppTheme.cardBorder, height: 16),
                  _buildPermissionRow('Notifications', Permission.notification, Icons.notifications),
                  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) ...[
                    const Divider(color: AppTheme.cardBorder, height: 16),
                    _buildPermissionRow('Unrestricted Battery', Permission.ignoreBatteryOptimizations, Icons.battery_charging_full),
                    const Padding(
                      padding: EdgeInsets.only(top: 8, bottom: 4),
                      child: Text(
                        '💡 For uninterrupted live GPS tracking during lock screen or background, allow Unrestricted Battery usage in Android App Settings.',
                        style: TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                      ),
                    ),
                  ],
                  const SizedBox(height: 16),
                  OutlinedButton.icon(
                    onPressed: () => openAppSettings(),
                    icon: const Icon(Icons.settings, size: 18),
                    label: const Text('Open System App Settings'),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 20),

            // App Version Info
            Center(
              child: Text(
                'SafeGuard v${AppConstants.appVersion} • AI Emergency Protection',
                style: const TextStyle(color: AppTheme.textMuted, fontSize: 12),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildPermissionRow(String title, Permission permission, IconData icon) {
    final status = _permissionStatuses[permission];
    final isBrowserManaged = kIsWeb &&
        (permission == Permission.location ||
            permission == Permission.camera ||
            permission == Permission.microphone ||
            permission == Permission.notification);
    final isGranted = status?.isGranted ?? false;

    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Row(
          children: [
            Icon(icon, color: AppTheme.textSecondary, size: 20),
            const SizedBox(width: 10),
            Text(title, style: const TextStyle(color: Colors.white, fontSize: 14)),
          ],
        ),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          decoration: BoxDecoration(
            color: isGranted ? AppTheme.successGreen.withValues(alpha: 0.15) : AppTheme.errorRed.withValues(alpha: 0.15),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Text(
            isBrowserManaged ? 'BROWSER' : (isGranted ? 'GRANTED' : 'DENIED'),
            style: TextStyle(
              color: isBrowserManaged
                  ? AppTheme.secondarySky
                  : (isGranted ? AppTheme.successGreen : AppTheme.errorRed),
              fontWeight: FontWeight.bold,
              fontSize: 12,
            ),
          ),
        ),
      ],
    );
  }
}
