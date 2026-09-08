import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/theme.dart';
import '../../models/sos_event.dart';
import '../../providers/sos_provider.dart';
import '../sos/sos_active_screen.dart';
import 'emergency_detail_screen.dart';

class EmergencyDashboardScreen extends StatefulWidget {
  const EmergencyDashboardScreen({super.key});

  @override
  State<EmergencyDashboardScreen> createState() => _EmergencyDashboardScreenState();
}

class _EmergencyDashboardScreenState extends State<EmergencyDashboardScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  String? _selectedStatus;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _loadData();
    });
  }

  void _loadData() {
    final sos = Provider.of<SosProvider>(context, listen: false);
    sos.checkAndRestoreActiveSos();
    sos.fetchHistory(refresh: true, status: _selectedStatus);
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
          'Emergency Dashboard',
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
        ),
        bottom: TabBar(
          controller: _tabController,
          indicatorColor: AppTheme.primaryCrimson,
          labelColor: Colors.white,
          unselectedLabelColor: AppTheme.textSecondary,
          tabs: const [
            Tab(icon: Icon(Icons.warning_amber_rounded), text: 'Active SOS'),
            Tab(icon: Icon(Icons.history_rounded), text: 'SOS History'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: [
          _buildActiveSosTab(),
          _buildHistoryTab(),
        ],
      ),
    );
  }

  Widget _buildActiveSosTab() {
    return Consumer<SosProvider>(
      builder: (context, sos, _) {
        if (sos.isLoading) {
          return const Center(child: CircularProgressIndicator());
        }

        if (!sos.isSosActive || sos.activeEvent == null) {
          return Center(
            child: Padding(
              padding: const EdgeInsets.all(32.0),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Container(
                    padding: const EdgeInsets.all(24),
                    decoration: BoxDecoration(
                      color: AppTheme.surfaceDark,
                      shape: BoxShape.circle,
                      border: Border.all(color: AppTheme.successGreen.withValues(alpha: 0.3)),
                    ),
                    child: const Icon(
                      Icons.shield_outlined,
                      size: 64,
                      color: AppTheme.successGreen,
                    ),
                  ),
                  const SizedBox(height: 20),
                  const Text(
                    'No Active Emergency',
                    style: TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.bold,
                      color: Colors.white,
                    ),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'You are safe. All emergency live tracking and location sharing are currently idle.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: AppTheme.textSecondary, fontSize: 14),
                  ),
                ],
              ),
            ),
          );
        }

        final event = sos.activeEvent!;
        return SingleChildScrollView(
          padding: const EdgeInsets.all(16.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Active Emergency Banner Card
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  gradient: AppTheme.darkCardGradient,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppTheme.primaryCrimson, width: 2),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: AppTheme.primaryCrimson,
                            borderRadius: BorderRadius.circular(20),
                          ),
                          child: const Text(
                            '🚨 SOS ACTIVE',
                            style: TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold,
                              fontSize: 13,
                            ),
                          ),
                        ),
                        const Spacer(),
                        const Icon(Icons.sensors, color: AppTheme.successGreen, size: 20),
                        const SizedBox(width: 4),
                        const Text(
                          'Live Tracking',
                          style: TextStyle(color: AppTheme.successGreen, fontSize: 12),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    Text(
                      'Session ID: ${event.id}',
                      style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Activated At: ${event.activatedAt.toLocal().toString().substring(0, 19)}',
                      style: const TextStyle(color: Colors.white, fontSize: 14),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Coordinates: (${event.latitude.toStringAsFixed(4)}, ${event.longitude.toStringAsFixed(4)})',
                      style: const TextStyle(color: AppTheme.secondarySky, fontSize: 14),
                    ),
                    const SizedBox(height: 16),
                    ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppTheme.primaryCrimson,
                        foregroundColor: Colors.white,
                        minimumSize: const Size(double.infinity, 44),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                      ),
                      onPressed: () {
                        Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => SosActiveScreen(
                              eventId: event.id,
                              initialLatitude: event.latitude,
                              initialLongitude: event.longitude,
                            ),
                          ),
                        );
                      },
                      icon: const Icon(Icons.open_in_new),
                      label: const Text('OPEN ACTIVE EMERGENCY VIEW'),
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

  Widget _buildHistoryTab() {
    return Consumer<SosProvider>(
      builder: (context, sos, _) {
        return Column(
          children: [
            // Status Filter Chips
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
              color: AppTheme.surfaceDark,
              child: Row(
                children: [
                  const Text('Filter: ', style: TextStyle(color: AppTheme.textSecondary)),
                  const SizedBox(width: 8),
                  _buildFilterChip('All', null),
                  const SizedBox(width: 6),
                  _buildFilterChip('Active', 'ACTIVE'),
                  const SizedBox(width: 6),
                  _buildFilterChip('Resolved', 'CANCELLED'),
                ],
              ),
            ),
            // History List
            Expanded(
              child: RefreshIndicator(
                onRefresh: () async {
                  await sos.fetchHistory(refresh: true, status: _selectedStatus);
                },
                child: sos.isLoadingHistory && sos.historyEvents.isEmpty
                    ? const Center(child: CircularProgressIndicator())
                    : sos.historyEvents.isEmpty
                        ? const Center(
                            child: Text(
                              'No emergency history found.',
                              style: TextStyle(color: AppTheme.textSecondary),
                            ),
                          )
                        : ListView.separated(
                            padding: const EdgeInsets.all(16),
                            itemCount: sos.historyEvents.length,
                            separatorBuilder: (_, __) => const SizedBox(height: 12),
                            itemBuilder: (context, index) {
                              final item = sos.historyEvents[index];
                              return _buildHistoryCard(item);
                            },
                          ),
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _buildFilterChip(String label, String? status) {
    final isSelected = _selectedStatus == status;
    return ChoiceChip(
      label: Text(label),
      selected: isSelected,
      selectedColor: AppTheme.primaryCrimson,
      backgroundColor: AppTheme.backgroundDark,
      labelStyle: TextStyle(
        color: isSelected ? Colors.white : AppTheme.textSecondary,
        fontSize: 12,
        fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
      ),
      onSelected: (selected) {
        setState(() {
          _selectedStatus = selected ? status : null;
        });
        Provider.of<SosProvider>(context, listen: false)
            .fetchHistory(refresh: true, status: _selectedStatus);
      },
    );
  }

  Widget _buildHistoryCard(SosHistoryItem item) {
    final isActive = item.isActive;
    final statusColor = isActive ? AppTheme.primaryCrimson : AppTheme.successGreen;
    final statusText = isActive ? 'ACTIVE' : 'RESOLVED';

    final dateStr = item.activatedAt != null
        ? item.activatedAt!.toLocal().toString().substring(0, 16)
        : 'Unknown Date';

    return InkWell(
      onTap: () {
        Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => EmergencyDetailScreen(eventId: item.id),
          ),
        );
      },
      borderRadius: BorderRadius.circular(14),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: AppTheme.surfaceDark,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppTheme.cardBorder),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: statusColor.withValues(alpha: 0.2),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: statusColor, width: 1),
                  ),
                  child: Text(
                    statusText,
                    style: TextStyle(
                      color: statusColor,
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Text(
                  dateStr,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                ),
                const Spacer(),
                const Icon(Icons.chevron_right, color: AppTheme.textSecondary, size: 20),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                const Icon(Icons.timer_outlined, color: AppTheme.textSecondary, size: 16),
                const SizedBox(width: 4),
                Text(
                  'Duration: ${item.durationFormatted}',
                  style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                ),
                const SizedBox(width: 16),
                const Icon(Icons.location_on_outlined, color: AppTheme.textSecondary, size: 16),
                const SizedBox(width: 4),
                Text(
                  'GPS Points: ${item.locationCount}',
                  style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
