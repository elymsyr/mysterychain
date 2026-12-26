// What only matters while building the keychain: the raw shake threshold and the board's lines as they come.
import 'package:flutter/material.dart';

import 'keychain.dart';
import 'pet_page.dart' show hhmm;
import 'theme.dart';

class DeveloperPage extends StatefulWidget {
  const DeveloperPage(this.k, {super.key});
  final Keychain k;

  @override
  State<DeveloperPage> createState() => _DeveloperPageState();
}

class _DeveloperPageState extends State<DeveloperPage> {
  double? dragged; // the slider while a finger is on it

  static const label = TextStyle(fontSize: 13, color: text2), hint = TextStyle(fontSize: 13, color: text3);

  void setShake(double v) {
    final s = widget.k.settings!;
    dragged = null;
    widget.k.set('shake ${v.toStringAsFixed(2)}',
        (vib: s.vib, shake: v, from: s.from, to: s.to, screen: s.screen, wake: s.wake, scene: s.scene, names: s.names));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Developer options')),
        body: ListenableBuilder(listenable: widget.k, builder: (context, _) {
          final k = widget.k, shake = dragged ?? k.settings?.shake;
          return ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
            if (shake != null) ...[
              Text('Shake threshold: ${shake.toStringAsFixed(2)} g', style: label),
              const Text('Lower reacts to gentler shakes', style: hint),
              Slider(
                value: shake.clamp(.3, 1),
                min: .3,
                max: 1,
                divisions: 14,
                label: shake.toStringAsFixed(2),
                onChanged: (v) => setState(() => dragged = v),
                onChangeEnd: setShake,
              ),
              const Divider(),
              const SizedBox(height: 12),
            ],
            if (k.synced != null) Text('Clock set at ${hhmm(k.synced!)}', style: hint),
            const Text('Lines from the keychain', style: label),
            const SizedBox(height: 8),
            for (final l in k.lines)
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(hhmm(l.at), style: const TextStyle(fontSize: 12, color: text3)),
                const SizedBox(width: 12),
                Expanded(child: Text(l.text, style: const TextStyle(fontSize: 13))),
              ]),
          ]);
        }),
      );
}
