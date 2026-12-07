"""Speak each script part in Adi's cloned voice (Chatterbox Turbo, MIT licence).

Runs in its own Python environment (its libraries clash with the rest), called by voice.py:
  python clone_voice.py SAMPLE.wav parts.json OUT_DIR
parts.json = ["text of part 1", "text of part 2", ...]  ->  OUT_DIR/part_0.wav, part_1.wav, ...
"""
import json
import os
import sys
import time

import torch
import torchaudio as ta
from chatterbox.tts_turbo import ChatterboxTurboTTS

sample, parts_file, out_dir = sys.argv[1:4]
torch.set_num_threads(os.cpu_count() or 4)
t0 = time.time()
model = ChatterboxTurboTTS.from_pretrained(device="cpu")
model.prepare_conditionals(sample, norm_loudness=True)
print(f"[clone] model ready in {time.time() - t0:.0f}s", flush=True)
for i, text in enumerate(json.load(open(parts_file))):
    t1 = time.time()
    wav = model.generate(text, temperature=0.7)
    ta.save(os.path.join(out_dir, f"part_{i}.wav"), wav, model.sr)
    print(f"[clone] part {i}: {wav.shape[-1] / model.sr:.1f}s audio in {time.time() - t1:.0f}s", flush=True)
