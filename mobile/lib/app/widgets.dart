import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../core/names.dart';
import 'theme.dart';

String fmtTwd(double? v) {
  if (v == null) return '—';
  final s = v.round().toString();
  final b = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0 && s[i - 1] != '-') b.write(',');
    b.write(s[i]);
  }
  return b.toString();
}

String fmtNum(int? v) => v == null ? '—' : fmtTwd(v.toDouble());
String fmt2(double? v) => v == null ? '—' : v.toStringAsFixed(2);

Color discColor(String verdict) => switch (verdict) {
      'good' => AppColors.good,
      'bad' => AppColors.bad,
      _ => AppColors.muted,
    };

class ItemImage extends StatelessWidget {
  final String? base;
  final double size;
  final int px;
  const ItemImage({super.key, required this.base, required this.size, this.px = 128});

  @override
  Widget build(BuildContext context) {
    final url = NameDb.sized(base, px);
    final ph = Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: const Color(0xFF191C22),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Icon(Icons.image_outlined, color: AppColors.muted, size: size * 0.4),
    );
    if (url == null) return ph;
    return ClipRRect(
      borderRadius: BorderRadius.circular(12),
      child: Container(
        width: size,
        height: size,
        color: const Color(0xFF191C22),
        child: CachedNetworkImage(
          imageUrl: url,
          fit: BoxFit.contain,
          fadeInDuration: const Duration(milliseconds: 120),
          placeholder: (_, __) => const SizedBox(),
          errorWidget: (_, __, ___) => Icon(Icons.broken_image_outlined, color: AppColors.muted, size: size * 0.4),
        ),
      ),
    );
  }
}

class SectionCard extends StatelessWidget {
  final String title;
  final IconData icon;
  final List<Widget> children;
  const SectionCard({super.key, required this.title, required this.icon, required this.children});

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Icon(icon, color: AppColors.accent, size: 20),
              const SizedBox(width: 8),
              Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            ]),
            const SizedBox(height: 12),
            ...children,
          ],
        ),
      ),
    );
  }
}

/// Numeric text field that reports a parsed double on every valid edit.
class NumField extends StatefulWidget {
  final String label;
  final double value;
  final String? suffix;
  final String? helper;
  final bool integer;
  final ValueChanged<double> onChanged;
  const NumField({
    super.key,
    required this.label,
    required this.value,
    required this.onChanged,
    this.suffix,
    this.helper,
    this.integer = false,
  });

  @override
  State<NumField> createState() => _NumFieldState();
}

class _NumFieldState extends State<NumField> {
  late final TextEditingController c;

  static String _s(double v, bool integer) =>
      integer || v == v.roundToDouble() ? v.round().toString() : v.toString();

  @override
  void initState() {
    super.initState();
    c = TextEditingController(text: _s(widget.value, widget.integer));
  }

  @override
  void dispose() {
    c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: c,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      decoration: InputDecoration(
        labelText: widget.label,
        suffixText: widget.suffix,
        helperText: widget.helper,
        helperMaxLines: 3,
      ),
      onChanged: (t) {
        final v = double.tryParse(t.trim());
        if (v != null) widget.onChanged(v);
      },
    );
  }
}

class Pill extends StatelessWidget {
  final String text;
  final Color color;
  const Pill(this.text, {super.key, this.color = AppColors.accent});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(text, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w600)),
    );
  }
}
