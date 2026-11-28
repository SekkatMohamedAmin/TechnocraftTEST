// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../../app/bea_logo.dart';
import '../../app/theme.dart';
import '../../app/motion.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';

const _fixtureIds = ['person_a_1', 'person_a_2', 'person_b_1'];

class KycScreen extends StatefulWidget {
  const KycScreen({
    super.key,
    required this.api,
    required this.onSessionChanged,
  });

  final ApiClient api;
  final void Function(String? id, String? state) onSessionChanged;

  @override
  State<KycScreen> createState() => _KycScreenState();
}

class _KycScreenState extends State<KycScreen> {
  Map<String, dynamic>? _session;
  String _frontFixture = _fixtureIds.first;
  String _backFixture = _fixtureIds.first;
  String _selfieFixture = _fixtureIds.first;
  String _videoFixture = _fixtureIds[1];
  bool _busy = false;
  String? _error;

  String? get _sessionId => _session?['session_id']?.toString();
  List<String> get _actions =>
      (_session?['permitted_next_actions'] as List<dynamic>? ?? const [])
          .map((e) => e.toString())
          .toList();

  Future<void> _run(Future<Map<String, dynamic>> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final response = await action();
      if (!mounted) return;
      if (response['session_id'] is! String ||
          response['state'] is! String ||
          response['permitted_next_actions'] is! List) {
        throw const ApiException(
          statusCode: 0,
          code: 'INVALID_RESPONSE',
          message: 'Le dossier reçu est incomplet. Actualisez la session.',
        );
      }
      setState(() => _session = response);
      final id = response['session_id']?.toString();
      widget.onSessionChanged(id, response['state'] as String?);
    } on ApiException catch (error) {
      if (mounted) {
        setState(() {
          _error = error.message;
          if (error.statusCode == 410) _session = null;
        });
        if (error.statusCode == 410) widget.onSessionChanged(null, null);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _createSession() =>
      _run(() => widget.api.post('/api/v1/kyc/sessions'));

  Future<void> _submitDocuments() => _run(
    () => widget.api.post(
      '/api/v1/kyc/sessions/$_sessionId/documents',
      body: {
        'document_type': 'national_id',
        'front_fixture_ref': _frontFixture,
        'back_fixture_ref': _backFixture,
        'document_country': 'DZ',
      },
    ),
  );

  Future<void> _submitCaptures() => _run(
    () => widget.api.post(
      '/api/v1/kyc/sessions/$_sessionId/captures',
      body: {
        'selfie_with_id_ref': _selfieFixture,
        'live_video_ref': _videoFixture,
        'video_duration_seconds': 3.5,
        'capture_source': 'synthetic_fixture',
      },
    ),
  );

  Future<void> _verify() => _run(
    () => widget.api.post('/api/v1/kyc/sessions/$_sessionId/biometric/verify'),
  );

  Future<void> _submitDossier() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final response = await widget.api.post(
        '/api/v1/kyc/sessions/$_sessionId/submit',
        body: const {'personal_information': <String, Object?>{}},
      );
      if (mounted) {
        setState(() {
          _session = {...?_session, ...response};
          _session = {
            ...?_session,
            'state': response['state'],
            'permitted_next_actions': <String>[],
            'dossier_id': response['dossier_id'],
          };
        });
        widget.onSessionChanged(_sessionId, response['state'] as String?);
      }
    } on ApiException catch (error) {
      if (mounted) {
        setState(() {
          _error = error.message;
          if (error.statusCode == 410) _session = null;
        });
        if (error.statusCode == 410) widget.onSessionChanged(null, null);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final verification = _session?['verification_result'];
    final actions = _actions;
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 18, 22, 30),
      children: [
        const _KycBrand(),
        const SizedBox(height: 24),
        Text(
          'Vérification d’identité',
          style: Theme.of(context).textTheme.headlineSmall?.copyWith(
            color: BeaColors.navy,
            fontWeight: FontWeight.w800,
          ),
        ),

        const SizedBox(height: 18),
        const _Notice(
          icon: Icons.science_outlined,
          text: 'Démonstration avec les images de test du serveur.',
        ),
        const SizedBox(height: 16),
        if (_sessionId == null)
          ElevatedButton.icon(
            onPressed: _busy ? null : _createSession,
            icon: const Icon(Icons.add_circle_outline),
            label: const Text('Créer une session KYC'),
          )
        else ...[
          Reveal(
            change: (_sessionId, _session?['state']),
            child: _SessionCard(session: _session!),
          ),
          const SizedBox(height: 14),
          if (actions.contains('submit_documents'))
            _WorkflowStep(
              number: 1,
              title: 'Pièce d’identité',
              detail: 'Choisissez les images de test du document.',
              complete: _session?['document_metadata'] != null,
              child: Column(
                children: [
                  _FixturePicker(
                    label: 'Recto',
                    value: _frontFixture,
                    onChanged: (v) => setState(() => _frontFixture = v),
                  ),
                  const SizedBox(height: 8),
                  _FixturePicker(
                    label: 'Verso',
                    value: _backFixture,
                    onChanged: (v) => setState(() => _backFixture = v),
                  ),
                  const SizedBox(height: 10),
                  _ActionButton(
                    label: 'Enregistrer les documents',
                    icon: Icons.credit_card_outlined,
                    loading: _busy,
                    enabled: actions.contains('submit_documents'),
                    onPressed: _submitDocuments,
                  ),
                ],
              ),
            ),
          const SizedBox(height: 10),
          if (actions.contains('submit_captures'))
            _WorkflowStep(
              number: 2,
              title: 'Selfie et vivacité',
              detail: 'Selfie avec pièce + vidéo de démonstration',
              complete: _session?['capture_metadata'] != null,
              child: Column(
                children: [
                  _FixturePicker(
                    label: 'Selfie avec pièce',
                    value: _selfieFixture,
                    onChanged: (v) => setState(() => _selfieFixture = v),
                  ),
                  const SizedBox(height: 8),
                  _FixturePicker(
                    label: 'Fixture de capture',
                    value: _videoFixture,
                    onChanged: (v) => setState(() => _videoFixture = v),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Ces images de test permettent de comparer les visages. La présence en direct exige des preuves supplémentaires.',
                    style: TextStyle(
                      color: BeaColors.muted,
                      fontSize: 12,
                      height: 1.4,
                    ),
                  ),
                  const SizedBox(height: 10),
                  _ActionButton(
                    label: 'Enregistrer les captures',
                    icon: Icons.face_retouching_natural,
                    loading: _busy,
                    enabled: actions.contains('submit_captures'),
                    onPressed: _submitCaptures,
                  ),
                ],
              ),
            ),
          const SizedBox(height: 10),
          if (actions.contains('verify_biometrics') || verification != null)
            _WorkflowStep(
              number: 3,
              title: 'Analyse biométrique',
              detail: 'Décision exclusivement fournie par le backend',
              complete: verification != null,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (actions.contains('verify_biometrics'))
                    _ActionButton(
                      label: 'Lancer la vérification',
                      icon: Icons.shield_outlined,
                      loading: _busy,
                      enabled: actions.contains('verify_biometrics'),
                      onPressed: _verify,
                    ),
                  if (verification is Map<String, dynamic>) ...[
                    const SizedBox(height: 12),
                    Reveal(child: _VerificationResult(result: verification)),
                  ],
                ],
              ),
            ),
          if (actions.contains('submit_dossier')) ...[
            const SizedBox(height: 10),
            _ActionButton(
              label: 'Soumettre le dossier',
              icon: Icons.upload_file,
              loading: _busy,
              enabled: true,
              onPressed: _submitDossier,
            ),
          ],
          if (actions.isEmpty)
            TextButton(
              onPressed: _busy ? null : _createSession,
              child: const Text('Créer un nouveau dossier'),
            ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: _busy
                ? null
                : () => _run(
                    () => widget.api.get('/api/v1/kyc/sessions/$_sessionId'),
                  ),
            icon: const Icon(Icons.refresh),
            label: const Text('Actualiser l’état depuis le serveur'),
          ),
        ],
        if (_error != null) ...[
          const SizedBox(height: 14),
          Reveal(child: _ErrorNotice(message: _error!)),
        ],
      ],
    );
  }
}

class _KycBrand extends StatelessWidget {
  const _KycBrand();

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.centerLeft,
    child: const BeaLogo(size: 44),
  );
}

class _SessionCard extends StatelessWidget {
  const _SessionCard({required this.session});

  final Map<String, dynamic> session;

  @override
  Widget build(BuildContext context) {
    final id = session['session_id']?.toString() ?? '';
    final state = session['state']?.toString() ?? 'UNKNOWN';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            const CircleAvatar(
              backgroundColor: BeaColors.mist,
              child: Icon(Icons.fingerprint, color: BeaColors.sea),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Session serveur',
                    style: TextStyle(color: BeaColors.muted, fontSize: 12),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    id,
                    style: const TextStyle(
                      color: BeaColors.navy,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
            ),
            _StatePill(label: state),
          ],
        ),
      ),
    );
  }
}

class _WorkflowStep extends StatelessWidget {
  const _WorkflowStep({
    required this.number,
    required this.title,
    required this.detail,
    required this.complete,
    required this.child,
  });

  final int number;
  final String title;
  final String detail;
  final bool complete;
  final Widget child;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 17,
                backgroundColor: complete
                    ? const Color(0xFFE3F5EE)
                    : BeaColors.mist,
                child: complete
                    ? const Icon(Icons.check, size: 19, color: BeaColors.ok)
                    : Text(
                        '$number',
                        style: const TextStyle(
                          color: BeaColors.navy,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
              ),
              const SizedBox(width: 11),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: const TextStyle(
                        color: BeaColors.navy,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    Text(
                      detail,
                      style: const TextStyle(
                        color: BeaColors.muted,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          child,
        ],
      ),
    ),
  );
}

class _FixturePicker extends StatelessWidget {
  const _FixturePicker({
    required this.label,
    required this.value,
    required this.onChanged,
  });

  final String label;
  final String value;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) => DropdownButtonFormField<String>(
    initialValue: value,
    decoration: InputDecoration(labelText: label, isDense: true),
    items: _fixtureIds
        .map((id) => DropdownMenuItem(value: id, child: Text(id)))
        .toList(),
    onChanged: (value) {
      if (value != null) onChanged(value);
    },
  );
}

class _ActionButton extends StatelessWidget {
  const _ActionButton({
    required this.label,
    required this.icon,
    required this.loading,
    required this.enabled,
    required this.onPressed,
  });

  final String label;
  final IconData icon;
  final bool loading;
  final bool enabled;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) => ElevatedButton.icon(
    onPressed: loading || !enabled ? null : onPressed,
    icon: loading
        ? const SizedBox.square(
            dimension: 18,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              color: Colors.white,
            ),
          )
        : Icon(icon),
    label: Text(label),
  );
}

class _VerificationResult extends StatelessWidget {
  const _VerificationResult({required this.result});

  final Map<String, dynamic> result;

  @override
  Widget build(BuildContext context) {
    final status = result['overall_status']?.toString() ?? 'UNKNOWN';
    final components = <(String, String)>[
      ('Détection du visage', _componentStatus(result['face_detection'])),
      ('Qualité de l’image', _componentStatus(result['image_quality'])),
      (
        'Similarité d’identité',
        _componentStatus(result['identity_similarity']),
      ),
      (
        'Anti-usurpation passive',
        _componentStatus(result['passive_anti_spoofing']),
      ),
      ('Vivacité temporelle', _componentStatus(result['temporal_liveness'])),
    ];
    final isApproved = status == 'APPROVED';
    final isRejected = status == 'REJECTED';
    final color = isApproved
        ? BeaColors.ok
        : isRejected
        ? BeaColors.alert
        : const Color(0xFF986600);
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: color.withValues(alpha: .08),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            status,
            style: TextStyle(
              color: color,
              fontWeight: FontWeight.w900,
              fontSize: 15,
            ),
          ),
          if (result['reason'] != null) ...[
            const SizedBox(height: 4),
            Text(
              result['reason'].toString(),
              style: const TextStyle(color: BeaColors.muted, fontSize: 12),
            ),
          ],
          const SizedBox(height: 10),
          ...components.map(
            (item) => Padding(
              padding: const EdgeInsets.symmetric(vertical: 3),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      item.$1,
                      style: const TextStyle(
                        fontSize: 12,
                        color: BeaColors.ink,
                      ),
                    ),
                  ),
                  Text(
                    item.$2,
                    style: const TextStyle(
                      fontSize: 11,
                      color: BeaColors.muted,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
            ),
          ),
          if (status == 'MANUAL_REVIEW' || status == 'INSUFFICIENT_EVIDENCE')
            const Padding(
              padding: EdgeInsets.only(top: 10),
              child: Text(
                'Aucune validation automatique : les preuves de vivacité nécessaires ne sont pas disponibles.',
                style: TextStyle(
                  color: BeaColors.navy,
                  fontSize: 12,
                  height: 1.4,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
        ],
      ),
    );
  }

  String _componentStatus(dynamic value) {
    if (value is! Map) return 'Non fourni';
    final status = value['status']?.toString() ?? 'INCONNU';
    final score = value['score'];
    return score is num
        ? '$status · ${(score * 100).toStringAsFixed(1)} %'
        : status;
  }
}

class _StatePill extends StatelessWidget {
  const _StatePill({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
    decoration: BoxDecoration(
      color: BeaColors.mist,
      borderRadius: BorderRadius.circular(20),
    ),
    child: Text(
      label.replaceAll('_', ' '),
      style: const TextStyle(
        color: BeaColors.navy,
        fontSize: 10,
        fontWeight: FontWeight.w800,
      ),
    ),
  );
}

class _Notice extends StatelessWidget {
  const _Notice({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: BeaColors.mist,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 20, color: BeaColors.sea),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(
              color: BeaColors.navy,
              fontSize: 12,
              height: 1.4,
            ),
          ),
        ),
      ],
    ),
  );
}

class _ErrorNotice extends StatelessWidget {
  const _ErrorNotice({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(13),
    decoration: BoxDecoration(
      color: const Color(0xFFFFEEEE),
      borderRadius: BorderRadius.circular(14),
    ),
    child: Row(
      children: [
        const Icon(Icons.error_outline, color: BeaColors.alert),
        const SizedBox(width: 9),
        Expanded(
          child: Text(
            message,
            style: const TextStyle(color: BeaColors.alert, fontSize: 12),
          ),
        ),
      ],
    ),
  );
}
