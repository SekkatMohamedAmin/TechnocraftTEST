import 'package:flutter/widgets.dart';
import 'package:flutter_svg/flutter_svg.dart';

class BeaLogo extends StatelessWidget {
  const BeaLogo({super.key, required this.size, this.heroTag});

  static const asset = 'assets/bea-icon.svg';
  final double size;
  final String? heroTag;

  @override
  Widget build(BuildContext context) {
    final mark = SvgPicture.asset(
      asset,
      width: size,
      height: size,
      semanticsLabel: 'BEA',
    );
    return heroTag == null ? mark : Hero(tag: heroTag!, child: mark);
  }
}

const beaBrandHeroTag = 'bea-brand-mark';

const beaHeaderLogo = Padding(
  padding: EdgeInsets.only(right: 16),
  child: BeaLogo(size: 36, heroTag: beaBrandHeroTag),
);
