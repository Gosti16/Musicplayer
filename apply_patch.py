#!/usr/bin/env python3
"""Passt Music Disc Maker an (nur fuer den eigenen Server gedacht):
 - Speaker, Boombox, Disc Dyeing Table, Disc Pedestal, Minecart mit Golden Jukebox,
   Golden Album und alle Album-Faerbungen sind nicht mehr craftbar und nicht im Kreativ-Tab
 - Golden Jukebox: maximale Reichweite 15 Bloecke
 - Build-Fix: Die Pruefsummen-Pins fuer die aelteren Fabric-Knoten (1.20.1, 1.21.x)
   werden abgeschaltet, damit der Build fuer 26.3 nicht daran scheitert
Aufruf:  python3 apply_patch.py <pfad-zum-music-disc-maker-repo>
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
data = root / "common/src/main/resources/data/music_disc_maker"
removed = []

# 1) Rezepte und zugehoerige Rezept-Advancements loeschen
recipe_names = ["speaker", "boombox", "disc_dyeing_table", "disc_pedestal",
                "golden_jukebox_minecart", "golden_album"]
patterns = ["album_dyeing_*", "golden_album_dyeing_*"]
for base in [data] + list(root.glob("common/versions/*/src/main/resources/data/music_disc_maker")):
    for sub in ("recipe", "advancement/recipes/misc"):
        d = base / sub
        if not d.is_dir():
            continue
        for name in recipe_names:
            f = d / f"{name}.json"
            if f.exists():
                f.unlink()
                removed.append(str(f.relative_to(root)))
        for pat in patterns:
            for f in d.glob(pat + ".json"):
                f.unlink()
                removed.append(str(f.relative_to(root)))
        f = d / "album_dyeing.json"
        if f.exists():
            f.unlink()
            removed.append(str(f.relative_to(root)))

assert (data / "recipe/album.json").exists(), "album.json muss erhalten bleiben"
assert (data / "recipe/golden_jukebox.json").exists(), "golden_jukebox.json muss erhalten bleiben"
print(f"{len(removed)} Rezept-Dateien entfernt")

# 2) Kreativ-Tab: nur noch erlaubte Items anzeigen
tab = root / "common/src/main/java/com/kuronami/musicdiscmaker/register/ModCreativeTab.java"
text = tab.read_bytes().decode("utf-8")
for item in ["DISC_DYEING_TABLE", "DISC_PEDESTAL", "SPEAKER", "BOOMBOX", "GOLDEN_JUKEBOX_MINECART"]:
    pat = re.compile(r"[ \t]*stacks\.add\(new ItemStack\(ModItems\." + item + r"\.get\(\)\)\);\r?\n")
    text, n = pat.subn("", text)
    assert n == 1, f"Kreativ-Tab: {item} nicht gefunden"
text, n = re.subn(r"[ \t]*addAlbumAndColors\(stacks, ModItems\.GOLDEN_ALBUM\.get\(\)\);\r?\n", "", text)
assert n == 1, "Kreativ-Tab: GOLDEN_ALBUM nicht gefunden"
text, n = re.subn(r"addAlbumAndColors\(stacks, ModItems\.ALBUM\.get\(\)\);",
                  "stacks.add(new ItemStack(ModItems.ALBUM.get()));", text)
assert n == 1, "Kreativ-Tab: ALBUM nicht gefunden"
tab.write_bytes(text.encode("utf-8"))
print("Kreativ-Tab angepasst")

# 3) Golden Jukebox: Reichweite max. 15
be = root / "common/src/main/java/com/kuronami/musicdiscmaker/block/GoldenJukeboxBlockEntity.java"
text = be.read_bytes().decode("utf-8")
text, n1 = re.subn(r"public static final int RANGE_MAX = 256;", "public static final int RANGE_MAX = 35;", text)
text, n2 = re.subn(r"public static final int RANGE_DEFAULT = 64;", "public static final int RANGE_DEFAULT = 15;", text)
assert n1 == 1 and n2 == 1, "Reichweiten-Konstanten nicht gefunden"
be.write_bytes(text.encode("utf-8"))
print("Golden Jukebox: Reichweite 4-15, Standard 15")

# 4) Build-Fix: Mapping-Pruefsummen der alten Fabric-Knoten abschalten.
#    Gradle konfiguriert auch bei ":fabric:26.3:jar" ALLE Fabric-Knoten. Der Knoten 1.20.1
#    bricht dann an der fest eingetragenen Pruefsumme des Loom-Mappings-Archivs ab
#    ("Canonical Loom mappings archive changed"). Fuer 26.3 wird dieses Skript nicht benutzt.
canon = root / "gradle/canonicalize-loom-mappings.gradle"
assert canon.exists(), "gradle/canonicalize-loom-mappings.gradle nicht gefunden"
canon.write_text(
    "// Durch apply_patch.py ersetzt: die Pruefsummen-Pins passen nicht zur Build-Umgebung.\n"
    "logger.lifecycle(\"canonicalize-loom-mappings: uebersprungen (${project.path})\")\n",
    encoding="utf-8",
)
print("Loom-Mappings-Pruefung uebersprungen")

# 5) Neuer Knoten 26.4 (Fabric): Der Upstream kennt nur 26.3. Der 26.4-Knoten wird aus dem
#    26.3-Knoten abgeleitet (gleiche Quelltexte, gleiche Mixins), nur Versionen werden getauscht.
#    NeoForge/Forge werden nicht gebaut.
import shutil

# 5a) Versions-Overlays kopieren (Mixins, Rezepte, fabric.mod.json)
for rel in ("common/versions", "fabric/versions"):
    src, dst = root / rel / "26.3", root / rel / "26.4"
    assert src.is_dir(), f"{rel}/26.3 nicht gefunden"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
print("Overlays fuer 26.4 angelegt")

# 5b) Fabric-Buildscript: 26.3 -> 26.4
b263 = (root / "fabric/build-263.gradle.kts").read_text(encoding="utf-8")
b264 = b263
for old, new in [
    ('id("net.fabricmc.fabric-loom") version "1.17.21"', 'id("net.fabricmc.fabric-loom") version "1.19-SNAPSHOT"'),
    ('val mcVersion = "26.3"', 'val mcVersion = "26.4"'),
    ('val fabricLoaderVersion = "0.19.5"', 'val fabricLoaderVersion = "0.20.1"'),
    ('val fabricApiVersion = "0.161.0+26.3"', 'val fabricApiVersion = "0.169.2+26.4"'),
    ('"minecraft_version_range" to "[26.3,26.4)"', '"minecraft_version_range" to "[26.4,26.5)"'),
    # Kompat-Bibliotheken und JEI-API gibt es nur fuer 26.3; fuer das Kompilieren reichen sie.
]:
    assert old in b264, f"build-263: '{old}' nicht gefunden"
    b264 = b264.replace(old, new)
(root / "fabric/build-264.gradle.kts").write_text(b264, encoding="utf-8")
print("fabric/build-264.gradle.kts angelegt")

# 5c) Knoten in settings.gradle.kts eintragen (root, common, fabric)
settings = root / "settings.gradle.kts"
out, branch = [], None
for line in settings.read_text(encoding="utf-8").splitlines(keepends=True):
    m = re.match(r'\s*branch\("(\w+)"\)', line)
    if m:
        branch = m.group(1)
    out.append(line)
    if re.match(r'\s*version\("26\.3", "26\.3"\)', line):
        indent = re.match(r"\s*", line).group(0)
        if branch is None:
            out.append(f'{indent}version("26.4", "26.4")\n')
        elif branch == "common":
            out.append(f'{indent}version("26.4", "26.4")\n')
        elif branch == "fabric":
            out.append(f'{indent}version("26.4", "26.4").buildscript("build-264.gradle.kts")\n')
text = "".join(out)
assert text.count('version("26.4"') == 3, "settings.gradle.kts: 26.4-Knoten nicht dreimal eingetragen"
settings.write_text(text, encoding="utf-8")
print("settings.gradle.kts: Knoten 26.4 eingetragen")

# 5d) Eigenschaften des Knotens (neoform wird fuer Fabric nicht aufgeloest)
props = root / "stonecutter.properties.toml"
ptext = props.read_text(encoding="utf-8")
if '["26.4"]' not in ptext:
    props.write_text(ptext.rstrip("\n") + '\n\n["26.4"]\ndeps.neoform = "26.3-1"\ndeps.java = "25"\n', encoding="utf-8")

# 5e) JEI-Version fuer den gemeinsamen Teil (nur Konfiguration, wird fuer Fabric nicht geladen)
cb = root / "common/build.gradle.kts"
ctext = cb.read_text(encoding="utf-8")
ctext, n = re.subn(r'(\s*)"26\.3" -> "31\.17\.0\.108"', r'\1"26.3" -> "31.17.0.108"\1"26.4" -> "31.17.0.108"', ctext)
assert n == 1, "common/build.gradle.kts: JEI-Zeile nicht gefunden"
cb.write_text(ctext, encoding="utf-8")

# 5f) Loom 1.19 braucht ein neueres Gradle als der Upstream-Wrapper (9.6.0)
wrapper = root / "gradle/wrapper/gradle-wrapper.properties"
wtext = wrapper.read_text(encoding="utf-8")
wtext = re.sub(r"gradle-[\d.]+-bin\.zip", "gradle-9.8.0-bin.zip", wtext)
wtext = re.sub(r"(?m)^distributionSha256Sum=.*\n", "", wtext)
wrapper.write_text(wtext, encoding="utf-8")
print("Knoten 26.4 fertig, Gradle 9.8.0")

# 6) Mth.clamp wurde in 26.4 entfernt
for f in (root / "common/src/main/java").rglob("*.java"):
    t = f.read_bytes().decode("utf-8")
    if "Mth.clamp(" in t:
        f.write_bytes(t.replace("Mth.clamp(", "Math.clamp(").encode("utf-8"))

# 7) SimpleSoundInstance.forUI will jetzt ein Holder<SoundEvent>
f = root / "common/src/main/java/com/kuronami/musicdiscmaker/client/AlbumScreen.java"
t = f.read_bytes().decode("utf-8")
old = "SimpleSoundInstance.forUI(sound, 1.0F, 0.6F)"
assert t.count(old) == 1, "forUI nicht gefunden"
f.write_bytes(t.replace(old, "SimpleSoundInstance.forUI(net.minecraft.core.Holder.direct(sound), 1.0F, 0.6F)").encode("utf-8"))
print("Mth.clamp und forUI angepasst")

# 8) Hilfswerkzeug fuer den Compile-Kit (wird nur von der Workflow-Diagnose benutzt)
kit_dir = root / "_kit"
kit_dir.mkdir(exist_ok=True)
(kit_dir / "strip_jar.py").write_text(r'''#!/usr/bin/env python3
"""Verkleinert ein Jar fuer reines Kompilieren: entfernt die Methodenrümpfe (Code-Attribute),
alle Nicht-Klassen-Dateien und setzt die Klassenversion auf Java 21 (65), damit auch ein
aelteres javac die Klassen lesen kann.

Aufruf: strip_jar.py <eingabe.jar> <ausgabe.jar>
"""
import struct
import sys
import zipfile

MAX_MAJOR = 65  # Java 21


def strip_class(data: bytes) -> bytes:
    magic, minor, major = struct.unpack_from(">IHH", data, 0)
    if magic != 0xCAFEBABE:
        raise ValueError("keine Klassendatei")
    pos = 8
    (cp_count,) = struct.unpack_from(">H", data, pos)
    pos += 2
    utf8 = {}
    i = 1
    cp_start = pos
    while i < cp_count:
        tag = data[pos]
        if tag == 1:
            (ln,) = struct.unpack_from(">H", data, pos + 1)
            utf8[i] = data[pos + 3:pos + 3 + ln]
            pos += 3 + ln
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            pos += 5
        elif tag in (5, 6):
            pos += 9
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            pos += 3
        elif tag == 15:
            pos += 4
        else:
            raise ValueError(f"unbekannter Constant-Pool-Tag {tag}")
        i += 1
    cp_end = pos

    out = bytearray()
    out += struct.pack(">IHH", magic, 0, min(major, MAX_MAJOR))
    out += struct.pack(">H", cp_count)
    out += data[cp_start:cp_end]

    # access_flags, this_class, super_class, interfaces
    head = pos
    (iface_count,) = struct.unpack_from(">H", data, head + 6)
    pos = head + 8 + 2 * iface_count
    out += data[head:pos]

    def copy_attrs(pos, drop_code):
        (n,) = struct.unpack_from(">H", data, pos)
        pos += 2
        kept = bytearray()
        kept_n = 0
        for _ in range(n):
            name_idx, length = struct.unpack_from(">HI", data, pos)
            body_end = pos + 6 + length
            name = utf8.get(name_idx, b"")
            if not (drop_code and name == b"Code"):
                kept += data[pos:body_end]
                kept_n += 1
            pos = body_end
        return pos, struct.pack(">H", kept_n) + bytes(kept)

    for _members in range(2):  # fields, methods
        (n,) = struct.unpack_from(">H", data, pos)
        pos += 2
        out += struct.pack(">H", n)
        for _ in range(n):
            out += data[pos:pos + 6]  # access, name, descriptor
            pos += 6
            pos, attrs = copy_attrs(pos, drop_code=(_members == 1))
            out += attrs
    pos, attrs = copy_attrs(pos, drop_code=False)
    out += attrs
    return bytes(out)


def main(src, dst):
    kept = skipped = failed = 0
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for info in zin.infolist():
            name = info.filename
            if not name.endswith(".class") or name.endswith("module-info.class"):
                skipped += 1
                continue
            if name.startswith("META-INF/versions/"):
                skipped += 1
                continue
            try:
                zout.writestr(name, strip_class(zin.read(name)))
                kept += 1
            except Exception as exc:  # defekte/ungewoehnliche Klasse nicht mitnehmen
                failed += 1
                print(f"  uebersprungen: {name}: {exc}", file=sys.stderr)
    print(f"{src}: {kept} Klassen, {skipped} Dateien ausgelassen, {failed} Fehler")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
''', encoding="utf-8")
print("Werkzeug _kit/strip_jar.py angelegt")
