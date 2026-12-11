from pathlib import Path
import os

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

BASE = Path(__file__).resolve().parent
TEXT = BASE / "blood_explainer_narration.txt"
OUT = BASE / "blood_explainer_female_neutral_documentary.wav"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"

VOICE_INSTRUCTION = (
    "An adult female narrator speaking clear Standard American English. "
    "Use a neutral documentary narration style: composed, factual, measured, "
    "even, and matter-of-fact, with a natural mid-range feminine voice and "
    "clear articulation. Maintain exactly the same neutral emotional state, "
    "vocal character, pitch range, energy, and delivery throughout the entire "
    "recording. Do not become excited, cheerful, dramatic, worried, sad, "
    "urgent, soothing, persuasive, or expressive in response to the meaning "
    "of any sentence. Do not perform or act out the words. Do not change "
    "emotion for the opening, call to action, scientific facts, warning, or "
    "conclusion. Treat every sentence as neutral informational narration. "
    "Keep pacing steady and consistent from the first word to the last."
)


def main() -> None:
    narration = TEXT.read_text(encoding="utf-8").strip()
    if not narration:
        raise ValueError(f"Narration file is empty: {TEXT}")

    cpu_count = os.cpu_count() or 2
    thread_count = max(1, min(cpu_count, int(os.environ.get("OMP_NUM_THREADS", "4"))))
    torch.set_num_threads(thread_count)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass

    print(f"Generating with {MODEL_ID} on CPU ({thread_count} threads).", flush=True)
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
        do_sample=False,
    )
    if not wavs or len(wavs[0]) == 0:
        raise RuntimeError("Qwen3-TTS returned an empty waveform.")

    sf.write(OUT, wavs[0], sample_rate, subtype="PCM_16")
    print(f"OUTPUT_FILE={OUT}", flush=True)
    print(f"SAMPLE_RATE={sample_rate}", flush=True)
    print(f"DURATION_SECONDS={len(wavs[0]) / sample_rate:.2f}", flush=True)
    print(f"FILE_SIZE_MB={OUT.stat().st_size / (1024 * 1024):.2f}", flush=True)


if __name__ == "__main__":
    main()
