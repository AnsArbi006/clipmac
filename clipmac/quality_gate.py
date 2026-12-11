"""Small upload-side verification, independent of inference/media imports."""
import hashlib
import re
from pathlib import Path

VERSION = 1


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def required(clip, result, cfg):
    imported = clip.get('source_kind') == 'manual_import' and result.get('imported_final') is True
    return cfg.get('automatic_quality') is True and not imported


def rejection_reason(clip, result, cfg, *, verify_file=False):
    if not required(clip, result, cfg):
        return ''
    proof = result.get('automatic_quality')
    if (not isinstance(proof, dict) or type(proof.get('version')) is not int
            or proof['version'] != VERSION or proof.get('state') != 'passed'
            or not isinstance(clip.get('id'),str) or not clip['id']
            or proof.get('clip_id') != clip.get('id')
            or not isinstance(proof.get('file_sha256'), str)
            or re.fullmatch(r'[0-9a-f]{64}',proof['file_sha256']) is None
            or type(proof.get('visual_samples')) is not int
            or proof.get('visual_samples', 0) < 2
            or proof.get('decode_ok') is not True
            or proof.get('captions_ok') is not True):
        return 'Qualitätsprüfung fehlt oder ist nicht bestanden. Kein automatischer Upload.'
    if verify_file:
        try:
            if sha256_file(result['file']) != proof['file_sha256']:
                return 'Videodatei wurde seit der Qualitätsprüfung verändert. Neue Prüfung erforderlich.'
        except (KeyError, OSError, TypeError):
            return 'Geprüfte Videodatei fehlt oder ist nicht lesbar.'
    return ''
