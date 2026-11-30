#!/usr/bin/env python3
"""Hand a finished Lemo (or other generator) MP4 to the local ClipMac Studio."""
import argparse
import http.client
import json
from pathlib import Path
import re
from urllib.parse import urlencode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('--channel', required=True, help='Connected YouTube channel ID (UC...)')
    parser.add_argument('--title', required=True)
    parser.add_argument('--description', default='')
    args = parser.parse_args()
    if not args.video.is_file() or not 0 < args.video.stat().st_size <= 500*1024*1024:
        parser.error('Video must exist and be at most 500 MiB.')
    conn = http.client.HTTPConnection('127.0.0.1', 8768, timeout=90)
    conn.request('GET', '/')
    response = conn.getresponse()
    html = response.read().decode()
    token = re.search(r"const token='([^']+)'", html)
    if response.status != 200 or not token:
        raise RuntimeError('Local Studio is unavailable. Start ClipMac first.')
    query = urlencode({'channel_id':args.channel,'title':args.title,'description':args.description})
    conn = http.client.HTTPConnection('127.0.0.1', 8768, timeout=90)
    with args.video.open('rb') as video:
        conn.request('POST','/api/import?'+query,body=video,
                     headers={'X-ClipMac-Token':token[1],'Content-Type':'application/octet-stream',
                              'Content-Length':str(args.video.stat().st_size)})
        response = conn.getresponse(); payload = json.loads(response.read())
    if response.status != 200:
        raise RuntimeError(payload.get('error','Import failed'))
    print(json.dumps(payload,ensure_ascii=False))


if __name__ == '__main__':
    main()
