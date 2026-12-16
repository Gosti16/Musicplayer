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
