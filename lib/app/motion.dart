import 'dart:math' as math;

import 'package:flutter/widgets.dart';

Duration motionDuration(BuildContext context) =>
    MediaQuery.disableAnimationsOf(context)
    ? Duration.zero
    : const Duration(milliseconds: 260);

/// Animates the current content in place. Replaying keeps form fields and
/// tab state alive, and immediately removes any previous sensitive content.
class Reveal extends StatefulWidget {
  const Reveal({
    super.key,
    this.change,
    this.from = const Offset(0, 10),
    this.delay = Duration.zero,
    required this.child,
  });
  final Offset from;
  final Duration delay;

  final Object? change;
  final Widget child;

  @override
  State<Reveal> createState() => _RevealState();
}

class _RevealState extends State<Reveal> with SingleTickerProviderStateMixin {
  late final _controller = AnimationController(
    vsync: this,
    duration: widget.delay + const Duration(milliseconds: 260),
  );
  bool? _reduced;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final reduced = MediaQuery.disableAnimationsOf(context);
    if (_reduced == null && !reduced) _controller.forward();
    if (reduced) _controller.value = 1;
    _reduced = reduced;
  }

  @override
  void didUpdateWidget(covariant Reveal oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.change != oldWidget.change && _reduced == false) {
      _controller.forward(from: 0);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: _controller,
    child: widget.child,
    builder: (context, child) {
      final interval = Interval(
        widget.delay.inMilliseconds / _controller.duration!.inMilliseconds,
        1,
        curve: Curves.easeOutCubic,
      );
      final value = interval.transform(_controller.value);
      return Transform.translate(
        offset: widget.from * (1 - value),
        child: Opacity(opacity: .45 + .55 * value, child: child),
      );
    },
  );
}

/// Adds press feedback without taking over the child's gestures or focus.
class PressFeedback extends StatefulWidget {
  const PressFeedback({super.key, required this.child});
  final Widget child;

  @override
  State<PressFeedback> createState() => _PressFeedbackState();
}

class _PressFeedbackState extends State<PressFeedback> {
  int? _pointer;

  void _release(PointerEvent event) {
    if (event.pointer == _pointer) setState(() => _pointer = null);
  }

  @override
  Widget build(BuildContext context) {
    final reduced = MediaQuery.disableAnimationsOf(context);
    return Listener(
      onPointerDown: (event) {
        if (!reduced && _pointer == null) {
          setState(() => _pointer = event.pointer);
        }
      },
      onPointerCancel: _release,
      onPointerUp: _release,
      child: AnimatedScale(
        scale: _pointer == null || reduced ? 1 : .955,
        duration: reduced
            ? Duration.zero
            : Duration(milliseconds: _pointer == null ? 170 : 85),
        curve: _pointer == null ? Curves.easeOutBack : Curves.easeOut,
        child: widget.child,
      ),
    );
  }
}

/// A single settling animation for a newly displayed status icon.
class IconArrival extends StatelessWidget {
  const IconArrival({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: .76, end: 1),
      duration: const Duration(milliseconds: 310),
      curve: Curves.easeOutBack,
      builder: (_, scale, icon) => Transform.scale(scale: scale, child: icon),
      child: child,
    );
  }
}

/// Reveals only the new value within its own line box. The actual amount
/// stays readable by assistive technology throughout the transition.
class BalanceReveal extends StatelessWidget {
  const BalanceReveal({super.key, required this.value, required this.child});
  final Object value;
  final Widget child;
  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return child;
    return ClipRect(
      child: TweenAnimationBuilder<double>(
        key: ValueKey(value),
        tween: Tween(begin: 0, end: 1),
        duration: motionDuration(context),
        curve: Curves.easeOutCubic,
        builder: (_, v, amount) => FractionalTranslation(
          translation: Offset(0, .7 * (1 - v)),
          child: Opacity(opacity: .25 + .75 * v, child: amount),
        ),
        child: child,
      ),
    );
  }
}

/// Draws the approval seal once, after the payment outcome is known.
class ApprovalSeal extends StatelessWidget {
  const ApprovalSeal({super.key, required this.size, required this.color});
  final double size;
  final Color color;
  @override
  Widget build(BuildContext context) {
    final reduced = MediaQuery.disableAnimationsOf(context);
    return SizedBox.square(
      dimension: size,
      child: TweenAnimationBuilder<double>(
        duration: reduced ? Duration.zero : const Duration(milliseconds: 560),
        tween: Tween(begin: reduced ? 1 : 0, end: 1),
        builder: (_, v, _) => Opacity(
          opacity: Curves.easeOutCubic.transform(v),
          child: Transform.scale(
            scale: .84 + .16 * Curves.easeOutBack.transform(v),
            child: CustomPaint(painter: _SealPainter(color, v)),
          ),
        ),
      ),
    );
  }
}

class _SealPainter extends CustomPainter {
  const _SealPainter(this.color, this.progress);
  final Color color;
  final double progress;
  @override
  void paint(Canvas canvas, Size size) {
    final d = size.shortestSide;
    final center = size.center(Offset.zero);
    final fill = Curves.easeOutCubic.transform((progress / .55).clamp(0, 1));
    final ink = Paint()..color = color.withValues(alpha: .13);
    canvas.drawCircle(center, d * (.39 + .11 * fill), ink);
    ink.color = color;
    canvas.drawCircle(center, d * .36 * fill, ink);
    final draw = Curves.easeOut.transform(((progress - .22) / .72).clamp(0, 1));
    final tick = Path()
      ..moveTo(d * .355, d * .51)
      ..lineTo(d * .455, d * .61)
      ..lineTo(d * .655, d * .395);
    final path = tick.computeMetrics().first;
    ink
      ..color = const Color(0xffffffff)
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..strokeWidth = d * .05;
    canvas.drawPath(path.extractPath(0, path.length * draw), ink);
  }

  @override
  bool shouldRepaint(_SealPainter old) =>
      old.progress != progress || old.color != color;
}

/// A single sweep around the fingerprint while the simulated reader is active.
class FingerprintSweep extends StatelessWidget {
  const FingerprintSweep({
    super.key,
    required this.active,
    required this.color,
    required this.child,
  });
  final bool active;
  final Color color;
  final Widget child;
  @override
  Widget build(BuildContext context) {
    if (!active || MediaQuery.disableAnimationsOf(context)) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 820),
      curve: Curves.easeInOut,
      child: child,
      builder: (_, v, icon) =>
          CustomPaint(foregroundPainter: _SweepPainter(color, v), child: icon),
    );
  }
}

class _SweepPainter extends CustomPainter {
  const _SweepPainter(this.color, this.position);
  final Color color;
  final double position;
  @override
  void paint(Canvas canvas, Size size) {
    final pen = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeWidth = 2.5;
    canvas.drawArc(
      (Offset.zero & size).deflate(1.5),
      math.pi * (2 * position - .5),
      math.pi * .65,
      false,
      pen,
    );
  }

  @override
  bool shouldRepaint(_SweepPainter old) =>
      old.position != position || old.color != color;
}
