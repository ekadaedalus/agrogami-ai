"""Create the tables and import the prebuilt SYNTHETIC demo into an empty database. Safe to run again.

The demo folder comes from scripts/build_demo.py. Files are copied first and rows last, in one transaction, so an
interrupted import leaves an empty database and simply runs again.
"""
from pathlib import Path
import shutil
import sys

from sqlalchemy import Engine, create_engine, func, inspect, insert, select, text

from agrogami.api.routers.operations import OperationsBase
from agrogami.application import BackendBase, BackendRepository
from agrogami.config import Settings
from agrogami.schemas import Source
from agrogami.storage import Base, SourceRow, Store

BUNDLE = Path("/bundle")
TARGET = Path("private_data/demo")
DATABASE = "agrogami-demo.db"
TABLES = (*Base.metadata.sorted_tables, *BackendBase.metadata.sorted_tables)


class SeedError(Exception):
    """A reason that is safe to print: it never contains evidence."""


def import_rows(source: Engine, target: Engine) -> dict[str, int]:
    counts = {}
    with source.connect() as reading, target.begin() as writing:
        for payload in reading.execute(select(SourceRow.payload)).scalars():
            if not Source.model_validate_json(payload).synthetic:
                raise SeedError("the demo folder holds a record that is not marked synthetic; nothing was imported")
        for table in TABLES:
            # rowid is the order the rows were added, so an original always comes before its correction.
            rows = [dict(row) for row in reading.execute(select(table).order_by(text("rowid"))).mappings()]
            if rows:
                writing.execute(insert(table), rows)
            counts[table.name] = writing.scalar(select(func.count()).select_from(table)) or 0
            if counts[table.name] != len(rows):
                raise SeedError(f"{table.name}: row counts differ after the import; nothing was imported")
    return counts


def seed(database_url: str, bundle: Path, target: Path) -> str:
    store = Store(database_url)
    try:
        BackendRepository(store)
        OperationsBase.metadata.create_all(store.engine)
        with store.engine.connect() as connection:
            if connection.scalar(select(func.count()).select_from(SourceRow)):
                return "The database already has data. Nothing was changed."
        if not (bundle / DATABASE).is_file():
            raise SeedError(f"{DATABASE} was not found in the demo folder")
        source = create_engine(f"sqlite:///file:{(bundle / DATABASE).as_posix()}?mode=ro&immutable=1&uri=true",
                               hide_parameters=True)
        try:
            left_out = sorted(set(inspect(source).get_table_names()) - {table.name for table in TABLES})
            shutil.copytree(bundle, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.db", "*.db-*"),
                            copy_function=shutil.copyfile)
            counts = import_rows(source, store.engine)
        finally:
            source.dispose()
        lines = [f"Imported the synthetic demo into {store.engine.dialect.name}:"]
        lines += [f"  {name}: {count}" for name, count in counts.items()]
        if left_out:
            lines.append(f"Not imported, because they are not demo evidence: {', '.join(left_out)}")
        return "\n".join(lines)
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    try:
        print(seed(Settings().database_url, BUNDLE, TARGET))
    except SeedError as error:
        sys.exit(f"FAIL: {error}")
