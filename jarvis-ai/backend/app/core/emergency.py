import asyncio
import time
import signal
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ManagedProcess:
    id: str
    name: str
    pid: int
    command: str
    cwd: str
    started_at: float = field(default_factory=time.time)
    proc: Optional[subprocess.Popen] = None


class EmergencyStopCoordinator:
    """Global kill-switch coordinating cancellation of streams, agents, voice, and child processes."""

    def __init__(self) -> None:
        self._stop_generation = 0
        self._active_streams: Dict[str, asyncio.Event] = {}
        self._processes: Dict[str, ManagedProcess] = {}
        self.emergency_active: bool = False
        self.last_stop_at: Optional[float] = None
        self.last_stop_reason: str = ""
        self.mic_muted: bool = False
        self.listening: bool = False
        self.wake_word_enabled: bool = False

    def create_cancel_event(self, stream_id: str) -> asyncio.Event:
        ev = asyncio.Event()
        self._active_streams[stream_id] = ev
        return ev

    def release_cancel_event(self, stream_id: str) -> None:
        self._active_streams.pop(stream_id, None)

    def cancel_stream(self, stream_id: str) -> bool:
        ev = self._active_streams.get(stream_id)
        if ev:
            ev.set()
            return True
        return False

    def register_process(self, managed: ManagedProcess) -> None:
        self._processes[managed.id] = managed

    def unregister_process(self, process_id: str) -> None:
        self._processes.pop(process_id, None)

    def list_processes(self) -> List[dict]:
        alive: List[dict] = []
        dead_ids: List[str] = []
        for pid_key, mp in self._processes.items():
            if mp.proc and mp.proc.poll() is not None:
                dead_ids.append(pid_key)
                continue
            alive.append(
                {
                    "id": mp.id,
                    "name": mp.name,
                    "pid": mp.pid,
                    "command": mp.command,
                    "cwd": mp.cwd,
                    "started_at": mp.started_at,
                }
            )
        for did in dead_ids:
            self._processes.pop(did, None)
        return alive

    def stop_process(self, process_id: str) -> bool:
        mp = self._processes.pop(process_id, None)
        if not mp:
            return False
        self._terminate_managed(mp)
        return True

    def _terminate_managed(self, mp: ManagedProcess) -> None:
        if mp.proc and mp.proc.poll() is None:
            try:
                mp.proc.terminate()
                mp.proc.wait(timeout=3)
            except Exception:
                try:
                    mp.proc.kill()
                except Exception:
                    pass
        elif mp.pid:
            try:
                import psutil
                p = psutil.Process(mp.pid)
                for child in p.children(recursive=True):
                    child.terminate()
                p.terminate()
            except Exception:
                try:
                    import os
                    os.kill(mp.pid, signal.SIGTERM)
                except Exception:
                    pass

    def trigger_emergency_stop(self, reason: str = "User triggered emergency stop") -> dict:
        self._stop_generation += 1
        self.emergency_active = True
        self.listening = False
        self.wake_word_enabled = False
        self.last_stop_at = time.time()
        self.last_stop_reason = reason

        cancelled_streams = 0
        for ev in list(self._active_streams.values()):
            if not ev.is_set():
                ev.set()
                cancelled_streams += 1

        stopped_processes = 0
        for mp in list(self._processes.values()):
            self._terminate_managed(mp)
            stopped_processes += 1
        self._processes.clear()

        return {
            "stopped": True,
            "generation": self._stop_generation,
            "cancelled_streams": cancelled_streams,
            "stopped_processes": stopped_processes,
            "listening": self.listening,
            "wake_word_enabled": self.wake_word_enabled,
            "reason": reason,
            "timestamp": self.last_stop_at,
        }

    def reset_emergency(self) -> dict:
        self.emergency_active = False
        return self.status()

    def status(self) -> dict:
        return {
            "emergency_active": self.emergency_active,
            "generation": self._stop_generation,
            "active_streams": len(self._active_streams),
            "running_processes": self.list_processes(),
            "mic_muted": self.mic_muted,
            "listening": self.listening,
            "wake_word_enabled": self.wake_word_enabled,
            "last_stop_at": self.last_stop_at,
            "last_stop_reason": self.last_stop_reason,
        }


emergency_coordinator = EmergencyStopCoordinator()
