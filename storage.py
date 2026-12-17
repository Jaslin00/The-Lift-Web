"""Select one per-user database across releases and take consistent SQLite snapshots."""
import argparse
from contextlib import closing
from datetime import date
import os
from pathlib import Path
import sqlite3
import tempfile

def database_path():
    if os.environ.get("FAIRTAXI_DB"):
        return Path(os.environ["FAIRTAXI_DB"]).expanduser().resolve()
    base = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home()/".local"/"share")
    return base/"FairTaxi"/"fairtaxi.sqlite3"

def snapshot(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        staging = Path(temp.name)
    try:
        uri = source.resolve().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as original, closing(sqlite3.connect(staging)) as copy:
            original.backup(copy)
            for table, fields in {"accounts":{"id","role","digest"}, "posts":{"owner","kind","data"}, "offers":{"leg","rider","quote"}}.items():
                if not fields <= {r[1] for r in copy.execute(f"PRAGMA table_info({table})")}:
                    raise ValueError("Select a Fair Taxi v7 database containing your accounts and trips.")
            if copy.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
                raise ValueError("Database integrity check failed.")
        os.link(staging, target)  # Publish the validated copy only if the destination is still absent.
    finally:
        staging.unlink(missing_ok=True)

def prepare(source=None):
    target=database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if source is not None:
        if target.exists():
            raise ValueError(f"Existing database preserved at {target}. Import requires an unused destination.")
        snapshot(Path(source),target)
    if target.exists():
        backup=target.parent/"backups"/f"{target.name}.{date.today().isoformat()}.bak"
        if not backup.exists():
            try:
                snapshot(target,backup)
            except FileExistsError:
                pass
    return target

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--import-from",type=Path)
    parser.add_argument("--startup",action="store_true")
    args=parser.parse_args()
    target=database_path()
    source=args.import_from
    if args.startup and not target.exists() and not source and not os.environ.get("FAIRTAXI_DB"):
        local=Path(__file__).with_name("fairtaxi.sqlite3")
        if local.is_file():
            source=local
        else:
            choice=input("First setup: paste the full path to your existing fairtaxi.sqlite3, or type NEW for an empty pilot: ").strip().strip('"')
            if choice.upper()!="NEW":
                if not Path(choice).is_file():
                    parser.exit(1,"File not found. Start again with the path to your existing database.\n")
                source=Path(choice)
    try:
        print("Fair Taxi database:",prepare(source))
    except (OSError,sqlite3.Error,ValueError) as exc:
        parser.exit(1,f"Database setup stopped: {exc}\n")

if __name__=="__main__":
    main()
