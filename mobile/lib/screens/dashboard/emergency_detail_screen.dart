import 'package:flutter/material.dart';
import '../../core/theme.dart';
import '../../models/sos_event.dart';
import '../../services/sos_service.dart';

class EmergencyDetailScreen extends StatefulWidget {
  final String eventId;

  const EmergencyDetailScreen({super.key, required this.eventId});

  @override
  State<EmergencyDetailScreen> createState() => _EmergencyDetailScreenState();
}

class _EmergencyDetailScreenState extends State<EmergencyDetailScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  bool _isLoading = true;
  String? _errorMessage;

  Map<String, dynamic>? _eventDetail;
  List<SosTimelineItem> _timeline = [];

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
    _loadEventData();
  }

  Future<void> _loadEventData() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final detail = await SosService.getEventDetail(widget.eventId);
      final timeline = await SosService.getEventTimeline(widget.eventId);

      if (mounted) {
        setState(() {
          _eventDetail = detail;
          _timeline = timeline;
          _isLoading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = e.toString();
          _isLoading = false;
        });
      }
    }
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.backgroundDark,
      appBar: AppBar(
        backgroundColor: AppTheme.surfaceDark,
        elevation: 0,
        title: const Text(
          'Emergency Session Details',
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
        ),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _errorMessage != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24.0),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Icon(Icons.error_outline, color: AppTheme.errorRed, size: 48),
                        const SizedBox(height: 12),
                        Text(
                          'Failed to load emergency details: $_errorMessage',
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: AppTheme.textSecondary),
                        ),
                        const SizedBox(height: 16),
                        ElevatedButton(
                          onPressed: _loadEventData,
                          child: const Text('Retry'),
                        ),
                      ],
                    ),
                  ),
                )
              : Column(
                  children: [
                    _buildHeaderCard(),
                    TabBar(
                      controller: _tabController,
                      indicatorColor: AppTheme.primaryCrimson,
                      labelColor: Colors.white,
                      unselectedLabelColor: AppTheme.textSecondary,
                      tabs: const [
                        Tab(icon: Icon(Icons.timeline_rounded, size: 18), text: 'Timeline'),
                        Tab(icon: Icon(Icons.route_rounded, size: 18), text: 'GPS Trail'),
                        Tab(icon: Icon(Icons.notifications_active_outlined, size: 18), text: 'Alerts'),
                      ],
                    ),
                    Expanded(
                      child: TabBarView(
                        controller: _tabController,
                        children: [
                          _buildTimelineTab(),
                          _buildLocationTrailTab(),
                          _buildNotificationsTab(),
                        ],
                      ),
                    ),
                  ],
                ),
    );
  }

  Widget _buildHeaderCard() {
    if (_eventDetail == null) return const SizedBox.shrink();

    final status = _eventDetail!['status']?.toString() ?? 'CANCELLED';
    final isActive = status == 'ACTIVE';
    final statusColor = isActive ? AppTheme.primaryCrimson : AppTheme.successGreen;

    final activatedStr = _eventDetail!['activated_at'] != null
        ? DateTime.tryParse(_eventDetail!['activated_at'].toString())
                ?.toLocal()
                .toString()
                .substring(0, 19) ??
            'Unknown'
        : 'Unknown';

    final durationSec = (_eventDetail!['duration_seconds'] as num?)?.toInt() ?? 0;
    final minutes = durationSec ~/ 60;
    final seconds = durationSec % 60;
    final durationFormatted = minutes == 0 ? '${seconds}s' : '${minutes}m ${seconds}s';

    return Container(
      margin: const EdgeInsets.all(16),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.surfaceDark,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.cardBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: statusColor.withValues(alpha: 0.2),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: statusColor),
                ),
                child: Text(
                  isActive ? '🚨 SOS ACTIVE' : '✅ RESOLVED',
                  style: TextStyle(
                    color: statusColor,
                    fontWeight: FontWeight.bold,
                    fontSize: 12,
                  ),
                ),
              ),
              const Spacer(),
              Text(
                'Duration: $durationFormatted',
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            'Session ID: ${widget.eventId}',
            style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
          ),
          const SizedBox(height: 4),
          Text(
            'Started: $activatedStr',
            style: const TextStyle(color: Colors.white70, fontSize: 13),
          ),
        ],
      ),
    );
  }

  Widget _buildTimelineTab() {
    if (_timeline.isEmpty) {
      return const Center(
        child: Text('No timeline events recorded.', style: TextStyle(color: AppTheme.textSecondary)),
      );
    }

    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: _timeline.length,
      itemBuilder: (context, index) {
        final item = _timeline[index];
        final isLast = index == _timeline.length - 1;

        IconData icon;
        Color iconColor;

        switch (item.type) {
          case 'SOS_ACTIVATED':
            icon = Icons.warning_rounded;
            iconColor = AppTheme.primaryCrimson;
            break;
          case 'LOCATION_UPDATED':
            icon = Icons.location_on;
            iconColor = AppTheme.secondarySky;
            break;
          case 'NOTIFICATION_DISPATCHED':
            icon = Icons.send_rounded;
            iconColor = AppTheme.warningAmber;
            break;
          case 'EVIDENCE_RECORDED':
            icon = Icons.videocam_rounded;
            iconColor = Colors.purpleAccent;
            break;
          case 'SOS_RESOLVED':
            icon = Icons.check_circle_rounded;
            iconColor = AppTheme.successGreen;
            break;
          default:
            icon = Icons.info_outline;
            iconColor = AppTheme.textSecondary;
        }

        final timeStr = item.timestamp.toLocal().toString().substring(11, 19);

        return Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Column(
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: iconColor.withValues(alpha: 0.2),
                    shape: BoxShape.circle,
                    border: Border.all(color: iconColor, width: 1.5),
                  ),
                  child: Icon(icon, size: 16, color: iconColor),
                ),
                if (!isLast)
                  Container(
                    width: 2,
                    height: 40,
                    color: AppTheme.cardBorder,
                  ),
              ],
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.only(bottom: 20.0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            item.title,
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold,
                              fontSize: 14,
                            ),
                          ),
                        ),
                        Text(
                          timeStr,
                          style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      item.description,
                      style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13),
                    ),
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _buildLocationTrailTab() {
    final locations = _eventDetail?['locations'] as List? ?? [];
    if (locations.isEmpty) {
      return const Center(
        child: Text('No location trail recorded.', style: TextStyle(color: AppTheme.textSecondary)),
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: locations.length,
      separatorBuilder: (_, __) => const Divider(color: AppTheme.cardBorder),
      itemBuilder: (context, index) {
        final loc = locations[index] as Map<String, dynamic>;
        final lat = (loc['latitude'] as num?)?.toDouble() ?? 0.0;
        final lng = (loc['longitude'] as num?)?.toDouble() ?? 0.0;
        final timeStr = loc['timestamp'] != null
            ? DateTime.tryParse(loc['timestamp'].toString())?.toLocal().toString().substring(11, 19) ?? ''
            : '';

        return ListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          leading: CircleAvatar(
            radius: 14,
            backgroundColor: AppTheme.secondarySky.withValues(alpha: 0.2),
            child: Text('${index + 1}', style: const TextStyle(color: AppTheme.secondarySky, fontSize: 11)),
          ),
          title: Text(
            'Lat: ${lat.toStringAsFixed(5)}, Lng: ${lng.toStringAsFixed(5)}',
            style: const TextStyle(color: Colors.white, fontSize: 13),
          ),
          trailing: Text(
            timeStr,
            style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
          ),
        );
      },
    );
  }

  Widget _buildNotificationsTab() {
    final notifs = _eventDetail?['notifications'] as List? ?? [];
    if (notifs.isEmpty) {
      return const Center(
        child: Text('No notification attempts recorded.', style: TextStyle(color: AppTheme.textSecondary)),
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: notifs.length,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (context, index) {
        final n = notifs[index] as Map<String, dynamic>;
        final status = n['status']?.toString() ?? 'unknown';
        final autoDelivered = n['auto_delivered'] == true;
        final recipient = n['recipient_name']?.toString() ?? 'Contact';
        final phone = n['recipient_phone']?.toString() ?? '';
        final provider = n['provider']?.toString() ?? 'Provider';

        Color statusColor = AppTheme.warningAmber;
        if (autoDelivered || status == 'delivered' || status == 'sent') {
          statusColor = AppTheme.successGreen;
        } else if (status == 'failed') {
          statusColor = AppTheme.errorRed;
        }

        return Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: AppTheme.surfaceDark,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppTheme.cardBorder),
          ),
          child: Row(
            children: [
              Icon(Icons.mark_chat_unread_outlined, color: statusColor, size: 20),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '$recipient ($phone)',
                      style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'Provider: $provider • Status: ${status.toUpperCase()}',
                      style: TextStyle(color: statusColor, fontSize: 11),
                    ),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
