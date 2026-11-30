import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
from retry_network import PERMANENT, TRANSIENT, run


with tempfile.TemporaryDirectory(prefix='network retry ') as directory:
    root = Path(directory)
    fixture = root / 'command.py'
    fixture.write_text('''import sys
from pathlib import Path
state = Path(sys.argv[1])
count = int(state.read_text()) + 1 if state.exists() else 1
state.write_text(str(count))
mode = sys.argv[2]
if mode == 'recover' and count > 1:
    print('Build succeeded')
    raise SystemExit(0)
if mode != 'compile':
    print("Could not GET Maven POM. Received status code 429 from server: Too Many Requests")
if mode in ('compile', 'mixed'):
    print('lib/main.dart:12:3: Error: Undefined name')
raise SystemExit(130 if mode == 'cancel' else 7)
''', encoding='utf-8')
    for mode, expected_code, expected_attempts, waits in [
        ('recover', 0, 2, [60]),
        ('persistent', 7, 3, [60, 120]),
        ('compile', 7, 1, []),
        ('mixed', 7, 1, []),
        ('cancel', 130, 1, []),
    ]:
        state = root / f'{mode}.txt'
        with patch('retry_network.time.sleep') as sleep, contextlib.redirect_stdout(io.StringIO()):
            result = run([sys.executable, str(fixture), str(state), mode])
        assert result == expected_code, mode
        assert int(state.read_text()) == expected_attempts, mode
        assert [call.args[0] for call in sleep.call_args_list] == waits, mode

    # Flutter is a .bat launcher on Windows: exercise the real quoting and exit code path.
    if os.name == 'nt':
        launcher = root / 'fake flutter.cmd'
        launcher.write_text('@echo off\necho arg:%~1\nexit /b 9\n', encoding='utf-8')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            assert run([str(launcher), 'value with spaces']) == 9
        assert 'arg:value with spaces' in output.getvalue()

    cli = subprocess.run([
        sys.executable, str(Path(__file__).with_name('retry_network.py')), '--', sys.executable, '-c',
        'import sys; sys.stdout.buffer.write("\\u2022 build output\\n".encode("utf-8"))',
    ], env={**os.environ, 'PYTHONIOENCODING': 'cp949'}, capture_output=True)
    assert cli.returncode == 0, cli.stderr
    assert cli.stdout.decode('utf-8').splitlines() == ['\u2022 build output']

for message in [
    'HTTP Error 429: Too Many Requests', 'HTTP/2 503', 'HTTP 504',
    'Server returned HTTP response code: 502', 'HTTP Error 500', 'Read timed out',
    'java.net.SocketTimeoutException: timeout', 'Connection reset by peer',
    'urllib.error.URLError: <urlopen error timed out>',
]:
    assert TRANSIENT.search(message), message
for message in ['HTTP Error 401', 'HTTP 403', 'HTTP 404', 'Gradle task failed with exit code 1']:
    assert not TRANSIENT.search(message), message
for message in [
    'e: file:///project/MainActivity.kt:12:3 Unresolved reference',
    'app/Main.java:4: error: cannot find symbol',
    'file.cpp(23): error C2039: missing member',
    'Failed to read key release from store', 'Keystore file release.jks not found',
    'SHA256 verification failed: dependency.zip', 'checksum mismatch',
    'PKIX path building failed', 'certificate verify failed',
]:
    assert PERMANENT.search(message), message
print('Temporary download recovery, retry limit, cancellation and permanent failure checks passed')
