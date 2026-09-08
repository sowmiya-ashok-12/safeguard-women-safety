import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/theme.dart';
import '../../providers/auth_provider.dart';
import '../../providers/contact_provider.dart';
import '../../providers/sos_provider.dart';
import '../auth/login_screen.dart';
import '../contacts/contacts_screen.dart';
import '../dashboard/emergency_dashboard_screen.dart';
import '../settings/settings_screen.dart';
import '../sos/sos_active_screen.dart';


class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with SingleTickerProviderStateMixin, WidgetsBindingObserver {
  late AnimationController _pulseController;
  late Animation<double> _pulseAnimation;
  late Animation<double> _glowAnimation;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);

    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    )..repeat(reverse: true);

    _pulseAnimation = Tween<double>(begin: 0.96, end: 1.04).animate(
      CurvedAnimation(parent: _pulseController, curve: Curves.easeInOut),
    );

    _glowAnimation = Tween<double>(begin: 15.0, end: 35.0).animate(
      CurvedAnimation(parent: _pulseController, curve: Curves.easeInOut),
    );

    // Initial contacts load and SOS session recovery
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        Provider.of<ContactProvider>(context, listen: false).fetchContacts();
        Provider.of<SosProvider>(context, listen: false).retryPendingUploads();
        _checkAndNavigateToActiveSos();
      }
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _checkAndNavigateToActiveSos();
    }
  }

  Future<void> _checkAndNavigateToActiveSos() async {
    if (!mounted) return;
    final sosProvider = Provider.of<SosProvider>(context, listen: false);
    final isActive = await sosProvider.checkAndRestoreActiveSos();
    if (isActive && mounted && sosProvider.activeEvent != null) {
      final event = sosProvider.activeEvent!;
      if (ModalRoute.of(context)?.isCurrent == true) {
        Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => SosActiveScreen(
              eventId: event.id,
              initialLatitude: event.latitude,
              initialLongitude: event.longitude,
            ),
          ),
        );
      }
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _pulseController.dispose();
    super.dispose();
  }

  Future<void> _handleSosTrigger() async {
    final contactProvider = Provider.of<ContactProvider>(context, listen: false);
    if (!contactProvider.hasContacts) {
      final proceed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: AppTheme.surfaceDark,
          title: const Text('No Emergency Contacts', style: TextStyle(color: Colors.white)),
          content: const Text(
            'You have not configured any emergency contacts yet. Alerts cannot be dispatched via WhatsApp until contacts are added.\n\nProceed with SOS anyway?',
            style: TextStyle(color: AppTheme.textSecondary),
          ),
          actions: [
            TextButton(
              onPressed: () {
                Navigator.of(ctx).pop(false);
                Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => const ContactsScreen()),
                );
              },
              child: const Text('Add Contacts First', style: TextStyle(color: AppTheme.secondarySky)),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.primaryCrimson),
              onPressed: () => Navigator.of(ctx).pop(true),
              child: const Text('Proceed with SOS'),
            ),
          ],
        ),
      );

    if (proceed != true) return;
    }

    if (!mounted) return;

    final sosProvider = Provider.of<SosProvider>(context, listen: false);
    final success = await sosProvider.startSos();

    if (success && mounted && sosProvider.activeEvent != null) {
      final event = sosProvider.activeEvent!;
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => SosActiveScreen(
            eventId: event.id,
            initialLatitude: event.latitude,
            initialLongitude: event.longitude,
          ),
        ),
      );
    } else if (mounted && sosProvider.errorMessage != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('SOS Activation Failed: ${sosProvider.errorMessage}'),
          backgroundColor: AppTheme.errorRed,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.backgroundDark,
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        title: Row(
          mainAxisSize: MainAxisSize.min,
          children: const [
            Icon(Icons.shield_rounded, color: AppTheme.primaryCrimson, size: 24),
            SizedBox(width: 8),
            Text('SafeGuard', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 20)),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.settings_outlined, color: AppTheme.textSecondary),
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => const SettingsScreen()),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.logout_rounded, color: AppTheme.textSecondary),
            onPressed: () async {
              await Provider.of<AuthProvider>(context, listen: false).logout();
              if (context.mounted) {
                Navigator.of(context).pushAndRemoveUntil(
                  MaterialPageRoute(builder: (_) => const LoginScreen()),
                  (route) => false,
                );
              }
            },
          ),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 20.0, vertical: 12.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // User Greeting & Status Card
              Consumer<AuthProvider>(
                builder: (context, auth, _) {
                  final userName = auth.currentUser?.name ?? 'User';
                  return Container(
                    padding: const EdgeInsets.all(18),
                    decoration: BoxDecoration(
                      gradient: AppTheme.darkCardGradient,
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(color: AppTheme.cardBorder),
                    ),
                    child: Row(
                      children: [
                        CircleAvatar(
                          radius: 24,
                          backgroundColor: AppTheme.surfaceDark,
                          child: const Icon(Icons.person, color: AppTheme.secondarySky, size: 28),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Hello, $userName',
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 18,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Row(
                                children: [
                                  Container(
                                    width: 8,
                                    height: 8,
                                    decoration: const BoxDecoration(
                                      color: AppTheme.successGreen,
                                      shape: BoxShape.circle,
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  const Text(
                                    'AI Safety Shield Active',
                                    style: TextStyle(
                                      color: AppTheme.successGreen,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  );
                },
              ),

              const SizedBox(height: 32),

              // Emergency SOS Giant Button
              Center(
                child: Consumer<SosProvider>(
                  builder: (context, sos, _) {
                    return AnimatedBuilder(
                      animation: _pulseController,
                      builder: (context, child) {
                        return Transform.scale(
                          scale: _pulseAnimation.value,
                          child: Semantics(
                            button: true,
                            label: sos.isLoading
                                ? 'Activating emergency SOS, please wait'
                                : 'Emergency SOS button. Tap to start emergency tracking and dispatch alerts',
                            enabled: !sos.isLoading,
                            child: GestureDetector(
                              onTap: sos.isLoading ? null : _handleSosTrigger,
                              child: Container(
                                width: 210,
                                height: 210,
                                decoration: BoxDecoration(
                                  shape: BoxShape.circle,
                                  gradient: AppTheme.emergencyGradient,
                                  boxShadow: [
                                    BoxShadow(
                                      color: AppTheme.crimsonGlow,
                                      blurRadius: _glowAnimation.value,
                                      spreadRadius: _glowAnimation.value / 3,
                                    ),
                                  ],
                                ),
                                child: Center(
                                  child: sos.isLoading
                                      ? Column(
                                          mainAxisAlignment: MainAxisAlignment.center,
                                          children: const [
                                            CircularProgressIndicator(color: Colors.white),
                                            SizedBox(height: 12),
                                            Text(
                                              'ACTIVATING SOS...',
                                              style: TextStyle(
                                                color: Colors.white,
                                                fontSize: 12,
                                                fontWeight: FontWeight.bold,
                                                letterSpacing: 1.0,
                                              ),
                                            ),
                                          ],
                                        )
                                      : Column(
                                          mainAxisAlignment: MainAxisAlignment.center,
                                          children: const [
                                            Icon(Icons.touch_app_rounded, size: 48, color: Colors.white),
                                            SizedBox(height: 8),
                                            Text(
                                              'SOS',
                                              style: TextStyle(
                                                fontSize: 38,
                                                fontWeight: FontWeight.w900,
                                                color: Colors.white,
                                                letterSpacing: 2.0,
                                              ),
                                            ),
                                            Text(
                                              'TAP FOR EMERGENCY',
                                              style: TextStyle(
                                                fontSize: 10,
                                                fontWeight: FontWeight.bold,
                                                color: Colors.white70,
                                                letterSpacing: 1.0,
                                              ),
                                            ),
                                          ],
                                        ),
                                ),
                              ),
                            ),
                          ),
                        );
                      },
                    );
                  },
                ),
              ),

              const SizedBox(height: 36),


              // Emergency Contacts Shortcut Card
              Consumer<ContactProvider>(
                builder: (context, contacts, _) {
                  return InkWell(
                    onTap: () {
                      Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => const ContactsScreen()),
                      );
                    },
                    borderRadius: BorderRadius.circular(16),
                    child: Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: AppTheme.surfaceDark,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(
                          color: contacts.hasContacts ? AppTheme.cardBorder : AppTheme.warningAmber,
                        ),
                      ),
                      child: Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: AppTheme.backgroundDark,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Icon(
                              Icons.contacts_rounded,
                              color: contacts.hasContacts ? AppTheme.secondarySky : AppTheme.warningAmber,
                            ),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text(
                                  'Emergency Contacts',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: Colors.white),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  contacts.hasContacts
                                      ? '${contacts.count} contacts configured for WhatsApp alerts'
                                      : '⚠️ No contacts added! Tap to configure.',
                                  style: TextStyle(
                                    color: contacts.hasContacts ? AppTheme.textSecondary : AppTheme.warningAmber,
                                    fontSize: 13,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const Icon(Icons.chevron_right, color: AppTheme.textSecondary),
                        ],
                      ),
                    ),
                  );
                },
              ),

              const SizedBox(height: 16),

              // Emergency Dashboard Shortcut Card
              Consumer<SosProvider>(
                builder: (context, sos, _) {
                  return InkWell(
                    onTap: () {
                      Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => const EmergencyDashboardScreen()),
                      );
                    },
                    borderRadius: BorderRadius.circular(16),
                    child: Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: AppTheme.surfaceDark,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(
                          color: sos.isSosActive ? AppTheme.primaryCrimson : AppTheme.cardBorder,
                        ),
                      ),
                      child: Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: AppTheme.backgroundDark,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Icon(
                              Icons.dashboard_customize_rounded,
                              color: sos.isSosActive ? AppTheme.primaryCrimson : AppTheme.secondarySky,
                            ),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text(
                                  'Emergency Dashboard',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: Colors.white),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  sos.isSosActive
                                      ? '🚨 1 Active Emergency — Live location tracking'
                                      : 'View past SOS history & session timelines',
                                  style: TextStyle(
                                    color: sos.isSosActive ? AppTheme.primaryCrimson : AppTheme.textSecondary,
                                    fontSize: 13,
                                    fontWeight: sos.isSosActive ? FontWeight.bold : FontWeight.normal,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const Icon(Icons.chevron_right, color: AppTheme.textSecondary),
                        ],
                      ),
                    ),
                  );
                },
              ),

              const SizedBox(height: 24),

            ],
          ),
        ),
      ),
    );
  }
}

