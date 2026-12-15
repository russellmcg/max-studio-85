# Max | Broadcast Studio 85

**[Download for Windows](https://github.com/russellmcg/max-studio-85/releases/latest/download/Max-Studio-85-Windows.zip)** · Windows 11 x64 · Beta

Ask a question at the console, say “Hey Max”, or show Max something through your webcam. Tune the on-air personality, change the broadcast effects and export audio from the same local dashboard.

**Max’s voice is included.** No VoiceStudio, paid API key or Unreal installation is required. The ZIP contains the launcher, source and a reusable voice profile. On first launch, setup downloads the [OmniVoice model](https://huggingface.co/k2-fsa/OmniVoice) (about 3.3 GB), plus Python packages and local AI models. Compatible NVIDIA systems can download another 3.2 GiB for accelerated speech. CPU synthesis can be slow.

**Upgrading from beta 1?** Stop the existing server and close its launcher first. Extract this version to a fresh folder. Otherwise the launcher may connect to the older Windows voice.

**Voice data** lives in `brain/presenter.npz`. It contains encoded reference audio, its transcript and a loudness value. Anyone with the download can reuse this profile. No permission to redistribute the voice separately is implied.

## Start on Windows 11 x64

1. Download **Max-Studio-85-Windows.zip**.
2. Choose **Extract All**. Use a writable folder you trust, such as Documents. Open the extracted folder.
3. Double-click **Start Max.cmd**. Check and approve any installation prompts. Leave the terminal open.
4. When Studio opens, type “Tell me a joke” and click **Ask Max**. **Say it** reads your words aloud instead.
5. To use speech, turn **Microphone** on. Allow the first speech model downloads to finish, then say “Hey Max, tell me a joke.”

The first launch requires internet, Windows Package Manager (App Installer), and several GB of disk space. Setup installs uv and Ollama if missing, provisions Python 3.13 in .venv and downloads qwen3:4b-instruct. An existing installation is reused. No paid key or Unreal Editor is required for default chat. Inference speed varies by CPU, GPU and RAM.

## Everyday use

Open **Start Max.cmd** again to return to Studio. If a tab does not open, visit http://127.0.0.1:8866/. If the server is stopped, click Start server. Use Voice & effects to audition and export WAVs. Use Personality to change the speaking style, examples, greeting and sign-off. Save to apply changes to the next conversation turn.

## Optional webcam

Choose a camera on the Studio tab, then click **Webcam**. If prompted, download Gemma 3 4B through Ollama (several GB) and click Webcam again. Allow your browser to use the camera. Leave this Studio tab open. Choose a different device from the list once permission has been granted.

Ask “Hey Max, what am I holding?” or type “What do you see?” and click **Ask Max**. The mirrored preview stays in your browser. For each visual question, Studio sends one unmirrored JPEG to local Ollama through the local Python service. Studio does not save pictures. The answer can appear in conversation history and logs. Vision can make mistakes, especially with small print or counting. Wait for Vision ready. A blank test image warms the local vision model, which stays loaded until you turn Webcam off. The first start can take a minute.

Click **Webcam** again to stop, or close the tab. Camera permission may persist in your browser but capture starts off each visit. If access is blocked, check site permissions and Windows camera privacy settings. If a tab is suspended, reopen Studio and enable the webcam again.

Click Stop in Studio to stop the brain. Press Ctrl+C in the launcher to exit. If Windows asks to terminate the batch job, press Y and Enter. Closing only the browser leaves the service running. Ollama is a shared application and can remain open.

## Privacy and storage

The microphone starts off and remembers your choice. Speech recognition and default chat run locally. Online searches and live questions can send queries to third-party services including Wikipedia, Bing, ESPN and news feeds. Conversation text logging and detailed lookup audits default to off. Local sessions can show conversation text in the browser and terminal. Keep computer controls off unless you want to grant access. Do not publish a folder you have used without reviewing its contents.

Settings are stored next to the app and in %LOCALAPPDATA%\MaxStudioPublic. The app uses loopback ports 8865–8867 and Ollama on 11434. To uninstall, stop Studio and delete the extracted app folder. The shared Ollama installation, models, uv, caches and local profile are separate.

## Troubleshooting

- If winget is missing, install or update Microsoft App Installer, then reopen the launcher. If setup cannot find uv or Ollama, install them from https://docs.astral.sh/uv/ and https://ollama.com/download/windows and reopen the launcher.
- If chat is unavailable, open Ollama and run `ollama pull qwen3:4b-instruct` in PowerShell.
- If “Hey Max” is silent, select the actual microphone in Devices & AI instead of the default headset. Wait for recognition to finish loading. For audio problems check Windows output, microphone privacy permissions and Devices & AI. Check that the first model download completed.
- To rebuild dependencies, close the launcher, rename .venv and start again. For an update, extract into a new folder.
- This is a source-based beta. First-time package installs, speech model downloads and system prompts vary by Windows configuration.

## Credits and licensing

Derived from [Casey’s desk-robot](https://github.com/cgro00/desk-robot). Its MIT notice is included in LICENSE-desk-robot.txt. This distribution includes independent changes to the studio, speech processing and local conversation engine. Third-party software and model weights are downloaded separately under their respective terms. See requirements.txt, [uv](https://github.com/astral-sh/uv), [Ollama](https://github.com/ollama/ollama), [Qwen](https://ollama.com/library/qwen3:4b-instruct) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
