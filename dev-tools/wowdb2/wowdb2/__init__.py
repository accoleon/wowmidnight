"""wowdb2 - the project's client-data (DB2/WDC5) reader.

One reader for the client's DB2 files, owned by this repository, so a question
about client data extends this tool instead of adding another minimal reader.
Layouts in `tables.py` are generated from TrinityCore's own metadata by
`dev-tools/wowdb2/gen_tables.py`; every file is validated against its layout
before a record is decoded (see `wdc5.WDC5File._validate`).

    import wowdb2

    item_effect = wowdb2.open_table("ItemEffect")           # data/dbc/enUS
    row = item_effect.by_id[70123]
    row["SpellID"], row["TriggerType"]

    spell_effect = wowdb2.open_table("SpellEffect")
    [record.id for record in spell_effect.find(Effect=150)]

Command line: `python3 -m wowdb2 <command>` or `dev-tools/wowdb2/wowdb2`.
"""

from .db2 import DB2, Record, conversation_line_next_id, data_dir, open_table, supported_tables
from .tables import TABLES
from .wdc5 import (COMMON_DATA, COMPRESSION_NAMES, DB2Error, DB2LayoutError, IMMEDIATE, NONE,
                   PALLET, PALLET_ARRAY, SIGNED_IMMEDIATE, WDC5File, open_file)

__all__ = [
    "DB2", "Record", "WDC5File", "TABLES", "open_table", "open_file", "data_dir",
    "supported_tables", "conversation_line_next_id", "DB2Error", "DB2LayoutError", "COMPRESSION_NAMES",
    "NONE", "IMMEDIATE", "COMMON_DATA", "PALLET", "PALLET_ARRAY", "SIGNED_IMMEDIATE",
]
