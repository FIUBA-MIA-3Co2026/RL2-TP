#!/usr/bin/env python3
"""Índice y transcripción de los videos de la cursada con Cohere Transcribe (transcribe.cpp en Docker).

  python3 tools/transcripcion/transcribir.py indice                rehace cursada/INDICE.md
  python3 tools/transcripcion/transcribir.py transcribir           los videos que no tienen transcript
  python3 tools/transcripcion/transcribir.py transcribir 3 14      solo esos números de video
  python3 tools/transcripcion/transcribir.py transcribir --rehacer 3
  python3 tools/transcripcion/transcribir.py reparar               los tramos incompletos, en dos mitades

Cada video deja en cursada/transcripts/ un <video>.txt (texto por tramo con su minuto), un <video>.srt
(subtítulos; el tiempo dentro de cada tramo es aproximado, repartido por largo del texto) y un
<video>.jsonl (un registro por tramo). La imagen se construye con construir.sh.

Lo que se aprendió en ESP32-VAD con este modelo: con más de 1 o 2 minutos de audio devuelve una o dos
palabras, así que el audio se corta en tramos de 30 s como máximo, en las pausas (la parte más baja de
la energía). Sobre silencio o ruido inventa frases ("Gracias.", "¡Suscríbete al canal!"): los tramos
sin voz no se mandan y las frases típicas se marcan como dudosas. El modelo no da marcas de tiempo.

El contenedor corre sin red, de solo lectura, sin root y sin capacidades; solo ve el modelo y los
tramos del video en curso, los dos de solo lectura. ffmpeg y el corte corren acá (numpy)."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CURSADA = ROOT / "cursada"
OUT = CURSADA / "transcripts"
INDEX = CURSADA / "INDICE.md"
MODEL = Path(os.environ.get("COHERE_MODEL", Path.home() / "Documents/IA_venvs/ESP32-VAD/data/models/cohere/"
                            "cohere-transcribe-03-2026-Q8_0.gguf"))
IMAGE = os.environ.get("IMAGE", "cohere-transcribe:275cd50")
MODEL_NAME = "Cohere Transcribe 03-2026 Q8_0 (transcribe.cpp 275cd50)"
SR = 16000
HOP = SR // 100  # frames of 10 ms

# Video number -> (title, PDF of the class in cursada/). New videos without an entry get a title from the
# file name and no PDF.
TEMAS = {
    1: ("TRPO", "uba-2026-mia-ar2-01.pdf"),
    2: ("PPO", "uba-2026-mia-ar2-01.pdf"),
    3: ("Ejemplo de PPO", "uba-2026-mia-ar2-01.pdf"),
    4: ("Ejemplo real de PPO", "uba-2026-mia-ar2-01.pdf"),
    5: ("Pipeline de RLHF con PPO", "uba-2026-mia-ar2-02.pdf"),
    6: ("RLHF: teoría", "uba-2026-mia-ar2-02.pdf"),
    7: ("Métricas en RLHF", "uba-2026-mia-ar2-02.pdf"),
    8: ("Resultados de RLHF", "uba-2026-mia-ar2-02.pdf"),
    9: ("RLAIF", "uba-2026-mia-ar2-02.pdf"),
    10: ("MARL: introducción", "uba-2026-mia-ar2-03.pdf"),
    11: ("MARL: arquitecturas", "uba-2026-mia-ar2-03.pdf"),
    12: ("MARL: bibliotecas", "uba-2026-mia-ar2-03.pdf"),
    13: ("MARL: juegos de Markov y en forma extensiva", "uba-2026-mia-ar2-03.pdf"),
    14: ("MARL: teoría de juegos y equilibrio de Nash", "uba-2026-mia-ar2-03b.pdf"),
    15: ("MARL: dilema del prisionero", "uba-2026-mia-ar2-03b.pdf"),
    16: ("MARL: Dec-POMDP", "uba-2026-mia-ar2-03b.pdf"),
    17: ("MARL: optimización multiobjetivo", "uba-2026-mia-ar2-03b.pdf"),
    18: ("MARL: comportamiento competitivo", "uba-2026-mia-ar2-03b.pdf"),
    19: ("MARL: comportamiento mixto", "uba-2026-mia-ar2-03b.pdf"),
}

# Stock phrases the model makes up on silence or noise, from ESP32-VAD/server/texto/transcriber.py
# (evaluations 24 and 25), on the text without accents or punctuation. A chunk is "dudoso" when nothing
# is left after removing them, or when it has one of the parliament / video sign-off ones anywhere.
STOCK = [r"(muchas )?gracias( a (todos|ustedes))?( por (ver|su atencion|mirar)( el (video|canal))?)?",
         r"(gracias )?(senor|senora) president[ae]", r"(gracias )?senorias", r"gracias doctor(a)?",
         r"suscribete al canal", r"no te olvides de suscribirte", r"subtitulos (realizados )?por .*",
         r"buenas (noches|tardes|dias)", r"(hola )?(que tal|bienvenidos)", r"chau", r"adios", r"(si|no)( (si|no))*"]
STOCK_ANYWHERE = [r"(senor|senora) president[ae]", r"senorias", r"suscrib", r"subtitulos"]


def doubtful(text):
    s = unicodedata.normalize("NFKD", text.lower())
    s = " ".join("".join(c for c in s if c.isalnum() or c.isspace()).split())
    if any(re.search(rf"\b{p}", s) for p in STOCK_ANYWHERE):
        return True
    for p in STOCK:
        s = re.sub(rf"\b{p}\b", " ", s)
    return not s.strip()


# ---------------------------------------------------------------- videos and index

def videos():
    """[(number, path)] of the course videos, by number."""
    found = []
    for p in CURSADA.glob("*.mp4"):
        m = re.search(r"_video_(\d+)$", p.stem)
        found.append((int(m.group(1)) if m else 10_000, p))
    return sorted(found)


def title(number, path):
    if number in TEMAS:
        return TEMAS[number][0]
    name = re.sub(r"^rl2_|_video_\d+$", "", path.stem).replace("_", " ")
    return name[:1].upper() + name[1:]


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(path)], capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def clock(seconds, hours=False):
    s = int(round(seconds))
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if hours or h else f"{m:02d}:{s:02d}"


def summary(stem):
    """What the .jsonl of a transcribed video says: counts of chunks by state and processing time."""
    path = OUT / f"{stem}.jsonl"
    c = {"tramos": 0, "dudoso": 0, "incompleto": 0, "error": 0, "omitido": 0, "segundos": 0.0}
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        r = json.loads(line)
        c["tramos"] += 1
        c["segundos"] += r.get("segundos", 0.0)
        for k in ("dudoso", "incompleto", "error", "omitido"):
            c[k] += bool(r.get(k))
    return c


def write_index():
    rows, total, done_s = [], 0.0, 0.0
    vids = videos()
    n_done = 0
    for number, path in vids:
        d = duration(path)
        total += d
        pdf = TEMAS.get(number, (None, None))[1]
        txt = OUT / f"{path.stem}.txt"
        if txt.exists():
            n_done += 1
            done_s += d
            s = summary(path.stem) or {}
            notes = [f"{s[k]} {k}{'s' if s[k] > 1 else ''}" for k in ("dudoso", "incompleto", "error")
                     if s.get(k)]
            state = (f"✅ [txt](transcripts/{txt.name}) · [srt](transcripts/{path.stem}.srt)"
                     + (f" ({', '.join(notes)})" if notes else ""))
        else:
            state = "⏳ falta"
        num = f"{number:02d}" if number < 10_000 else "—"
        pdf_cell = f"[{pdf.removesuffix('.pdf').removeprefix('uba-2026-mia-ar2-')}]({pdf})" if pdf else "—"
        rows.append(f"| {num} | {title(number, path)} | {clock(d)} | {pdf_cell} | {state} | "
                    f"[mp4]({path.name}) |")
    text = f"""# Aprendizaje por Refuerzo II: videos de la cursada

Transcripts: **{n_done} de {len(vids)}** videos ({clock(done_s, True)} de {clock(total, True)} de audio).
Índice generado por `tools/transcripcion/transcribir.py indice` el {date.today().isoformat()}; se rehace solo
después de cada transcripción.

| N° | Tema | Duración | Diapositivas | Transcript | Video |
|---:|------|---------:|:------------:|------------|:-----:|
{chr(10).join(rows)}

Los transcripts los hizo {MODEL_NAME} en Docker, sin red: el audio se corta en tramos de 30 s como máximo en
las pausas, y cada tramo lleva su minuto en el `.txt`. El modelo no da marcas de tiempo propias, así que
dentro de cada tramo el tiempo del `.srt` es aproximado. Las marcas de las notas:

- **dudoso**: el tramo es solo una frase que el modelo suele inventar sobre silencio o ruido
  ("Gracias.", "¡Suscríbete al canal!"). Va marcado con `[?]` en el `.txt`.
- **incompleto**: el decodificador empezó a repetirse y cortó; el texto del tramo puede estar cortado.
- **error**: el tramo no tiene texto.

Diapositivas: 01 = TRPO y PPO, 02 = RLHF, 03 = MARL parte 1, 03b = MARL parte 2 (teoría de juegos),
dp = consigna del desafío práctico ([uba-2026-mia-ar2-dp.pdf](uba-2026-mia-ar2-dp.pdf)).
"""
    INDEX.write_text(text)
    return n_done, len(vids)


# ---------------------------------------------------------------- audio

def extract(video, wav):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(video), "-vn",
                    "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(wav)], check=True)
    with wave.open(str(wav)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")


def energy(x):
    """(dB of each 10 ms frame, dB over 300 ms around each frame)."""
    n = len(x) // HOP
    power = (x[:n * HOP].astype(np.float32).reshape(n, HOP) ** 2).mean(axis=1) + 1.0
    return 10 * np.log10(power), 10 * np.log10(np.convolve(power, np.ones(30) / 30, mode="same"))


def quietest(smooth, lo, hi):
    """Frame of the quietest 300 ms in [lo, hi): the latest one, if several are within 3 dB."""
    window = smooth[lo:hi]
    return lo + int(np.nonzero(window <= window.min() + 3.0)[0][-1])


def chunks(x, hard=30.0, longest=28.0, shortest=12.0, min_voice_db=10.0):
    """[(start, end, voice)] in samples: pieces of at most `hard` seconds, cut at the quietest 300 ms
    between `shortest` and `longest` seconds into the piece. voice is False when the loud frames of the
    piece are less than min_voice_db above the floor of the whole video."""
    db, smooth = energy(x)
    n = len(db)
    floor = np.percentile(db, 10)
    cuts, start = [0], 0
    while n - start > hard * 100:
        start = quietest(smooth, start + int(shortest * 100), start + int(longest * 100))
        cuts.append(start)
    cuts.append(n)
    out = []
    for a, b in zip(cuts, cuts[1:]):
        voice = b - a >= 30 and np.percentile(db[a:b], 90) - floor >= min_voice_db
        out.append((a * HOP, len(x) if b == n else b * HOP, bool(voice)))
    return out


def write_wav(path, samples):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(samples.astype("<i2").tobytes())


# ---------------------------------------------------------------- container

def run_container(work, names, threads, label, seconds_by_name):
    """Yields the JSONL record of each chunk from transcribe-cli --batch, as they come out."""
    cmd = ["docker", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--user", "1000:1000",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "8g", "--pids-limit", "64",
           "-v", f"{MODEL}:/model.gguf:ro", "-v", f"{work}:/trabajo:ro", IMAGE,
           "-m", "/model.gguf", "-l", "es", "--threads", str(threads),
           "--batch", "/trabajo/lista.txt", "--batch-jsonl"]
    (work / "lista.txt").write_text("".join(f"/trabajo/{n}\n" for n in names))
    log = open(work / "stderr.log", "w")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True)
    t0, audio, done = time.monotonic(), 0.0, 0
    total = sum(seconds_by_name.values())
    for line in proc.stdout:
        line = line.strip()
        if not line.startswith("{"):
            continue
        rec = json.loads(line)
        if rec.get("type") == "batch_header":
            continue
        name = Path(rec["file"]).name
        done += 1
        audio += seconds_by_name.get(name, 0.0)
        el = time.monotonic() - t0
        print(f"  {label}: {done}/{len(names)} tramos, {clock(audio)} de {clock(total)} de audio en {clock(el)} "
              f"({audio / el:.2f}x tiempo real)", flush=True)
        yield name, rec
    proc.wait()
    log.close()
    if done < len(names):
        tail = (work / "stderr.log").read_text()[-1500:]
        raise RuntimeError(f"transcribe-cli salió con {proc.returncode} después de {done}/{len(names)} tramos:\n{tail}")


# ---------------------------------------------------------------- outputs

def cues(text, t0, t1, max_chars=110):
    """Subtitle cues for one chunk: sentences (or pieces of long ones) with time shared by length."""
    parts = []
    for sentence in re.split(r"(?<=[.!?…])\s+", text.strip()):
        while len(sentence) > max_chars:
            cut = sentence.rfind(", ", 0, max_chars)
            cut = cut + 1 if cut > max_chars // 3 else sentence.rfind(" ", 0, max_chars)
            if cut <= 0:
                break
            parts.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            parts.append(sentence)
    total = sum(len(p) for p in parts) or 1
    out, t = [], t0
    for p in parts:
        dt = (t1 - t0) * len(p) / total
        out.append((t, t + dt, p))
        t += dt
    return out


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_outputs(number, video, length, records):
    OUT.mkdir(exist_ok=True)
    stem = video.stem
    head = (f"# {title(number, video)} (video {number:02d})\n\n"
            f"Fuente: {video.name} · {clock(length)} · {MODEL_NAME} · {date.today().isoformat()}\n"
            "Un párrafo por tramo de hasta 30 s, con el minuto en que empieza. [?] = dudoso (frase que el "
            "modelo suele inventar sobre silencio o ruido); [incompleto] = el decodificador cortó una repetición.\n")
    paras, srt, k = [], [], 0
    for r in records:
        if r.get("omitido") or not r.get("texto"):
            continue
        mark = (" [?]" if r.get("dudoso") else "") + (" [incompleto]" if r.get("incompleto") else "")
        paras.append(f"[{clock(r['inicio'])}] {r['texto']}{mark}")
        for a, b, p in cues(r["texto"], r["inicio"], r["fin"]):
            k += 1
            srt.append(f"{k}\n{srt_time(a)} --> {srt_time(b)}\n{p}\n")
    files = {".txt": head + "\n" + "\n\n".join(paras) + "\n", ".srt": "\n".join(srt),
             ".jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)}
    # The .txt goes last: it is what marks the video as done.
    for ext in (".jsonl", ".srt", ".txt"):
        tmp = OUT / f".{stem}{ext}.part"
        tmp.write_text(files[ext])
        os.replace(tmp, OUT / f"{stem}{ext}")


def result(out):
    """Fields of a chunk record from its transcribe-cli JSONL line."""
    text = " ".join((out.get("text") or "").split())
    err = out.get("error")
    r = {"segundos": round((out.get("mel_ms", 0) + out.get("encode_ms", 0) + out.get("decode_ms", 0)) / 1000, 1)}
    if text:
        r["texto"] = text
        if doubtful(text):
            r["dudoso"] = True
        if err:
            r["incompleto"] = err
    else:
        r["error"] = err or "sin texto"
    return r


def repair_video(number, video, args):
    """Chunks left incomplete or without text, again in two halves cut at the quietest 300 ms between
    35 % and 65 % of the chunk. A chunk keeps the new text only if both halves come out complete."""
    path = OUT / f"{video.stem}.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    bad = [r for r in records if r.get("incompleto") or r.get("error")]
    if not bad:
        return
    label = f"{number:02d} {title(number, video)}"
    work = Path(tempfile.mkdtemp(prefix=f"{video.stem}.", dir=args.trabajo))
    try:
        os.chmod(work, 0o755)
        x = extract(video, work / "audio.wav")
        (work / "audio.wav").unlink()
        names, secs = [], {}
        for r in bad:
            a, b = int(r["inicio"] * SR), int(r["fin"] * SR)
            _, smooth = energy(x[a:b])
            mid = a + quietest(smooth, int(len(smooth) * 0.35), int(len(smooth) * 0.65)) * HOP
            for j, (s, e) in enumerate(((a, mid), (mid, b))):
                name = f"t{r['tramo']:04d}_{j}.wav"
                write_wav(work / name, x[s:e])
                os.chmod(work / name, 0o644)
                names.append(name)
                secs[name] = (e - s) / SR
        print(f"{label}: {len(bad)} tramos para reparar, en {len(names)} mitades", flush=True)
        halves = {name: result(out) for name, out in run_container(work, names, args.threads, label, secs)}
        for r in bad:
            h = [halves[f"t{r['tramo']:04d}_{j}.wav"] for j in (0, 1)]
            ok = all(p.get("texto") and not p.get("incompleto") for p in h)
            before = r.get("texto", "")
            if ok:
                for k in ("texto", "dudoso", "incompleto", "error"):
                    r.pop(k, None)
                r.update(result({"text": " ".join(p["texto"] for p in h)}), partido=True,
                         segundos=round(sum(p["segundos"] for p in h), 1))
            print(f"  tramo {r['tramo']} [{clock(r['inicio'])}]: {'reparado' if ok else 'sigue igual'}: "
                  f"{before[:60]!r} -> {' | '.join(p.get('texto', p.get('error', ''))[:80] for p in h)!r}",
                  flush=True)
        write_outputs(number, video, len(x) / SR, records)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def transcribe_video(number, video, args):
    label = f"{number:02d} {title(number, video)}"
    work = Path(tempfile.mkdtemp(prefix=f"{video.stem}.", dir=args.trabajo))
    try:
        os.chmod(work, 0o755)  # the container runs as uid 1000
        t0 = time.monotonic()
        x = extract(video, work / "audio.wav")
        (work / "audio.wav").unlink()
        pieces = chunks(x)
        records, names, secs = [], [], {}
        for i, (a, b, voice) in enumerate(pieces, 1):
            rec = {"tramo": i, "inicio": round(a / SR, 2), "fin": round(b / SR, 2)}
            if voice:
                name = f"t{i:04d}.wav"
                write_wav(work / name, x[a:b])
                os.chmod(work / name, 0o644)
                names.append(name)
                secs[name] = (b - a) / SR
                rec["wav"] = name
            else:
                rec["omitido"] = "sin voz"
            records.append(rec)
        print(f"{label}: {clock(len(x) / SR)} de audio, {len(pieces)} tramos ({len(pieces) - len(names)} sin voz)",
              flush=True)
        by_name = {r["wav"]: r for r in records if "wav" in r}
        for name, out in run_container(work, names, args.threads, label, secs):
            by_name[name].update(result(out))
        for r in records:
            r.pop("wav", None)
        write_outputs(number, video, len(x) / SR, records)
        el = time.monotonic() - t0
        s = summary(video.stem)
        print(f"{label}: listo en {clock(el)} ({len(x) / SR / el:.2f}x tiempo real); {s['dudoso']} dudosos, "
              f"{s['incompleto']} incompletos, {s['error']} con error -> {OUT / video.stem}.txt", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("indice", help="rehace cursada/INDICE.md")
    t = sub.add_parser("transcribir", help="transcribe los videos que faltan (o los números pedidos)")
    t.add_argument("numeros", nargs="*", type=int, help="números de video (por defecto, los que faltan)")
    t.add_argument("--rehacer", action="store_true", help="también los que ya tienen transcript")
    t.add_argument("--threads", type=int, default=8)
    t.add_argument("--trabajo", type=Path, default=None, help="carpeta para los tramos (por defecto, la temporal)")
    r = sub.add_parser("reparar", help="rehace en dos mitades los tramos incompletos o con error")
    r.add_argument("numeros", nargs="*", type=int, help="números de video (por defecto, todos los transcriptos)")
    r.add_argument("--threads", type=int, default=8)
    r.add_argument("--trabajo", type=Path, default=None)
    args = ap.parse_args()

    if args.cmd == "indice":
        done, total = write_index()
        print(f"{INDEX}: {done} de {total} videos con transcript")
        return
    if not MODEL.exists():
        sys.exit(f"Falta el modelo: {MODEL} (huggingface.co/handy-computer/cohere-transcribe-03-2026-gguf)")
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode:
        sys.exit(f"Falta la imagen {IMAGE}: correr tools/transcripcion/construir.sh (con Docker andando)")
    if args.cmd == "reparar":
        for number, video in videos():
            if (not args.numeros or number in args.numeros) and (OUT / f"{video.stem}.jsonl").exists():
                repair_video(number, video, args)
        done, total = write_index()
        print(f"{INDEX}: {done} de {total} videos con transcript")
        return
    todo = [(n, v) for n, v in videos() if (not args.numeros or n in args.numeros)
            and (args.rehacer or not (OUT / f"{v.stem}.txt").exists())]
    print(f"{len(todo)} videos para transcribir: {', '.join(f'{n:02d}' for n, _ in todo) or 'ninguno'}", flush=True)
    failed = []
    for number, video in todo:
        try:
            transcribe_video(number, video, args)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
            failed.append(number)
            print(f"{number:02d}: falló: {e}", file=sys.stderr, flush=True)
        write_index()
    done, total = write_index()
    print(f"{INDEX}: {done} de {total} videos con transcript" + (f"; fallaron {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
