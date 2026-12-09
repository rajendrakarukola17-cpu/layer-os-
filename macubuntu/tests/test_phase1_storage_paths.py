"""Storage-path regression tests; all homes and SQLite files are temporary.

These tests document selected ownership boundaries, not a complete inventory or
an authorization to migrate user databases.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys


def run_fixture(tmp_path: Path, script: str) -> dict:
    home = tmp_path / "home"
    target = tmp_path / "target home"
    runtime = tmp_path / "runtime"
    home.mkdir()
    target.mkdir()
    runtime.mkdir()
    env = dict(os.environ)
    env.pop("SUDO_USER", None)
    env.update(
        HOME=str(home),
        TARGET_HOME=str(target),
        XDG_RUNTIME_DIR=str(runtime),
        DRY_RUN="1",
        CELINA_STORAGE_DIR=str(tmp_path / "separate storage"),
        CELINA_HABIT_DB=str(tmp_path / "overrides/habits-custom.db"),
        CELINA_SELFHEAL_DB=str(tmp_path / "overrides/selfheal-custom.db"),
        PYTHONDONTWRITEBYTECODE="1",
        FIXTURE_ROOT=str(tmp_path),
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=20,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)


def test_distinct_memory_stores_are_not_merged_by_checkpoint(tmp_path: Path):
    result = run_fixture(
        tmp_path,
        """
import json,os,sqlite3
from pathlib import Path
from celina_pkg import config,gear0_storage
from celina_pkg.memory import MemoryDB
main = config.DB_PATH
main.parent.mkdir(parents=True, exist_ok=True)
mem = MemoryDB(db_path=main)
mem.set_fact('which_store', 'main')
mem.close()
legacy = gear0_storage.SHARED_DIR / 'memory.db'
legacy.parent.mkdir(parents=True, exist_ok=True)
with sqlite3.connect(legacy) as db:
    db.execute('create table legacy_marker (value text)')
    db.execute("insert into legacy_marker values ('separate')")
cp = Path(gear0_storage.create_checkpoint('fixture'))
with sqlite3.connect(cp / 'memory.db') as db:
    marker = db.execute('select value from legacy_marker').fetchone()[0]
with sqlite3.connect(legacy) as db:
    original = db.execute('select value from legacy_marker').fetchone()[0]
mem = MemoryDB(db_path=main)
facts, _ = mem.recall_relevant('which_store', max_facts=5)
mem.close()
print(json.dumps({'main':str(main),'legacy':str(legacy),'marker':marker,'original':original,'facts':facts}))
""",
    )
    assert result["main"] == str(tmp_path / "target home/.local/share/celina/memory.db")
    assert result["legacy"] == str(tmp_path / "separate storage/shared/memory.db")
    assert result["main"] != result["legacy"]
    assert result["marker"] == result["original"] == "separate"
    assert any("main" in str(item) for item in result["facts"])


def test_explicit_memory_and_plugin_overrides_remain_distinct(tmp_path: Path):
    result = run_fixture(
        tmp_path,
        """
import json,os
from pathlib import Path
from celina_pkg import config
from celina_pkg.memory import MemoryDB
from celina_pkg.plugins import habit_engine,self_heal
root = Path(os.environ['FIXTURE_ROOT'])
custom = root / 'overrides/caller-memory.db'
custom.parent.mkdir(parents=True)
mem = MemoryDB(db_path=custom)
mem.set_fact('explicit_path', 'kept')
mem.close()
habit_engine.log_command('fixture')
self_heal.SelfHealingFallback()
print(json.dumps({'custom':str(custom), 'default':str(config.DB_PATH),
'habit':str(habit_engine._DB_PATH), 'selfheal':str(self_heal._DB_PATH)}))
""",
    )
    assert Path(result["custom"]).is_file()
    assert not Path(result["default"]).exists()
    assert Path(result["habit"]) == tmp_path / "overrides/habits-custom.db"
    assert Path(result["selfheal"]) == tmp_path / "overrides/selfheal-custom.db"
    assert Path(result["habit"]).is_file() and Path(result["selfheal"]).is_file()
    assert len({result["custom"], result["habit"], result["selfheal"]}) == 3


def test_additional_store_paths_and_constructor_overrides(tmp_path: Path):
    result = run_fixture(
        tmp_path,
        """
import json, os
from pathlib import Path
root = Path(os.environ['FIXTURE_ROOT'])
os.environ['XDG_DATA_HOME'] = str(root / 'xdg-data')
os.environ['CELINA_EVENTS_FILE'] = str(root / 'custom-events.jsonl')
from celina_pkg import config, events, l0_cache, telemetry
from celina_pkg.macos_glue import FinderTagStore
from celina_pkg.memory_tiers import PriorityGraphIndex
from celina_pkg.planner.task_graph import TaskGraph
from celina_pkg.spotlight_index import SPOTLIGHT_DB_PATH
custom = root / 'overrides'
custom.mkdir()
trace = telemetry.DurableTraceStore(custom / 'trace.db')
finder = FinderTagStore(custom / 'finder.db')
priority = PriorityGraphIndex(custom / 'priority.db')
graph = TaskGraph(custom / 'tasks.db')
paths = {'trace': str(trace.db_path), 'finder': str(finder.db_path),
         'priority': str(priority.db_path), 'tasks': str(graph.db_path),
         'target_base': str(config.BASE_DIR), 'spotlight': str(SPOTLIGHT_DB_PATH),
         'exact_cache': str(l0_cache._default_l0_db()),
         'request_log': str(telemetry._default_request_log_db()),
         'events': str(events.event_path())}
trace.close()
finder.close()
priority.close()
graph.close()
print(json.dumps(paths))
""",
    )
    assert result["target_base"] == str(tmp_path / "target home/.local/share/celina")
    assert result["spotlight"] == str(
        tmp_path / "target home/.local/share/celina/spotlight_index.db"
    )
    assert result["exact_cache"] == str(tmp_path / "xdg-data/celina/cache/l0_exact.db")
    assert result["request_log"] == str(tmp_path / "xdg-data/celina/telemetry/request_log.db")
    assert result["events"] == str(tmp_path / "custom-events.jsonl")
    for key, filename in [
        ("trace", "trace.db"),
        ("finder", "finder.db"),
        ("priority", "priority.db"),
        ("tasks", "tasks.db"),
    ]:
        assert Path(result[key]) == tmp_path / "overrides" / filename
        assert Path(result[key]).is_file()
    assert not (tmp_path / "target home/.local/share/celina/traces.db").exists()
