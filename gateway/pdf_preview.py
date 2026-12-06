"""Bounded first-page thumbnails; never execute embedded document content."""
import hashlib
from pathlib import Path
import shutil
import subprocess
from fastapi import HTTPException


def first_page(path:Path,cache:Path):
    if path.suffix.lower()!='.pdf': raise HTTPException(415,'PDF preview requires a PDF document')
    if path.stat().st_size>12*1024*1024: raise HTTPException(413,'PDF is too large')
    digest=hashlib.sha256(path.read_bytes()).hexdigest();target=cache/(digest+'.png')
    if target.exists(): return target
    renderer=shutil.which('pdftoppm')
    if not renderer: raise HTTPException(503,'Document preview is unavailable. Open the original document.')
    try:
        result=subprocess.run([renderer,'-f','1','-singlefile','-scale-to','1400','-png',str(path)],capture_output=True,timeout=20,check=True)
        if not result.stdout.startswith(b'\x89PNG') or len(result.stdout)>8*1024*1024: raise ValueError('Invalid thumbnail')
        cache.mkdir(parents=True,exist_ok=True)
        import tempfile
        import os
        with tempfile.NamedTemporaryFile(dir=cache,suffix='.tmp',delete=False) as output:
            temporary=Path(output.name);output.write(result.stdout)
        os.replace(temporary,target)
        return target
    except (subprocess.SubprocessError,OSError,ValueError) as exc:
        raise HTTPException(503,'Document preview is unavailable. Open the original document.') from exc
