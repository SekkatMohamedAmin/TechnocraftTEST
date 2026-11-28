import 'dart:math' as math;
import 'dart:ui' show ImageFilter;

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
  Offset _magnet = Offset.zero;

  Offset _magnetFor(Offset position) {
    final size = context.size;
    if (size == null || size.isEmpty) return Offset.zero;
    return Offset(
      ((position.dx / size.width) - .5) * 8,
      ((position.dy / size.height) - .5) * 8,
    );
  }

  void _release(PointerEvent event) {
    if (event.pointer == _pointer) {
      setState(() {
        _pointer = null;
        _magnet = Offset.zero;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final reduced = MediaQuery.disableAnimationsOf(context);
    return Listener(
      onPointerDown: (event) {
        if (!reduced && _pointer == null) {
          setState(() {
            _pointer = event.pointer;
            _magnet = _magnetFor(event.localPosition);
          });
        }
      },
      onPointerMove: (event) {
        if (!reduced && event.pointer == _pointer) {
          setState(() => _magnet = _magnetFor(event.localPosition));
        }
      },
      onPointerCancel: _release,
      onPointerUp: _release,
      child: AnimatedScale(
        scale: _pointer == null || reduced ? 1 : .955,
        duration: reduced ? Duration.zero : const Duration(milliseconds: 150),
        curve: Curves.easeOutCubic,
        child: TweenAnimationBuilder<Offset>(
          tween: Tween(end: reduced ? Offset.zero : _magnet),
          duration: reduced ? Duration.zero : const Duration(milliseconds: 120),
          curve: Curves.easeOutBack,
          builder: (context, offset, child) =>
              Transform.translate(offset: offset, child: child),
          child: widget.child,
        ),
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
        duration: const Duration(milliseconds: 250),
        curve: Curves.easeOutCubic,
        builder: (_, v, amount) => ImageFiltered(
          imageFilter: ImageFilter.blur(
            sigmaX: 8 * (1 - v),
            sigmaY: 8 * (1 - v),
          ),
          child: Opacity(opacity: v, child: amount),
        ),
        child: child,
      ),
    );
  }
}

/// Rolls a formatted bank amount when its numeric value changes. Masked values
/// stay literal and never get interpolated into readable digits.
class AnimatedAmountText extends StatefulWidget {
  const AnimatedAmountText({
    super.key,
    required this.value,
    required this.style,
    this.fractionStyle,
    this.textAlign = TextAlign.start,
  });

  final String value;
  final TextStyle style;
  final TextStyle? fractionStyle;
  final TextAlign textAlign;

  @override
  State<AnimatedAmountText> createState() => _AnimatedAmountTextState();
}

class _AnimatedAmountTextState extends State<AnimatedAmountText> {
  int? _fromCents;
  int? _toCents;
  bool _animate = false;

  @override
  void initState() {
    super.initState();
    _toCents = _parse(widget.value);
    _fromCents = _toCents;
  }

  @override
  void didUpdateWidget(covariant AnimatedAmountText oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.value == oldWidget.value) return;
    final previous = _parse(oldWidget.value);
    final next = _parse(widget.value);
    _fromCents = previous;
    _toCents = next;
    _animate =
        previous != null &&
        next != null &&
        previous != next &&
        !MediaQuery.disableAnimationsOf(context);
  }

  int? _parse(String value) {
    final match = RegExp(
      r'^(-?)([0-9\s\u00a0\u202f]+)(?:[,.](\d{1,2}))?$',
    ).firstMatch(value);
    if (match == null) return null;
    final whole = int.tryParse(
      match.group(2)!.replaceAll(RegExp(r'[\s\u00a0\u202f]'), ''),
    );
    if (whole == null) return null;
    final fraction = int.tryParse((match.group(3) ?? '').padRight(2, '0')) ?? 0;
    final cents = whole * 100 + fraction;
    return match.group(1) == '-' ? -cents : cents;
  }

  String _format(int cents) {
    final absolute = cents.abs();
    final whole = (absolute ~/ 100).toString();
    final grouping =
        RegExp(r'[\s\u00a0\u202f]').firstMatch(widget.value)?.group(0) ?? ' ';
    final grouped = StringBuffer();
    for (var i = 0; i < whole.length; i++) {
      if (i > 0 && (whole.length - i) % 3 == 0) grouped.write(grouping);
      grouped.write(whole[i]);
    }
    final decimal = widget.value.contains(',')
        ? ','
        : widget.value.contains('.')
        ? '.'
        : ',';
    final fraction = (absolute % 100).toString().padLeft(2, '0');
    final sign = cents < 0 ? '-' : '';
    return widget.value.contains(',') || widget.value.contains('.')
        ? '$sign$grouped$decimal$fraction'
        : '$sign$grouped';
  }

  Widget _text(String value) {
    final split = RegExp(r'^(.*?)([,.])(\d{2})$').firstMatch(value);
    return Text.rich(
      TextSpan(
        style: widget.style,
        children: [
          TextSpan(text: split?.group(1) ?? value),
          if (split != null)
            TextSpan(
              text: '${split.group(2)}${split.group(3)}',
              style: widget.fractionStyle,
            ),
        ],
      ),
      textAlign: widget.textAlign,
      maxLines: 1,
      overflow: TextOverflow.ellipsis,
    );
  }

  @override
  Widget build(BuildContext context) {
    if (!_animate ||
        _fromCents == null ||
        _toCents == null ||
        MediaQuery.disableAnimationsOf(context)) {
      return _text(widget.value);
    }
    return TweenAnimationBuilder<double>(
      key: ValueKey('$_fromCents-$_toCents'),
      tween: Tween(begin: _fromCents!.toDouble(), end: _toCents!.toDouble()),
      duration: const Duration(milliseconds: 600),
      curve: Curves.easeOutCubic,
      builder: (context, amount, child) => _text(_format(amount.round())),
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
        duration: reduced ? Duration.zero : const Duration(milliseconds: 700),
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
    final ring = Curves.easeOutCubic.transform((progress / .56).clamp(0, 1));
    final halo = Paint()
      ..color = color.withValues(alpha: .24 * (1 - ring))
      ..style = PaintingStyle.stroke
      ..strokeWidth = d * .035;
    canvas.drawCircle(center, d * (.28 + .2 * ring), halo);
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
      duration: const Duration(milliseconds: 600),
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
