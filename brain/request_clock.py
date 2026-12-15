"""One local clock reading per outgoing AI prompt. No external time service."""
from datetime import datetime
def system_clock():
    d=datetime.now().astimezone()
    return f"Windows local time: {d.isoformat(timespec='seconds')} ({d:%A, %Z}). Memory and training data are not evidence of current facts."
