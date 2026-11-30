"""Retry a CI command only for temporary download failures; keep its build cache."""
import os
import re
import shutil
import subprocess
import sys
import time


# ponytail: CLI errors are text; extend these patterns for newly observed transport diagnostics.
TRANSIENT = re.compile(
    r'\b(?:HTTP(?: Error|/\d(?:\.\d)?)?|(?:status|response)\s*code)\s*[:=]?\s*'
    r'(?:408|429|500|502|503|504)\b|'
    r'\b(?:connect(?:ion)?|read|socket) timed out\b|'
    r'\b(?:SocketTimeoutException|ConnectTimeoutException|ReadTimeoutException)\b|'
    r'\b(?:connection reset by peer|temporary failure in name resolution|'
    r'remote end closed connection without response|urlopen error timed out)\b',
    re.IGNORECASE,
)
PERMANENT = re.compile(
    r'\.(?:dart|java|kt|kts|c|cc|cpp|h|m|mm|swift):\d+(?::\d+)?:\s*(?:fatal )?error:|'
    r'^\s*e:\s+.*\.kts?(?::\d+|\()|\berror (?:C\d{4}|LNK\d{4}):|'
    r'\bcompilation (?:error|failed)\b|'
    r'\b(?:failed to read key|cannot recover key|keystore was tampered)\b|'
    r'\bkeystore\b.*\b(?:not found|incorrect)\b|'
    r'\bsigningconfig\b.*\bmissing\b|'
    r'\b(?:SHA\d*|MD5|checksum|signature)\b.*\b(?:verification failed|mismatch|invalid)\b|'
    r'certificate verify failed|PKIX path building failed|unable to find valid certification path',
    re.IGNORECASE | re.MULTILINE,
)


def launch_command(command):
    executable = shutil.which(command[0]) or command[0]
    if os.name == 'nt' and executable.lower().endswith(('.bat', '.cmd')):
        # Flutter and sdkmanager are batch files on Windows. Keep CI arguments
        # literal in PowerShell instead of interpolating them into a cmd string.
        quoted = ' '.join("'" + arg.replace("'", "''") + "'" for arg in [executable, *command[1:]])
        return [shutil.which('pwsh') or 'powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                "$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); & "
                + quoted + '; exit $LASTEXITCODE']
    return [executable, *command[1:]]


def run(command, delays=(60, 120)):
    for attempt in range(len(delays) + 1):
        transient = permanent = False
        with subprocess.Popen(launch_command(command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding='utf-8', errors='replace',
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
            for line in process.stdout:
                sys.stdout.write(line)
                sys.stdout.flush()
                transient |= bool(TRANSIENT.search(line))
                permanent |= bool(PERMANENT.search(line))
            code = process.wait()
        # Never turn a cancellation, compiler, signing or integrity error into a retry.
        if code == 0 or code < 0 or code in (130, 137, 143) or permanent or not transient:
            return code if code >= 0 else 128 - code
        if attempt == len(delays):
            print(f'::error::Temporary download failure persisted after {attempt + 1} attempts.', flush=True)
            return code
        delay = delays[attempt]
        print(f'::warning::Temporary download failure; retry {attempt + 2}/{len(delays) + 1} '
              f'in {delay} seconds. Existing build cache is retained.', flush=True)
        time.sleep(delay)


if __name__ == '__main__':
    # Windows consoles can default to cp949; compiler output includes Unicode.
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    command = sys.argv[1:]
    if command[:1] == ['--']:
        command = command[1:]
    if not command:
        raise SystemExit('Usage: retry_network.py [--] COMMAND [ARG ...]')
    raise SystemExit(run(command))
