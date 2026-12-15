"""Optional CUDA acceleration. Preserve the CPU install on unsupported machines."""
import subprocess
import sys

def supported():
    try:
        result = subprocess.run(["nvidia-smi","--query-gpu=driver_version,memory.total,compute_cap",
                                 "--format=csv,noheader,nounits"], capture_output=True,
                                text=True, timeout=8,check=True)
        driver, memory, capability = result.stdout.splitlines()[0].split(",")
        return int(driver.split(".")[0]) >= 572 and int(memory) >= 8000 and 7.5 <= float(capability) <= 12
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return False

if __name__ == "__main__" and supported():
    print("Installing NVIDIA speech acceleration (3.2 GiB)...", flush=True)
    command = ["uv","pip","install","--python",sys.executable,"--no-deps"]
    gpu = command + ["--index-url","https://download.pytorch.org/whl/cu128",
                     "torch==2.8.0+cu128","torchaudio==2.8.0+cu128"]
    if subprocess.run(gpu).returncode:
        print("Using CPU speech instead.")
        subprocess.run(command+["torch==2.8.0","torchaudio==2.8.0"],check=True)
