from pathlib import Path
import os

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

BASE = Path(__file__).resolve().parent
TEXT_PATH = BASE / "eyes_light_narration.txt"
OUTPUT_PATH = BASE / "eyes_light_female_natural_documentary.wav"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"

# One voice design and one steady delivery instruction for the entire script.
# The wording is deliberately positive and concise, avoiding a long list of
# prohibitions that can make synthetic delivery sound stiff.
VOICE_INSTRUCTION = (
    "A naturally voiced adult female documentary presenter with a warm, "
    "full and clear timbre, smooth resonance, and confident, effortless "
    "articulation. She speaks fluent, natural English in a clear General "
    "American accent. Her delivery feels human and conversational, with "
    "subtle, believable sentence intonation, gentle vocal texture, and "
    "unforced pacing. The style is polished, intelligent and engaging, "
    "like a high-quality science documentary narrated for a general audience. "
    "Keep one consistent female voice identity and a calm, neutral, informative "
    "emotional tone throughout the entire recording. Maintain the same vocal "
    "character, accent, energy and overall delivery from beginning to end; "
    "do not shift into dramatic, excited, worried or theatrical emotion."
)


def main() -> None:
    narration = TEXT_PATH.read_text(encoding="utf-8").strip()
    if not narration:
        raise ValueError(f"Narration file is empty: {TEXT_PATH}")

    # The public GitHub-hosted runner is CPU-only.
    cpu_count = os.cpu_count() or 2
    threads = max(1, min(cpu_count, int(os.environ.get("OMP_NUM_THREADS", "4"))))
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass

    # Sampling is enabled as recommended by the Qwen3-TTS API for most
    # generation tasks; moderate settings retain intelligibility while
    # allowing more natural prosody than deterministic greedy decoding.
    torch.manual_seed(27)
    print(f"Loading {MODEL_ID} on CPU with {threads} threads.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
    )

    wavs, sample_rate = model.generate_voice_design(
        text=narration,
        language="English",
        instruct=VOICE_INSTRUCTION,
        do_sample=True,
        top_k=50,
        top_p=0.90,
        temperature=0.75,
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
