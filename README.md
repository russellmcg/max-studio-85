<div align="center">

# MAX · BROADCAST STUDIO 85

**Your Windows voice assistant. Formerly the most trusted name in news on this particular desk.**

[**⬇ Download Max for Windows**](https://github.com/russellmcg/max-studio-85/releases/latest/download/Max-Studio-85-Windows.zip) &nbsp; · &nbsp; [**▶ Hear Max · 8 sec WAV**](https://raw.githubusercontent.com/russellmcg/max-studio-85/main/docs/max.wav) &nbsp; · &nbsp; [Release notes & checksum](https://github.com/russellmcg/max-studio-85/releases/latest)

Windows 11 x64 &nbsp; / &nbsp; Beta 2 &nbsp; / &nbsp; Voice included &nbsp; / &nbsp; No paid API key

</div>

> **MAX** &nbsp; “Good evening. I was promised a prime-time slot, a corner office and a staff of forty. I’ve just been informed I’ll be sharing a USB hub with a little fan.”

![Broadcast Studio 85 dashboard with Max’s sunset test card, microphone, speaker, webcam, audio monitor and chat controls](docs/studio.png)

## Good evening. You’re my entire audience.

I’m Max. I live on your PC, I can look things up online, and if you turn on the webcam I can finally answer the question that’s been keeping the nation awake.

> **YOU** &nbsp; What am I holding?<br>
> **MAX** &nbsp; A stapler.<br>
> **YOU** &nbsp; How many fingers am I holding up?<br>
> **MAX** &nbsp; One. I see the review is in.

This download includes **my voice and the studio console** you see above. The console opens in your browser and runs on your PC. My animated Unreal character is a separate project. Apparently we’re doing radio until the cheekbones come in.

## Put me on the air

1. **[Download the Windows ZIP](https://github.com/russellmcg/max-studio-85/releases/latest/download/Max-Studio-85-Windows.zip)** and choose **Extract All**. Use a writable folder such as Documents.
2. Open the extracted folder and double-click **Start Max.cmd**. Review the installation prompts and leave the terminal open. The first launch downloads several GB.
3. When Studio opens, type **Announce my return from the kitchen as if I’ve just landed on the moon** and click **Ask Max**.
4. For hands-free chat, select your microphone in **Devices & AI**, turn **Microphone** on and let speech recognition load. Say **“Hey Max”** and wait for the greeting.

**Ask Max** lets me answer. **Say it** makes me read whatever you type. One of these buttons gives you complete editorial control. I’ve filed a grievance about it.

## Tonight on Channel 85

| Time | Programme | Your cue |
| --- | --- | --- |
| 6:00 | **The Six O’Clock News** | “Hey Max, what’s in the news today? Give me the short version.” |
| 6:01 | **The Weather, Despite Our Objections** | “Is it going to rain in Chicago, or do I have to go jogging?” |
| 6:05 | **Investigative Reporting** | “Who invented the snooze button?” Then ask “Tell me more.” |
| 6:14 | **Investigative Reporting** | Nine minutes later, ask again. |
| 6:30 | **Antiques Roadshow, Office Supplies Division** | Turn on **Webcam**, wait for **Vision ready**, hold something up and ask “What am I holding?” |
| 7:00 | **The Annual Employee Review** | Open **Personality**. Change my greeting, speaking style or sign-off. Save to hear the changes on my next reply. |

### A word from our s-s-sponsor

Open **Voice & effects**, turn up the stutter and pitch jumps, then preview this line and export it as a WAV.

> “Tonight’s broadcast is brought to you by the letter B. We paid for it once. We intend to get our money’s worth.”

## Before the first broadcast

You’ll need internet for setup, Windows Package Manager (App Installer) and room for several GB of downloads. Setup installs uv and Ollama if missing, provisions Python 3.13 in `.venv` and downloads Qwen 3 4B Instruct for chat. It reuses existing installations where possible.

The included Max profile works without VoiceStudio. The [OmniVoice model](https://huggingface.co/k2-fsa/OmniVoice) adds about 3.3 GB. Compatible NVIDIA systems may download another 3.2 GiB for GPU acceleration. CPU speech synthesis can be slow. Webcam vision is optional and needs its own model.

**Upgrading from beta 1?** Stop Studio and exit the old launcher first. Extract beta 2 to a fresh folder so you don’t reconnect to the old Windows voice.

**Returning to Studio?** Run **Start Max.cmd** again. If the browser doesn’t open, visit [the local console](http://127.0.0.1:8866/). If the server is stopped, click **Start server**.

## Optional webcam · live from your kitchen

Choose a camera on the Studio tab, then click **Webcam**. If prompted, download Gemma 3 4B through Ollama (several GB) and click Webcam again. Allow your browser to use the camera. Leave this Studio tab open. Choose a different device from the list once permission has been granted.

Ask “Hey Max, what am I holding?” or type “What do you see?” and click **Ask Max**. The mirrored preview stays in your browser. For each visual question, Studio sends one unmirrored JPEG to local Ollama through the local Python service. Studio does not save pictures. The answer can appear in conversation history and logs. Vision can make mistakes, especially with small print or counting. Wait for Vision ready. A blank test image warms the local vision model, which stays loaded until you turn Webcam off. The first start can take a minute.

Click **Webcam** again to stop, or close the tab. Camera permission may persist in your browser but capture starts off each visit. If access is blocked, check site permissions and Windows camera privacy settings. If a tab is suspended, reopen Studio and enable the webcam again.

### How to take me off the air

Closing the browser is like turning your chair around. I’m still here.

Click **Stop** in Studio to stop the brain. Press Ctrl+C in the launcher to exit. If Windows asks to terminate the batch job, press Y and Enter. Closing only the browser leaves the service running. Ollama is a shared application and can remain open.

## Privacy and storage

**The included voice is reusable.** `brain/presenter.npz` contains encoded reference speech, the corresponding transcript and a loudness value. No permission to redistribute the voice separately is implied.

The microphone starts off and remembers your choice. Speech recognition and default chat run locally. Online searches and live questions can send queries to third-party services including Wikipedia, Bing, ESPN and news feeds. Conversation text logging and detailed lookup audits default to off. Local sessions can show conversation text in the browser and terminal. Keep computer controls off unless you want to grant access. Do not publish a folder you have used without reviewing its contents.

Settings are stored next to the app and in %LOCALAPPDATA%\MaxStudioPublic. The app uses loopback ports 8865–8867 and Ollama on 11434. To uninstall, stop Studio and delete the extracted app folder. The shared Ollama installation, models, uv, caches and local profile are separate.

## Please stand by · troubleshooting

> **MAX** &nbsp; “We’re experiencing technical difficulties. For once, those aren’t the ones you selected in Voice & effects.”


- If winget is missing, install or update Microsoft App Installer, then reopen the launcher. If setup cannot find uv or Ollama, install them from https://docs.astral.sh/uv/ and https://ollama.com/download/windows and reopen the launcher.
- If chat is unavailable, open Ollama and run `ollama pull qwen3:4b-instruct` in PowerShell.
- If “Hey Max” is silent, select the actual microphone in Devices & AI instead of the default headset. Wait for recognition to finish loading. For audio problems check Windows output, microphone privacy permissions and Devices & AI. Check that the first model download completed.
- To rebuild dependencies, close the launcher, rename .venv and start again. For an update, extract into a new folder.
- This is a source-based beta. First-time package installs, speech model downloads and system prompts vary by Windows configuration.

## Credits and licensing

Derived from [Casey’s desk-robot](https://github.com/cgro00/desk-robot). Its MIT notice is included in LICENSE-desk-robot.txt. This distribution includes independent changes to the studio, speech processing and local conversation engine. Third-party software and model weights are downloaded separately under their respective terms. See requirements.txt, [uv](https://github.com/astral-sh/uv), [Ollama](https://github.com/ollama/ollama), [Qwen](https://ollama.com/library/qwen3:4b-instruct) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

---

**11:59 PM · Station sign-off**

*From both of us here at Broadcast Studio 85, good night.*

*The fan would like to thank you for your support.*
