"""WDC5 (DB2) reader, mirroring TrinityCore's own loader.

This is the *format* layer: header, sections, all five column compressions, the
string storage, the row id (index) column and the id/record-copy/parent-lookup
tables.  It mirrors

  trinitycore/src/common/DataStores/DB2FileLoader.h                 (structures)
  trinitycore/src/common/DataStores/DB2FileLoader.cpp               (behaviour)
  trinitycore/src/common/DataStores/DB2Meta.h / DB2Meta.cpp         (layout rules)

including the two very different physical layouts a WDC5 file can use:

* **regular** (`header.flags & 0x1 == 0`): fixed-size records laid out by
  `DB2ColumnMeta` bit offsets, with immediate/common-data/pallet/pallet-array
  compression, a packed-data area, an optional id table and copy table.
* **sparse** (`header.flags & 0x1 != 0`, e.g. `ItemSparse.db2`, `Spell.db2`):
  a catalog of `(FileOffset, RecordSize)` entries pointing at variable-length
  records whose fields are placed by the per-field `DB2FieldEntry` offsets.

Owner: this repository.  See dev-tools/wowdb2/README.md - extend this rather than
adding another DB2 reader.
"""

import struct

from .tables import TABLES

SIGNATURE = 0x35434457  # 'WDC5'
VERSION = 5

# DB2ColumnCompression
NONE, IMMEDIATE, COMMON_DATA, PALLET, PALLET_ARRAY, SIGNED_IMMEDIATE = range(6)
COMPRESSION_NAMES = {
    NONE: "none",
    IMMEDIATE: "immediate",
    COMMON_DATA: "common-data",
    PALLET: "pallet",
    PALLET_ARRAY: "pallet-array",
    SIGNED_IMMEDIATE: "signed-immediate",
}

_HEADER = struct.Struct("<II128s" + "I" * 9 + "Hh" + "I" * 7)
_SECTION = struct.Struct("<QIIIIIIII")
_FIELD = struct.Struct("<hH")
_COLUMN = struct.Struct("<HHII")
_CATALOG_ENTRY = struct.Struct("<IH")   # DB2CatalogEntry  { uint32 FileOffset; uint16 RecordSize }
_RECORD_COPY = struct.Struct("<II")     # DB2RecordCopy    { uint32 NewRowId; uint32 SourceRowId }
_INDEX_INFO = struct.Struct("<III")     # DB2IndexDataInfo { uint32 NumEntries; MinId; MaxId }
_INDEX_ENTRY = struct.Struct("<II")     # DB2IndexEntry    { uint32 ParentId; uint32 RecordIndex }

DUMMY_TACT_ID = 0x5452494E49545900      # 'TRINITY\0'

_UNSET = object()

# DB2FieldMeta::Type -> (byte size in a regular record, "<fmt")
_TYPE_INFO = {
    "BYTE": (1, "B"),
    "SHORT": (2, "H"),
    "INT": (4, "I"),
    "LONG": (8, "Q"),
    "FLOAT": (4, "f"),
    "STRING": (4, "I"),                 # a uint32 distance to the string
    "STRING_NOT_LOCALIZED": (4, "I"),
}
_STRINGS = ("STRING", "STRING_NOT_LOCALIZED")


class DB2Error(Exception):
    """The file cannot be read."""


class DB2LayoutError(DB2Error):
    """The file does not match the layout declared in tables.py (drift)."""


def _packed_value(record, bit_offset, bit_width):
    """Mirror DB2FileLoaderRegularImpl::RecordGetPackedValue."""
    byte_offset = bit_offset // 8
    chunk = struct.unpack("<Q", bytes(record[byte_offset:byte_offset + 8]).ljust(8, b"\0"))[0]
    bits_to_read = bit_offset & 7
    return ((chunk << (64 - bits_to_read - bit_width)) & 0xFFFFFFFFFFFFFFFF) >> (64 - bit_width)


def _sign_extend(value, bits):
    mask = 1 << (bits - 1)
    return (value ^ mask) - mask


def _narrow(value, ftype, signed):
    """Truncate a compressed 32-bit value to the declared field type.

    DB2FileLoader's `RecordGetVarInt<T>` memcpys `min(sizeof(T), 4)` bytes of the
    decoded value into a T, so a `short` or `byte` column only keeps the low bytes
    of its immediate/common/pallet value.
    """
    if ftype == "FLOAT":
        return struct.unpack("<f", struct.pack("<I", value & 0xFFFFFFFF))[0]
    if ftype == "BYTE":
        value &= 0xFF
        return value - 0x100 if signed and value >= 0x80 else value
    if ftype == "SHORT":
        value &= 0xFFFF
        return value - 0x10000 if signed and value >= 0x8000 else value
    if ftype == "LONG":
        return value & 0xFFFFFFFF
    value &= 0xFFFFFFFF
    return value - 0x100000000 if signed and value >= 0x80000000 else value


def _entries(structure, data, position, count):
    """`count` consecutive tuples of `structure`; a truncated file raises struct.error."""
    chunk = data[position:position + count * structure.size]
    if len(chunk) != count * structure.size:
        raise struct.error("%d entries of %d bytes do not fit at offset %d" % (count, structure.size, position))
    return structure.iter_unpack(chunk)


class Section(object):
    __slots__ = ("tact_id", "file_offset", "record_count", "string_table_size", "catalog_offset",
                 "id_table_size", "parent_lookup_size", "catalog_count", "copy_table_count", "known")

    def __init__(self, values):
        (self.tact_id, self.file_offset, self.record_count, self.string_table_size,
         self.catalog_offset, self.id_table_size, self.parent_lookup_size, self.catalog_count,
         self.copy_table_count) = values
        self.known = self.tact_id == 0 or self.tact_id == DUMMY_TACT_ID


class FieldEntry(object):
    __slots__ = ("unused_bits", "offset")

    def __init__(self, unused_bits, offset):
        self.unused_bits = unused_bits
        self.offset = offset


class ColumnMeta(object):
    __slots__ = ("bit_offset", "bit_size", "additional_size", "compression",
                 "immediate_bit_offset", "immediate_bit_width", "common_value",
                 "pallet_bit_offset", "pallet_bit_width", "pallet_array_size")

    def __init__(self, bit_offset, bit_size, additional_size, compression, union):
        self.bit_offset = bit_offset
        self.bit_size = bit_size
        self.additional_size = additional_size
        self.compression = compression
        a, b, c = struct.unpack("<III", union)
        self.immediate_bit_offset = a
        self.immediate_bit_width = b
        self.common_value = a
        self.pallet_bit_offset = a
        self.pallet_bit_width = b
        self.pallet_array_size = c


class WDC5File(object):
    """One DB2 file decoded with one declared layout.

    Records are indexed in *file order* (the order TrinityCore iterates them);
    rows inside an encrypted section are absent, exactly as in the server
    (`DB2FileLoaderRegularImpl::GetRawRecordData` returns nothing for them).
    """

    def __init__(self, path, layout, skip_encrypted=True):
        self.path = path
        self.layout = layout
        self.skip_encrypted = skip_encrypted
        with open(path, "rb") as handle:
            self.data = handle.read()
        self._parse_header()
        self._validate()
        self._parse_layout_sections()
        if self.sparse:
            self._read_catalog()
        else:
            self._read_tables()

    # -- header ------------------------------------------------------------

    def _parse_header(self):
        if len(self.data) < _HEADER.size:
            raise DB2Error("%s: too short to be a DB2 file" % self.path)
        values = _HEADER.unpack(self.data[:_HEADER.size])
        names = ("signature", "version", "schema", "record_count", "field_count", "record_size",
                 "string_table_size", "table_hash", "layout_hash", "min_id", "max_id", "locale",
                 "flags", "index_field", "total_field_count", "packed_data_offset",
                 "parent_lookup_count", "column_meta_size", "common_data_size", "pallet_data_size",
                 "section_count")
        header = dict(zip(names, values))
        header["schema"] = header["schema"].split(b"\0", 1)[0].decode("ascii", "replace")
        self.header = header
        if header["signature"] != SIGNATURE:
            raise DB2Error("%s: not a WDC5 file (signature %#x)" % (self.path, header["signature"]))
        if header["version"] != VERSION:
            raise DB2Error("%s: unsupported DB2 version %d" % (self.path, header["version"]))
        if header["parent_lookup_count"] > 1:
            raise DB2Error("%s: %d parent lookups, only one is allowed"
                           % (self.path, header["parent_lookup_count"]))
        self.sparse = bool(header["flags"] & 0x1)

    def _parse_layout_sections(self):
        header = self.header
        offset = _HEADER.size
        self.sections = []
        for index in range(header["section_count"]):
            chunk = self.data[offset:offset + _SECTION.size]
            if len(chunk) < _SECTION.size:
                raise DB2Error("%s: truncated section header %d" % (self.path, index))
            self.sections.append(Section(_SECTION.unpack(chunk)))
            offset += _SECTION.size
        self.field_entries = []
        for index in range(header["field_count"]):
            chunk = self.data[offset:offset + 4]
            if len(chunk) < 4:
                raise DB2Error("%s: truncated field information" % self.path)
            self.field_entries.append(FieldEntry(*_FIELD.unpack(chunk)))
            offset += 4
        # DB2FileLoader only reads the column metadata when the header declares
        # any (`if (_header.ColumnMetaSize)`); a few extracted files declare their
        # fields but ship no column metadata at all (record count 0).
        self.columns = []
        if header["column_meta_size"]:
            count = header["column_meta_size"] // 24
            if count != header["total_field_count"]:
                raise DB2Error("%s: %d column metadata entries for %d field(s)"
                               % (self.path, count, header["total_field_count"]))
            for index in range(count):
                chunk = self.data[offset:offset + 24]
                if len(chunk) < 24:
                    raise DB2Error("%s: truncated column metadata" % self.path)
                bit_offset, bit_size, additional_size, compression = _COLUMN.unpack(chunk[:12])
                self.columns.append(ColumnMeta(bit_offset, bit_size, additional_size, compression,
                                               chunk[12:24]))
                offset += 24
        self.pallets = {}
        for index, column in enumerate(self.columns):
            if column.compression != PALLET:
                continue
            count = column.additional_size // 4
            self.pallets[index] = list(struct.unpack("<%dI" % count, self.data[offset:offset + count * 4]))
            offset += count * 4
        self.pallet_arrays = {}
        for index, column in enumerate(self.columns):
            if column.compression != PALLET_ARRAY:
                continue
            count = column.additional_size // 4
            self.pallet_arrays[index] = list(struct.unpack("<%dI" % count, self.data[offset:offset + count * 4]))
            offset += count * 4
        self.common = {}
        for index, column in enumerate(self.columns):
            if column.compression != COMMON_DATA or not column.additional_size:
                continue
            count = column.additional_size // 8
            values = struct.unpack("<%dI" % (count * 2), self.data[offset:offset + count * 8])
            self.common[index] = {values[2 * k]: values[2 * k + 1] for k in range(count)}
            offset += count * 8

    # -- layout validation (the anti-drift check) --------------------------

    def _validate(self):
        """The checks DB2FileLoader::LoadHeaders performs, plus the file's own field count.

        A failure here means tables.py (or the client file) changed and the
        layouts must be regenerated with gen_tables.py.
        """
        header = self.header
        layout = self.layout
        expected = header["total_field_count"] + (
            1 if layout.parent_index_field >= header["total_field_count"] else 0)
        if expected != layout.field_count:
            raise DB2LayoutError(
                "%s: incorrect number of fields, expected %d, got %d (layout drift: regenerate "
                "dev-tools/wowdb2/wowdb2/tables.py)" % (self.path, layout.field_count, expected))
        if header["layout_hash"] != layout.layout_hash:
            raise DB2LayoutError(
                "%s: incorrect layout hash, expected 0x%08X, got 0x%08X (wrong client version or "
                "layout drift)" % (self.path, layout.layout_hash, header["layout_hash"]))
        if not self.sparse and header["field_count"] != layout.file_field_count:
            raise DB2LayoutError(
                "%s: %d file fields, layout declares %d (layout drift)"
                % (self.path, header["field_count"], layout.file_field_count))
        if self.sparse and layout.field_count != header["field_count"]:
            raise DB2Error("%s: found unsupported parent index in sparse db2" % self.path)
        if header["parent_lookup_count"] and layout.parent_index_field == -1:
            raise DB2LayoutError("%s: unexpected parent lookup" % self.path)

    # -- records -----------------------------------------------------------

    def _read_tables(self):
        """Regular layout: fixed-size records, id table, copy table, parent lookups.

        Records do not stay where the file puts them: the loader reads *every*
        section's records into one buffer in record order and then *every*
        section's string table (`DB2FileLoaderRegularImpl::LoadTableData`), and a
        string field is a distance into that buffer measured from the field itself
        (`DB2FileLoaderRegularImpl::RecordGetString`).  In the file that distance
        does not hold: a section's id and copy tables sit between its records and
        its strings, and the next section's records follow those.  `_string_regions`
        maps the buffer's string area back onto the file, so this reader can keep
        reading the strings where they are instead of copying the file around.
        """
        header = self.header
        record_size = header["record_size"]
        self._record_offsets = []
        self._record_windows = None        # the sparse layout's per-record window
        self._string_regions = []          # (buffer offset, file offset or None, size)
        self._string_area_start = record_size * header["record_count"]
        buffer_offset = self._string_area_start
        self.ids = []
        self.id_by_record = {}
        self._in_data_ids = {}             # record index -> index-column value
        self.copies = []                   # (new_id, source row id)
        self.parents_by_record = {}
        record_index = 0
        for section in self.sections:
            if section.string_table_size:
                # the loader reads records then strings, so a known section's
                # string table starts right behind its records; a skipped
                # (encrypted) section's is somewhere else in the file
                known = not (self.skip_encrypted and not section.known)
                self._string_regions.append((
                    buffer_offset,
                    section.file_offset + record_size * section.record_count if known else None,
                    section.string_table_size))
                buffer_offset += section.string_table_size
            if self.skip_encrypted and not section.known:
                self._record_offsets.extend([None] * section.record_count)
                record_index += section.record_count
                continue
            start = section.file_offset
            self._record_offsets.extend(start + row * record_size for row in range(section.record_count))
            position = start + record_size * section.record_count + section.string_table_size
            if section.id_table_size:
                count = section.id_table_size // 4
                values = list(struct.unpack("<%dI" % count, self.data[position:position + count * 4]))
                position += count * 4
                base = len(self.ids)
                # the loader repairs broken id tables (id <= MinId -> MinId + offset)
                if min(values) <= header["min_id"]:
                    values = [header["min_id"] + base + k if value <= header["min_id"] else value
                              for k, value in enumerate(values)]
                self.ids.extend(values)
                self.id_by_record.update(zip(range(base, base + count), values))
            if not self.sparse and section.copy_table_count:
                count = section.copy_table_count
                self.copies.extend(_entries(_RECORD_COPY, self.data, position, count))
                position += count * 8
            self._read_parent_lookups(section, position, record_index)
            record_index += section.record_count

    def _read_parent_lookups(self, section, position, record_index):
        for _ in range(self.header["parent_lookup_count"]):
            info = _INDEX_INFO.unpack_from(self.data, position)
            position += 12
            if not info[0]:
                continue
            entries = _entries(_INDEX_ENTRY, self.data, position, info[0])
            self.parents_by_record.update((record_index + row, parent_id) for parent_id, row in entries)
            position += info[0] * 8

    def _read_catalog(self):
        """Sparse layout: catalog of variable-length records + catalog ids.

        Sparse records carry their strings inline, so the regular layout's string
        regions (see `_read_tables`) do not exist here.
        """
        self._record_offsets = []
        self._record_windows = []
        self._string_regions = []
        self._string_area_start = 0
        self.ids = []
        self.id_by_record = {}
        self._in_data_ids = {}
        self.copies = []
        self.parents_by_record = {}
        record_index = 0
        for section in self.sections:
            position = section.catalog_offset
            count = section.catalog_count
            catalog_ids = list(struct.unpack("<%dI" % count, self.data[position:position + count * 4]))
            position += count * 4
            if section.copy_table_count:
                self.copies.extend(_entries(_RECORD_COPY, self.data, position, section.copy_table_count))
                position += section.copy_table_count * 8
            entries = list(_entries(_CATALOG_ENTRY, self.data, position, count))
            position += count * 6
            if self.skip_encrypted and not section.known:
                self._record_offsets.extend([None] * count)
                self._record_windows.extend([None] * count)
                record_index += count
                continue
            for row in range(count):
                offset, size = entries[row]
                self._record_offsets.append(offset)
                self._record_windows.append((offset, offset + size))
                self.ids.append(catalog_ids[row])
                self.id_by_record[record_index + row] = catalog_ids[row]
            self._read_parent_lookups(section, position, record_index)
            record_index += count
        self.sparse_offsets_cache = {}

    def calculate_sparse_offsets(self, record_index):
        """Per-array-element byte offsets inside one sparse record."""
        offsets = []
        position = 0
        record_offset = self._record_offsets[record_index]
        window_end = self._record_windows[record_index][1]
        for field, entry in zip(self.layout.fields, self.field_entries):
            if not field.in_file:
                offsets.append(None)
                continue
            per_element = []
            for _element in range(field.array_size):
                per_element.append(position)
                if field.type in _STRINGS:
                    end = self.data.find(b"\0", record_offset + position, window_end)
                    if end < 0:
                        raise DB2Error("%s: unterminated string in record %d"
                                       % (self.path, record_index))
                    position += end - (record_offset + position) + 1
                else:
                    position += 4 - entry.unused_bits // 8
            offsets.append(per_element)
        return offsets

    @property
    def record_count(self):
        return len(self._record_offsets)

    @property
    def records_without_id(self):
        """Rows the loader cannot see (they live in an encrypted TACT section)."""
        return sum(1 for offset in self._record_offsets if offset is None)

    def iter_records(self):
        """Record indices that are actually present (encrypted sections are absent)."""
        for index, offset in enumerate(self._record_offsets):
            if offset is not None:
                yield index

    def has_record(self, index):
        return 0 <= index < len(self._record_offsets) and self._record_offsets[index] is not None

    def record_bytes(self, index):
        if not self.has_record(index):
            raise DB2Error("%s: record %d is not present (encrypted section?)" % (self.path, index))
        offset = self._record_offsets[index]
        if self.sparse:
            return self.data[offset:self._record_windows[index][1]]
        return self.data[offset:offset + self.header["record_size"]]

    def record_id(self, index):
        """The row key of record `index`.

        A file either stores the id column (the layout's `index_field`, always
        uncompressed/immediate - DB2FileLoader validates that) or leaves it out
        and provides an id table.  Mirrors DB2FileLoaderRegularImpl::RecordGetId.
        """
        layout = self.layout
        if layout.index_field != -1 and layout.index_field < layout.file_field_count:
            cached = self._in_data_ids.get(index, _UNSET)
            if cached is _UNSET:
                field = layout.fields[layout.index_field]
                if field.type in _STRINGS:
                    cached = self.string(index, layout.index_field, 0)
                else:
                    cached = self.value(index, layout.index_field, 0, field.type, field.signed)
                self._in_data_ids[index] = cached
            return cached
        return self.id_by_record.get(index)

    def parent_id(self, index):
        return self.parents_by_record.get(index)

    # -- field access ------------------------------------------------------

    def field_offset(self, field, array_index=0):
        """Byte offset of a field inside a regular record (uncompressed fields)."""
        column = self.columns[field]
        return column.bit_offset // 8 + array_index * 4

    def value(self, record_index, field, array_index=0, ftype="INT", signed=False):
        """Decode one field, applying the compression the file declared for it."""
        record = self.record_bytes(record_index)
        if self.sparse:
            return self._sparse_value(record_index, record, field, array_index, ftype, signed)
        if field >= len(self.columns):
            raise DB2Error("%s has no column metadata (record %d, field %d): the file declares %d "
                           "field(s) but ships no column data"
                           % (self.path, record_index, field, self.header["field_count"]))
        column = self.columns[field]
        compression = column.compression
        if compression == NONE:
            size, fmt = _TYPE_INFO[ftype]
            if ftype == "LONG" and signed:
                fmt = "q"
            if ftype == "INT" and signed:
                fmt = "i"
            if ftype == "SHORT" and signed:
                fmt = "h"
            offset = column.bit_offset // 8 + size * array_index
            chunk = bytes(record[offset:offset + size])
            if len(chunk) < size:
                raise DB2Error("%s: record %d too short for field %d" % (self.path, record_index, field))
            return struct.unpack("<" + fmt, chunk)[0]
        if compression in (IMMEDIATE, SIGNED_IMMEDIATE):
            if array_index:
                raise DB2Error("%s: compressed field %d has no array elements" % (self.path, field))
            width = column.immediate_bit_width
            value = _packed_value(record, column.immediate_bit_offset + self.header["packed_data_offset"] * 8, width)
            if compression == SIGNED_IMMEDIATE:
                value = _sign_extend(value, width)
            return _narrow(value, ftype, signed)
        if compression == COMMON_DATA:
            value = self.common.get(field, {}).get(self.record_id(record_index), column.common_value)
            return _narrow(value, ftype, signed)
        if compression == PALLET:
            if array_index:
                raise DB2Error("%s: pallet field %d has no array elements" % (self.path, field))
            index = _packed_value(record, column.pallet_bit_offset + self.header["packed_data_offset"] * 8,
                                  column.pallet_bit_width)
            return _narrow(self.pallets[field][index], ftype, signed)
        if compression == PALLET_ARRAY:
            index = _packed_value(record, column.pallet_bit_offset + self.header["packed_data_offset"] * 8,
                                  column.pallet_bit_width)
            value = self.pallet_arrays[field][index * column.pallet_array_size + array_index]
            return _narrow(value, ftype, signed)
        raise DB2Error("%s: unsupported compression %d" % (self.path, compression))

    def _sparse_value(self, record_index, record, field, array_index, ftype, signed):
        entry = self.field_entries[field]
        offsets = self.sparse_offsets_cache.get(record_index)
        if offsets is None:
            offsets = self.sparse_offsets_cache[record_index] = self.calculate_sparse_offsets(record_index)
        offset = offsets[field][array_index]
        if ftype in _STRINGS:
            if offset >= len(record):
                return None
            end = record.find(b"\0", offset)
            if end < 0:
                return None
            return record[offset:end].decode("utf-8", "replace")
        if ftype == "BYTE":
            return record[offset]
        if ftype == "SHORT":
            return struct.unpack_from("<H", record, offset)[0]
        if ftype == "FLOAT":
            return struct.unpack_from("<f", record, offset)[0]
        if ftype == "LONG":
            return struct.unpack_from("<Q", record, offset)[0]
        size = 4 - entry.unused_bits // 8
        chunk = bytes(record[offset:offset + size]).ljust(4, b"\0")
        value = struct.unpack("<I", chunk)[0]
        if signed:
            return _sign_extend(value << entry.unused_bits & 0xFFFFFFFF, 32 - entry.unused_bits)
        return (value << entry.unused_bits & 0xFFFFFFFF) >> entry.unused_bits

    def string_position(self, buffer_position):
        """Where a position in the loader's record buffer lives in the file.

        `DB2FileLoaderRegularImpl` loads **all** sections' records into one buffer
        and then **all** sections' string tables (`LoadTableData`), so a string
        field's distance is relative to that buffer -
        `record_index * record_size + field_offset` (`RecordGetString`) - and *not*
        to the record's own place in the file: a section's records are followed
        there by an id table and a copy table, and only then by its strings.

        Returns the file offsets to read between.  `(None, None)` means the distance
        addresses nothing the loader could read: past the buffer, an encrypted
        section the file cannot be read from, or - a broken file - the record area.
        """

        header = self.header
        record_size = header["record_size"]
        if buffer_position < self._string_area_start:
            index, offset = divmod(buffer_position, record_size)
            record = self._record_offsets[index] if index < len(self._record_offsets) else None
            if record is None:
                return None, None
            return record + offset, record + record_size
        for start, file_start, size in self._string_regions:
            if start <= buffer_position < start + size:
                if file_start is None:
                    return None, None
                return file_start + (buffer_position - start), file_start + size
        return None, None

    def string(self, record_index, field, array_index=0):
        """A string field: a distance to a NUL-terminated string (regular layout) or
        an inline NUL-terminated string (sparse layout)."""
        if self.sparse:
            return self.value(record_index, field, array_index, "STRING", True)
        record = self.record_bytes(record_index)
        offset = self.field_offset(field, array_index)
        distance = struct.unpack_from("<I", record, offset)[0]
        if not distance:
            return None
        start, end = self.string_position(record_index * self.header["record_size"]
                                          + offset + distance)
        if start is None or start >= end:
            return None
        found = self.data.find(b"\0", start, end)
        if found < 0:
            found = end
        return self.data[start:found].decode("utf-8", "replace")


def open_file(path, table=None, layout=None, skip_encrypted=True):
    """Open a DB2 file.  `table` is the layout name (default: the file's stem)."""
    if layout is None:
        import os
        if table is None:
            table = os.path.splitext(os.path.basename(path))[0]
        layout = TABLES.get(table)
        if layout is None:
            raise DB2Error("no layout for table %r (see dev-tools/wowdb2/wowdb2/tables.py)" % table)
    return WDC5File(path, layout, skip_encrypted=skip_encrypted)
