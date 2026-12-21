#!/usr/bin/env python3
"""Analyze piano harmony, generate orchestral accompaniment, and export a piano mix."""
import argparse
import copy
import json
import os
from pathlib import Path
import random
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
CHECKPOINT = 'grpo_clamp+track_epoch_6.pt'
REVISION = 'e667241b7c347d89ddaa336f1b579a0fd24ce959'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('-o', '--output', type=Path, default=ROOT / 'outputs/orchestration.mid')
    p.add_argument('--checkpoint', type=Path)
    p.add_argument('--device', choices=['auto', 'cpu', 'cuda', 'mps'], default='auto')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--max-bars', type=int, help='Generate only an opening excerpt')
    p.add_argument('--prepare-only', action='store_true', help='Export skeleton without loading weights')
    p.add_argument('--download-only', action='store_true')
    p.add_argument('--threads', type=int, default=4)
    a = p.parse_args()
    if a.threads < 1 or (a.max_bars is not None and a.max_bars < 1):
        p.error('threads and max-bars must be positive')
    if not a.input.is_file():
        p.error(f'MIDI not found: {a.input}')
    if a.output.resolve() == a.input.resolve():
        p.error('Output must differ from input')
    sys.path.insert(0, str(ROOT / 'symphony_gen'))
    os.environ.setdefault('WORK_DIR', str(ROOT / 'outputs/symphony_work'))
    import numpy as np
    import torch
    from miditoolkit import MidiFile
    from data_prep.main import preprocess_midi, export_midi
    from arch.config import BAR_NUM

    torch.set_num_threads(a.threads)
    random.seed(a.seed)
    np.random.seed(a.seed)
    torch.manual_seed(a.seed)
    source = MidiFile(str(a.input))
    piano = copy.deepcopy(source)
    piano.instruments = [i for i in piano.instruments if not i.is_drum and 0 <= i.program <= 7]
    if not any(i.notes for i in piano.instruments):
        p.error('Input has no piano notes (GM programs 0–7)')
    bars = preprocess_midi(copy.deepcopy(piano), analyze_harmo=True)
    excerpt = a.max_bars is not None and a.max_bars < len(bars)
    if a.max_bars:
        bars = bars[:a.max_bars]
    if not any(b.harmony_track and b.harmony_track.notes for b in bars):
        p.error('No harmony skeleton extracted')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    skeleton = a.output.with_name(a.output.stem + '_skeleton.mid')

    def restore_timing(midi):
        ratio = midi.ticks_per_beat / source.ticks_per_beat
        for attr in ('tempo_changes', 'time_signature_changes', 'key_signature_changes'):
            events = copy.deepcopy(getattr(source, attr))
            for event in events:
                event.time = round(event.time * ratio)
            if events:
                setattr(midi, attr, events)

    outline = copy.deepcopy(bars)
    for bar in outline:
        bar.tracks.clear()
    export_midi(outline, str(skeleton), harmo_is_cond=True)
    sk = MidiFile(str(skeleton))
    restore_timing(sk)
    sk.dump(str(skeleton))
    print(f'Condition skeleton: {len(bars)} bars -> {skeleton}', flush=True)
    if a.prepare_only:
        return
    checkpoint = a.checkpoint
    if checkpoint is None:
        from huggingface_hub import hf_hub_download
        checkpoint = Path(hf_hub_download('SymphonyGen/SymphonyGen', CHECKPOINT,
                          revision=REVISION, local_dir=ROOT / 'models/symphony_gen'))
    if not checkpoint.is_file():
        p.error(f'Checkpoint not found: {checkpoint}')
    if a.download_only:
        print(f'Checkpoint ready: {checkpoint}')
        return
    from arch.symph.model import MusicModel3D
    from arch.symph.cond_gen import SymphonyGenerator3D
    from arch.symph.data_tensor import MusicTensorConverter3D
    from arch.symph import generate
    from arch.symph.sampling import DissonanceConstrainer
    device = ('cuda' if torch.cuda.is_available() else 'cpu') if a.device == 'auto' else a.device
    print(f'Loading model on {device}; {len(bars)} bars, chunks of {BAR_NUM}', flush=True)
    model = MusicModel3D.from_pretrained(str(checkpoint), device=device).eval()
    generate.FORBID_PIANO = True
    DissonanceConstrainer.enabled = True
    DissonanceConstrainer.HN_weight = 1.0
    DissonanceConstrainer.NN_weight = 10.0
    DissonanceConstrainer.register_decay = True
    generator = SymphonyGenerator3D(MusicTensorConverter3D(), print_warning=True)
    result = MidiFile(ticks_per_beat=source.ticks_per_beat)
    restore_timing(result)
    offset = 0
    with tempfile.TemporaryDirectory(dir=a.output.parent) as temp:
        for start in range(0, len(bars), BAR_NUM):
            chunk = bars[start:start + BAR_NUM]
            print(f'Generating bars {start + 1}–{start + len(chunk)}', flush=True)
            with torch.inference_mode():
                songs = generator.run(model, [copy.deepcopy(chunk)], group_size=1)
            if 0 not in songs:
                raise RuntimeError('Model failed to decode generated MIDI')
            generated = songs[0][:len(chunk)]
            part = Path(temp) / 'part.mid'
            export_midi(generated, str(part), include_harmo=False)
            midi = MidiFile(str(part))
            ratio = result.ticks_per_beat / midi.ticks_per_beat
            # Merge by instrument and occurrence, avoiding track-ID changes across chunks.
            occurrences = {}
            for inst in midi.instruments:
                key = (inst.program, inst.is_drum)
                index = occurrences.get(key, 0)
                occurrences[key] = index + 1
                name = f'Orchestra {inst.program}:{int(inst.is_drum)}:{index}'
                target = next((i for i in result.instruments if i.name == name), None)
                if target is None:
                    target = copy.deepcopy(inst)
                    target.name, target.notes = name, []
                    result.instruments.append(target)
                for note in inst.notes:
                    note.start = offset + round(note.start * ratio)
                    note.end = offset + round(note.end * ratio)
                    target.notes.append(note)
            offset += round(sum(b.duration_q for b in chunk) * result.ticks_per_beat / 8)
    if not any(i.notes for i in result.instruments):
        raise RuntimeError('Model generated no accompaniment notes')
    from midi_routing import export_routed_midi
    accompaniment_routing = export_routed_midi(result, a.output)
    mix = copy.deepcopy(result)
    for inst in piano.instruments:
        if excerpt:
            from miditoolkit import ControlChange
            inst.notes = [n for n in inst.notes if n.start < offset]
            for note in inst.notes:
                note.end = min(note.end, offset)
            inst.control_changes = [c for c in inst.control_changes if c.time < offset]
            inst.control_changes.append(ControlChange(64, 0, offset))
            inst.pitch_bends = [b for b in inst.pitch_bends if b.time < offset]
        mix.instruments.append(inst)
    mix_path = a.output.with_name(a.output.stem + '_with_piano.mid')
    mix_routing = export_routed_midi(mix, mix_path)
    a.output.with_suffix('.json').write_text(json.dumps({
        'input': str(a.input.resolve()), 'checkpoint': str(checkpoint),
        'model_revision': REVISION, 'seed': a.seed, 'device': device,
        'bars': len(bars), 'chunk_size': BAR_NUM,
        'tracks': len(result.instruments),
        'routing': {
            'format': 'SMF MIDI Port meta event; unique (port, channel) per track',
            'accompaniment_report': str(a.output.with_suffix('.routing.json')),
            'mix_report': str(mix_path.with_suffix('.routing.json')),
            'accompaniment_endpoints': accompaniment_routing['verification']['unique_endpoints'],
            'mix_endpoints': mix_routing['verification']['unique_endpoints'],
            'standalone_parts': True,
        },
    }, indent=2) + '\n')
    print(f'Accompaniment: {a.output}\nWith original piano: {mix_path}', flush=True)


if __name__ == '__main__':
    main()
