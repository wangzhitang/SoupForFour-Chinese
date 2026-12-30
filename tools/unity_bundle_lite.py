#!/usr/bin/env python3
"""
Pure-Python stdlib UnityFS (v6/v7/v8) + SerializedFile (v22) + Unity.Localization
StringTable extractor for INARI: The Seven Daughters (Unity 6000.3.9f1).

Zero external dependencies (only Python 3 standard library).
"""

import glob
import lzma
import os
import re
import struct
from typing import Any, Dict, List, Optional, Tuple

COMMON_STRING_LIST = [
    "AABB", "AnimationClip", "AnimationCurve", "AnimationState", "Array",
    "Base", "BitField", "bitset", "bool", "char", "ColorRGBA", "Component",
    "data", "deque", "double", "dynamic_array", "FastPropertyName", "first",
    "float", "Font", "GameObject", "Generic Mono", "GradientNEW", "GUID",
    "GUIStyle", "int", "list", "long long", "map", "Matrix4x4f", "MdFour",
    "MonoBehaviour", "MonoScript", "m_ByteSize", "m_Curve",
    "m_EditorClassIdentifier", "m_EditorHideFlags", "m_Enabled",
    "m_ExtensionPtr", "m_GameObject", "m_Index", "m_IsArray", "m_IsStatic",
    "m_MetaFlag", "m_Name", "m_ObjectHideFlags", "m_PrefabInternal",
    "m_PrefabParentObject", "m_Script", "m_StaticEditorFlags", "m_Type",
    "m_Version", "Object", "pair", "PPtr<Component>", "PPtr<GameObject>",
    "PPtr<Material>", "PPtr<MonoBehaviour>", "PPtr<MonoScript>",
    "PPtr<Object>", "PPtr<Prefab>", "PPtr<Sprite>", "PPtr<TextAsset>",
    "PPtr<Texture>", "PPtr<Texture2D>", "PPtr<Transform>", "Prefab",
    "Quaternionf", "Rectf", "RectInt", "RectOffset", "second", "set",
    "short", "size", "SInt16", "SInt32", "SInt64", "SInt8", "staticvector",
    "string", "TextAsset", "TextMesh", "Texture", "Texture2D", "Transform",
    "TypelessData", "UInt16", "UInt32", "UInt64", "UInt8", "unsigned int",
    "unsigned long long", "unsigned short", "vector", "Vector2f", "Vector3f",
    "Vector4f", "m_ScriptingClassIdentifier", "Gradient", "Type*",
    "int2_storage", "int3_storage", "BoundsInt",
    "m_CorrespondingSourceObject", "m_PrefabInstance", "m_PrefabAsset",
    "FileSize", "Hash128",
]

COMMON_STRING_BYTES = b"".join(s.encode("ascii") + b"\x00" for s in COMMON_STRING_LIST)

TAG_RE = re.compile(r"<(/?[a-zA-Z0-9_#-]+)(?:=[^>]*)?(?:\s+[^>]*)?>")
BRACE_RE = re.compile(r"\{[^{}]+\}")


def lz4_decompress(src: bytes, uncompressed_size: int) -> bytes:
    out = bytearray(uncompressed_size)
    i = 0
    o = 0
    n = len(src)
    while i < n:
        token = src[i]
        i += 1
        lit_len = token >> 4
        if lit_len == 15:
            while True:
                b = src[i]
                i += 1
                lit_len += b
                if b != 255:
                    break
        out[o : o + lit_len] = src[i : i + lit_len]
        i += lit_len
        o += lit_len
        if i >= n:
            break
        offset = src[i] | (src[i + 1] << 8)
        i += 2
        match_len = (token & 0x0F) + 4
        if (token & 0x0F) == 15:
            while True:
                b = src[i]
                i += 1
                match_len += b
                if b != 255:
                    break
        m_pos = o - offset
        if offset >= match_len:
            out[o : o + match_len] = out[m_pos : m_pos + match_len]
            o += match_len
        else:
            for _ in range(match_len):
                out[o] = out[m_pos]
                o += 1
                m_pos += 1
    return bytes(out[:o])


def decompress_block(data: bytes, uncompressed_size: int, comp_type: int) -> bytes:
    if comp_type == 0:
        return data
    if comp_type == 1:
        header = data[:5] + struct.pack("<Q", uncompressed_size)
        return lzma.decompress(header + data[5:], format=lzma.FORMAT_ALONE)
    if comp_type in (2, 3):
        return lz4_decompress(data, uncompressed_size)
    raise ValueError(f"Unsupported UnityFS compression type: {comp_type}")


class BinaryReader:
    def __init__(self, data: bytes, endian: str = "<"):
        self.data = data
        self.pos = 0
        self.endian = endian

    def align(self, n: int = 4) -> None:
        rem = self.pos % n
        if rem:
            self.pos += n - rem

    def read(self, n: int) -> bytes:
        res = self.data[self.pos : self.pos + n]
        self.pos += n
        return res

    def read_fmt(self, fmt: str):
        full = self.endian + fmt
        sz = struct.calcsize(full)
        val = struct.unpack_from(full, self.data, self.pos)
        self.pos += sz
        return val[0] if len(val) == 1 else val

    def u8(self) -> int:
        v = self.data[self.pos]
        self.pos += 1
        return v

    def i8(self) -> int:
        return self.read_fmt("b")

    def u16(self) -> int:
        return self.read_fmt("H")

    def i16(self) -> int:
        return self.read_fmt("h")

    def u32(self) -> int:
        return self.read_fmt("I")

    def i32(self) -> int:
        return self.read_fmt("i")

    def u64(self) -> int:
        return self.read_fmt("Q")

    def i64(self) -> int:
        return self.read_fmt("q")

    def f32(self) -> float:
        return self.read_fmt("f")

    def f64(self) -> float:
        return self.read_fmt("d")

    def read_cstring(self) -> str:
        end = self.data.index(b"\x00", self.pos)
        s = self.data[self.pos : end].decode("utf-8", errors="replace")
        self.pos = end + 1
        return s

    def read_aligned_string(self) -> str:
        length = self.i32()
        if length < 0 or self.pos + length > len(self.data):
            raise ValueError(f"Invalid aligned string length {length} at {self.pos}")
        s = self.data[self.pos : self.pos + length].decode("utf-8", errors="replace")
        self.pos += length
        self.align(4)
        return s


class UnityFSBundle:
    def __init__(self, path: str):
        self.path = path
        self.signature = ""
        self.version = 0
        self.unity_version = ""
        self.unity_revision = ""
        self.flags = 0
        self.blocks: List[Tuple[int, int, int, int, int]] = []
        self.nodes: List[Tuple[int, int, int, str]] = []
        self._fp = open(path, "rb")
        self._block_cache: Dict[int, bytes] = {}
        self._parse_header()

    def close(self) -> None:
        if self._fp:
            self._fp.close()
            self._fp = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _read_cstring_fp(self) -> str:
        buf = bytearray()
        while True:
            b = self._fp.read(1)
            if not b or b == b"\x00":
                break
            buf.extend(b)
        return buf.decode("utf-8", errors="replace")

    def _parse_header(self) -> None:
        fp = self._fp
        fp.seek(0)
        self.signature = self._read_cstring_fp()
        if self.signature != "UnityFS":
            raise ValueError(f"Not UnityFS: {self.signature!r} in {self.path}")
        self.version = struct.unpack(">I", fp.read(4))[0]
        self.unity_version = self._read_cstring_fp()
        self.unity_revision = self._read_cstring_fp()
        size, csize, usize, flags = struct.unpack(">qIII", fp.read(20))
        self.flags = flags

        need_align = self.version >= 7
        if not need_align and self.unity_revision:
            try:
                if int(self.unity_revision.split(".")[0]) >= 2020:
                    need_align = True
            except Exception:
                pass
        if need_align:
            pos = fp.tell()
            rem = pos % 16
            if rem:
                fp.seek(pos + (16 - rem))

        if flags & 0x80:
            data_start = fp.tell()
            fp.seek(size - csize)
            cblocks_info = fp.read(csize)
            fp.seek(data_start)
        else:
            cblocks_info = fp.read(csize)
            if flags & 0x200:
                pos = fp.tell()
                rem = pos % 16
                if rem:
                    fp.seek(pos + (16 - rem))
            data_start = fp.tell()

        if (flags & 0x80) and (flags & 0x200):
            rem = data_start % 16
            if rem:
                data_start += 16 - rem

        blocks_info = decompress_block(cblocks_info, usize, flags & 0x3F)
        r = BinaryReader(blocks_info, ">")
        _hash = r.read(16)
        block_count = r.i32()
        u_off = 0
        c_off = data_start
        for _ in range(block_count):
            u_sz, c_sz, b_flags = r.read_fmt("IIH")
            self.blocks.append((u_off, u_sz, c_off, c_sz, b_flags & 0x3F))
            u_off += u_sz
            c_off += c_sz
        node_count = r.i32()
        for _ in range(node_count):
            n_off, n_sz, n_flags = r.read_fmt("qqI")
            n_path = r.read_cstring()
            self.nodes.append((n_off, n_sz, n_flags, n_path))

    def _get_block(self, idx: int) -> bytes:
        if idx in self._block_cache:
            return self._block_cache[idx]
        _, u_sz, c_off, c_sz, c_type = self.blocks[idx]
        self._fp.seek(c_off)
        dec = decompress_block(self._fp.read(c_sz), u_sz, c_type)
        if len(self._block_cache) > 64:
            self._block_cache.clear()
        self._block_cache[idx] = dec
        return dec

    def read_range(self, offset: int, size: int) -> bytes:
        out = bytearray()
        end = offset + size
        lo, hi = 0, len(self.blocks) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            u_off, u_sz, _, _, _ = self.blocks[mid]
            if offset < u_off:
                hi = mid - 1
            elif offset >= u_off + u_sz:
                lo = mid + 1
            else:
                lo = mid
                break
        cur = offset
        idx = lo
        while cur < end and idx < len(self.blocks):
            u_off, u_sz, _, _, _ = self.blocks[idx]
            blk = self._get_block(idx)
            s = cur - u_off
            take = min(u_sz - s, end - cur)
            out.extend(blk[s : s + take])
            cur += take
            idx += 1
        return bytes(out)

    def read_node(self, node_idx: int) -> bytes:
        n_off, n_sz, _, _ = self.nodes[node_idx]
        return self.read_range(n_off, n_sz)


class TypeTreeNode:
    __slots__ = ("version", "level", "type_flags", "type_name", "name", "byte_size", "index", "meta_flag", "children")

    def __init__(self, version, level, type_flags, type_name, name, byte_size, index, meta_flag):
        self.version = version
        self.level = level
        self.type_flags = type_flags
        self.type_name = type_name
        self.name = name
        self.byte_size = byte_size
        self.index = index
        self.meta_flag = meta_flag
        self.children: List["TypeTreeNode"] = []


def _get_tt_str(buf: bytes, offset: int) -> str:
    if offset & 0x80000000:
        off = offset & 0x7FFFFFFF
        src = COMMON_STRING_BYTES
    else:
        off = offset
        src = buf
    if off >= len(src):
        return f"<str:{offset}>"
    end = src.find(b"\x00", off)
    if end == -1:
        end = len(src)
    return src[off:end].decode("utf-8", errors="replace")


def _read_type_tree_blob(r: BinaryReader, sf_version: int) -> List[TypeTreeNode]:
    node_count = r.i32()
    str_buf_size = r.i32()
    raw_nodes = []
    for _ in range(node_count):
        ver = r.u16()
        lvl = r.u8()
        tflags = r.u8()
        type_off = r.u32()
        name_off = r.u32()
        byte_sz = r.i32()
        idx = r.i32()
        meta_flag = r.u32()
        if sf_version >= 19:
            _ref_hash = r.u64()
        raw_nodes.append((ver, lvl, tflags, type_off, name_off, byte_sz, idx, meta_flag))
    str_buf = r.read(str_buf_size)
    nodes = [
        TypeTreeNode(ver, lvl, tflags, _get_tt_str(str_buf, type_off), _get_tt_str(str_buf, name_off), byte_sz, idx, meta_flag)
        for ver, lvl, tflags, type_off, name_off, byte_sz, idx, meta_flag in raw_nodes
    ]
    stack: List[TypeTreeNode] = []
    for node in nodes:
        while stack and stack[-1].level >= node.level:
            stack.pop()
        if stack:
            stack[-1].children.append(node)
        stack.append(node)
    return nodes


class SerializedType:
    def __init__(self):
        self.class_id = 0
        self.is_stripped = 0
        self.script_type_index = -1
        self.script_id = b""
        self.old_type_hash = b""
        self.nodes: List[TypeTreeNode] = []
        self.class_name = ""
        self.namespace = ""
        self.asm_name = ""


class ObjectInfo:
    def __init__(self, path_id: int, byte_start: int, byte_size: int, type_idx: int, class_id: int):
        self.path_id = path_id
        self.byte_start = byte_start
        self.byte_size = byte_size
        self.type_idx = type_idx
        self.class_id = class_id


class SerializedFile:
    def __init__(self, data: bytes, name: str = ""):
        self.name = name
        self.data = data
        self.version = 0
        self.data_offset = 0
        self.endian = "<"
        self.unity_version = ""
        self.enable_type_tree = False
        self.types: List[SerializedType] = []
        self.ref_types: List[SerializedType] = []
        self.ref_type_map: Dict[Tuple[str, str, str], SerializedType] = {}
        self.objects: List[ObjectInfo] = []
        self.externals: List[str] = []
        self._parse()

    def _read_type(self, r: BinaryReader, is_ref_type: bool) -> SerializedType:
        st = SerializedType()
        st.class_id = r.i32()
        if self.version >= 16:
            st.is_stripped = r.u8()
        if self.version >= 17:
            st.script_type_index = r.i16()
        if self.version >= 13:
            if (is_ref_type and st.script_type_index >= 0) or (self.version < 16 and st.class_id < 0) or (self.version >= 16 and st.class_id == 114):
                st.script_id = r.read(16)
            st.old_type_hash = r.read(16)
        if self.enable_type_tree:
            st.nodes = _read_type_tree_blob(r, self.version)
            if self.version >= 21:
                if is_ref_type:
                    st.class_name = r.read_cstring()
                    st.namespace = r.read_cstring()
                    st.asm_name = r.read_cstring()
                else:
                    dep_cnt = r.i32()
                    r.read(dep_cnt * 4)
        return st

    def _parse(self) -> None:
        r = BinaryReader(self.data, ">")
        _msz = r.u32()
        _fsz = r.u32()
        self.version = r.u32()
        self.data_offset = r.u32()
        if self.version >= 9:
            endian_byte = r.u8()
            r.read(3)
            self.endian = ">" if endian_byte else "<"
        if self.version >= 22:
            _msz = r.u32()
            _fsz = r.i64()
            self.data_offset = r.i64()
            r.i64()
        r.endian = self.endian
        if self.version >= 7:
            self.unity_version = r.read_cstring()
        if self.version >= 8:
            r.i32()
        if self.version >= 13:
            self.enable_type_tree = bool(r.u8())

        for _ in range(r.i32()):
            self.types.append(self._read_type(r, False))

        for _ in range(r.i32()):
            if self.version >= 14:
                r.align(4)
                path_id = r.i64()
            else:
                path_id = r.i32()
            byte_start = r.i64() if self.version >= 22 else r.u32()
            byte_size = r.u32()
            type_id = r.i32()
            if self.version < 16:
                class_id = r.u16()
                r.read(2)
                type_idx = type_id
            else:
                type_idx = type_id
                class_id = self.types[type_idx].class_id if 0 <= type_idx < len(self.types) else type_id
            if self.version in (15, 16):
                r.u8()
            self.objects.append(ObjectInfo(path_id, self.data_offset + byte_start, byte_size, type_idx, class_id))

        if self.version >= 11:
            for _ in range(r.i32()):
                r.i32()
                if self.version >= 14:
                    r.align(4)
                    r.i64()
                else:
                    r.i32()

        for _ in range(r.i32()):
            if self.version >= 6:
                r.read_cstring()
            if self.version >= 5:
                r.read(16)
                r.i32()
            self.externals.append(r.read_cstring())

        if self.version >= 20:
            for _ in range(r.i32()):
                rt = self._read_type(r, True)
                self.ref_types.append(rt)
                self.ref_type_map[(rt.class_name, rt.namespace, rt.asm_name)] = rt

    def get_object_bytes(self, oi: ObjectInfo) -> bytes:
        return self.data[oi.byte_start : oi.byte_start + oi.byte_size]

    def read_object_typetree(self, oi: ObjectInfo) -> Any:
        st = self.types[oi.type_idx]
        if not st.nodes:
            return None
        r = BinaryReader(self.get_object_bytes(oi), self.endian)
        return self._read_node(r, st.nodes[0])

    def _read_node(self, r: BinaryReader, node: TypeTreeNode) -> Any:
        t = node.type_name
        align = bool(node.meta_flag & 0x4000)

        if t == "SInt8":
            v = r.i8()
        elif t in ("UInt8", "char"):
            v = r.u8()
        elif t in ("SInt16", "short"):
            v = r.i16()
        elif t in ("UInt16", "unsigned short"):
            v = r.u16()
        elif t in ("SInt32", "int"):
            v = r.i32()
        elif t in ("UInt32", "unsigned int", "Type*"):
            v = r.u32()
        elif t in ("SInt64", "long long"):
            v = r.i64()
        elif t in ("UInt64", "unsigned long long", "FileSize"):
            v = r.u64()
        elif t == "float":
            v = r.f32()
        elif t == "double":
            v = r.f64()
        elif t == "bool":
            v = bool(r.u8())
        elif t == "string":
            v = r.read_aligned_string()
            align = False
        elif t == "TypelessData":
            sz = r.i32()
            v = r.read(sz)
            r.align(4)
            align = False
        elif t == "ManagedReferencesRegistry":
            v = self._read_managed_refs(r, node)
        elif node.children and node.children[0].type_name == "Array":
            arr_node = node.children[0]
            arr_align = bool(arr_node.meta_flag & 0x4000)
            sz = r.i32()
            elem_node = arr_node.children[1]
            if elem_node.type_name in ("UInt8", "SInt8", "char") and not elem_node.children:
                v = r.read(sz)
            else:
                v = [self._read_node(r, elem_node) for _ in range(sz)]
            if arr_align:
                r.align(4)
        elif t == "Array":
            sz = r.i32()
            elem_node = node.children[1]
            if elem_node.type_name in ("UInt8", "SInt8", "char") and not elem_node.children:
                v = r.read(sz)
            else:
                v = [self._read_node(r, elem_node) for _ in range(sz)]
        elif t == "pair":
            v = (self._read_node(r, node.children[0]), self._read_node(r, node.children[1]))
        elif t == "ReferencedObject":
            v = {}
            ref_type_info = None
            for ch in node.children:
                if ch.type_name == "ReferencedObjectData":
                    if ref_type_info:
                        key = (ref_type_info.get("class", ""), ref_type_info.get("ns", ""), ref_type_info.get("asm", ""))
                        rt = self.ref_type_map.get(key)
                        v[ch.name] = self._read_node(r, rt.nodes[0]) if (rt and rt.nodes) else None
                    else:
                        v[ch.name] = None
                else:
                    val = self._read_node(r, ch)
                    v[ch.name] = val
                    if ch.type_name in ("ReferencedObjectType", "ReferencedManagedType"):
                        ref_type_info = val
        else:
            v = {}
            for ch in node.children:
                v[ch.name] = self._read_node(r, ch)

        if align:
            r.align(4)
        return v

    def _read_managed_refs(self, r: BinaryReader, node: TypeTreeNode) -> Any:
        ver = r.i32()
        refs = []
        if ver == 2:
            ref_obj_node = None
            for ch in node.children:
                if ch.name == "RefIds" and ch.children:
                    arr = ch.children[0]
                    if len(arr.children) >= 2:
                        ref_obj_node = arr.children[1]
            cnt = r.i32()
            for _ in range(cnt):
                if ref_obj_node:
                    refs.append(self._read_node(r, ref_obj_node))
                else:
                    rid = r.i64()
                    cls = r.read_aligned_string()
                    ns = r.read_aligned_string()
                    asm = r.read_aligned_string()
                    rt = self.ref_type_map.get((cls, ns, asm))
                    data_val = self._read_node(r, rt.nodes[0]) if (rt and rt.nodes) else None
                    refs.append({"rid": rid, "type": {"class": cls, "ns": ns, "asm": asm}, "data": data_val})
        elif ver == 1:
            while True:
                rid = r.i64()
                cls = r.read_aligned_string()
                ns = r.read_aligned_string()
                asm = r.read_aligned_string()
                if cls == "Terminus" and ns == "UnityEngine.DMAT":
                    break
                rt = self.ref_type_map.get((cls, ns, asm))
                data_val = self._read_node(r, rt.nodes[0]) if (rt and rt.nodes) else None
                refs.append({"rid": rid, "type": {"class": cls, "ns": ns, "asm": asm}, "data": data_val})
        return {"version": ver, "RefIds": refs}

    def read_monoscript_basic(self, oi: ObjectInfo) -> Dict[str, str]:
        r = BinaryReader(self.get_object_bytes(oi), self.endian)
        name = r.read_aligned_string()
        _exec_order = r.i32()
        _hash = r.read(16)
        cls = r.read_aligned_string()
        ns = r.read_aligned_string()
        asm = r.read_aligned_string()
        return {"m_Name": name, "m_ClassName": cls, "m_Namespace": ns, "m_AssemblyName": asm}

    def read_monobehaviour_header(self, oi: ObjectInfo) -> Dict[str, Any]:
        r = BinaryReader(self.get_object_bytes(oi), self.endian)
        go_fid = r.i32()
        go_pid = r.i64()
        enabled = r.u8()
        r.align(4)
        sc_fid = r.i32()
        sc_pid = r.i64()
        name = r.read_aligned_string()
        return {"go_fid": go_fid, "go_pid": go_pid, "m_Enabled": enabled, "script_fid": sc_fid, "script_pid": sc_pid, "m_Name": name}


def extract_game_string_tables(game_dir: str) -> Dict[str, Any]:
    """
    Parse INARI's Addressables localization bundles in pure Python.
    Returns:
      {
        "meta": {"unity_version": ..., "catalog_hash": ..., "locales_found": [...], "bundles_parsed": [...]},
        "tables": {
          "<TableName>": {
            "<Key>": {"id": int, "ko": str|None, "en": str|None, "smart": bool, "tags": [...], "placeholders": [...], "comments": [...]}
          }
        }
      }
    """
    aa_root = os.path.join(game_dir, "Inari_Data", "StreamingAssets", "aa")
    win64_dir = os.path.join(aa_root, "StandaloneWindows64")
    if not os.path.isdir(win64_dir):
        raise FileNotFoundError(f"Addressables directory not found: {win64_dir}")

    catalog_hash = ""
    hash_file = os.path.join(aa_root, "catalog.hash")
    if os.path.isfile(hash_file):
        with open(hash_file, "r", encoding="utf-8", errors="replace") as f:
            catalog_hash = f.read().strip()

    # Load MonoScripts from *_monoscripts_*.bundle so we accurately identify SharedTableData / StringTable
    monoscripts: Dict[Tuple[str, int], Dict[str, str]] = {}
    for ms_path in sorted(glob.glob(os.path.join(win64_dir, "*monoscripts*.bundle"))):
        with UnityFSBundle(ms_path) as ufs:
            for ni, (_, _, _, npath) in enumerate(ufs.nodes):
                if npath.lower().endswith((".ress", ".resource")):
                    continue
                sf = SerializedFile(ufs.read_node(ni), npath)
                for oi in sf.objects:
                    if oi.class_id == 115:
                        info = sf.read_monoscript_basic(oi)
                        monoscripts[(npath.lower(), oi.path_id)] = info
                        monoscripts[(os.path.basename(npath).lower(), oi.path_id)] = info

    def resolve_class(sf: SerializedFile, hdr: Dict[str, Any]) -> str:
        sc_fid, sc_pid = hdr["script_fid"], hdr["script_pid"]
        sinfo = None
        if sc_fid == 0:
            sinfo = monoscripts.get((sf.name.lower(), sc_pid))
        elif 0 <= sc_fid - 1 < len(sf.externals):
            ext = os.path.basename(sf.externals[sc_fid - 1]).lower()
            sinfo = monoscripts.get((ext, sc_pid))
        if sinfo:
            return sinfo.get("m_ClassName", "")
        # Fallback: inspect TypeTree root/children if monoscripts bundle was renamed
        return ""

    unity_version = ""
    bundles_parsed: List[str] = []
    shared_by_cab_pid: Dict[Tuple[str, int], Dict[str, Any]] = {}
    shared_by_name: Dict[str, Dict[str, Any]] = {}
    raw_string_tables: List[Dict[str, Any]] = []

    # 1. Read SharedTableData from localization-assets-shared*.bundle
    shared_bundles = sorted(glob.glob(os.path.join(win64_dir, "localization-assets-shared*.bundle")))
    for bpath in shared_bundles:
        bundles_parsed.append(os.path.basename(bpath))
        with UnityFSBundle(bpath) as ufs:
            if not unity_version:
                unity_version = ufs.unity_revision
            for ni, (_, _, _, npath) in enumerate(ufs.nodes):
                if npath.lower().endswith((".ress", ".resource")):
                    continue
                sf = SerializedFile(ufs.read_node(ni), npath)
                for oi in sf.objects:
                    if oi.class_id != 114 or not sf.enable_type_tree:
                        continue
                    hdr = sf.read_monobehaviour_header(oi)
                    cls = resolve_class(sf, hdr)
                    if cls and cls != "SharedTableData":
                        continue
                    obj = sf.read_object_typetree(oi)
                    if not isinstance(obj, dict) or "m_TableCollectionName" not in obj or "m_Entries" not in obj:
                        continue
                    entries = {e["m_Id"]: e["m_Key"] for e in obj.get("m_Entries", []) if isinstance(e, dict)}
                    info = {
                        "collection_name": obj["m_TableCollectionName"],
                        "collection_guid": obj.get("m_TableCollectionNameGuidString", ""),
                        "entries": entries,
                    }
                    shared_by_cab_pid[(npath.lower(), oi.path_id)] = info
                    shared_by_cab_pid[(os.path.basename(npath).lower(), oi.path_id)] = info
                    shared_by_name[info["collection_name"]] = info

    # 2. Read all StringTables from localization-string-tables-*.bundle
    st_bundles = sorted(glob.glob(os.path.join(win64_dir, "localization-string-tables-*.bundle")))
    locales_found = set()
    for bpath in st_bundles:
        bundles_parsed.append(os.path.basename(bpath))
        with UnityFSBundle(bpath) as ufs:
            if not unity_version:
                unity_version = ufs.unity_revision
            for ni, (_, _, _, npath) in enumerate(ufs.nodes):
                if npath.lower().endswith((".ress", ".resource")):
                    continue
                sf = SerializedFile(ufs.read_node(ni), npath)
                for oi in sf.objects:
                    if oi.class_id != 114 or not sf.enable_type_tree:
                        continue
                    hdr = sf.read_monobehaviour_header(oi)
                    cls = resolve_class(sf, hdr)
                    if cls and cls != "StringTable":
                        continue
                    obj = sf.read_object_typetree(oi)
                    if not isinstance(obj, dict) or "m_TableData" not in obj or "m_LocaleId" not in obj:
                        continue
                    loc_code = obj["m_LocaleId"].get("m_Code", "") if isinstance(obj["m_LocaleId"], dict) else ""
                    if loc_code:
                        locales_found.add(loc_code)
                    raw_string_tables.append({
                        "name": hdr["m_Name"],
                        "cab": npath,
                        "externals": sf.externals,
                        "locale": loc_code,
                        "data": obj,
                    })

    # 3. Join SharedTableData + StringTables (matching only active SharedTableData keys!)
    tables_out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    table_locales_map: Dict[str, Dict[str, Dict[int, Dict[str, Any]]]] = {}
    table_shared_info: Dict[str, Dict[str, Any]] = {}

    for tbl in raw_string_tables:
        d = tbl["data"]
        loc_code = tbl["locale"]
        spptr = d.get("m_SharedData", {})
        sfid = spptr.get("m_FileID", 0)
        spid = spptr.get("m_PathID", 0)
        sinfo = None
        if sfid == 0:
            sinfo = shared_by_cab_pid.get((tbl["cab"].lower(), spid))
        elif 0 <= sfid - 1 < len(tbl["externals"]):
            ext = os.path.basename(tbl["externals"][sfid - 1]).lower()
            sinfo = shared_by_cab_pid.get((ext, spid))
        if sinfo is None:
            for cn, si in shared_by_name.items():
                if tbl["name"].startswith(cn + "_") or tbl["name"] == cn:
                    sinfo = si
                    break
        if sinfo is None:
            continue

        col_name = sinfo["collection_name"]
        table_shared_info[col_name] = sinfo
        table_locales_map.setdefault(col_name, {})

        refs_by_rid = {}
        refs_reg = d.get("references", {})
        if isinstance(refs_reg, dict):
            for ro in refs_reg.get("RefIds", []):
                if isinstance(ro, dict) and "rid" in ro:
                    refs_by_rid[ro["rid"]] = ro

        loc_entries: Dict[int, Dict[str, Any]] = {}
        for row in d.get("m_TableData", []):
            if not isinstance(row, dict):
                continue
            eid = row.get("m_Id")
            val = row.get("m_Localized", "")
            is_smart = False
            comments = []
            meta_col = row.get("m_Metadata", {})
            if isinstance(meta_col, dict):
                for mi in meta_col.get("m_Items", []):
                    rid = mi.get("rid") if isinstance(mi, dict) else None
                    if rid is not None and rid in refs_by_rid:
                        ref_obj = refs_by_rid[rid]
                        rtype = ref_obj.get("type", {}).get("class", "")
                        rdata = ref_obj.get("data")
                        if "SmartFormat" in rtype:
                            is_smart = True
                        if rtype == "Comment" and isinstance(rdata, dict):
                            ct = rdata.get("m_CommentText", "")
                            if ct:
                                comments.append(ct)
            loc_entries[eid] = {"value": val, "is_smart": is_smart, "comments": comments}
        table_locales_map[col_name][loc_code] = loc_entries

    for col_name in sorted(table_shared_info.keys()):
        sinfo = table_shared_info[col_name]
        shared_keys = sinfo["entries"]
        loc_map = table_locales_map.get(col_name, {})
        ordered_entries: Dict[str, Dict[str, Any]] = {}
        for eid in sorted(shared_keys.keys(), key=lambda x: (shared_keys.get(x, ""), x)):
            key_str = shared_keys[eid] or f"id:{eid}"
            ko_e = loc_map.get("ko", {}).get(eid)
            en_e = loc_map.get("en", {}).get(eid)
            ko_v = ko_e["value"] if ko_e else None
            en_v = en_e["value"] if en_e else None
            tags_found = sorted(set(TAG_RE.findall(ko_v or "") + TAG_RE.findall(en_v or "")))
            phs_found = sorted(set(BRACE_RE.findall(ko_v or "") + BRACE_RE.findall(en_v or "")))
            comments = []
            if ko_e:
                comments.extend(f"ko:{c}" for c in ko_e["comments"])
            if en_e:
                comments.extend(f"en:{c}" for c in en_e["comments"])
            ordered_entries[key_str] = {
                "id": eid,
                "ko": ko_v,
                "en": en_v,
                "smart": bool((ko_e and ko_e["is_smart"]) or (en_e and en_e["is_smart"])),
                "tags": tags_found,
                "placeholders": phs_found,
                "comments": comments,
            }
        tables_out[col_name] = ordered_entries

    return {
        "meta": {
            "unity_version": unity_version,
            "catalog_hash": catalog_hash,
            "locales_found": sorted(locales_found),
            "bundles_parsed": bundles_parsed,
            "table_counts": {k: len(v) for k, v in tables_out.items()},
            "total_keys": sum(len(v) for v in tables_out.values()),
        },
        "tables": tables_out,
    }
