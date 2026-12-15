"""Run Broadcast Studio with local conversation and the Windows audio backend."""
import asyncio
from brain import main, diagnostics
import max_style, webcam, controls, espn_sports, local_clock, local_conversation, public_feeds
import public_reference, web_lookup, wikipedia_reader

def install():
    import sys
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    for feature in (public_reference, espn_sports, wikipedia_reader, web_lookup,
                    public_feeds, controls, local_clock, local_conversation, webcam, max_style, diagnostics):
        feature.install(main)

if __name__ == "__main__":
    install()
    import threading
    from brain import presenter
    threading.Thread(target=presenter.prepare, name="Voice preload", daemon=True).start()
    try:
        asyncio.run(main.main())
    except KeyboardInterrupt:
        pass
