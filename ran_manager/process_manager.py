"""Manage only a gNB started by this manager; never signal an unrelated process."""
import os
from pathlib import Path
import signal
import subprocess
import time

class RanManager:
    def __init__(self, root=None):
        self.root = Path(root or Path(__file__).resolve().parents[1])
        self.pidfile = self.root / '.runtime/swarm-gnb.pid'
        self.logfile = self.root / '.runtime/swarm-gnb.log'
        self.disconnect_file = self.root / '.runtime/swarm-gnb-disconnect-time'
    def status(self):
        try:
            pid = int(self.pidfile.read_text())
            cmd = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
            if not cmd or Path(os.fsdecode(cmd[0])).resolve() != (self.root/'srsRAN_Project/build/apps/gnb/gnb').resolve(): return None
            if str(self.root/'configs/ran/gnb-swarm.yaml').encode() not in cmd: return None
            return {'pid':pid, 'pgid':os.getpgid(pid)}
        except (FileNotFoundError, ProcessLookupError, ValueError): return None
    def start(self):
        if self.status(): raise RuntimeError('Managed gNB already running')
        # The bundled RIC specifies a 60-second E2 time-to-wait after disconnect.
        # Wait only for stops recorded by this manager; do not guess after a crash.
        try:
            disconnected_at = float(self.disconnect_file.read_text())
            remaining = max(0.0, min(60.0, disconnected_at + 60.0 - time.time()))
            if remaining:
                print(f'Waiting {remaining:.1f} seconds for the RIC E2 time-to-wait.', flush=True)
                time.sleep(remaining)
        except FileNotFoundError:
            pass
        if subprocess.run(['pgrep','-x','gnb'],stdout=subprocess.DEVNULL).returncode == 0:
            raise RuntimeError('Another native gNB is already running')
        self.pidfile.parent.mkdir(parents=True, exist_ok=True)
        binary=self.root/'srsRAN_Project/build/apps/gnb/gnb'
        config=self.root/'configs/ran/gnb-swarm.yaml'
        with self.logfile.open('ab', buffering=0) as output:
            process=subprocess.Popen([str(binary),'-c',str(config)],stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
        self.pidfile.write_text(str(process.pid))
        # Popen can return before exec has installed the gNB command line.
        # Do not confuse this short process identity race with a failed start.
        end = time.monotonic() + 5
        while time.monotonic() < end:
            info = self.status()
            if info:
                return info
            if process.poll() is not None:
                self.pidfile.unlink(missing_ok=True)
                raise RuntimeError('gNB exited during startup; inspect the managed log')
            time.sleep(.05)
        raise TimeoutError('gNB process identity was not confirmed; inspect its PID and log before retrying')
    def stop(self, timeout=25):
        info=self.status()
        if not info: return False
        os.killpg(info['pgid'], signal.SIGINT)
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if not self.status():
                self.pidfile.unlink(missing_ok=True)
                self.disconnect_file.write_text(str(time.time()))
                return True
            time.sleep(.2)
        raise TimeoutError('gNB did not terminate gracefully; no forced signal was sent')
