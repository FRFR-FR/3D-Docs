from pathlib import Path
import os

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

BASE = Path(__file__).resolve().parent
TEXT_PATH = BASE / "eyes_light_narration.txt"
OUTPUT_PATH = BASE / "eyes_light_female_monotone_documentary.wav"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"

# A single stable female voice and restrained delivery for the complete script.
VOICE_INSTRUCTION = (
    "Adult female voice, medium-low register, speaking clear General American "
    "English. Neutral, matter-of-fact documentary narration. Use a flat, even "
    "delivery with a narrow pitch range, minimal pitch movement, very little "
    "intonation, and level sentence endings. Keep the speaking rate, volume, "
    "pitch range, and vocal character consistent from the first word to the "
    "last. Precise, clear articulation. No expressive emphasis, conversational "
    "lift, dramatic inflection, excitement, warmth, or emotional performance. "
    "Deliver factual information in a restrained, almost monotone style."
)


def main() -> None:
    narration = TEXT_PATH.read_text(encoding="utf-8").strip()
    if not narration:
        raise ValueError(f"Narration file is empty: {TEXT_PATH}")

    # GitHub's hosted runner is CPU-only.
    cpu_count = os.cpu_count() or 2
    threads = max(1, min(cpu_count, int(os.environ.get("OMP_NUM_THREADS", "4"))))
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass

    torch.manual_seed(27)
    print(f"Loading {MODEL_ID} on CPU with {threads} threads.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
    )

    # Deterministic decoding reduces sampling-driven variation for this
    # intentionally restrained, nearly monotone documentary delivery.
    wavs, sample_rate = model.generate_voice_design(
        text=narration,
        language="English",
        instruct=VOICE_INSTRUCTION,
        do_sample=False,
    )

    if not wavs or len(wavs[0]) == 0:
        raise RuntimeError("Qwen3-TTS returned an empty waveform.")

    sf.write(OUTPUT_PATH, wavs[0], sample_rate, subtype="PCM_16")
    duration = len(wavs[0]) / sample_rate
    size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
    print(f"OUTPUT_FILE={OUTPUT_PATH}", flush=True)
    print(f"SAMPLE_RATE={sample_rate}", flush=True)
    print(f"DURATION_SECONDS={duration:.2f}", flush=True)
    print(f"FILE_SIZE_MB={size_mb:.2f}", flush=True)


if __name__ == "__main__":
    main()
