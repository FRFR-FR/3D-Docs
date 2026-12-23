from pathlib import Path
import gc
import os

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

BASE = Path(__file__).resolve().parent
OUT = BASE / "samples"
OUT.mkdir(parents=True, exist_ok=True)

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
TEXT = (
    "The American party system did not appear all at once. "
    "It developed through conflict, political alliances, and rules "
    "that rewarded the strongest two contenders. "
    "To understand why two parties dominate, we need to look at how "
    "the system was built."
)
DELIVERY = (
    "Neutral documentary narration. Calm, measured, clear, and natural. "
    "Keep the same vocal identity and timbre throughout. Use steady pacing, "
    "natural sentence phrasing, restrained intonation, and crisp articulation. "
    "Do not sound like a trailer, advertisement, audiobook character, or "
    "synthetic assistant. No dramatic emotion or exaggerated emphasis."
)

def configure_cpu():
    threads = max(1, min(os.cpu_count() or 2, int(os.environ.get("OMP_NUM_THREADS", "4"))))
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    torch.manual_seed(7300)
    print(f"CPU threads: {threads}", flush=True)

def main():
    configure_cpu()
    print(f"Loading {MODEL_ID}", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
    )
    speakers = ["Ryan", "Aiden"]
    for speaker in speakers:
        print(f"Generating built-in speaker: {speaker}", flush=True)
        wavs, sr = model.generate_custom_voice(
            text=TEXT,
            language="English",
            speaker=speaker,
            instruct=DELIVERY,
            do_sample=False,
        )
        if not wavs or len(wavs[0]) == 0:
            raise RuntimeError(f"Empty output for {speaker}")
        path = OUT / f"{speaker.lower()}_neutral_documentary.wav"
        sf.write(path, wavs[0], sr, subtype="PCM_16")
        print(f"CREATED={path} RATE={sr} DURATION={len(wavs[0])/sr:.2f}s", flush=True)

    del model
    gc.collect()
    print("Built-in voice comparison complete.", flush=True)

if __name__ == "__main__":
    main()
