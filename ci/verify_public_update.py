"""Use the public update path. Never run the installer from this check."""
from pathlib import Path
import shutil, sys, time
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater
from build_info import VERSION,BUILD,ATTEMPT,DRAFT

if __name__=="__main__":
    expected=f"v{VERSION}-build.{BUILD}.{ATTEMPT}"
    filename=updater.installer_name(updater.current_key())
    local=Path("release")/filename
    assert not DRAFT and local.is_file()
    # This release retains the 0.7.11 feed and download logic. Check discovery and an anonymous download.
    with patch.object(updater,"current_key",return_value=(0,7,11,31,1)):
        for pause in (0,5,10,15,20):
            time.sleep(pause)
            try:
                found=updater.find_update()
                if found!=(expected,filename):
                    raise RuntimeError(f"Expected {expected}, found {found}")
                file=updater.download(*found)
                break
            except (OSError,RuntimeError) as exc:
                print("Public feed retry",exc)
        else:raise RuntimeError("The public update could not be downloaded")
    try:
        assert updater.sha256_file(file)==updater.sha256_file(local)
        print("PUBLIC_UPDATE_VERIFIED",expected,updater.sha256_file(file))
    finally:shutil.rmtree(file.parent)
