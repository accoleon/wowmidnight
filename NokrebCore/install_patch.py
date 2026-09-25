#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
install_patch.py — установщик SQL-патчей из папки `patch` для StefalWoW.

Основан на install_updates.py, но заточен под папку patch:
  1) находит mysql.exe (рядом со скриптом > PATH > Program Files);
  2) читает подключения из worldserver.conf рядом со скриптом;
  3) сканирует папку patch (по умолчанию <скрипт>/patch) рекурсивно;
  4) целевая БД: USE в файле > имя первой подпапки
     (auth/world/characters/hotfixes; FSB -> отдельная база followship)
     > суффикс имени (_world.sql, ...);
  5) FSB-бутстрап: patch/FSB/create_mysql.sql (пользователь + база followship)
     выполняется первым, patch/FSB/followship_database.sql — вторым;
  6) применяет ТОЛЬКО неприменённое (журнал patch/installed_patches.json
     + таблица `updates` в БД; повторный запуск безопасен);
  7) печатает отчёт по базам.

Запуск (при остановленном worldserver):
    python install_patch.py --dry-run     # только план
    python install_patch.py               # установка
    python install_patch.py --patch-root E:\\Stefal\\_revan\\patch

Журнал установленных патчей: <patch-root>/installed_patches.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

# ----------------------------------------------------------------------------
# Настройки
# ----------------------------------------------------------------------------

DEFAULT_PATCH_ROOT = SCRIPT_DIR / "patch"
COMPANION_FILENAME = "installed_patches.json"

# Базы, не описанные в worldserver.conf — берём хост/логин из characters-DSN
FOLLOWSHIP_DB = "followship"
NPCBOT_DB = "npcbot"
PLAYERBOT_DB = "playerbot"

DEFAULT_DSN = {
    "auth":       ("127.0.0.1", 3306, "root", "admin", "auth"),
    "world":      ("127.0.0.1", 3306, "root", "admin", "world"),
    "characters": ("127.0.0.1", 3306, "root", "admin", "characters"),
    "hotfixes":   ("127.0.0.1", 3306, "root", "admin", "hotfixes"),
    NPCBOT_DB:    ("127.0.0.1", 3306, "root", "admin", NPCBOT_DB),
    PLAYERBOT_DB: ("127.0.0.1", 3306, "root", "admin", PLAYERBOT_DB),
}

CONF_KEYS = {
    "LoginDatabaseInfo":     "auth",
    "WorldDatabaseInfo":     "world",
    "CharacterDatabaseInfo": "characters",
    "HotfixDatabaseInfo":    "hotfixes",
}

# Порядок применения: сначала бутстрап FSB, потом основные базы, затем bot-DB
DB_ORDER = ["followship", "auth", "world", "characters", "hotfixes",
            NPCBOT_DB, PLAYERBOT_DB]

DB_ALIASES = {
    "auth": "auth", "realmd": "auth",
    "world": "world",
    "characters": "characters", "character": "characters",
    "hotfixes": "hotfixes",
    "followship": FOLLOWSHIP_DB, "fsb": FOLLOWSHIP_DB,
    "npcbot": NPCBOT_DB,
    "playerbot": PLAYERBOT_DB,
}

# Первая подпапка в patch -> БД
FOLDER_DB = {
    "auth": "auth", "world": "world",
    "characters": "characters", "hotfixes": "hotfixes",
    "fsb": FOLLOWSHIP_DB,
    "npcbot": NPCBOT_DB,
    "playerbot": PLAYERBOT_DB,
}

# Суффикс имени файла -> БД (fallback, если папка не распознана)
FILE_SUFFIX_DB = (
    ("_characters", "characters"),
    ("_hotfixes", "hotfixes"),
    ("_world", "world"),
    ("_character", "characters"),
    ("_auth", "auth"),
    ("_realmd", "auth"),
    ("_followship", FOLLOWSHIP_DB),
    ("_fsb", FOLLOWSHIP_DB),
    ("_npcbot", NPCBOT_DB),
    ("_playerbot", PLAYERBOT_DB),
)

# Файлы с такими словами в имени применяются раньше остальных в своей базе
PRIORITY_WORDS = ("create", "base", "setup", "schema", "database")

# Подпапки patch/* — применяются ПОСЛЕ всего остального в своей базе
LATE_FOLDER_WORDS = ("high_priority", "high_prority")

DDL_UPDATES = """
CREATE TABLE IF NOT EXISTS `updates` (
  `name`      VARCHAR(200) NOT NULL,
  `hash`      CHAR(40) NOT NULL DEFAULT '',
  `state`     ENUM('RELEASED','ARCHIVED') NOT NULL DEFAULT 'RELEASED',
  `timestamp` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `speed`     INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
"""

RE_USE = re.compile(r"^\s*USE\s+`?([A-Za-z0-9_]+)`?\s*;", re.I | re.M)
RE_QUALIFIED_DB = re.compile(
    r"\b(auth|world|characters|hotfixes|followship|npcbot|playerbot)\."
    r"`?([A-Za-z0-9_]+)`?", re.I)
RE_CREATE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?([A-Za-z0-9_]+)`?", re.I)

# Ошибки, означающие «уже существует» — для бутстрапа create_mysql.sql
RE_ALREADY = re.compile(r"error\s+(1396|1007|1050)\b|already exist", re.I)

# Ошибки «дубликат»: объект/запись уже есть (применялось раньше) —
# такой файл можно считать применённым и просто отметить в `updates`
RE_DUP = re.compile(r"error\s+106[012]\b|duplicate (column|entry|key)", re.I)


# ----------------------------------------------------------------------------
# Утилиты
# ----------------------------------------------------------------------------

def qident(s):
    return "`" + s.replace("`", "``") + "`"


def qstr(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def short_err(err, limit=4):
    lines = [l for l in err.splitlines() if l.strip()]
    if not lines:
        return "неизвестная ошибка mysql"
    return "\n           ".join(lines[:limit])


def sha1_file(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------
# MySQL-клиент
# ----------------------------------------------------------------------------

class MySqlClient:
    def __init__(self, exe, host, port, user, password, database=""):
        self.exe = str(exe)
        self.host = str(host)
        self.port = int(port)
        self.user = str(user)
        self.password = str(password)
        self.database = str(database)

    def _cmd(self, database=None):
        if database is None:
            database = self.database
        cmd = [self.exe, "-h" + self.host, "-P" + str(self.port),
               "-u" + self.user, "--default-character-set=utf8mb4",
               "--binary-mode", "--batch", "--skip-column-names"]
        if database:
            cmd.append("--database=" + database)
        return cmd

    def _env(self):
        env = os.environ.copy()
        if self.password:
            env["MYSQL_PWD"] = self.password
        return env

    def exec(self, sql, database=None):
        proc = subprocess.run(self._cmd(database) + ["-e", sql],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=self._env())
        return (proc.returncode,
                proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))

    def exec_file(self, path, database=None):
        with open(path, "rb") as f:
            proc = subprocess.run(self._cmd(database), stdin=f,
                                  stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=self._env())
        return (proc.returncode,
                proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))

    def scalar(self, sql, database=None):
        rc, out, _ = self.exec(sql, database)
        if rc != 0:
            return None
        out = out.strip()
        return out if out else None


def find_mysql(explicit):
    cands = []
    if explicit:
        cands.append(Path(explicit))
    cands += [
        SCRIPT_DIR / "mysql.exe",
        SCRIPT_DIR / "bin" / "mysql.exe",
        SCRIPT_DIR / "mysql" / "bin" / "mysql.exe",
    ]
    w = shutil.which("mysql") or shutil.which("mysql.exe")
    if w:
        cands.append(Path(w))
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    for v in ("MySQL Server 8.4", "MySQL Server 8.0", "MySQL Server 5.7"):
        cands.append(Path(pf) / "MySQL" / v / "bin" / "mysql.exe")
    cands += [Path(r"C:\xampp\mysql\bin\mysql.exe"),
              Path(r"C:\MySQL\bin\mysql.exe")]
    for c in cands:
        if c.is_file():
            return c
    return None


def parse_worldserver_conf(path):
    if not path.is_file():
        return None
    result = {}
    rx = re.compile(r'^\s*(\w+)\s*=\s*"([^"]*)"')
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        m = rx.match(line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if key not in CONF_KEYS or not val:
            continue
        parts = val.split(";")
        if len(parts) < 5:
            continue
        try:
            port = int(parts[1])
        except ValueError:
            port = 3306
        result[CONF_KEYS[key]] = (parts[0], port, parts[2],
                                  ";".join(parts[3:-1]), parts[-1])
    return result or None


# ----------------------------------------------------------------------------
# Сбор SQL-файлов
# ----------------------------------------------------------------------------

class PatchFile:
    __slots__ = ("path", "relp", "name", "sha1", "db", "dbs", "tables",
                 "no_db", "multi_db")

    def __init__(self, path, relp, name, sha1, db, tables, dbs=None,
                 no_db=False, multi_db=False):
        self.path = path
        self.relp = relp
        self.name = name
        self.sha1 = sha1
        self.db = db
        self.dbs = dbs or ([db] if db else [])
        self.tables = tables
        self.no_db = no_db   # выполнять без --database (сам создаёт базы)
        self.multi_db = multi_db  # hotfixes.* + world.* в одном файле


def iter_sql_files(root):
    for dirpath, dirnames, filenames in os.walk(str(root)):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d.lower() not in
                       ("node_modules", "__pycache__")]
        for fn in sorted(filenames):
            if fn.lower().endswith(".sql"):
                yield Path(dirpath) / fn


def qualified_dbs(text):
    found = set()
    for m in RE_QUALIFIED_DB.finditer(text):
        db = DB_ALIASES.get(m.group(1).lower())
        if db:
            found.add(db)
    return found


def pick_primary_db(dbs):
    if "world" in dbs:
        return "world"
    ordered = [d for d in DB_ORDER if d in dbs]
    return ordered[0] if ordered else sorted(dbs)[0]


def target_db(relp, text, tables):
    qdbs = qualified_dbs(text)
    if qdbs:
        primary = pick_primary_db(qdbs)
        return primary, sorted(qdbs), len(qdbs) > 1

    m = RE_USE.search(text)
    if m:
        db = DB_ALIASES.get(m.group(1).lower())
        if db:
            return db, [db], False
    parts = relp.split("/")
    if parts:
        folder = parts[0].lower()
        db = FOLDER_DB.get(folder)
        if db:
            return db, [db], False
        if folder in LATE_FOLDER_WORDS:
            return "world", ["world"], False
    fname = relp.rsplit("/", 1)[-1].lower()
    stem = fname[:-4] if fname.endswith(".sql") else fname
    for suf, db in FILE_SUFFIX_DB:
        if stem.endswith(suf):
            return db, [db], False
    if tables and all(t.lower().startswith("playerbot") for t in tables):
        return PLAYERBOT_DB, [PLAYERBOT_DB], False
    if tables and any(t.lower().startswith(
            ("creature_llm", "npchero", "npcbots", "character_llm"))
                      for t in tables):
        return NPCBOT_DB, [NPCBOT_DB], False
    return None, [], False


def collect_patch_files(root):
    result, unknown = [], []
    for p in iter_sql_files(root):
        try:
            relp = p.relative_to(root).as_posix()
        except ValueError:
            continue
        try:
            sha1 = sha1_file(p)
        except OSError:
            continue
        name = relp.rsplit("/", 1)[-1]
        try:
            text = p.read_bytes().decode("utf-8", "replace")
        except OSError:
            text = ""
        tables = RE_CREATE.findall(text)
        db, dbs, multi_db = target_db(relp, text, tables)
        # бутстрап FSB: создаёт пользователя и базу — без/default БД
        no_db = relp.lower().endswith("create_mysql.sql")
        if no_db:
            db = FOLLOWSHIP_DB
            dbs = [FOLLOWSHIP_DB]
            multi_db = False
        pf = PatchFile(p, relp, name, sha1, db, tables, dbs, no_db, multi_db)
        if db is None:
            unknown.append(pf)
        else:
            result.append(pf)

    def sort_key(f):
        low = f.name.lower()
        relp_low = f.relp.lower()
        if any("/" + w + "/" in "/" + relp_low + "/"
               or relp_low.startswith(w + "/") for w in LATE_FOLDER_WORDS):
            prio = 2   # high_priority — в конце своей базы
        elif any(w in low for w in PRIORITY_WORDS):
            prio = 0   # create/base — в начале
        else:
            prio = 1
        return (DB_ORDER.index(f.db) if f.db in DB_ORDER else 9,
                prio, f.relp.lower())

    result.sort(key=sort_key)
    return result, unknown


def is_late_file(f):
    relp_low = f.relp.lower()
    in_late_folder = any(
        relp_low.startswith(w + "/") or ("/" + w + "/") in relp_low
        for w in LATE_FOLDER_WORDS)
    return f.multi_db or in_late_folder


# ----------------------------------------------------------------------------
# Работа с БД
# ----------------------------------------------------------------------------

def db_exists(client, schema):
    v = client.scalar(
        "SELECT COUNT(*) FROM information_schema.SCHEMATA "
        "WHERE SCHEMA_NAME=" + qstr(schema) + ";", database="")
    try:
        return v is not None and int(v) > 0
    except ValueError:
        return False


def updates_table_exists(client, schema):
    v = client.scalar(
        "SELECT COUNT(*) FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=" + qstr(schema) + " AND TABLE_NAME='updates';",
        database="")
    try:
        return v is not None and int(v) > 0
    except ValueError:
        return False


def list_tables(client, schema):
    rc, out, _ = client.exec(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=" + qstr(schema) + " ORDER BY TABLE_NAME;",
        database="")
    if rc != 0:
        return []
    return [l.strip() for l in out.splitlines() if l.strip()]


def load_applied(client, schema):
    rc, out, _ = client.exec("SELECT `name`,`hash` FROM `updates`;", schema)
    if rc != 0:
        return None
    d = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            d[parts[0]] = parts[1]
    return d


class Recorder:
    """Пакетная запись применённых файлов в `updates` (быстро)."""

    def __init__(self, client, schema):
        self.client = client
        self.schema = schema
        self.pending = []
        self.ok = True
        self.full = False
        rc, out, _ = client.exec("SHOW COLUMNS FROM `updates`;", schema)
        if rc == 0:
            cols = set()
            for line in out.splitlines():
                if line.strip():
                    cols.add(line.split("\t")[0].strip())
            self.full = ("state" in cols and "speed" in cols)
        else:
            self.ok = False

    def add(self, name, sha1):
        if not self.ok:
            return
        self.pending.append((name, sha1))
        if len(self.pending) >= 200:
            self.flush()

    def flush(self):
        if not self.pending or not self.ok:
            self.pending = []
            return
        if self.full:
            rows = ",".join("(" + qstr(n) + "," + qstr(h) + ",'RELEASED',0)"
                            for n, h in self.pending)
            sql = ("INSERT INTO `updates` (`name`,`hash`,`state`,`speed`) "
                   "VALUES " + rows +
                   " ON DUPLICATE KEY UPDATE `hash`=VALUES(`hash`),"
                   "`state`='RELEASED';")
            rc, _, _ = self.client.exec(sql, self.schema)
            if rc == 0:
                self.pending = []
                return
        rows = ",".join("(" + qstr(n) + "," + qstr(h) + ")"
                        for n, h in self.pending)
        rc, _, _ = self.client.exec(
            "INSERT INTO `updates` (`name`,`hash`) VALUES " + rows +
            " ON DUPLICATE KEY UPDATE `hash`=VALUES(`hash`);", self.schema)
        self.pending = []
        if rc != 0:
            self.ok = False
            print("  (!) не удалось писать в `updates` — повторный запуск "
                  "может переприменить файлы")


class PatchCompanion:
    """Локальный журнал установленных патчей (installed_patches.json)."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = {"version": 1, "patches": {}}
        self.dirty = False
        self.load()

    def load(self):
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print("  (!) не удалось прочитать %s: %s — новый журнал"
                  % (self.path, exc))
            return
        if isinstance(raw, dict) and isinstance(raw.get("patches"), dict):
            self.data = raw

    def count(self):
        return len(self.data.get("patches", {}))

    def check(self, relp, sha1):
        entry = self.data.get("patches", {}).get(relp)
        if not entry:
            return None
        if entry.get("sha1") == sha1:
            return "ok"
        return "outdated"

    def mark(self, patch_file):
        self.data.setdefault("patches", {})[patch_file.relp] = {
            "name": patch_file.name,
            "sha1": patch_file.sha1,
            "dbs": patch_file.dbs,
            "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        self.dirty = True

    def save(self):
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.data, ensure_ascii=False, indent=2) + "\n"
        self.path.write_text(text, encoding="utf-8")
        self.dirty = False


def ensure_companion_template(path):
    p = Path(path)
    if p.is_file():
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    template = {
        "version": 1,
        "comment": "Журнал install_patch.py. Не редактировать sha1 вручную.",
        "patches": {},
    }
    p.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------

def parse_args():
    ap = argparse.ArgumentParser(
        description="Установка SQL-патчей из папки patch (повторный запуск "
                    "безопасен).")
    ap.add_argument("--mysql", help="путь к mysql.exe (по умолчанию рядом со скриптом)")
    ap.add_argument("--conf", default=str(SCRIPT_DIR / "worldserver.conf"))
    ap.add_argument("--patch-root", default=str(DEFAULT_PATCH_ROOT),
                    help="папка с патчами (по умолчанию <скрипт>/patch)")
    ap.add_argument("--companion", default="",
                    help="журнал установленных патчей "
                         "(по умолчанию <patch-root>/installed_patches.json)")
    ap.add_argument("--force", action="store_true",
                    help="переприменять изменившиеся файлы")
    ap.add_argument("--dry-run", action="store_true", help="только показать план")
    return ap.parse_args()


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    args = parse_args()
    patch_root = Path(args.patch_root)
    companion_path = (Path(args.companion) if args.companion
                      else patch_root / COMPANION_FILENAME)

    print("=" * 72)
    print(" StefalWoW — установка патчей из %s" % patch_root)
    print(" Журнал    : %s" % companion_path)
    print(" Рекомендуется запускать при остановленном worldserver")
    print("=" * 72)
    if args.dry_run:
        print("[DRY-RUN] Изменения в базу не вносятся.\n")

    if not patch_root.is_dir():
        print("\nОШИБКА: папка патчей не найдена: %s" % patch_root)
        return 2

    if not args.dry_run:
        ensure_companion_template(companion_path)
    companion = PatchCompanion(companion_path)
    if companion.count():
        print("в журнале: %d установленных патчей" % companion.count())

    # 1) mysql.exe -----------------------------------------------------------
    mysql_exe = find_mysql(args.mysql)
    if not mysql_exe:
        print("\nОШИБКА: mysql.exe не найден. Положите рядом со скриптом или:")
        print('  python install_patch.py --mysql "C:\\...\\mysql.exe"')
        return 2
    print("mysql.exe : %s" % mysql_exe)

    # 2) worldserver.conf ----------------------------------------------------
    conf_path = Path(args.conf)
    dsns = dict(DEFAULT_DSN)
    parsed = parse_worldserver_conf(conf_path)
    if parsed:
        dsns.update(parsed)
        print("конфиг    : %s (подключения взяты из него)" % conf_path)
    else:
        print("конфиг    : %s не найден/без DSN — значения по умолчанию" % conf_path)

    # followship: тот же сервер/логин, что и auth, база followship
    ah, ap_, au, pw, _ = dsns["auth"]
    dsns[FOLLOWSHIP_DB] = (ah, ap_, au, pw, FOLLOWSHIP_DB)
    # npcbot / playerbot: тот же сервер/логин, что и characters
    ch, cp_, cu, cpw, _ = dsns["characters"]
    dsns[NPCBOT_DB] = (ch, cp_, cu, cpw, NPCBOT_DB)
    dsns[PLAYERBOT_DB] = (ch, cp_, cu, cpw, PLAYERBOT_DB)

    clients = {db: MySqlClient(mysql_exe, *dsns[db]) for db in DB_ORDER}
    real = {db: dsns[db][4] for db in DB_ORDER}

    # 3) проверка соединения -------------------------------------------------
    ver = clients["auth"].scalar("SELECT VERSION();", database="")
    if not ver:
        print("\nОШИБКА: не удалось подключиться к MySQL (%s:%s, user=%s)."
              % (dsns["auth"][0], dsns["auth"][1], dsns["auth"][2]))
        return 2
    print("сервер    : MySQL %s\n" % ver)

    # 4) скан файлов патчей --------------------------------------------------
    print("Сканирую %s ..." % patch_root)
    t0 = time.time()
    files, unknown = collect_patch_files(patch_root)
    print("Найдено SQL-файлов: %d (%.1f с)" % (len(files), time.time() - t0))
    if unknown:
        print("Не удалось определить БД (будут пропущены): %d" % len(unknown))
        for f in unknown[:15]:
            print("  ? %s" % f.relp)

    by_db = {}
    late_files = []
    for f in files:
        if is_late_file(f):
            late_files.append(f)
        else:
            by_db.setdefault(f.db, []).append(f)
    late_files.sort(key=lambda f: (DB_ORDER.index(f.db) if f.db in DB_ORDER else 9,
                                   f.relp.lower()))
    for db in DB_ORDER:
        if by_db.get(db):
            print("  %-10s -> %s: %d файлов" % (db, real[db], len(by_db[db])))

    if not files:
        print("\nНет SQL-файлов для применения. Готово.")
        return 0

    # 5) базы: создать отсутствующие основные -------------------------------
    for db in DB_ORDER:
        schema = real[db]
        if db_exists(clients[db], schema):
            continue
        if args.dry_run:
            print("[%s] база %s: будет создана" % (db.ljust(10), schema))
            continue
        rc, _, err = clients[db].exec(
            "CREATE DATABASE IF NOT EXISTS " + qident(schema) +
            " CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;", database="")
        if rc != 0:
            print("[%s] ОШИБКА создания базы %s: %s"
                  % (db, schema, short_err(err)))
            return 2
        print("[%s] база %s: создана" % (db.ljust(10), schema))

    # 6) бутстрап FSB (create_mysql.sql: пользователь + база followship) -----
    bootstraps = [f for f in by_db.get(FOLLOWSHIP_DB, []) if f.no_db]
    applied_names = {}   # name -> sha1, отмечается в followship.updates позже
    for f in bootstraps:
        if args.dry_run:
            print("  + %s (бутстрап: пользователь/база followship)" % f.name)
            applied_names[f.name] = f.sha1
            continue
        if updates_table_exists(clients[FOLLOWSHIP_DB], real[FOLLOWSHIP_DB]):
            applied = load_applied(clients[FOLLOWSHIP_DB], real[FOLLOWSHIP_DB])
            if applied is not None and f.name in applied:
                print("  = %s (бутстрап уже применён)" % f.name)
                continue
        rc, _, err = clients[FOLLOWSHIP_DB].exec_file(f.path, database="")
        if rc == 0 or RE_ALREADY.search(err):
            print("  + %s (бутстрап%s)" % (f.name,
                  ", уже существовал" if rc != 0 else ""))
            applied_names[f.name] = f.sha1
        else:
            print("  ! %s\n           %s" % (f.name, short_err(err)))

    # 7) применение по базам -------------------------------------------------
    states = {}
    totals = {db: {"applied": 0, "skipped": 0, "marked": 0, "outdated": 0,
                   "errors": 0} for db in DB_ORDER}

    def get_state(db):
        if db in states:
            return states[db]
        client, schema = clients[db], real[db]
        track = updates_table_exists(client, schema)
        # для основных баз гарантируем таблицу `updates`
        # (followship — НЕ трогаем: её схема создаёт свою `updates`)
        if not track and db != FOLLOWSHIP_DB and not args.dry_run:
            client.exec(DDL_UPDATES, schema)
            track = updates_table_exists(client, schema)
        if track and not args.dry_run:
            applied = load_applied(client, schema) or {}
            rec = Recorder(client, schema)
        else:
            applied, rec = {}, None
            if not track and db == FOLLOWSHIP_DB:
                print("  (%s: схемы ещё нет — контроль по существованию таблиц)"
                      % schema)
        tables = set(list_tables(client, schema))
        states[db] = {"applied": applied, "rec": rec, "tables": tables,
                      "track": track, "pending": []}
        return states[db]

    def record(db, st, name, sha1):
        st["applied"][name] = sha1
        if st["rec"]:
            st["rec"].add(name, sha1)
        else:
            st["pending"].append((name, sha1))

    def record_all(f):
        for db_name in f.dbs:
            record(db_name, get_state(db_name), f.name, f.sha1)
        if not args.dry_run:
            companion.mark(f)

    def exec_target_db(f):
        if f.no_db or f.multi_db:
            return ""
        return real[f.db]

    def already_applied(f):
        cs = companion.check(f.relp, f.sha1)
        if cs == "ok":
            return "ok"
        if cs == "outdated":
            return "outdated"
        for db_name in f.dbs:
            st = get_state(db_name)
            applied = st["applied"]
            if f.name not in applied:
                return False
            if applied[f.name] != f.sha1:
                return "outdated"
        if f.dbs:
            return "ok"
        return False

    def process_file(db, f):
        st = get_state(db)
        applied = st["applied"]
        apply_state = already_applied(f)

        if apply_state == "ok":
            totals[db]["skipped"] += 1
            if companion.check(f.relp, f.sha1) is None and not args.dry_run:
                companion.mark(f)
            tag = " (multi-db)" if f.multi_db else ""
            print("  = %s (уже в журнале%s)" % (f.name, tag))
            return

        if apply_state == "outdated":
            if args.force and not args.dry_run:
                rc, _, err = clients[db].exec_file(f.path, exec_target_db(f))
                if rc == 0:
                    totals[db]["applied"] += 1
                    st["tables"].update(f.tables)
                    record_all(f)
                    print("  + %s (переприменён: файл изменился%s)"
                          % (f.name, ", multi-db" if f.multi_db else ""))
                elif RE_DUP.search(err):
                    totals[db]["marked"] += 1
                    record_all(f)
                    print("  . %s (уже применён ранее: дубликат — отмечено)"
                          % f.name)
                else:
                    totals[db]["errors"] += 1
                    print("  ! %s\n           %s" % (f.name, short_err(err)))
            else:
                totals[db]["outdated"] += 1
                print("  ~ %s (файл изменился после установки; --force)"
                      % f.name)
            return

        # записи в updates нет — может, таблицы из файла уже существуют?
        if f.tables and st["track"] and not f.multi_db:
            missing = [t for t in f.tables if t not in st["tables"]]
            if not missing:
                totals[db]["marked"] += 1
                if not args.dry_run:
                    record_all(f)
                print("  . %s (таблицы уже существуют — отмечено)" % f.name)
                return

        if args.dry_run:
            totals[db]["applied"] += 1
            tag = " (multi-db: %s)" % ",".join(f.dbs) if f.multi_db else ""
            print("  + %s (будет применён%s)" % (f.name, tag))
            return

        rc, _, err = clients[db].exec_file(f.path, exec_target_db(f))
        if rc == 0:
            totals[db]["applied"] += 1
            st["tables"].update(f.tables)
            record_all(f)
            tag = " [multi-db: %s]" % ",".join(f.dbs) if f.multi_db else ""
            print("  + %s%s" % (f.name, tag))
        elif RE_DUP.search(err):
            totals[db]["marked"] += 1
            record_all(f)
            print("  . %s (уже применён ранее: дубликат — отмечено)" % f.name)
        else:
            totals[db]["errors"] += 1
            print("  ! %s\n           %s" % (f.name, short_err(err)))

    for db in DB_ORDER:
        flist = [f for f in by_db.get(db, []) if not f.no_db]
        if not flist:
            continue
        print("\n--- %s (%s): файлов — %d ---" % (db, real[db], len(flist)))
        for f in flist:
            process_file(db, f)
        st = states.get(db)
        if st:
            if st["rec"]:
                st["rec"].flush()
            # файлы, применённые до появления `updates` (followship) —
            # отметить, как только таблица появилась
            if st["pending"] and updates_table_exists(clients[db], real[db]):
                rec = Recorder(clients[db], real[db])
                for name, sha1 in st["pending"]:
                    rec.add(name, sha1)
                rec.flush()
                st["pending"] = []

    if late_files:
        print("\n--- late overrides (после всех баз): файлов — %d ---"
              % len(late_files))
        for f in late_files:
            process_file(f.db, f)

    # 8) итог ---------------------------------------------------------------
    print("\n" + "=" * 72)
    print(" ИТОГ")
    print("=" * 72)
    any_err = 0
    for db in DB_ORDER:
        t = totals[db]
        any_err += t["errors"]
        if not any((t["applied"], t["skipped"], t["marked"],
                    t["outdated"], t["errors"])):
            continue
        print("  %s: применено %d, отмечено %d, пропущено %d, "
              "устарело %d, ошибок %d"
              % (db.ljust(10), t["applied"], t["marked"], t["skipped"],
                 t["outdated"], t["errors"]))
    if unknown:
        print("  неопределено (пропущено): %d" % len(unknown))

    if not args.dry_run:
        companion.save()
        print("\nЖурнал обновлён: %s" % companion_path)

    print("\nГотово." if not any_err else "\nГотово С ОШИБКАМИ — см. выше.")
    return 1 if any_err else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nПрервано пользователем (Ctrl+C).")
        sys.exit(130)
