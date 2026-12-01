import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:oplayer/core/playback_sync.dart';
import 'package:oplayer/core/playlist_store.dart';
import 'package:oplayer/core/plugins/plugin_store.dart';
import 'package:oplayer/core/resource_locks.dart';
import 'package:oplayer/core/resume_store.dart';
import 'package:oplayer/core/settings.dart';
import 'package:oplayer/features/settings/playback_sync_page.dart';
import 'package:oplayer/sources/server_store.dart';

void main() {
  testWidgets('connecting an unconfigured sync extension opens setup and cancelling does not connect', (tester) async {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStorage.setMockInitialValues({});
    await tester.runAsync(() async {
      await AppSettings.instance.init();
      await ResourceLocks.instance.init();
      await PlaylistStore.instance.init();
      await ResumeStore.instance.init();
      await ServerStore.instance.init();
      await PluginStore.instance.init();
      await PluginStore.instance.load(await File('plugins/sync.webdav.js').readAsString());
      await PlaybackSync.instance.init();
      await PlaybackSync.instance.selectProvider('sync.webdav');
    });
    addTearDown(PlaybackSync.instance.dispose);
    await tester.pumpWidget(const MaterialApp(home: PlaybackSyncPage()));
    await tester.tap(find.text('동기화 계정 연결'));
    // The connection progress indicator remains animated underneath the setup dialog.
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('WebDAV 동기화 설정'), findsOneWidget);
    expect(find.byType(TextFormField), findsNWidgets(3));
    expect(PlaybackSync.instance.connected, false);
    await tester.tap(find.text('취소'));
    await tester.pumpAndSettle();
    expect(PlaybackSync.instance.connected, false);
    expect(PlaybackSync.instance.error, isNull);
    expect(ServerStore.instance.accounts, isEmpty);
  });
}
