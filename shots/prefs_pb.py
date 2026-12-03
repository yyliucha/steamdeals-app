"""调试用：读写 AndroidX DataStore Preferences 的 protobuf 文件（不进仓库）。

用法：
  python prefs_pb.py dump <file.pb>
  python prefs_pb.py set <in.pb> <out.pb> key=value [key=value ...]   # 只支持 string 值
"""
import sys

VALUE_TYPES = {1: "bool", 2: "float", 3: "int32", 4: "int64", 5: "string", 6: "string_set", 7: "double", 8: "bytes"}


def read_varint(b, i):
    r = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        if not (x & 0x80):
            return r, i
        s += 7


def parse(b):
    fields = []
    i = 0
    while i < len(b):
        tag, i = read_varint(b, i)
        fnum, wt = tag >> 3, tag & 7
        if wt == 0:
            v, i = read_varint(b, i)
        elif wt == 2:
            ln, i = read_varint(b, i)
            v = b[i:i + ln]
            i += ln
        elif wt == 5:
            v = b[i:i + 4]
            i += 4
        elif wt == 1:
            v = b[i:i + 8]
            i += 8
        else:
            raise ValueError(f"unsupported wire type {wt}")
        fields.append((fnum, wt, v))
    return fields


def decode_value(value_bytes):
    fields = parse(value_bytes)
    if not fields:
        return None, None
    fnum, wt, val = fields[0]
    kind = VALUE_TYPES.get(fnum)
    if kind == "string":
        return kind, val.decode("utf-8")
    if kind in ("int32", "int64", "bool"):
        return kind, val
    if kind == "string_set":
        return kind, [x[2].decode("utf-8") for x in parse(val) if x[0] == 1]
    return kind, val


def decode_prefs(b):
    out = {}
    for fnum, wt, entry in parse(b):
        if fnum != 1 or wt != 2:
            continue
        key = None
        raw_value = None
        for f2, w2, v2 in parse(entry):
            if f2 == 1 and w2 == 2:
                key = v2.decode("utf-8")
            elif f2 == 2 and w2 == 2:
                raw_value = v2
        if key is not None:
            out[key] = (raw_value, decode_value(raw_value) if raw_value is not None else (None, None))
    return out


def enc_varint(n):
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n:
            out.append(x | 0x80)
        else:
            out.append(x)
            return bytes(out)


def enc_tag(fnum, wt):
    return enc_varint((fnum << 3) | wt)


def enc_len_field(fnum, payload):
    return enc_tag(fnum, 2) + enc_varint(len(payload)) + payload


def enc_string_value(s):
    raw = s.encode("utf-8")
    return enc_len_field(5, raw)


def enc_entry(key, raw_value):
    return enc_len_field(1, key.encode("utf-8")) + enc_len_field(2, raw_value)


def dump(path):
    with open(path, "rb") as f:
        data = f.read()
    prefs = decode_prefs(data)
    for k, (raw, (kind, v)) in prefs.items():
        print(f"{k}: {kind} = {v!r}")
    return prefs


def set_values(src, dst, pairs):
    with open(src, "rb") as f:
        data = f.read()
    prefs = decode_prefs(data)
    for pair in pairs:
        key, _, value = pair.partition("=")
        prefs[key] = (enc_string_value(value), ("string", value))
    out = b"".join(enc_len_field(1, enc_entry(k, raw)) for k, (raw, _) in prefs.items())
    with open(dst, "wb") as f:
        f.write(out)
    print(f"wrote {dst} ({len(out)} bytes)")
    for k, (raw, (kind, v)) in decode_prefs(out).items():
        print(f"  {k}: {kind} = {v!r}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "dump":
        dump(sys.argv[2])
    elif cmd == "set":
        set_values(sys.argv[2], sys.argv[3], sys.argv[4:])
    else:
        raise SystemExit("unknown command")
