# Max Studio 85 on Mac

**Experimental developer kit for people who already have Lite working.** This is source for a Mac port. It has not been compiled or tested on macOS. It cannot reproduce the exact Windows face out of the box.

[Download the Unreal project and Python bridge](./Max-Mac-Source.zip) · [SHA-256](./SHA256SUMS.txt)

The ZIP includes the UE 5.8 game module, studio map, camera and lights, animated panel material, speech poses, glasses, hair, fitted suit, Python pose sender and two test utilities. The Windows tray host, Epic engine, original head, DNA, shared rig, baked skin, teeth materials and groom assets are excluded. Generate a local character through Epic. Existing Lite handles voice, microphone and chat. Keep your working Lite installation intact.

## 1. Verify the link without Unreal

1. Extract the kit. Stop any other running Lite backend. Activate the Python environment that already runs your Mac version of Lite.
2. In the extracted project folder run `python3 listen.py`. This listens on loopback UDP 18901 and exits after printing one pose.
3. From a separate terminal in a **copy** of the working Lite source folder, with its environment activated, run `python3 /path/to/extracted/run_visual.py`. Replace the path with the actual one. This replaces the usual studio_engine.py invocation for the test. It assumes the public Python module layout. Keep any environment variables required by your port. If you have a custom launcher, insert the following after studio_engine.install() and before running its async main loop, with the extracted project on PYTHONPATH. Use only one launcher.

~~~python
from companion import pose
pose.install(studio_engine.main)
~~~

4. Have Lite speak. Expect a JSON packet with kind pose, stamp in seconds, level, phone, tilt, chin, emotion and glitch. The listener must exit before starting Unreal. Install a compatible Mac [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) executable on PATH as rhubarb or at tools/rhubarb inside the extracted project for phonetic cues. If unavailable the sender falls back to audio levels.

## 2. Bring up the character

1. Check [Epic's macOS prerequisites](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine) and [MetaHuman hardware requirements](https://dev.epicgames.com/documentation/metahuman/metahuman-hardware-requirements-in-unreal-engine?application_version=5.8). Use matching UE 5.8, Xcode and MetaHuman Creator content. Generate project files for VicVector.uproject and build VicVectorEditor for Mac. Start with a normal Unreal window. The initial editor map is intentionally empty.
2. **Before opening Studio**, create a MetaHuman named Vic using your own licensed assets. Rig it with joints and blendshapes and assemble using UE Cine. Target /Game/MetaHumans/Vic/BP_Vic (Content/MetaHumans/Vic/BP_Vic.uasset). Keep the Face and Body component names and the standard MetaHuman skeleton. The C++ controller looks for BP_Vic_C. A different face will look different. Adjust the fit of hair, glasses and collar for your proportions.
3. Import SourceArt/Suit/BlackTieAtlas.png as /Game/PresenterStyle/BlackTieAtlas. The original imported texture contained a local file path. Check the BlackTieWorsted material texture reference. Use the new character's default face and teeth materials.
4. Open /Game/Presenters/Studio on a copy. Expect some missing references to the original groom or skin. Clear stale material overrides and verify the Vic actor exists. If absent, place BP_Vic and align it to the suit. Preserve the camera, lights and backdrop. Avoid saving over your only copy. Check the Game Instance is MaxStudio and run Standalone Game. The project uses 30 FPS with ray tracing and Lumen off. For performance try r.ScreenPercentage 100.
5. Run `python3 check_renderer.py` in the extracted folder while Lite speaks. This checks UDP 18902 for five seconds. Look for a bound face and a changing playback clock. Check mouth timing by ear and eye. If compiling fails, share the first build error, Mac chip, macOS, Xcode and UE versions after removing private paths. Package for Mac only after validating the editor build.

## Scope and credits

The actual game module is in Source/VicVector/MaxLive.cpp. The Mac adaptation skips Windows-specific voice alignment flags and the original skin overrides. Studio uses its saved materials. Scripts/build_max_panels.py is optional authoring source and overwrites the Panels material if run. No editor script is needed to open the project.

The fitted suit derives from [MakeHuman male_elegantsuit01](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html), listed under [CC0](https://www.makehumancommunity.org/about/license.html). Unreal and MetaHuman are Epic technologies. Obtain Epic content under your own [Unreal terms](https://www.unrealengine.com/en-US/eula/unreal). This project grants no rights to third-party characters, voices or marks. Do not commit locally assembled MetaHuman assets, credentials or machine-specific files to the public repository.
