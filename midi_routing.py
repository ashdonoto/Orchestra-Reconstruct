#!/usr/bin/env python3
"""Isolate generated SMF tracks by (port, channel), without re-encoding notes.

Supported input: synchronous SMF, one channel and fixed source port per musical
track, explicit track-local programs. Ambiguous shared-control layouts and SysEx
fail before writing. A port-aware player is required for the combined output;
parts are intended for separate plugin instances, never one merged MIDI port.
"""
import argparse
from collections import Counter, defaultdict, deque
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

import mido

MELODIC_CHANNELS = tuple(c for c in range(16) if c != 9)
ROUTING_META = {'midi_port', 'channel_prefix'}
NAMES = {'track_name', 'instrument_name'}
GLOBAL_META = {'set_tempo', 'time_signature', 'key_signature', 'smpte_offset'}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def absolute(track):
    tick = 0
    for index, msg in enumerate(track):
        tick += msg.time
        yield tick, index, msg


def from_absolute(events):
    track = mido.MidiTrack()
    previous = 0
    for tick, msg in events:
        track.append(msg.copy(time=tick - previous))
        previous = tick
    return track


def channel_message(msg):
    return not msg.is_meta and hasattr(msg, 'channel')


def endpoints(midi):
    """All channel traffic owns an endpoint, including CC/PC/aftertouch/off."""
    owners = defaultdict(set)
    for ti, track in enumerate(midi.tracks):
        port = 0
        for _, _, msg in absolute(track):
            if msg.type == 'midi_port':
                port = msg.port
            elif channel_message(msg):
                owners[(port, msg.channel)].add(ti)
    return owners


def event_signature(track, channel_only=False):
    result = []
    for tick, _, msg in absolute(track):
        if msg.type in ROUTING_META | NAMES:
            continue
        if channel_only and not channel_message(msg):
            continue
        data = msg.dict()
        data.pop('time', None)
        data.pop('channel', None)
        result.append((tick, data))
    return result


def paired_notes(midi, global_state=False):
    """FIFO note tuples with onset program; source intent is track-local.

    Global mode simulates endpoint state and note offs across tracks, so a
    shared endpoint can close another track's notes. No sustain expansion.
    """
    events = sorted((t,ti,ei,msg) for ti,tr in enumerate(midi.tracks)
                    for t,ei,msg in absolute(tr))
    ports = defaultdict(int)
    programs = defaultdict(int)
    pending = defaultdict(deque)
    result = Counter()
    for tick, ti, _, msg in events:
        if msg.type == 'midi_port':
            ports[ti] = msg.port
        elif channel_message(msg):
            key = (ports[ti],msg.channel) if global_state else (ti,ports[ti],msg.channel)
            if msg.type == 'program_change':
                programs[key] = msg.program
            elif msg.type == 'note_on' and msg.velocity > 0:
                pending[(key,msg.note)].append((ti,msg.note,tick,msg.velocity,programs[key]))
            elif msg.type == 'note_off' or msg.type == 'note_on' and msg.velocity == 0:
                queue = pending[(key,msg.note)]
                if not queue:
                    raise ValueError(f'Unmatched note off at track {ti}, tick {tick}')
                origin,pitch,start,velocity,program = queue.popleft()
                result[(origin,pitch,start,tick,velocity,program)] += 1
    if any(pending.values()):
        raise ValueError('Unmatched note on')
    return result


def global_metadata(midi):
    return sorted((tick,repr(msg.copy(time=0))) for track in midi.tracks
                  for tick,_,msg in absolute(track) if msg.type in GLOBAL_META)


def verify_routing(source, routed):
    if source.type != routed.type or source.ticks_per_beat != routed.ticks_per_beat:
        raise ValueError('SMF header changed')
    if len(source.tracks) != len(routed.tracks):
        raise ValueError('Track count changed')
    for i,(a,b) in enumerate(zip(source.tracks,routed.tracks)):
        if event_signature(a) != event_signature(b):
            raise ValueError(f'Non-routing events changed in track {i}')
    owners = endpoints(routed)
    conflicts = {str(k):sorted(v) for k,v in owners.items() if len(v)>1}
    if conflicts:
        raise ValueError(f'Shared endpoints: {conflicts}')
    intended = paired_notes(source)
    if intended != paired_notes(routed) or intended != paired_notes(routed,global_state=True):
        raise ValueError('Pitch/start/end/velocity/onset-program or note multiplicity changed')
    if global_metadata(source) != global_metadata(routed):
        raise ValueError('Tempo/signature/key/SMPTE metadata changed')
    return dict(unique_endpoints=len(owners), shared_endpoints=0,
        note_count=sum(intended.values()), notes_and_onset_program_equal=True,
        all_non_routing_events_equal=True, global_metadata_equal=True,
        global_endpoint_note_simulation_equal=True)


def route_label(old, programs, port, channel):
    base = re.sub(r' \[GM [^\]]*; Port \d+; Ch \d+\]$', '', old) or 'Instrument'
    gm = ','.join(f'{p:03d}' for p in programs)
    return f'{base} [GM {gm}; Port {port}; Ch {channel + 1}]'


def route_midi(source):
    if source.type == 2 or source.ticks_per_beat <= 0:
        raise ValueError('Only synchronous SMF type 0/1 with PPQ timing is supported')
    routed = copy.deepcopy(source)
    rows = []
    melodic = drums = 0
    for ti,track in enumerate(source.tracks):
        if any(msg.type == 'sysex' for msg in track):
            raise ValueError('SysEx may reset multiple instruments; route manually before export')
        channels = {msg.channel for msg in track if channel_message(msg)}
        if not channels:
            continue
        if len(channels) != 1:
            raise ValueError(f'Track {ti} has multiple channels; split explicitly before routing')
        if not any(msg.type == 'note_on' and msg.velocity>0 for msg in track):
            raise ValueError(f'Track {ti} has channel controls but no notes; ownership is ambiguous')
        source_ports = set()
        current_port = 0
        for msg in track:
            if msg.type == 'midi_port':
                current_port = msg.port
            elif channel_message(msg):
                source_ports.add(current_port)
        if len(source_ports)>1:
            raise ValueError(f'Track {ti} changes ports; split explicitly before routing')
        # Require local program intent; do not guess programs from corrupted
        # globally shared channel state or redistribute control-only tracks.
        has_program = False
        for msg in track:
            if msg.type == 'program_change':
                has_program = True
            if msg.type == 'note_on' and msg.velocity>0 and not has_program:
                raise ValueError(f'Track {ti} needs a local Program Change before notes')
        old_channel = next(iter(channels))
        if old_channel == 9:
            port, channel = drums, 9
            drums += 1
        else:
            port, slot = divmod(melodic, len(MELODIC_CHANNELS))
            channel = MELODIC_CHANNELS[slot]
            melodic += 1
        if port > 255:
            raise ValueError('MIDI Port metadata capacity exceeded')
        programs = sorted({msg.program for msg in track if msg.type == 'program_change'})
        label = route_label(track.name, programs, port, channel)
        events = [(0,mido.MetaMessage('midi_port',port=port)),
                  (0,mido.MetaMessage('track_name',name=label))]
        for tick,_,msg in absolute(track):
            if msg.type in {'midi_port','track_name'}:
                continue
            if msg.type == 'instrument_name':
                msg = msg.copy(name=label)
            elif msg.type == 'channel_prefix' or channel_message(msg):
                msg = msg.copy(channel=channel)
            events.append((tick,msg))
        routed.tracks[ti] = from_absolute(events)
        rows.append(dict(track_index=ti,original_name=track.name,track_name=label,
            programs=programs,source_port=next(iter(source_ports),0),source_channel=old_channel,
            port=port,channel=channel,channel_display=channel+1,is_drum=old_channel==9,
            note_count=sum(msg.type=='note_on' and msg.velocity>0 for msg in track),
            cc64_count=sum(msg.type=='control_change' and msg.control==64 for msg in track)))
    verify_routing(source,routed)
    return routed, rows


def atomic_save(midi, path):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.mid',delete=False) as f:
        temp = Path(f.name)
    try:
        midi.save(temp)
        # Check parser support before publishing the file.
        mido.MidiFile(temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_parts(routed, rows, folder):
    """One file per endpoint; each requires its own receiving instrument."""
    folder = Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    # Global timing can be stored in any original track. Copy it to the
    # standalone conductor, including original multiplicity and absolute time.
    conductor_events = []
    for ti, track in enumerate(routed.tracks):
        for tick,ei,msg in absolute(track):
            if msg.type in GLOBAL_META or (not any(channel_message(m) for m in track)
                    and msg.type not in ROUTING_META | {'end_of_track'}):
                conductor_events.append((tick,ti,ei,msg))
    conductor_events.sort(key=lambda x:x[:3])
    parts=[]
    for row in rows:
        track = routed.tracks[row['track_index']]
        channel = 9 if row['is_drum'] else 0
        part = mido.MidiFile(type=1,ticks_per_beat=routed.ticks_per_beat,charset=routed.charset)
        part.tracks.append(from_absolute([(t,m) for t,_,_,m in conductor_events]))
        events=[]
        for tick,_,msg in absolute(track):
            if msg.type in GLOBAL_META: continue
            if msg.type=='midi_port': msg=msg.copy(port=0)
            elif msg.type in NAMES: msg=msg.copy(name=route_label(row['original_name'],row['programs'],0,channel))
            elif msg.type=='channel_prefix' or channel_message(msg): msg=msg.copy(channel=channel)
            events.append((tick,msg))
        part.tracks.append(from_absolute(events))
        path=folder/f"track_{row['track_index']:03d}_gm_{'_'.join(str(p) for p in row['programs'])}.mid"
        atomic_save(part,path)
        read=mido.MidiFile(path)
        if event_signature(track,True)!=event_signature(read.tracks[1],True):
            raise ValueError('Part channel events changed')
        if global_metadata(routed)!=global_metadata(read):
            raise ValueError('Part global timing metadata changed')
        notes=paired_notes(read,True)
        expected=Counter({(1,*key[1:]):count for key,count in paired_notes(routed).items()
                          if key[0]==row['track_index']})
        if notes!=expected: raise ValueError('Part notes changed')
        parts.append(dict(source_track=row['track_index'],file=str(path),sha256=sha256(path),
            port=0,channel=channel,note_count=sum(notes.values()),verified=True))
    return parts


def route_file(source, output, backup_dir=None, parts=True):
    source,output=Path(source),Path(output)
    if source.resolve()==output.resolve():
        raise ValueError('Use a separate output; input MIDI must remain unchanged')
    before=sha256(source)
    original=mido.MidiFile(source)
    routed,rows=route_midi(original)  # Preflight before backups/output.
    backup=None
    if backup_dir is not None:
        folder=Path(backup_dir)/before
        folder.mkdir(parents=True,exist_ok=True)
        backup=folder/source.name
        if backup.exists() and sha256(backup)!=before:
            raise ValueError('Existing backup differs from input')
        if not backup.exists(): shutil.copy2(source,backup)
        if sha256(backup)!=before: raise ValueError('Backup verification failed')
    atomic_save(routed,output)
    reread=mido.MidiFile(output)
    verification=verify_routing(original,reread)
    part_files=write_parts(reread,rows,output.parent/(output.stem+'_parts')/before[:16]) if parts else []
    if sha256(source)!=before: raise ValueError('Source changed during routing')
    report=dict(schema_version=1,source=str(source),output=str(output),source_sha256=before,
        output_sha256=sha256(output),backup=str(backup) if backup else None,
        convention='port/channel/program zero-based; channel_display is one-based',
        routing='one endpoint per channel-bearing track; melodic channels exclude 9',
        verification=verification,tracks=rows,parts=part_files,
        daw_verified=False,requires_port_aware_player=True)
    output.with_suffix('.routing.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


def export_routed_midi(midi_object, output):
    """Final miditoolkit boundary: dump once, rename, then use mido only."""
    from rename_midi_tracks import rename_midi
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        raw=Path(temp)/'unrouted.mid'
        midi_object.dump(str(raw))
        rename_report=rename_midi(raw,raw)
        report=route_file(raw,output)
        # Temporary paths are not provenance. This export's source is in-memory.
        report['source']='miditoolkit in-memory export (after naming)'
        output.with_suffix('.routing.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        rename_report['source']=rename_report['output']=str(output)
        for row in rename_report['tracks']:
            route=next(r for r in report['tracks'] if r['track_index']==row['track_index'])
            row['new_name']=route['track_name']
            row['port'],row['channels']=route['port'],[route['channel']]
        output.with_suffix('.tracks.json').write_text(json.dumps(rename_report,ensure_ascii=False,indent=2)+'\n')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('-o','--output',required=True,type=Path)
    parser.add_argument('--backup-dir',type=Path,default=Path('outputs/backups/midi_routing'))
    args=parser.parse_args()
    report=route_file(args.source,args.output,backup_dir=args.backup_dir)
    print(json.dumps(report['verification'],indent=2))
    print(f"Output: {args.output}; standalone parts: {len(report['parts'])}")

if __name__=='__main__': main()
