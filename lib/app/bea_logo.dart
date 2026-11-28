import 'package:flutter/widgets.dart';
import 'package:flutter_svg/flutter_svg.dart';

class BeaLogo extends StatelessWidget {
  const BeaLogo({super.key, required this.size});

  static const asset = 'assets/bea-icon.svg';
  final double size;

  @override
  Widget build(BuildContext context) =>
      SvgPicture.asset(asset, width: size, height: size, semanticsLabel: 'BEA');
}

const beaHeaderLogo = Padding(
  padding: EdgeInsets.only(right: 16),
  child: BeaLogo(size: 36),
);
