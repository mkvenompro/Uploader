#!/usr/bin/env python3
import os, struct, zipfile, shutil, sys

def read_pool(d, off):
    cnt, stylecnt, flags, sstart, styles = struct.unpack_from("<IIIII", d, off + 8)
    utf8 = bool(flags & 0x100)
    arr = off + 28
    strings = []
    for i in range(cnt):
        so, = struct.unpack_from("<I", d, arr + i * 4)
        q = off + sstart + so
        if utf8:
            n = d[q]; q += 1
            if n & 0x80: n = ((n & 0x7f) << 8) | d[q]; q += 1
            u = d[q]; q += 1
            if u & 0x80: u = ((u & 0x7f) << 8) | d[q]; q += 1
            strings.append(d[q:q + u].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", d, q)[0]; q += 2
            if n & 0x8000:
                n = ((n & 0x7fff) << 16) | struct.unpack_from("<H", d, q)[0]
                q += 2
            strings.append(d[q:q + n * 2].decode("utf-16le", "replace"))
    return strings

def manifest_package(data):
    off = 8
    strings = []
    while off + 8 <= len(data):
        ctype, chs, cs = struct.unpack_from("<HHI", data, off)
        if ctype == 0x0001:
            strings = read_pool(data, off)
        elif ctype == 0x0102:
            ns, nm = struct.unpack_from("<II", data, off + 16)
            astart, asize, acnt = struct.unpack_from("<HHH", data, off + 24)
            if nm >= len(strings) or strings[nm] != "manifest":
                return ""
            ap = off + 16 + astart
            for _ in range(acnt):
                ans, aname, raw = struct.unpack_from("<III", data, ap)
                if aname < len(strings) and strings[aname] == "package":
                    typed = data[ap + 12:ap + 20]
                    dt = typed[3]
                    val = struct.unpack("<I", typed[4:8])[0]
                    if dt == 0x03 and val < len(strings):
                        return strings[val]
                    if raw < len(strings):
                        return strings[raw]
                ap += asize
            return ""
        off += cs
    return ""

def collect_tree(tree, name, out):
    apps_path = os.path.join(out, "apps.txt")
    write_header = not os.path.exists(apps_path) or os.path.getsize(apps_path) == 0
    af = open(apps_path, "a")
    if write_header:
        af.write("package\tpartition\tpath\tsize_bytes\tsize_MiB\n")
    appc = 0
    propc = 0
    for dirpath, dirs, files in os.walk(tree):
        for fn in files:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, tree)
            if fn == "build.prop":
                dst = os.path.join(out, "build_props", name, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(full, dst)
                propc += 1
            elif fn.endswith(".apk"):
                pkg = ""
                try:
                    with zipfile.ZipFile(full) as z:
                        if "AndroidManifest.xml" in z.namelist():
                            pkg = manifest_package(z.read("AndroidManifest.xml"))
                except Exception:
                    pass
                size = os.path.getsize(full)
                af.write("%s\t%s\t%s\t%d\t%.2f\n" % (pkg or "(unknown)", name, rel, size, size / 1048576.0))
                appc += 1
    af.close()
    with open(os.path.join(out, "_parts.txt"), "a") as sf:
        sf.write("%s\tapks=%d\tprops=%d\n" % (name, appc, propc))
    print("collected %s apks=%d props=%d" % (name, appc, propc))

def main():
    cmd = sys.argv[1]
    if cmd == "collect":
        _, _, tree, name, out = sys.argv
        collect_tree(tree, name, out)
    elif cmd == "summary":
        _, _, out = sys.argv
        apps = 0
        props = 0
        p = os.path.join(out, "apps.txt")
        if os.path.exists(p):
            with open(p) as f:
                for i, line in enumerate(f):
                    if i == 0: continue
                    if line.strip(): apps += 1
        for dp, ds, fs in os.walk(os.path.join(out, "build_props")):
            for fn in fs:
                if fn == "build.prop":
                    props += 1
        with open(os.path.join(out, "summary.txt"), "w") as f:
            f.write("APKs: %d\nbuild.prop files: %d\n" % (apps, props))
            parts = os.path.join(out, "_parts.txt")
            if os.path.exists(parts):
                f.write("\nBy partition:\n")
                f.write(open(parts).read())
        print("APKs: %d build.props: %d" % (apps, props))
    else:
        raise SystemExit("unknown cmd")

if __name__ == "__main__":
    main()
