import 'package:flutter/material.dart';

import 'app/compare_page.dart';
import 'app/list_page.dart';
import 'app/settings_page.dart';
import 'app/state.dart';
import 'app/theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const CsArbApp());
}

class CsArbApp extends StatefulWidget {
  /// [state] can be injected (tests / screenshots); when given, init() is not called.
  final AppState? state;
  final String? fontFamily;
  const CsArbApp({super.key, this.state, this.fontFamily});

  @override
  State<CsArbApp> createState() => _CsArbAppState();
}

class _CsArbAppState extends State<CsArbApp> {
  late final AppState state = widget.state ?? AppState();
  int tab = 0;

  @override
  void initState() {
    super.initState();
    if (widget.state == null) state.init();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'CS2 飾品比價',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(widget.fontFamily),
      themeMode: ThemeMode.dark,
      darkTheme: buildTheme(widget.fontFamily),
      home: Scaffold(
        body: IndexedStack(
          index: tab,
          children: [
            ComparePage(state: state),
            ListPage(state: state),
            SettingsPage(state: state),
          ],
        ),
        bottomNavigationBar: NavigationBar(
          selectedIndex: tab,
          onDestinationSelected: (i) => setState(() => tab = i),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.compare_arrows_rounded), label: '比價'),
            NavigationDestination(icon: Icon(Icons.list_alt_rounded), label: '清單'),
            NavigationDestination(icon: Icon(Icons.settings_rounded), label: '設定'),
          ],
        ),
      ),
    );
  }
}
