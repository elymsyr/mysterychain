// The pet settings, kept on the board: every change goes out as `#set ...` at once; the board answers with `settings`.
// They show only once the board has sent them. Connection is the phone's own switch. What only matters while building
// the keychain is under Developer options (developer_page.dart).
import 'package:flutter/material.dart';

import 'character_list.dart';
import 'developer_page.dart';
import 'keychain.dart';
import 'protocol.dart';
import 'theme.dart';

class SettingsPage extends StatefulWidget {
  const SettingsPage(this.k, {super.key});
  final Keychain k;

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late Settings s = widget.k.settings!; // late: read only once the board's settings are in

  void set(String cmd, Settings next) {
    setState(() => s = next);
    widget.k.set(cmd, next);
  }

  void night(int from, int to) => set('night $from $to', (vib: s.vib, shake: live.shake, from: from, to: to, screen: s.screen, wake: s.wake, scene: live.scene, names: live.names));

  void screen(int v) => set('screen $v', (vib: s.vib, shake: live.shake, from: s.from, to: s.to, screen: v, wake: s.wake, scene: live.scene, names: live.names));

  void wake(int bit, bool on) {
    final w = on ? s.wake | bit : s.wake & ~bit;
    set('wake $w', (vib: s.vib, shake: live.shake, from: s.from, to: s.to, screen: s.screen, wake: w, scene: live.scene, names: live.names));
  }

  Widget hour(int v, void Function(int) on) => DropdownButton<int>(
        value: v,
        dropdownColor: surface,
        underline: const SizedBox(),
        items: [for (var h = 0; h < 24; h++) DropdownMenuItem(value: h, child: Text('${h.toString().padLeft(2, '0')}:00'))],
        onChanged: (h) => on(h!),
      );

  static const label = TextStyle(fontSize: 13, color: text2), hint = TextStyle(fontSize: 13, color: text3);

  Settings get live => widget.k.settings ?? s; // the board's latest look, names and threshold: a change here never undoes one made elsewhere

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListenableBuilder(listenable: widget.k, builder: (context, _) => ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
        if (widget.k.settings != null) ...pet(),
        section('Connection'),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Connect to the keychain'),
          subtitle: const Text('Off: no messages, calls, music or weather on it', style: hint),
          value: widget.k.service,
          onChanged: widget.k.setService,
        ),
        if (widget.k.settings != null) ...scores(),
        const Divider(),
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Developer options'),
          trailing: const Icon(Icons.chevron_right, color: text3),
          onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => DeveloperPage(widget.k))),
        ),
      ])),
    );
  }

  Widget section(String title) => Padding(
        padding: const EdgeInsets.only(top: 20, bottom: 8),
        child: Text(title, style: TextStyle(fontSize: 14, fontWeight: FontWeight.w500, color: accent)),
      );

  Future<void> reset(String? look) async {
    final what = look == null ? 'all high scores' : 'the high score of ${live.names[look] ?? looks[look]}';
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: surface,
        title: Text('Reset $what?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Reset')),
        ],
      ),
    );
    if (ok == true) widget.k.resetBest(look);
  }

  List<Widget> scores() {
    final best = widget.k.best;
    return [
      Row(children: [
        Expanded(child: section('High scores')),
        TextButton(onPressed: best.values.any((v) => v > 0) ? () => reset(null) : null, child: const Text('Reset all')),
      ]),
      for (final look in looks.keys.where(best.containsKey))
        ListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: Text(live.names[look] ?? looks[look]!),
          trailing: Row(mainAxisSize: MainAxisSize.min, children: [
            Text('${best[look]}', style: const TextStyle(fontSize: 15)),
            IconButton(
              icon: const Icon(Icons.restart_alt, size: 20),
              color: text2,
              tooltip: 'Reset',
              onPressed: best[look]! > 0 ? () => reset(look) : null,
            ),
          ]),
        ),
    ];
  }

  List<Widget> pet() {
    final nightOn = s.from != s.to;
    return [
      section('Character'),
      CharacterList(widget.k),
      const Text('Each has its own name and high score. The app\'s icon follows your pick', style: hint),
      section('Screen'),
      const Text('Turns off after', style: label),
      RadioGroup<int>(
        groupValue: s.screen, // an older board's 20 s matches none
        onChanged: (v) => screen(v!),
        child: Column(children: [
          for (final (v, name) in [(30, '30 s'), (60, '1 min'), (300, '5 min')])
            RadioListTile<int>(contentPadding: EdgeInsets.zero, value: v, title: Text(name)),
        ]),
      ),
      const SizedBox(height: 12),
      const Text('Turns on', style: label),
      const Text('At least one; motion turns it on in the pocket too', style: hint),
      for (final (bit, name) in [(wakeLift, 'When lifted'), (wakeShake, 'When shaken'), (wakeButton, 'With the button')])
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: Text(name),
          value: s.wake & bit != 0,
          onChanged: s.wake == bit ? null : (v) => wake(bit, v!), // the last one stays on
        ),
      section('Vibration and night'),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Vibration'),
        subtitle: const Text('Find always buzzes', style: hint),
        value: s.vib,
        onChanged: (v) => set('vib ${v ? 1 : 0}', (vib: v, shake: live.shake, from: s.from, to: s.to, screen: s.screen, wake: s.wake, scene: live.scene, names: live.names)),
      ),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Night'),
        subtitle: const Text('The pet sleeps and nothing buzzes', style: hint),
        value: nightOn,
        onChanged: (v) => v ? night(23, 7) : night(0, 0),
      ),
      if (nightOn)
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [ // large fonts: the end goes to a second line
          const Text('From', style: label),
          const SizedBox(width: 12),
          hour(s.from, (h) => night(h, s.to)),
          const SizedBox(width: 24),
          const Text('to', style: label),
          const SizedBox(width: 12),
          hour(s.to, (h) => night(s.from, h)),
        ]),
    ];
  }
}
