from pathlib import Path
import os
import torch
import soundfile as sf
from qwen_tts import Qwen3TTSModel

BASE = Path(__file__).resolve().parent
TEXT_PATH = BASE / "two_parties_narration.txt"
OUTPUT_PATH = BASE / "two_parties_qwen3_neutral_documentary.wav"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"

# One complete synthesis pass: one designed voice, no speaker switching,
# no per-scene prompts, and deterministic decoding.
VOICE_INSTRUCTION = (
    "One adult female narrator, medium-low register, speaking clear General "
    "American English. Calm, neutral, natural documentary narration. "
    "Measured and composed, with a restrained but human conversational flow; "
    "clear articulation and subtle natural phrasing. Keep one identical "
    "vocal identity, timbre, register, pitch range, speaking rate, volume, "
    "and emotional state from the first word to the last. Maintain a steady "
    "neutral delivery across every sentence. No character acting, no dramatic "
    "or emotional shifts, no excitement, no persuasive emphasis, no theatrical "
    "intonation, no exaggerated pitch movement, and no robotic or synthetic "
    "sounding cadence. Do not change voice or delivery to match the meaning "
    "of individual sentences. This is continuous factual documentary narration."
)


def main() -> None:
    narration = TEXT_PATH.read_text(encoding="utf-8").strip()
    if not narration:
        raise ValueError(f"Narration file is empty: {TEXT_PATH}")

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
    print(f"OUTPUT_FILE={OUTPUT_PATH}", flush=True)
    print(f"SAMPLE_RATE={sample_rate}", flush=True)
    print(f"DURATION_SECONDS={duration:.2f}", flush=True)
    print(f"FILE_SIZE_MB={OUTPUT_PATH.stat().st_size / (1024 * 1024):.2f}", flush=True)


if __name__ == "__main__":
    main()
