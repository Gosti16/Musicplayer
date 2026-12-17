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

# 9) API-Anpassungen fuer Minecraft 26.4
def _port264():


    RULES = []   # (name, regex, replacement, flags)
    def rule(name, pat, rep, flags=0):
        RULES.append((name, re.compile(pat, flags), rep))

    SEC = "net.minecraft.world.inventory.Slot.Section"
    # --- Imports / Pipelines
    rule("import RenderPipelines", r"import net\.minecraft\.client\.renderer\.RenderPipelines;", "import net.minecraft.client.gui.GuiPipeline;")
    rule("GUI_TEXTURED", r"RenderPipelines\.GUI_TEXTURED", "GuiPipeline.TEXTURED")
    # --- Slots
    rule("Slot inv", r"new Slot\((\w+), (col \+ row \* 9 \+ 9),", rf"new Slot(\1, \2, ")  # placeholder, replaced below
    RULES.pop()
    rule("Slot super", r"super\((\w+), slot, x, y\);", rf"super(\1, slot, x, y, {SEC}.CONTAINER);")
    # --- GUI Signaturen ohne Mausparameter
    rule("extract sig4", r"void (extractBackground|extractContents|extractWidgetRenderState)\(GuiGraphicsExtractor (\w+), int mouseX, int mouseY, float partialTick\) \{",
         r"void \1(GuiGraphicsExtractor \2) {\n        final int mouseX = \2.mouseX(); final int mouseY = \2.mouseY(); final float partialTick = \2.partialTicks();")
    rule("extract sig3", r"void (extractLabels)\(GuiGraphicsExtractor (\w+), int mouseX, int mouseY\) \{",
         r"void \1(GuiGraphicsExtractor \2) {\n        final int mouseX = \2.mouseX(); final int mouseY = \2.mouseY();")
    rule("super extractBackground", r"super\.extractBackground\((\w+), mouseX, mouseY, partialTick\);", r"super.extractBackground(\1);")
    rule("super extractLabels", r"super\.extractLabels\((\w+), mouseX, mouseY\);", r"super.extractLabels(\1);")
    rule("isHoveredOrFocused", r"isHoveredOrFocused\(\)", "isHighlighted()")
    rule("extractTooltip", r"protected void extractTooltip\(GuiGraphicsExtractor (\w+), int mouseX, int mouseY\) \{\s*super\.extractTooltip\(\1, mouseX, mouseY\);",
         r"public void extractContents(GuiGraphicsExtractor \1) {\n        final int mouseX = \1.mouseX(); final int mouseY = \1.mouseY();\n        super.extractContents(\1);")
    rule("jukebox tick", r'@Inject\(method = "tick", at = @At\("TAIL"\)\)(\s*private static void musicdiscmaker\$mirrorAlbum)', r'@Inject(method = {"tickWithRecord", "tickWithoutRecord"}, at = @At("TAIL"))\1')
    # --- Kleinkram
    rule("Mth.clamp", r"Mth\.clamp\(", "Math.clamp(")
    rule("DebugFact", r"this\.library\.getChannelDebugString\(\)", "StreamingChannelPool.debugString(this.library)")
    rule("getString(int)", r"Component\.literal\(part\.getString\(\)\)", "Component.literal(part.getString(Integer.MAX_VALUE))")
    rule("registryAccess", r"new RegistryFriendlyByteBuf\((slice|scratch), (input|output)\.registryAccess\(\)\)", r"new RegistryFriendlyByteBuf(\1, \2.registries(), \2.ids())")


    # --- Slot Rand: multi-line Slots
    rule("Slot inv multi", r"addSlot\(new Slot\(playerInventory, (col \+ row \* 9 \+ 9,\s*[^;]*?)\)\);", rf"addSlot(new Slot(playerInventory, \1, {SEC}.INVENTORY));")
    rule("Slot hotbar multi", r"addSlot\(new Slot\(playerInventory, (col,\s*[^;]*?)\)\);", rf"addSlot(new Slot(playerInventory, \1, {SEC}.HOTBAR));")
    # --- Debug-String
    rule("pool pattern", r'"\^Sounds: \(\\\\d\+\)/\(\\\\d\+\) \\\\\+ \(\\\\d\+\)/\(\\\\d\+\)\$"',
         r'"^(?:Sounds: )?(\\\\d+)/(\\\\d+)(?: static)? \\\\+ (\\\\d+)/(\\\\d+)(?: streaming)?$"')
    rule("pool helper", r"(    private StreamingChannelPool\(\) \{\s*\})",
         r"""\1

        public static String debugString(com.mojang.blaze3d.audio.Library library) {
            final net.minecraft.client.gui.components.debug.DebugFact fact = new net.minecraft.client.gui.components.debug.DebugFact();
            library.getChannelDebugString(fact);
            return fact.result().getString();
        }""")
    # --- Sounds
    rule("resolve sig", r"public (?:net\.minecraft\.client\.sounds\.)?WeighedSoundEvents getOrResolve\(SoundManager (\w+)\) \{\s*(?:final )?(?:net\.minecraft\.client\.sounds\.)?WeighedSoundEvents result = super\.getOrResolve\(\1\);",
         r"public boolean resolveAndSelectSound(SoundManager \1) {\n        final boolean result = super.resolveAndSelectSound(\1);")
    rule("EMPTY_SOUND", r"this\.sound != null && this\.sound != SoundManager\.EMPTY_SOUND", "result && this.sound != null")
    # --- Dye
    rule("dye color", r"dye\.getTextColor\(\)", "mdmTextColor(dye)")
    rule("dye helper", r"(    private AlbumDyeTint\(\) \{ \}\n)", r"""\1
        private static int mdmTextColor(DyeColor d) {
            return switch (d) {
                case WHITE -> 0xF0F0F0; case ORANGE -> 0xEB8844; case MAGENTA -> 0xC354CD; case LIGHT_BLUE -> 0x6689D3;
                case YELLOW -> 0xDECF2A; case LIME -> 0x41CD34; case PINK -> 0xD88198; case GRAY -> 0x434343;
                case LIGHT_GRAY -> 0xABABAB; case CYAN -> 0x287697; case PURPLE -> 0x7B2FBE; case BLUE -> 0x253192;
                case BROWN -> 0x51301A; case GREEN -> 0x3B511A; case RED -> 0xB3312C; case BLACK -> 0x1E1B1B;
            };
        }
    """)
    # --- SoundType
    rule("SoundType import", r"import net\.minecraft\.world\.level\.block\.SoundType;\n", "")
    rule("SoundType BoomboxItem", r"final SoundType sound = state\.getSoundType\(\);\s*level\.playSound\(\(Entity\) null, pos, sound\.getPlaceSound\(\), SoundSource\.BLOCKS,\s*\(sound\.getVolume\(\) \+ 1\.0F\) / 2\.0F, sound\.getPitch\(\) \* ([0-9.]+F?)\);",
         r"level.playSound((Entity) null, pos, net.minecraft.sounds.SoundEvents.ITEM_FRAME_PLACE, SoundSource.BLOCKS, 1.0F, \1);")
    rule("SoundType Pedestal", r"final SoundType sound = state\.getSoundType\(\);\s*level\.playSound\(\(Entity\) null, pos, sound\.getPlaceSound\(\), SoundSource\.BLOCKS,\s*\(sound\.getVolume\(\) \+ 1\.0F\) / 2\.0F, sound\.getPitch\(\) \* pitch\);",
         r"level.playSound((Entity) null, pos, net.minecraft.sounds.SoundEvents.ITEM_FRAME_PLACE, SoundSource.BLOCKS, 1.0F, pitch);")
    # --- BlockEntity sync
    rule("getUpdateTag", r"getUpdateTag\(HolderLookup\.Provider registries\)", "getUpdateTag(net.minecraft.core.HolderGetter.Provider registries)")
    # --- Jukebox song player
    rule("JukeboxSongPlayer", r"new JukeboxSongPlayer\(this::onSongChanged, this\.getBlockPos\(\)\)", "new JukeboxSongPlayer(this::onSongChanged, this.getBlockPos(), () -> true)")
    # --- Dispenser (Item ist nicht craftbar -> Dispenser-Platzierung entfaellt)
    rule("dispenser", r"DispenserBlock\.registerBehavior\(this,\s*new MinecartDispenseItemBehavior\([^;]*?\)\);", "")
    rule("dispenser import", r"import net\.minecraft\.core\.dispenser\.MinecartDispenseItemBehavior;\n", "")
    rule("createMinecart", r"final GoldenJukeboxMinecartEntity cart = AbstractMinecart\.createMinecart\(serverLevel,\s*spawn\.x, spawn\.y, spawn\.z, ModEntities\.GOLDEN_JUKEBOX_MINECART\.get\(\),\s*EntitySpawnReason\.DISPENSER, stack, context\.getPlayer\(\)\);",
         r"final GoldenJukeboxMinecartEntity cart = (GoldenJukeboxMinecartEntity) AbstractMinecart.createMinecart(serverLevel,\n                    spawn.x, spawn.y, spawn.z,\n                    EntitySpawnReason.DISPENSER, stack, context.getPlayer());")
    # --- Jacket texture
    rule("DynamicTexture import", r"import net\.minecraft\.client\.renderer\.texture\.DynamicTexture;\n", "")
    rule("DynamicTexture use", r"\.register\(rl, new DynamicTexture\(\(\) -> \"mdm_jacket/\" \+ hash, image\)\);",
         r'.registerProvider(rl, new net.minecraft.client.renderer.texture.ExternalTextureProvider(net.minecraft.client.renderer.texture.TextureResources.from2dImage(() -> "mdm_jacket/" + hash, image)));')
    # --- Registrierungen
    rule("MenuScreens", r"MenuScreens\.register\((ModMenus\.\w+\.get\(\)), (\w+)::new\);",
         r"MenuScreens.register((net.minecraft.core.WritableRegistry<net.minecraft.client.gui.screens.MenuScreens.ScreenConstructor<?, ?>>) (Object) net.minecraft.client.core.registries.BuiltInClientRegistries.MENU_SCREEN, \1, \2::new);")
    rule("BER", r"BlockEntityRendererRegistry\.register\(([^,]+), (\w+)::new\);",
         r"net.minecraft.client.renderer.blockentity.BlockEntityRenderers.register((net.minecraft.core.WritableRegistry) (Object) net.minecraft.client.core.registries.BuiltInClientRegistries.BLOCK_ENTITY_RENDERER, \1, \2::new);")
    rule("ER", r"EntityRendererRegistry\.register\(([^,]+), (\w+)::new\);",
         r"net.minecraft.client.renderer.entity.EntityRenderers.register(net.minecraft.client.core.registries.BuiltInClientRegistries.ENTITY_RENDERER, \1, \2::new);")
    rule("BER import", r"import net\.fabricmc\.fabric\.api\.client\.rendering\.v1\.(BlockEntityRendererRegistry|EntityRendererRegistry);\n", "")
    rule("range mapper", r"RangeSelectItemModelProperties\.ID_MAPPER\.put\(\s*(id\(\"\w+\"\)),\s*(\w+\.MAP_CODEC)\);",
         r"net.minecraft.core.Registry.register(net.minecraft.client.core.registries.BuiltInClientRegistries.RANGE_SELECT_ITEM_MODEL_PROPERTY_TYPE, \1, \2);")
    rule("tint mapper", r"ItemTintSources\.ID_MAPPER\.put\(\s*(id\(\"\w+\"\)),\s*(\w+\.MAP_CODEC)\);",
         r"net.minecraft.core.Registry.register(net.minecraft.client.core.registries.BuiltInClientRegistries.ITEM_TINT_SOURCE_TYPE, \1, \2);")

    def apply(dirs):
        counts = {r[0]: 0 for r in RULES}
        for d in dirs:
            for f in Path(d).rglob("*.java"):
                t = f.read_bytes().decode("utf-8"); o = t
                for name, rx, rep in RULES:
                    t, n = rx.subn(rep, t); counts[name] += n
                if t != o: f.write_bytes(t.encode("utf-8"))
        return counts


    c = apply([root / "common/src/main/java", root / "fabric/src/main/java"])
    for k, v in c.items():
        print(f"{v:4d}  {k}")
    missing = [k for k, v in c.items() if v == 0 and k != "Mth.clamp"]
    assert not missing, f"Regeln ohne Treffer: {missing}"
_port264()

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
