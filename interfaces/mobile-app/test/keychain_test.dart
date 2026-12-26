import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mysterychain/keychain.dart';
import 'package:mysterychain/pet_page.dart';
import 'package:mysterychain/protocol.dart';
import 'package:mysterychain/settings_page.dart';

// Android's side: answers "status" with [status] and keeps what the app calls
Future<Keychain> withPhone(WidgetTester t, Map<String, Object> status, [List<MethodCall>? calls]) async {
  t.binding.defaultBinaryMessenger.setMockMethodCallHandler(const MethodChannel('mysterychain/link'), (c) async {
    calls?.add(c);
    return c.method == 'status' ? status : true;
  });
  final k = Keychain();
  await k.refresh();
  return k;
}

void main() {
  test('parses the board lines the app keeps', () {
    expect(parseStats('stats 1234 happy'), (steps: 1234, mood: 'happy', battery: null));
    expect(parseStats('stats 1234 tired 12'), (steps: 1234, mood: 'tired', battery: 12));
    expect(parseStats('stats 0 happy -1'), (steps: 0, mood: 'happy', battery: -1));
    final old = parseSettings('settings vib=1 shake=0.45 night=23-7 name=Mio Kedi')!;
    expect((old.vib, old.shake, old.from, old.to, old.scene), (true, .45, 23, 7, 'cat'));
    expect(old.names, {'cat': 'Mio Kedi'}); // records compare a map by identity
    expect(parseSettings('settings vib=1 shake=0.45 night=23-7 scene=pavi name=Mio')?.names, {'pavi': 'Mio'});
    final s = parseSettings('settings vib=1 shake=0.45 night=23-7 scene=nausicaa name=Cat|Pavi 2|Nau')!;
    expect(s.names, {'cat': 'Cat', 'pavi': 'Pavi 2', 'nausicaa': 'Nau'});
    expect(nameOf(s), 'Nau');
    expect((s.screen, s.wake), (20, wakeButton)); // older board
    final w = parseSettings('settings vib=1 shake=0.45 night=23-7 screen=300 wake=6 scene=pavi name=Cat|Mio')!;
    expect((w.screen, w.wake, w.scene, w.names['pavi']), (300, wakeShake | wakeLift, 'pavi', 'Mio'));
    expect(parseGame('game 12 best 40'), (score: 12, best: 40));
    expect(parseStats('stats x happy'), isNull);
    expect(parseSettings('button 3'), isNull);
    expect(parseGame('game over'), isNull);
    expect(parseBest('best 3|0|17|0|5'), [3, 0, 17, 0, 5]);
    expect(parseBest('best '), isNull);
  });

  test('board lines update the screen state or land in the activity list', () {
    final k = Keychain()
      ..ringing = true
      ..onLine('stats 10 sleepy')
      ..onLine('settings vib=0 shake=0.30 night=0-0 name=Pet')
      ..onLine('fed')
      ..onLine('found');
    expect(k.stats, (steps: 10, mood: 'sleepy', battery: null));
    expect(k.settings?.vib, isFalse);
    expect(k.ringing, isFalse);
    expect(k.events.map((e) => e.text), ['Found', 'Ate']); // newest first; stats/settings aren't events
    k
      ..onLine('settings vib=1 shake=0.45 night=23-7 scene=pavi name=Cat|Pavi|Nau|Gan|Sau')
      ..onLine('best 3|0|17|0|5')
      ..onLine('game 9 best 9');
    expect(k.best, {'cat': 3, 'pavi': 9, 'nausicaa': 17, 'gandalf': 0, 'sauron': 5}); // a game over updates its look
  });

  test('the activity list speaks plainly, the raw lines are kept for the developer options', () {
    final k = Keychain()
      ..onLine('button 3')
      ..onLine('shake 2 (0.91 g)')
      ..onLine('media next')
      ..onLine('something new 7');
    expect(k.events.map((e) => e.text), ['Next song', 'Shaken', 'Button pressed']);
    expect(k.lines.map((l) => l.text), ['something new 7', 'media next', 'shake 2 (0.91 g)', 'button 3']);
    for (var i = 0; i < 300; i++) {
      k.onLine('button $i');
    }
    expect(k.lines.length, 200);
    expect(k.lines.first.text, 'button 299');
  });

  testWidgets('pairing: the app says what to do on the keychain', (t) async {
    final calls = <MethodCall>[];
    Future<Keychain> show(String pairing) async {
      final k = await withPhone(t, {'paired': true, 'access': true, 'location': true, 'pairing': pairing}, calls);
      await t.pumpWidget(MaterialApp(home: PetPage(key: UniqueKey(), keychain: k)));
      return k;
    }

    await show('ask');
    expect(find.textContaining('Tap its button twice'), findsOneWidget);
    expect(find.text('Pair'), findsNothing);
    await show('busy');
    expect(find.textContaining('Tap its button once'), findsOneWidget);
    final k = await show('denied');
    expect(k.status, 'Paired with another phone');
    expect(find.textContaining('hold its button for 3 s'), findsOneWidget);
    await t.tap(find.text('Pair'));
    await t.pump();
    expect(calls.map((c) => c.method), contains('pair'));
    await show('refused');
    expect(find.text('Pair'), findsOneWidget);
    await show('');
    expect(find.text('Pair'), findsNothing);
  });

  testWidgets('settings: the shake threshold and the raw lines are under Developer options', (t) async {
    t.view.physicalSize = const Size(1080, 6000);
    addTearDown(t.view.reset);
    final calls = <MethodCall>[];
    final k = await withPhone(t, {'connected': true}, calls)
      ..onLine('settings vib=1 shake=0.45 night=23-7 screen=60 wake=1 scene=pavi name=Cat|Pavi|Nau|Gan|Sau')
      ..onLine('best 3|0|17|0|5')
      ..onLine('shake 2 (0.91 g)');
    await t.pumpWidget(MaterialApp(home: SettingsPage(k)));
    for (final section in ['Character', 'Screen', 'Vibration and night', 'Connection', 'High scores']) {
      expect(find.text(section), findsOneWidget);
    }
    expect(find.textContaining('threshold'), findsNothing);
    expect(find.textContaining('Triple tap'), findsNothing);
    await t.tap(find.text('Developer options'));
    await t.pumpAndSettle();
    expect(find.text('Shake threshold: 0.45 g'), findsOneWidget);
    expect(find.text('shake 2 (0.91 g)'), findsOneWidget);
    await t.drag(find.byType(Slider), const Offset(600, 0));
    await t.pumpAndSettle();
    expect(calls.last.arguments, '#set shake 1.00');
    expect(k.settings?.scene, 'pavi');
    await t.pageBack();
    await t.pumpAndSettle();
    await t.tap(find.text('Vibration')); // a change here keeps the threshold just set
    await t.pump();
    expect((k.settings?.vib, k.settings?.shake), (false, 1.0));
  });
}
