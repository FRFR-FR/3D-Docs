from pathlib import Path
import os
import torch
import soundfile as sf
from qwen_tts import Qwen3TTSModel

BASE = Path(__file__).resolve().parent
PROMPT_PATH = BASE / "default_voice_description.txt"
OUTPUT_PATH = BASE / "default_documentary_voice_test.wav"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"

TEST_TEXT = (
    "In the early years of the United States, political leaders disagreed "
    "about how the new government should work. Those disagreements gradually "
    "formed organized groups, and the groups developed into the first "
    "American political parties. The Constitution never created a two-party "
    "system. It emerged through elections, political conflict, and the rules "
    "that shape how votes are counted."
)

def main():
    instruction = PROMPT_PATH.read_text(encoding="utf-8").strip()
    if not instruction:
        raise ValueError("Default voice description is empty.")

    threads = max(1, min(os.cpu_count() or 2, int(os.environ.get("OMP_NUM_THREADS", "4"))))
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    torch.manual_seed(27)

    print(f"Loading {MODEL_ID} on CPU ({threads} threads).", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
    )
    wavs, sample_rate = model.generate_voice_design(
        text=TEST_TEXT,
        language="English",
        instruct=instruction,
        do_sample=False,
    )
    if not wavs or len(wavs[0]) == 0:
        raise RuntimeError("Qwen3-TTS returned an empty waveform.")

    audio = wavs[0]
    duration = len(audio) / sample_rate
    if duration < 8:
        raise RuntimeError(f"Generated audio is unexpectedly short: {duration:.2f}s")
    if not (audio == audio).all():
        raise RuntimeError("Generated audio contains NaN values.")

    sf.write(OUTPUT_PATH, audio, sample_rate, subtype="PCM_16")
    print(f"OUTPUT_FILE={OUTPUT_PATH}", flush=True)
    print(f"SAMPLE_RATE={sample_rate}", flush=True)
    print(f"DURATION_SECONDS={duration:.2f}", flush=True)
    print(f"FILE_SIZE_MB={OUTPUT_PATH.stat().st_size / (1024 * 1024):.2f}", flush=True)

if __name__ == "__main__":
    main()
