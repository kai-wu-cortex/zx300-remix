#!/usr/bin/env python3
"""Read-only Sony ZX300 2.02 playback ABI evidence check (not an installer).

No target code is loaded or executed. A successful result establishes only that
the supplied artifacts match the offline analysis, never runtime ABI readiness,
device compatibility, transaction validity, or audible effects.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from extract_sony_qt_audio import extract_class

HASHES = {
    'HgrmMediaPlayerApp_vendor': 'b3809b0ed65abe9060fa9f661eeae3b8460efca1bd108427b9aec32a64d5f0a4',
    'libPlayerServiceClient.so': 'c0f93b60ed5c8318fed4315145e9ec5abde607d125b52addf1a9425e350a4bef',
    'libPlayerService.so': 'eb0d1ede6837ce163babae33aae81f888a4140cf9d010b4d20ac4a1c830cca7f',
    'libSoundService.so': 'bb88ce881867533c3e8ce5cab24dbb316615d07512a91cda94e5d6b7be6e0785',
    'libSoundServiceFw.so': '0ad23b67b38b6766c846485d3783650405ab87c6704a1af2951dc04d707d6bfc',
    'libPlayerServiceClientUtil.so': '6e04e2d2a5cba6bbdf2deb79554706ff170cd138477f333aa91b4a55f4fb14bd',
}
REQUIRED = {
    'AudioPlayerImpl': {
        'OnReqOpen(TrackSequenceModel*,PlayState,int)': 'slot',
        'OnReqClose()': 'slot',
        'onNotifyPlayStateChanged(PlayState)': 'slot',
    },
    'AudioSourceMgr': {
        'notifyCurrentPlayState(PlayState)': 'signal',
        'onNotifyCurrentPlayState(PlayState)': 'slot',
    },
    'PowerSave': {
        'OnNotifyPlayState(PlayState)': 'slot',
        'PowerSaveNotify(PowerSaveTrigger)': 'signal',
    },
    'BasicPlayerControls': {
        'OnPlayButtonClicked()': 'slot',
        'OnNextButtonClicked()': 'slot',
        'OnPrevButtonClicked()': 'slot',
    },
    'MusicPlayerViewModelBase': {
        'OnScrubBarPressed()': 'slot',
        'OnScrubBarReleased(int)': 'slot',
        'OnNotifyPlaytime(int32_t,int32_t)': 'slot',
    },
    'ContentsViewModel': {'TouchListAt(int,QString)': 'slot'},
    'TrackSequenceViewModel': {'TouchListAt(int,QString)': 'slot'},
}


def check_artifact(name, data):
    digest = hashlib.sha256(data).hexdigest()
    if digest != HASHES[name]:
        raise ValueError(name + ': firmware hash mismatch')
    if (len(data) < 52 or data[:6] != b'\x7fELF\x01\x01'
            or struct.unpack_from('<H', data, 18)[0] != 40):
        raise ValueError(name + ': expected ARM32 little-endian ELF')
    return {'name': name, 'sha256': digest, 'bytes': len(data)}


def player_formats(data):
    # Pinned artifact: this table's pointers address the first PT_LOAD segment,
    # where original ELF VA equals file offset. It ends at a null pointer.
    rows = []
    for offset in range(0x14870, 0x14938, 8):
        pointer, value = struct.unpack_from('<II', data, offset)
        if not pointer:
            if offset != 0x14930 or value:
                raise ValueError('unexpected format table terminator')
            break
        end = data.find(b'\0', pointer, pointer + 16)
        if not (0x13c00 <= pointer <= 0x13c62) or end < pointer:
            raise ValueError('format table string outside verified bounds')
        rows.append({'extension': data[pointer:end].decode('ascii'), 'format': value})
    formats = {r['extension']: r['format'] for r in rows}
    if len(rows) != 24 or formats.get('mp3') != 2 or formats.get('flac') != 9:
        raise ValueError('unexpected PlayerService format enum')
    return rows


def verify(directory, client_util):
    result = {
        'schema': 1, 'firmware': 'Sony ZX300 2.02',
        'static_contract_verified': False, 'runtime_ready': False,
        'artifacts': [], 'errors': [],
        'limitations': [
            'Offline evidence only; does not verify the connected device or installation transaction.',
            'C++ object ownership, callbacks, native playback and effects still need runtime validation.',
            'Growth-file streaming and all output routes remain unverified.',
        ],
    }
    blobs = {}
    for name in HASHES:
        path = client_util if name == 'libPlayerServiceClientUtil.so' else directory / name
        try:
            data = path.read_bytes()
            result['artifacts'].append(check_artifact(name, data))
            blobs[name] = data
        except (OSError, ValueError) as error:
            result['errors'].append(str(error))
    # Fail before decoding layouts when any supplied artifact is unrecognized.
    if result['errors']:
        return result
    try:
        result['player_service_formats'] = player_formats(blobs['libPlayerServiceClientUtil.so'])
        contracts = []
        for short, required in REQUIRED.items():
            item = extract_class(blobs['HgrmMediaPlayerApp_vendor'], 'dmpapp::' + short)
            if item is None:
                raise ValueError(short + ': Qt metadata missing')
            signatures = {
                method['name'] + '(' + ','.join(a['type'] for a in method['arguments']) + ')': method['kind']
                for method in item['methods']
            }
            for signature, kind in required.items():
                if signatures.get(signature) != kind:
                    raise ValueError(short + ': signature mismatch: ' + signature)
            contracts.append({'class': item['class'], 'required': required,
                              'metadata_file_offset': item['metadata_offset']})
        result['qt_contracts'] = contracts
        result['static_contract_verified'] = True
    except (ValueError, IndexError, struct.error) as error:
        result['errors'].append(str(error))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library_directory', type=Path)
    parser.add_argument('--client-util', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = verify(args.library_directory, args.client_util)
    payload = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        sources = [(args.library_directory / n).resolve() for n in HASHES]
        if args.output.resolve() in sources + [args.client_util.resolve()]:
            parser.error('output must not overwrite a firmware input')
        args.output.write_text(payload, encoding='utf-8')
    print(payload)
    return 0 if result['static_contract_verified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
