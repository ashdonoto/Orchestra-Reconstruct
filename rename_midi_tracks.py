#!/usr/bin/env python3
"""Rename MIDI tracks by GM instrument and note-on register; preserve musical events."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import mean, median
import tempfile

import mido

# GM program numbers are zero-based. C3 here means MIDI note 48 (C4 = 60).
GM = {
    **dict.fromkeys(range(8), 'Piano'),
    46: 'Harp', 47: 'Timpani',
    56: 'Trumpet', 57: 'Trombone', 58: 'Tuba', 59: 'Muted Trumpet',
    60: 'French Horn', 61: 'Brass Ensemble', 62: 'Synth Brass', 63: 'Synth Brass',
    64: 'Soprano Saxophone', 65: 'Alto Saxophone', 66: 'Tenor Saxophone',
    67: 'Baritone Saxophone', 68: 'Oboe', 69: 'English Horn',
    70: 'Bassoon', 71: 'Clarinet', 72: 'Piccolo', 73: 'Flute',
    74: 'Recorder', 75: 'Pan Flute',
}
STRING_PROGRAMS = set(range(40, 46)) | set(range(48, 52))
ALIASES = [
    ('Double Bass', r'double[ _-]?bass|contrabass'),
    ('English Horn', r'english[ _-]?horn|cor anglais'),
    ('French Horn', r'french[ _-]?horn|\bhorns?\b'),
    ('Piccolo', r'piccolo'), ('Flute', r'flutes?'), ('Oboe', r'oboes?'),
    ('Clarinet', r'clarinets?'), ('Bassoon', r'bassoons?'),
    ('Trumpet', r'trumpets?'), ('Trombone', r'trombones?'), ('Tuba', r'tuba'),
    ('Harp', r'\bharp\b'), ('Timpani', r'timpani'), ('Piano', r'piano'),
]


def pitch_name(note):
    return f'{("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")[note % 12]}{note // 12 - 1}'


def classify(row, pitches):
    programs = row['programs']
    label = row['old_name'].lower()
    if row['channels'] == [9]:
        return 'Percussion', 'MIDI percussion channel'
    if len(programs) > 1 or (9 in row['channels'] and len(row['channels']) > 1):
        return 'Mixed Instruments', 'Multiple active instruments; review manually'
    program = programs[0] if programs else None
    if 'outline' in label or 'skeleton' in label:
        return 'Harmony Skeleton', 'Reference skeleton label'
    strings = program in STRING_PROGRAMS or program not in GM and re.search(r'string|violin|viola|cello|contrabass|double[ _-]?bass', label)
    if strings:
        avg, mid = row['mean_pitch'], row['median_pitch']
        if avg < 48 and sum(n < 48 for n in pitches) / len(pitches) >= .5:
            return 'Double Bass', 'Mean below C3 and at least half of notes below C3'
        if avg < 60:
            return 'Cello', 'Low/middle register: mean below C4'
        if avg < 67 or mid < 67:
            return 'Viola', 'Middle register: mean or median below G4'
        return 'Violin', 'High register: mean and median at least G4'
    if program in GM:
        return GM[program], 'GM program (register alone cannot distinguish winds/brass)'
    for name, pattern in ALIASES:
        if re.search(pattern, label):
            return name, 'Existing instrument label'
    if 'woodwind' in label:
        avg = row['mean_pitch']
        return ('Flute' if avg >= 76 else 'Oboe' if avg >= 69 else 'Clarinet' if avg >= 60 else 'Bassoon'), 'Generic woodwind label + register heuristic'
    if 'brass' in label:
        avg = row['mean_pitch']
        return ('Trumpet' if avg >= 67 else 'French Horn' if avg >= 55 else 'Trombone' if avg >= 45 else 'Tuba'), 'Generic brass label + register heuristic'
    return (f'GM {program + 1:03d}' if program is not None else 'Instrument'), 'Unknown instrument; retained as unidentified'


def rename_midi(source, output=None):
    """Save renamed copy (or explicitly overwrite source). Return an audit report.

    Notes with velocity zero are note-offs and are excluded from statistics.
    Mean is per note onset, not weighted by duration. No channel/program changes.
    """
    source = Path(source)
    output = Path(output) if output is not None else source.with_name(source.stem + '_renamed.mid')
    midi = mido.MidiFile(source)
    rows = []
    for index, track in enumerate(midi.tracks):
        pitches, channels, programs = [], set(), set()
        current = {}
        for msg in track:
            if msg.type == 'program_change':
                current[msg.channel] = msg.program
            elif msg.type == 'note_on' and msg.velocity > 0:
                pitches.append(msg.note)
                channels.add(msg.channel)
                if msg.channel in current and msg.channel != 9:
                    programs.add(current[msg.channel])
        if not pitches:
            continue  # Preserve conductor, tempo, and empty tracks exactly.
        row = {
            'track_index': index, 'old_name': track.name,
            'note_count': len(pitches), 'min_pitch': min(pitches), 'max_pitch': max(pitches),
            'mean_pitch': mean(pitches), 'median_pitch': median(pitches),
            'min_note': pitch_name(min(pitches)), 'max_note': pitch_name(max(pitches)),
            'channels': sorted(channels), 'programs': sorted(programs),
        }
        row['section'], row['reason'] = classify(row, pitches)
        row['review'] = len(pitches) < 8 or max(pitches) - min(pitches) > 36 or row['section'] in ('Mixed Instruments', 'Instrument')
        rows.append(row)
    violins = sorted((r for r in rows if r['section'] == 'Violin'), key=lambda r: (-r['mean_pitch'], r['track_index']))
    for rank, row in enumerate(violins):
        row['section'] = 'Violin I' if rank < (len(violins) + 1) // 2 else 'Violin II'
        row['reason'] += '; upper/lower half of violin tracks ranked by mean pitch'
    totals = Counter(r['section'] for r in rows)
    counts = Counter()
    used_names = {t.name for i, t in enumerate(midi.tracks) if i not in {r['track_index'] for r in rows}}
    for row in rows:
        section = row['section']
        counts[section] += 1
        name = section if totals[section] == 1 else f'{section} {counts[section]}'
        while name in used_names:
            name += ' (part)'
        used_names.add(name)
        row['new_name'] = name
        track = midi.tracks[row['track_index']]
        found = False
        # Edit all name metadata in place to retain its original delta time.
        for msg in track:
            if msg.type in ('track_name', 'instrument_name'):
                msg.name = name
                found |= msg.type == 'track_name'
        if not found:
            track.insert(0, mido.MetaMessage('track_name', name=name, time=0))
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix='.mid', delete=False) as stream:
            temporary = Path(stream.name)
        midi.save(temporary)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    report = {'source': str(source), 'output': str(output), 'pitch_convention': 'C4=60; C3=48', 'tracks': rows}
    output.with_suffix('.tracks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path, nargs='+')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('-o', '--output', type=Path, help='Output path (single input only)')
    group.add_argument('--in-place', action='store_true', help='Explicitly overwrite inputs')
    args = parser.parse_args()
    if args.output and len(args.inputs) != 1:
        parser.error('--output requires exactly one input')
    if args.output and args.output.resolve() == args.inputs[0].resolve():
        parser.error('Use --in-place to overwrite input')
    for source in args.inputs:
        report = rename_midi(source, source if args.in_place else args.output)
        print(f"{source} -> {report['output']}")
        for row in report['tracks']:
            review = ' [review register]' if row['review'] else ''
            print(f"  {row['track_index']:2}: {row['new_name']:20} mean={row['mean_pitch']:.1f} "
                  f"range={row['min_note']}–{row['max_note']}{review}")


if __name__ == '__main__':
    main()
