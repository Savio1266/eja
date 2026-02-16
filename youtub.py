import os
import re
import sys
import zipfile
import shutil
import urllib.request
import subprocess
from typing import Optional

FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def parse_time_to_seconds(t: str) -> float:
    """
    Aceita:
      - "90" (segundos)
      - "02:20" (mm:ss)
      - "01:02:20" (hh:mm:ss)
      - com decimal: "2:20.5"
    """
    t = t.strip()
    if re.fullmatch(r"\d+(\.\d+)?", t):
        return float(t)

    parts = t.split(":")
    if len(parts) == 2:
        mm = int(parts[0])
        ss = float(parts[1])
        return mm * 60 + ss
    if len(parts) == 3:
        hh = int(parts[0])
        mm = int(parts[1])
        ss = float(parts[2])
        return hh * 3600 + mm * 60 + ss

    raise ValueError("Tempo inválido. Use 90 ou 02:20 ou 01:02:20.")


def project_dir() -> str:
    return os.path.dirname(os.path.abspath(__file__))


def ffmpeg_paths():
    base = os.path.join(project_dir(), "tools", "ffmpeg")
    ffmpeg_exe = os.path.join(base, "bin", "ffmpeg.exe")
    ffprobe_exe = os.path.join(base, "bin", "ffprobe.exe")
    return base, ffmpeg_exe, ffprobe_exe


def ensure_ffmpeg_local() -> str:
    base, ffmpeg_exe, _ = ffmpeg_paths()
    if os.path.isfile(ffmpeg_exe):
        return ffmpeg_exe

    os.makedirs(base, exist_ok=True)
    zip_path = os.path.join(base, "ffmpeg.zip")
    extract_path = os.path.join(base, "_extract")

    print("\n🔧 FFmpeg não encontrado. Vou baixar e configurar automaticamente (apenas 1x)...")

    try:
        urllib.request.urlretrieve(FFMPEG_URL, zip_path)
    except Exception as e:
        raise RuntimeError(f"Falha ao baixar FFmpeg: {e}")

    if os.path.isdir(extract_path):
        shutil.rmtree(extract_path, ignore_errors=True)
    os.makedirs(extract_path, exist_ok=True)

    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(extract_path)
    except Exception as e:
        raise RuntimeError(f"Falha ao extrair FFmpeg: {e}")

    extracted_root = None
    for name in os.listdir(extract_path):
        full = os.path.join(extract_path, name)
        if os.path.isdir(full) and name.lower().startswith("ffmpeg-") and "essentials" in name.lower():
            extracted_root = full
            break
    if not extracted_root:
        raise RuntimeError("Não encontrei a pasta do FFmpeg dentro do ZIP extraído.")

    src_bin = os.path.join(extracted_root, "bin")
    dst_bin = os.path.join(base, "bin")

    if os.path.isdir(dst_bin):
        shutil.rmtree(dst_bin, ignore_errors=True)

    shutil.move(src_bin, dst_bin)

    try:
        os.remove(zip_path)
        shutil.rmtree(extract_path, ignore_errors=True)
    except Exception:
        pass

    if not os.path.isfile(ffmpeg_exe):
        raise RuntimeError("FFmpeg não foi configurado corretamente.")

    print("✅ FFmpeg pronto!")
    return ffmpeg_exe


def get_duration_seconds(ffprobe_exe: str, input_path: str) -> Optional[float]:
    if not os.path.isfile(ffprobe_exe):
        return None
    try:
        out = subprocess.check_output(
            [
                ffprobe_exe, "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                input_path
            ],
            text=True
        ).strip()
        return float(out)
    except Exception:
        return None


def main():
    print("=== Cortar trecho e salvar em MP3 (arquivo local) ===")
    print("Cole o arquivo de áudio/vídeo na pasta do projeto ou informe o caminho completo.\n")

    input_path = input("Arquivo (ex: musica.mp3 ou C:\\\\...\\\\musica.mp3): ").strip().strip('"')
    if not os.path.isabs(input_path):
        input_path = os.path.join(project_dir(), input_path)

    if not os.path.isfile(input_path):
        print("\n❌ Arquivo não encontrado:", input_path)
        return

    ffmpeg_exe = ensure_ffmpeg_local()
    _, _, ffprobe_exe = ffmpeg_paths()

    duration = get_duration_seconds(ffprobe_exe, input_path)
    if duration:
        print(f"\nDuração detectada: {duration:.2f}s (~{duration/60:.2f} min)")

    print("\nAgora informe o trecho para cortar (ex.: 02:20 até 02:40):")
    start_str = input("De (início): ").strip()
    end_str = input("Até (fim): ").strip()

    try:
        start_s = parse_time_to_seconds(start_str)
        end_s = parse_time_to_seconds(end_str)
    except ValueError as e:
        print("\n❌", e)
        return

    if start_s < 0 or end_s <= start_s:
        print("\n❌ Intervalo inválido (fim precisa ser maior que início).")
        return

    if duration and end_s > duration:
        print("\n⚠️ O fim ultrapassa a duração. Ajustando para o final do arquivo.")
        end_s = duration

    base_name = os.path.splitext(os.path.basename(input_path))[0]
    out_name = input("\nNome do MP3 de saída (ENTER = automático): ").strip() or f"{base_name}_{start_str.replace(':','-')}_a_{end_str.replace(':','-')}"
    out_path = os.path.join(os.path.dirname(input_path), out_name + ".mp3")

    cmd = [
        ffmpeg_exe,
        "-y",
        "-ss", str(start_s),
        "-to", str(end_s),
        "-i", input_path,
        "-vn",
        "-acodec", "libmp3lame",
        "-b:a", "192k",
        out_path
    ]

    print("\n🎬 Cortando e exportando...")
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        print("\n❌ Falha ao exportar MP3.")
        return

    print("\n✅ MP3 cortado salvo em:", out_path)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        print("\n❌", e)
        sys.exit(1)
