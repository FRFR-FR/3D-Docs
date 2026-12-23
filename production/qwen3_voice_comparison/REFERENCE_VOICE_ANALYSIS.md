# Qwen3 reference-voice comparison

## Reference files examined

Three user-provided 20-second MP3 samples:
- `03_reflective_somber-20s.mp3`
- `04_urgent_intense-20s.mp3`
- `05_neutral_documentary-20s.mp3`

All three are mono, 24 kHz, 20 seconds long. The files contain no speaker/model metadata beyond the MP3 encoder tag.

## Acoustic comparison

A basic acoustic comparison found very similar MFCC summary profiles across the three samples (pairwise cosine similarity: 0.966, 0.986, and 0.984). The estimated voiced-region median pitch differs by emotion:
- Urgent/intense: approximately 130 Hz
- Neutral/documentary: approximately 96 Hz
- Reflective/somber: approximately 100 Hz

This pattern is consistent with one similar vocal timbre delivered with different prosody/emotional intensity, rather than three clearly different speaker identities. These are signal-level comparisons, not a biometric speaker-identification result.

## Model and preset distinction

Qwen3-TTS has separate model families:
- `1.7B-VoiceDesign`: a voice is described in natural language; it is not a named preset speaker.
- `1.7B-CustomVoice`: includes named preset speakers. The official English presets are Ryan and Aiden.

The three MP3s do not contain a speaker ID or metadata that identifies them as Ryan, Aiden, or any other named preset. Therefore, the exact original preset cannot be proven from the files alone.

## Comparison test

The companion GitHub Actions workflow generates the same neutral documentary passage with the two official English CustomVoice presets, Ryan and Aiden. It holds the text and delivery instruction constant so the main variable is the speaker preset.

No reference audio is supplied to Qwen3 as a cloning input. The comparison uses only text instructions and built-in speaker IDs.
