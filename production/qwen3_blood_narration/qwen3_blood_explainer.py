from pathlib import Path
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

def main():
    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle GPU is unavailable; refusing CPU fallback.")
    narration = TEXT.read_text(encoding="utf-8").strip()
    if not narration:
        raise ValueError("Narration file is empty.")
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID, device_map="cuda:0", dtype=dtype, attn_implementation="sdpa"
    )
    wavs, sample_rate = model.generate_voice_design(
        text=narration, language="English", instruct=VOICE_INSTRUCTION,
        do_sample=False,
    )
    if not wavs:
        raise RuntimeError("Qwen3-TTS returned no waveform.")
    sf.write(OUT, wavs[0], sample_rate)
    print(f"OUTPUT_FILE={OUT}")
    print(f"SAMPLE_RATE={sample_rate}")
    print(f"DURATION_SECONDS={len(wavs[0]) / sample_rate:.2f}")

if __name__ == "__main__":
    main()
