"""
FTP Deploy Script — Upload Kirby project to Aruba shared hosting.
Excludes dev-only files (.git, .claude, .planning, .env, node_modules, etc.)
Credenziali FTP lette dal .env (HOST, FTP_USER, FTP_PW).
Uso: python deploy-ftp.py [--prova]   (--prova: si ferma prima della connessione)
"""

import ftplib
import os
import sys
import time

LOCAL_ROOT = os.path.dirname(os.path.abspath(__file__))


def load_env(path):
    """Legge le variabili dal .env (cifrato con git-crypt nel repo)."""
    env = {}
    if not os.path.exists(path):
        return env
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


# Config: host, utente e password FTP solo dal .env (mai scritti qui)
_env = load_env(os.path.join(LOCAL_ROOT, '.env'))
FTP_HOST = _env.get('HOST', '')
FTP_USER = _env.get('FTP_USER', '')
FTP_PASS = _env.get('FTP_PW', '')
REMOTE_ROOT = "/www.avvocatozanin.it"

# Directories and files to EXCLUDE from upload
EXCLUDE_DIRS = {
    '.git', '.claude', '.planning', 'node_modules', '__pycache__',
    '.vscode', '.idea', '_WP',
}

EXCLUDE_FILES = {
    '.env', '.gitignore', '.gitattributes', 'CLAUDE.md',
    'deploy-ftp.py', '.DS_Store', 'Thumbs.db',
}

# Stats
stats = {'dirs': 0, 'files': 0, 'errors': 0, 'skipped': 0, 'bytes': 0}


def should_exclude(name, is_dir=False):
    if is_dir:
        return name in EXCLUDE_DIRS
    return name in EXCLUDE_FILES


def ensure_remote_dir(ftp, path):
    """Create remote directory tree if it doesn't exist."""
    dirs = path.strip('/').split('/')
    current = ''
    for d in dirs:
        current += '/' + d
        try:
            ftp.cwd(current)
        except ftplib.error_perm:
            try:
                ftp.mkd(current)
                stats['dirs'] += 1
            except ftplib.error_perm:
                pass


def upload_file(ftp, local_path, remote_path):
    """Upload a single file."""
    size = os.path.getsize(local_path)
    try:
        with open(local_path, 'rb') as f:
            ftp.storbinary(f'STOR {remote_path}', f)
        stats['files'] += 1
        stats['bytes'] += size
        return True
    except Exception as e:
        print(f"  ERROR: {remote_path} — {e}")
        stats['errors'] += 1
        return False


def upload_directory(ftp, local_dir, remote_dir):
    """Recursively upload a directory."""
    ensure_remote_dir(ftp, remote_dir)

    for entry in sorted(os.listdir(local_dir)):
        local_path = os.path.join(local_dir, entry)
        remote_path = remote_dir + '/' + entry

        if os.path.isdir(local_path):
            if should_exclude(entry, is_dir=True):
                stats['skipped'] += 1
                continue
            upload_directory(ftp, local_path, remote_path)
        else:
            if should_exclude(entry, is_dir=False):
                stats['skipped'] += 1
                continue
            # Show progress
            rel = os.path.relpath(local_path, LOCAL_ROOT)
            size_kb = os.path.getsize(local_path) / 1024
            print(f"  [{stats['files']+1:>4}] {rel} ({size_kb:.0f}KB)")
            upload_file(ftp, local_path, remote_path)


def main():
    dry_run = '--prova' in sys.argv
    missing = [n for n, v in (('HOST', FTP_HOST), ('FTP_USER', FTP_USER), ('FTP_PW', FTP_PASS)) if not v]
    if missing:
        print(f"ERRORE: mancano nel .env: {', '.join(missing)} (repo sbloccata con git-crypt?)")
        sys.exit(1)

    print(f"=== FTP Deploy to {FTP_HOST} ===")
    print(f"Local:  {LOCAL_ROOT}")
    print(f"Remote: {REMOTE_ROOT}")
    print()

    # Count files first
    total = 0
    for root, dirs, files in os.walk(LOCAL_ROOT):
        dirs[:] = [d for d in dirs if not should_exclude(d, is_dir=True)]
        for f in files:
            if not should_exclude(f, is_dir=False):
                total += 1
    print(f"Files to upload: {total}")
    print()

    if dry_run:
        print(f"Prova: utente {FTP_USER}, password letta dal .env ({len(FTP_PASS)} caratteri).")
        print("Prova finita: nessuna connessione, nessun file caricato.")
        return

    # Connect
    print(f"Connecting to {FTP_HOST}...")
    ftp = ftplib.FTP()
    ftp.connect(FTP_HOST, 21, timeout=30)
    ftp.login(FTP_USER, FTP_PASS)
    ftp.encoding = 'utf-8'
    print(f"Connected. Server: {ftp.getwelcome()}")
    print()

    start = time.time()

    # Upload
    print("Uploading...")
    upload_directory(ftp, LOCAL_ROOT, REMOTE_ROOT)

    elapsed = time.time() - start

    # Summary
    print()
    print("=" * 50)
    print(f"Done in {elapsed:.0f}s")
    print(f"  Directories created: {stats['dirs']}")
    print(f"  Files uploaded:      {stats['files']}/{total}")
    print(f"  Errors:              {stats['errors']}")
    print(f"  Skipped:             {stats['skipped']}")
    print(f"  Total size:          {stats['bytes']/1024/1024:.1f}MB")
    print("=" * 50)

    ftp.quit()

    if stats['errors'] > 0:
        sys.exit(1)


if __name__ == '__main__':
    main()
