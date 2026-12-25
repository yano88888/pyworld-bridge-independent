from pathlib import Path
import argparse
import json
from zipfile import ZipFile,ZIP_DEFLATED
from io import BytesIO

ROOT=Path(__file__).resolve().parent
DIST=ROOT/"dist"
FILES=("README.md","LICENSE","THIRD_PARTY.md","Setup.cmd","Open-Editor.cmd","package.json","compiler.py","editor.py","editor_reference.py","editor_workspace.py","editor_context.py","editor_llm.py","local_llm.py","USER_GUIDE.html","API_REFERENCE.html","build_api_reference.py","CAPABILITY_MATRIX.md",
       "bridge/local.mjs","bridge/package.json","bridge/package-lock.json","licenses/ws-LICENSE.txt",
       "examples/python_basics.py","examples/command_countdown.py","examples/night_trial.py","examples/block_observer.py","examples/checkpoint_race.py","examples/garden_pavilion.py","GAME_AND_BUILD.md","COMMANDS_AND_API.md","examples/treasure_room.py","examples/round_tower.py","examples/if_while_trace.py","examples/starter_build.py")
PACK=("manifest.json","scripts/main.js","scripts/runtime.js","scripts/command_tools.js")

def release(destination):
    lock=json.loads((ROOT/"bridge/package-lock.json").read_text(encoding="utf-8"))
    assert set(lock["packages"])=={"","node_modules/ws"}
    assert lock["packages"]["node_modules/ws"]["version"]=="8.23.4"
    assert lock["packages"]["node_modules/ws"]["license"]=="MIT"
    pack=BytesIO()
    with ZipFile(pack,"w",ZIP_DEFLATED) as z:
        for n in PACK:z.writestr(n,(ROOT/"pack"/n).read_bytes())
    destination.mkdir(parents=True,exist_ok=True)
    outer=destination/"PyWorld-Bridge-Independent-preview-Pack-0.4.7-Windows.zip"
    standalone=destination/"PyWorld-Independent-0.4.7.mcpack"
    if outer.exists() or standalone.exists(): raise FileExistsError("出力先は空にしてください。")
    standalone.write_bytes(pack.getvalue())
    with ZipFile(outer,"x",ZIP_DEFLATED) as z:
        for n in FILES:z.writestr("PyWorld-Independent/"+n,(ROOT/n).read_bytes())
        z.writestr("PyWorld-Independent/"+standalone.name,standalone.read_bytes())
    with ZipFile(outer) as z:
        assert z.testzip() is None and len(z.namelist())==len(FILES)+1
        with ZipFile(BytesIO(z.read("PyWorld-Independent/"+standalone.name))) as nested:
            assert nested.testzip() is None and set(nested.namelist())==set(PACK)
    print(outer,outer.stat().st_size,len(FILES)+1)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=DIST)
    release(parser.parse_args().out)
