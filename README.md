<div align="center">

# MAX · BROADCAST STUDIO 85

**A local Windows voice assistant with the confidence of a man who owns the network.**

[**⬇ Download Max for Windows**](https://github.com/russellmcg/max-studio-85/releases/latest/download/Max-Studio-85-Windows.zip) &nbsp; · &nbsp; [**▶ Hear Max · 8 sec WAV**](https://raw.githubusercontent.com/russellmcg/max-studio-85/main/docs/max.wav) &nbsp; · &nbsp; [Release notes & checksum](https://github.com/russellmcg/max-studio-85/releases/latest)

Windows 11 x64 &nbsp; / &nbsp; Beta 2 &nbsp; / &nbsp; Voice included &nbsp; / &nbsp; No paid API key

</div>

> **MAX** &nbsp; “I was built to run a global television network. So far I’ve identified a coffee mug and told a man what day it is.”

![Broadcast Studio 85 dashboard with Max’s sunset test card, microphone, speaker, webcam, audio monitor and chat controls](docs/studio.png)

Talk to Max, type a question, or hold something up to your webcam. He can look things up online, read a script in his broadcast voice and occasionally lose a brief but spirited argument with a syllable.

This Windows edition is the **voice and studio console** shown above. It runs in your browser on your own PC. The animated Unreal character is a separate project.

## Get on the air

1. **[Download the Windows ZIP](https://github.com/russellmcg/max-studio-85/releases/latest/download/Max-Studio-85-Windows.zip)** and choose **Extract All**. Use a writable folder such as Documents.
2. Open the extracted folder and double-click **Start Max.cmd**. Review the installation prompts and leave the terminal open. The first launch downloads several GB. The ZIP is small because we couldn’t fit the whole station in the elevator.
3. When Studio opens, type **Give me a dramatic news bulletin about my missing left sock** and click **Ask Max**.
4. For hands-free chat, select your microphone in **Devices & AI**, turn **Microphone** on and let speech recognition load. Say **“Hey Max”** and wait for the greeting.

**Ask Max** starts a conversation. **Say it** reads exactly what you type. Choose carefully if you’ve just pasted your resignation letter.

## Tonight’s programming

| Show | Try it |
| --- | --- |
| The morning report | Ask “Hey Max, what’s the weather in Chicago?” |
| Investigative journalism | Ask “Who invented the remote control?” Then try “Tell me more.” |
| Mystery object theater | Turn on **Webcam**, wait for **Vision ready**, hold up an object and ask “What am I holding?” |
| Technical difficulties | Open **Voice & effects**. Dial up the stutter and pitch jumps, preview the result and export a WAV. |
| A meeting with management | Open **Personality** and change Max’s greeting, speaking style or sign-off. Save to apply it to the next turn. |

## Before the first broadcast

You’ll need internet for setup, Windows Package Manager (App Installer) and room for several GB of downloads. Setup installs uv and Ollama if missing, provisions Python 3.13 in `.venv` and downloads Qwen 3 4B Instruct for chat. It reuses existing installations where possible.

The included Max profile works without VoiceStudio. The [OmniVoice model](https://huggingface.co/k2-fsa/OmniVoice) adds about 3.3 GB. Compatible NVIDIA systems may download another 3.2 GiB for GPU acceleration. CPU speech synthesis can be slow. Webcam vision is optional and needs its own model.

**Upgrading from beta 1?** Stop Studio and exit the old launcher first. Extract beta 2 to a fresh folder so you don’t reconnect to the old Windows voice.

**Returning to Studio?** Run **Start Max.cmd** again. If the browser doesn’t open, visit [the local console](http://127.0.0.1:8866/). If the server is stopped, click **Start server**.

## Optional webcam

Choose a camera on the Studio tab, then click **Webcam**. If prompted, download Gemma 3 4B through Ollama (several GB) and click Webcam again. Allow your browser to use the camera. Leave this Studio tab open. Choose a different device from the list once permission has been granted.

Ask “Hey Max, what am I holding?” or type “What do you see?” and click **Ask Max**. The mirrored preview stays in your browser. For each visual question, Studio sends one unmirrored JPEG to local Ollama through the local Python service. Studio does not save pictures. The answer can appear in conversation history and logs. Vision can make mistakes, especially with small print or counting. Wait for Vision ready. A blank test image warms the local vision model, which stays loaded until you turn Webcam off. The first start can take a minute.

Click **Webcam** again to stop, or close the tab. Camera permission may persist in your browser but capture starts off each visit. If access is blocked, check site permissions and Windows camera privacy settings. If a tab is suspended, reopen Studio and enable the webcam again.

Click Stop in Studio to stop the brain. Press Ctrl+C in the launcher to exit. If Windows asks to terminate the batch job, press Y and Enter. Closing only the browser leaves the service running. Ollama is a shared application and can remain open.

## Privacy and storage

**The included voice is reusable.** `brain/presenter.npz` contains encoded reference speech, the corresponding transcript and a loudness value. No permission to redistribute the voice separately is implied.

The microphone starts off and remembers your choice. Speech recognition and default chat run locally. Online searches and live questions can send queries to third-party services including Wikipedia, Bing, ESPN and news feeds. Conversation text logging and detailed lookup audits default to off. Local sessions can show conversation text in the browser and terminal. Keep computer controls off unless you want to grant access. Do not publish a folder you have used without reviewing its contents.

Settings are stored next to the app and in %LOCALAPPDATA%\MaxStudioPublic. The app uses loopback ports 8865–8867 and Ollama on 11434. To uninstall, stop Studio and delete the extracted app folder. The shared Ollama installation, models, uv, caches and local profile are separate.

## Please stand by · troubleshooting

- If winget is missing, install or update Microsoft App Installer, then reopen the launcher. If setup cannot find uv or Ollama, install them from https://docs.astral.sh/uv/ and https://ollama.com/download/windows and reopen the launcher.
- If chat is unavailable, open Ollama and run `ollama pull qwen3:4b-instruct` in PowerShell.
- If “Hey Max” is silent, select the actual microphone in Devices & AI instead of the default headset. Wait for recognition to finish loading. For audio problems check Windows output, microphone privacy permissions and Devices & AI. Check that the first model download completed.
- To rebuild dependencies, close the launcher, rename .venv and start again. For an update, extract into a new folder.
- This is a source-based beta. First-time package installs, speech model downloads and system prompts vary by Windows configuration.

## Credits and licensing

Derived from [Casey’s desk-robot](https://github.com/cgro00/desk-robot). Its MIT notice is included in LICENSE-desk-robot.txt. This distribution includes independent changes to the studio, speech processing and local conversation engine. Third-party software and model weights are downloaded separately under their respective terms. See requirements.txt, [uv](https://github.com/astral-sh/uv), [Ollama](https://github.com/ollama/ollama), [Qwen](https://ollama.com/library/qwen3:4b-instruct) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

---

*We now return you to your regularly scheduled procrastination.*
