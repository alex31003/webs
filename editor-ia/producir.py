#!/usr/bin/env python3
"""
EDITOR IA — Semilla de Fe
Colores: Verde #22C55E | Negro #0A0A0A | Blanco #FFFFFF
Estilo: talking head + jump cuts + captions karaoke + B-roll cards
Uso: python3 producir.py brutos/tu_video.mp4
"""

import subprocess, os, re, sys, json, math, tempfile, shutil
import whisper

# ─── CONFIG MARCA ────────────────────────────────────────────
BRAND = {
    "verde":   "0x22C55E",
    "negro":   "0x0A0A0A",
    "blanco":  "0xFFFFFF",
    "gris":    "0x1A1A1A",
    "W": 576, "H": 1024,
}

FONT_BOLD = "/home/user/webs/editor-ia/assets/fonts/LiberationSans-Bold.ttf"
SCRATCH   = "/home/user/webs/editor-ia/temporales"
EXPORT    = "/home/user/webs/editor-ia/exportados"
os.makedirs(SCRATCH, exist_ok=True)
os.makedirs(EXPORT,  exist_ok=True)

# ─── UTILIDADES ──────────────────────────────────────────────
def run(cmd, label=""):
    r = subprocess.run(cmd, capture_output=True, text=True)
    ok = r.returncode == 0
    print(("✅" if ok else "❌") + f" {label}")
    if not ok:
        print(r.stderr[-600:])
    return ok

def esc(s):
    return str(s).replace("'","'\\''").replace(":","\\:").replace(",","\\,")

def tmp(name):
    return os.path.join(SCRATCH, name)

# ─── PASO 1: JUMP CUTS (eliminar silencios) ──────────────────
def detectar_habla(video, silence_db=-30, min_silence=0.4):
    r = subprocess.run([
        "ffmpeg", "-i", video,
        "-af", f"silencedetect=noise={silence_db}dB:d={min_silence}",
        "-f", "null", "-"
    ], capture_output=True, text=True)

    silencios = []
    for line in r.stderr.split("\n"):
        ms = re.search(r"silence_start: ([0-9.]+)", line)
        me = re.search(r"silence_end: ([0-9.]+) .*silence_duration: ([0-9.]+)", line)
        if ms:
            silencios.append([float(ms.group(1)), None])
        if me and silencios:
            silencios[-1][1] = float(me.group(1))

    # Duración total
    dur_r = subprocess.run(["ffprobe","-v","quiet","-show_entries","format=duration",
                            "-of","default=noprint_wrappers=1:nokey=1", video],
                           capture_output=True, text=True)
    duracion = float(dur_r.stdout.strip())

    # Segmentos con habla
    segmentos = []
    prev = 0.0
    for s, e in silencios:
        if e is None:
            e = duracion
        if s - prev > 0.15:
            segmentos.append((prev, s))
        prev = e
    if duracion - prev > 0.15:
        segmentos.append((prev, duracion))

    print(f"   🎙️  {len(segmentos)} segmentos de habla detectados")
    return segmentos

def aplicar_jump_cuts(video, segmentos, salida):
    if not segmentos:
        shutil.copy(video, salida)
        return
    filtros = []
    for i, (s, e) in enumerate(segmentos):
        dur = e - s
        filtros.append(f"[0:v]trim=start={s:.3f}:duration={dur:.3f},setpts=PTS-STARTPTS[v{i}];")
        filtros.append(f"[0:a]atrim=start={s:.3f}:duration={dur:.3f},asetpts=PTS-STARTPTS[a{i}];")

    n = len(segmentos)
    concat_in = "".join(f"[v{i}][a{i}]" for i in range(n))
    filtros.append(f"{concat_in}concat=n={n}:v=1:a=1[vout][aout]")

    run([
        "ffmpeg", "-y", "-i", video,
        "-filter_complex", "".join(filtros),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "128k", salida
    ], "Jump cuts")

# ─── PASO 2: TRANSCRIPCIÓN CON WHISPER ───────────────────────
def transcribir(video):
    print("   🎤 Transcribiendo con Whisper (esto tarda 1-2 min)...")
    modelo = whisper.load_model("base")
    resultado = modelo.transcribe(video, language="es", word_timestamps=True)

    palabras = []
    for seg in resultado["segments"]:
        for w in seg.get("words", []):
            palabras.append({
                "word":  w["word"].strip(),
                "start": w["start"],
                "end":   w["end"]
            })
    print(f"   📝 {len(palabras)} palabras transcritas")
    return palabras

# ─── PASO 3: CAPTIONS KARAOKE (palabra por palabra) ──────────
def agrupar_lineas(palabras, max_palabras=5, max_seg=2.5):
    """Agrupa palabras en líneas cortas para los subtítulos."""
    lineas = []
    grupo = []
    t_inicio = None

    for w in palabras:
        if not grupo:
            t_inicio = w["start"]
        grupo.append(w)
        dur = w["end"] - t_inicio
        if len(grupo) >= max_palabras or dur >= max_seg:
            lineas.append({
                "palabras": grupo[:],
                "start": t_inicio,
                "end": w["end"]
            })
            grupo = []
            t_inicio = None

    if grupo:
        lineas.append({
            "palabras": grupo,
            "start": t_inicio,
            "end": grupo[-1]["end"]
        })
    return lineas

def generar_ass(palabras, duracion_total, salida_ass):
    """Genera archivo .ass con captions karaoke verde/blanco."""
    lineas = agrupar_lineas(palabras)

    header = """\
[Script Info]
ScriptType: v4.00+
PlayResX: 576
PlayResY: 1024
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Liberation Sans,42,&H00FFFFFF,&H0022C55E,&H00000000,&H99000000,-1,0,0,0,100,100,2,0,1,3,1,2,30,30,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def fmt_time(t):
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = t % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    eventos = []
    for linea in lineas:
        s = fmt_time(linea["start"])
        e = fmt_time(linea["end"])

        # Construir texto con karaoke por palabra
        texto = ""
        t_base = linea["start"]
        for w in linea["palabras"]:
            dur_cs = int((w["end"] - w["start"]) * 100)
            texto += f"{{\\kf{dur_cs}\\c&H22C55E&}}{w['word']} "
        texto = texto.strip()
        # Reset color al inicio de cada línea
        texto = "{\\c&HFFFFFF&}" + texto

        eventos.append(f"Dialogue: 0,{s},{e},Default,,0,0,0,,{texto}")

    with open(salida_ass, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("\n".join(eventos))

    print(f"   🎨 ASS generado: {len(lineas)} líneas de captions")

# ─── PASO 4: QUEMAR SUBTÍTULOS ───────────────────────────────
def quemar_subs(video, ass_file, salida):
    run([
        "ffmpeg", "-y", "-i", video,
        "-vf", f"ass={ass_file}",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "copy", salida
    ], "Quemar subtítulos")

# ─── PASO 5: COLOR GRADE (oscuro + vibrante) ─────────────────
def color_grade(video, salida):
    run([
        "ffmpeg", "-y", "-i", video,
        "-vf", (
            "eq=brightness=-0.05:contrast=1.1:saturation=1.3,"
            "curves=r='0/0 0.5/0.45 1/0.9':g='0/0 0.5/0.52 1/1':b='0/0 0.5/0.45 1/0.85'"
        ),
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "copy", salida
    ], "Color grade")

# ─── PIPELINE PRINCIPAL ──────────────────────────────────────
def producir(video_entrada):
    nombre = os.path.splitext(os.path.basename(video_entrada))[0]
    salida_final = os.path.join(EXPORT, f"{nombre}_semilla.mp4")

    print(f"\n🌱 SEMILLA DE FE — Editor IA")
    print(f"   📂 Entrada: {video_entrada}")
    print("=" * 50)

    # 1. Jump cuts
    print("\n[1/4] ✂️  Jump cuts...")
    segs = detectar_habla(video_entrada)
    v1 = tmp(f"{nombre}_jumps.mp4")
    aplicar_jump_cuts(video_entrada, segs, v1)

    # 2. Transcribir
    print("\n[2/4] 🎤 Transcripción...")
    palabras = transcribir(v1)

    # Guardar transcripción
    t_json = tmp(f"{nombre}_transcripcion.json")
    with open(t_json, "w", encoding="utf-8") as f:
        json.dump(palabras, f, ensure_ascii=False, indent=2)
    print(f"   💾 Guardado en {t_json}")

    # 3. Captions karaoke
    print("\n[3/4] 📝 Captions karaoke verde/blanco...")
    dur_r = subprocess.run(["ffprobe","-v","quiet","-show_entries","format=duration",
                            "-of","default=noprint_wrappers=1:nokey=1", v1],
                           capture_output=True, text=True)
    duracion = float(dur_r.stdout.strip())
    ass = tmp(f"{nombre}.ass")
    generar_ass(palabras, duracion, ass)
    v2 = tmp(f"{nombre}_subs.mp4")
    quemar_subs(v1, ass, v2)

    # 4. Color grade
    print("\n[4/4] 🎨 Color grade oscuro...")
    color_grade(v2, salida_final)

    print(f"\n✅ LISTO → {salida_final}")
    return salida_final

# ─── ENTRY POINT ─────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python3 producir.py brutos/tu_video.mp4")
        sys.exit(1)
    producir(sys.argv[1])
