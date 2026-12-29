"""Publish only the pinned aggregate reports for offline Studio."""
from pathlib import Path
import json
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[1]
PUBLIC=ROOT/'docs/studio/v7'
TARGET=ROOT/'psyforge/studio/static/fielddata.js'
REPORTS={
    'meeting':'eea0236606d94751e60f3b0f34990d5d5583a4f4b871068272e984034992253b',
    'bc3':'dcbbc00f0799ca5f14347fd8ab7bac39bb3c7f4c3d43305e9de56c6789458bc2',
    'voice':'77de2cbf7d0b46351586d789fcbc42923c72fe17d6a9b11fe6631c4a3c92e815',
    'leaders':'9fdeec014e741cbdef7a0b3c881492b8d03a18ec67bc327ba0df9a81cb902bea',
    'goods':'def39312b25b4a19c2c3e3cbddf357b940f43a86a701a06bc29b0fe5c6529c3c',
    'dpg':'0fde54eb37889881343aef881351621edd2ce3336c78b1fab788ef7ee5c199d9',
    'confidence':'34412178536dd196ff1ed13552f783911545abfcd6829860afcca2d2f8b34a94',
    'transfer':'9e19c6a7f823aae41165a914d9fa8ecb5e015f3b650bde1c0fa6164a4719379a',
    'ballots':'8f110e920512436541f85082c0ff17fddccaec7e1f1a67795c1adce9345b422f',
    'recal':'a87842ef1f117e14333f58a5f70ec0428abe51700f374f437a14874f2fd77e23',
    'diary':'12736c8a5d3710f6a786ee3b04434618ce747d6868742e33971f2af1c8a79a66',
    'norbury':'064b20702c426c9882c372f41d3f75d266a6cf8621ca3cc51b06648dd424ab05',
    'helping':'fb3051d9f9561224582efc73f0a12df3971c327bb8888885bdf0328b0b35d2c7'
}


def module():
    data={}
    for key,digest in REPORTS.items():
        blob=(PUBLIC/(key+'.json')).read_bytes()
        if sha256(blob).hexdigest()!=digest:
            raise ValueError('Review aggregate before publishing '+key)
        data[key]=json.loads(blob)
    return 'export const reports='+json.dumps(data,allow_nan=False,separators=(',',':'))+'\n'


if __name__=='__main__':
    TARGET.write_text(module(),encoding='utf-8')
